"""进度上报。事件只携带消息引用，渲染留在展示层。"""

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Literal

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MessageRef:
    """可翻译消息的引用，不是渲染后的字符串。"""

    key: str
    """翻译键。"""
    params: dict[str, object] = field(default_factory=dict)
    """``**kwargs`` 透传容器，对应 translate(language, key, **kwargs)。"""


@dataclass(frozen=True)
class ErrorRef:
    """错误消息的引用。"""

    key: str
    """翻译键。"""
    params: dict[str, object] = field(default_factory=dict)
    """``**kwargs`` 透传容器。"""


@dataclass(frozen=True)
class PhaseRef:
    """进度分组的快照。"""

    name: MessageRef
    """分组名称。"""
    current: int = 0
    """当前步数。"""
    total: int | None = None
    """总步数。"""


ProgressKind = Literal[
    'started', 'message', 'step', 'phase_enter', 'phase_exit', 'finished', 'failed'
]


@dataclass(frozen=True)
class TaskProgressEvent:
    """进度事件。"""

    run_id: str
    """运行标识。"""
    task_id: str
    """任务标识。"""
    kind: ProgressKind
    """事件类型。"""
    seq: int
    """单调递增序号，供展示层检测丢事件。"""
    at: float
    """事件时间戳。"""
    percent: int | None = None
    """任务内百分比。"""
    phase_path: tuple[PhaseRef, ...] = ()
    """当前进度分组路径。"""
    message: MessageRef | None = None
    """消息引用。"""
    error: ErrorRef | None = None
    """错误引用。"""
    run_total_tasks: int | None = None
    """本轮任务总数。"""
    run_completed_tasks: int | None = None
    """本轮已完成任务数。"""


@dataclass(frozen=True)
class TaskProgressSnapshot:
    """单个任务的最新进度状态。"""

    run_id: str
    task_id: str
    at: float
    status: Literal['running', 'finished', 'failed', 'interrupted']
    percent: int | None = None
    message: MessageRef | None = None
    current_steps: int | None = None
    total_steps: int | None = None
    phase: MessageRef | None = None
    phase_path: tuple[PhaseRef, ...] = ()
    error: ErrorRef | None = None
    run_total_tasks: int | None = None
    run_completed_tasks: int | None = None


class ProgressHub:
    """线程安全的进度事件总线。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: list[Callable[[TaskProgressEvent], None]] = []
        self._latest_by_task: dict[str, TaskProgressSnapshot] = {}
        self._seq = 0

    def next_seq(self) -> int:
        """分配单调递增的事件序号。"""
        with self._lock:
            self._seq += 1
            return self._seq

    def publish(self, event: TaskProgressEvent) -> None:
        """更新快照并通知订阅者。单个订阅者异常只记录日志。"""
        with self._lock:
            self._latest_by_task[event.task_id] = _next_snapshot(
                self._latest_by_task.get(event.task_id), event
            )
            subscribers = list(self._subscribers)
        for callback in subscribers:
            try:
                callback(event)
            except Exception:
                logger.exception('Progress subscriber raised an exception.')

    def subscribe(self, callback: Callable[[TaskProgressEvent], None]) -> Callable[[], None]:
        """订阅事件，返回 unsubscribe 函数。"""
        with self._lock:
            self._subscribers.append(callback)

        def _unsubscribe() -> None:
            with self._lock:
                if callback in self._subscribers:
                    self._subscribers.remove(callback)

        return _unsubscribe

    def snapshot(self) -> dict[str, TaskProgressSnapshot]:
        """返回各任务的最新快照副本。"""
        with self._lock:
            return dict(self._latest_by_task)


@dataclass
class _PhaseState:
    """进度分组的可变状态。"""

    name: MessageRef
    current_steps: int = 0
    total_steps: int | None = None


class TaskReporter:
    """任务内的进度上报器。"""

    def __init__(self, hub: ProgressHub, run_id: str, task_id: str, task_name: str = '') -> None:
        """
        :param hub: 事件总线。
        :param run_id: 运行标识。
        :param task_id: 任务标识。
        :param task_name: 展示用任务名称，仅作兼容信息。
        """
        self.hub = hub
        self.run_id = run_id
        self.task_id = task_id
        self.task_name = task_name
        self._phase_stack: list[_PhaseState] = []

    def to_message_ref(self, value: MessageRef | str) -> MessageRef:
        """把字面文本包装为消息引用。"""
        if isinstance(value, MessageRef):
            return value
        return MessageRef('text.literal', {'text': value})

    def message(self, text: MessageRef | str) -> None:
        """上报一条消息。

        :param text: 消息引用或字面文本。
        """
        payload: dict[str, object] = {'message': self.to_message_ref(text)}
        current = self._current_phase()
        if current is not None:
            payload['current_steps'] = current.current_steps
            if current.total_steps is not None:
                payload['total_steps'] = current.total_steps
                payload['percent'] = _compute_percent(current.current_steps, current.total_steps)
        self._publish('message', phase_path=self._phase_path(), **payload)

    def phase(self, name: MessageRef | str, total: int | None = None) -> 'Phase':
        """创建进度分组上下文。"""
        return Phase(self, name=self.to_message_ref(name), total=total)

    def started(
        self,
        message: MessageRef | str | None = None,
        *,
        run_total_tasks: int | None = None,
        run_completed_tasks: int | None = None,
    ) -> None:
        """上报任务开始。"""
        self._publish(
            'started',
            message=self.to_message_ref(message) if message is not None else None,
            run_total_tasks=run_total_tasks,
            run_completed_tasks=run_completed_tasks,
        )

    def finished(self, message: MessageRef | str | None = None) -> None:
        """上报任务成功结束。"""
        self._publish(
            'finished',
            percent=100,
            message=self.to_message_ref(message) if message is not None else None,
        )

    def failed(self, error: ErrorRef | str, message: MessageRef | str | None = None) -> None:
        """上报任务失败。"""
        error_ref = error if isinstance(error, ErrorRef) else ErrorRef('error.literal', {'text': error})
        self._publish(
            'failed',
            error=error_ref,
            message=self.to_message_ref(message) if message is not None else None,
        )

    def _push_phase(self, name: MessageRef, total: int | None) -> _PhaseState:
        """进入进度分组。"""
        state = _PhaseState(name=name, total_steps=total)
        self._phase_stack.append(state)
        self._publish(
            'phase_enter',
            message=MessageRef('progress.phase_started', {'name': name}),
            phase_path=self._phase_path(),
            current_steps=0,
            total_steps=total,
            percent=0 if total is not None else None,
        )
        return state

    def _pop_phase(self, state: _PhaseState, failed: bool) -> None:
        """退出进度分组。"""
        phase_path = self._phase_path()
        if not phase_path or phase_path[-1].name != state.name:
            phase_path = phase_path + (PhaseRef(state.name, state.current_steps, state.total_steps),)
        if self._phase_stack and self._phase_stack[-1] is state:
            self._phase_stack.pop()
        elif state in self._phase_stack:
            self._phase_stack.remove(state)

        key = 'progress.phase_failed' if failed else 'progress.phase_completed'
        self._publish(
            'phase_exit',
            message=MessageRef(key, {'name': state.name}),
            phase_path=phase_path,
            current_steps=state.current_steps,
            total_steps=state.total_steps,
            percent=_compute_percent(state.current_steps, state.total_steps)
            if state.total_steps is not None else None,
        )

    def _phase_step(
        self,
        state: _PhaseState,
        *,
        advance: int = 1,
        message: MessageRef | str | None = None,
    ) -> None:
        """推进进度分组。"""
        if advance < 0:
            raise ValueError('advance must be >= 0')
        state.current_steps += advance
        if state.total_steps is not None and state.current_steps > state.total_steps:
            state.current_steps = state.total_steps

        self._publish(
            'step',
            message=self.to_message_ref(message) if message is not None else None,
            phase_path=self._phase_path(),
            current_steps=state.current_steps,
            total_steps=state.total_steps,
            percent=_compute_percent(state.current_steps, state.total_steps)
            if state.total_steps is not None else None,
        )

    def _current_phase(self) -> _PhaseState | None:
        """当前最内层分组。"""
        return self._phase_stack[-1] if self._phase_stack else None

    def _phase_path(self) -> tuple[PhaseRef, ...]:
        """当前分组路径的不可变快照。"""
        return tuple(
            PhaseRef(phase.name, phase.current_steps, phase.total_steps)
            for phase in self._phase_stack
        )

    def _publish(
        self,
        kind: ProgressKind,
        *,
        percent: int | None = None,
        phase_path: tuple[PhaseRef, ...] = (),
        message: MessageRef | None = None,
        error: ErrorRef | None = None,
        current_steps: int | None = None,
        total_steps: int | None = None,
        run_total_tasks: int | None = None,
        run_completed_tasks: int | None = None,
    ) -> None:
        """发布事件。"""
        self.hub.publish(TaskProgressEvent(
            run_id=self.run_id,
            task_id=self.task_id,
            kind=kind,
            seq=self.hub.next_seq(),
            at=time.time(),
            percent=percent,
            phase_path=phase_path,
            message=message,
            error=error,
            run_total_tasks=run_total_tasks,
            run_completed_tasks=run_completed_tasks,
        ))


class Phase:
    """进度分组上下文管理器。"""

    def __init__(self, reporter: TaskReporter, *, name: MessageRef, total: int | None) -> None:
        if total is not None and total <= 0:
            raise ValueError('total must be > 0')
        self._reporter = reporter
        self._name = name
        self._total = total
        self._state: _PhaseState | None = None

    def __enter__(self) -> 'Phase':
        self._state = self._reporter._push_phase(self._name, self._total)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._state is None:
            return
        self._reporter._pop_phase(self._state, failed=exc is not None)

    def step(self, message: MessageRef | str | None = None, *, advance: int = 1) -> None:
        """推进分组，可附带消息。"""
        if self._state is None:
            raise RuntimeError('Phase is not active. Use "with reporter.phase(...):"')
        self._reporter._phase_step(self._state, advance=advance, message=message)


class DummyPhase:
    """不上报任何进度的分组替身。"""

    def __enter__(self) -> 'DummyPhase':
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def step(self, message: MessageRef | str | None = None, *, advance: int = 1) -> None:
        return None


class DummyTaskReporter:
    """不上报任何进度的 reporter 替身。"""

    def message(self, text: MessageRef | str) -> None:
        return None

    def phase(self, name: MessageRef | str, total: int | None = None) -> DummyPhase:
        return DummyPhase()

    def started(
        self,
        message: MessageRef | str | None = None,
        *,
        run_total_tasks: int | None = None,
        run_completed_tasks: int | None = None,
    ) -> None:
        return None

    def finished(self, message: MessageRef | str | None = None) -> None:
        return None

    def failed(self, error: ErrorRef | str, message: MessageRef | str | None = None) -> None:
        return None


def _compute_percent(current_steps: int, total_steps: int) -> int:
    """计算并裁剪百分比。"""
    if total_steps <= 0:
        return 0
    return int(max(0, min(100, current_steps * 100 / total_steps)))


def _next_snapshot(
    prev: TaskProgressSnapshot | None, event: TaskProgressEvent
) -> TaskProgressSnapshot:
    """按事件更新快照，未携带的字段沿用上一次值。"""
    if prev is None:
        status: Literal['running', 'finished', 'failed', 'interrupted'] = 'running'
    else:
        status = prev.status
    if event.kind == 'started':
        status = 'running'
    elif event.kind == 'finished':
        status = 'finished'
    elif event.kind == 'failed':
        status = 'failed'

    percent = event.percent
    message = event.message
    phase = event.phase_path[-1].name if event.phase_path else None
    current_steps = event.phase_path[-1].current if event.phase_path else None
    total_steps = event.phase_path[-1].total if event.phase_path else None
    error = event.error
    run_total = event.run_total_tasks
    run_completed = event.run_completed_tasks

    if prev is not None:
        if percent is None:
            percent = prev.percent
        if message is None:
            message = prev.message
        if phase is None:
            phase = prev.phase
        if current_steps is None:
            current_steps = prev.current_steps
        if total_steps is None:
            total_steps = prev.total_steps
        if error is None:
            error = prev.error
        if run_total is None:
            run_total = prev.run_total_tasks
        if run_completed is None:
            run_completed = prev.run_completed_tasks

    if event.kind == 'started':
        percent = 0
        current_steps = None
        total_steps = None
        phase = None
        error = None
        run_completed = event.run_completed_tasks
    elif event.kind == 'finished':
        percent = event.percent if event.percent is not None else 100
        error = None
    elif event.kind == 'failed':
        error = event.error

    return TaskProgressSnapshot(
        run_id=event.run_id,
        task_id=event.task_id,
        at=event.at,
        status=status,
        percent=percent,
        message=message,
        current_steps=current_steps,
        total_steps=total_steps,
        phase=phase,
        phase_path=event.phase_path if event.phase_path else (prev.phase_path if prev else ()),
        error=error,
        run_total_tasks=run_total,
        run_completed_tasks=run_completed,
    )
