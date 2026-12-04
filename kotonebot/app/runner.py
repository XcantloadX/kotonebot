"""任务执行编排。runner 提供机制，app 提供政策。"""

import logging
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Literal, Protocol, runtime_checkable

from kotonebot.backend.context import get_context, init_context, vars
from kotonebot.backend.flow_controller import FlowController
from kotonebot.client import Device
from kotonebot.errors import StopCurrentTask

from .task import TaskSpec

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TaskResult:
    """单个任务的执行结果。"""

    task: TaskSpec
    """对应的任务描述。"""
    status: Literal['success', 'failed', 'skipped', 'interrupted']
    """任务结局。"""
    error: Exception | None
    """失败时的原始异常，其余情况为 None。"""
    started_at: float
    """开始时间戳。"""
    finished_at: float
    """结束时间戳。"""


@dataclass(frozen=True)
class RunOutcome:
    """一次运行的最终结局。"""

    reason: Literal['completed', 'user_request', 'error']
    """结束原因。"""
    results: tuple[TaskResult, ...]
    """已执行任务的结果，按执行顺序排列。"""
    exception: Exception | None
    """仅 reason 为 error 时非 None，保留原始 traceback。"""

    def raise_if_failed(self) -> None:
        """reason 为 error 且携带异常时重抛，其余静默返回。"""
        if self.reason == 'error' and self.exception is not None:
            raise self.exception


@dataclass(frozen=True)
class RunHooks:
    """app 独有的运行钩子。所有钩子均为只读观察者，不得改变控制流。"""

    on_thread_start: Callable[[], None] | None = None
    """线程启动后、任何日志输出之前调用，用于设置线程级 ContextVar。"""
    on_context_ready: Callable[[], None] | None = None
    """设备与上下文就绪后调用，用于注入 game-specific 状态。"""
    on_task_start: Callable[[TaskSpec], None] | None = None
    """任务开始前调用。"""
    on_task_finish: Callable[[TaskResult], None] | None = None
    """逐任务的只读观察者。不得改变控制流。"""
    on_finish: Callable[[RunOutcome], None] | None = None
    """运行结束、设备已释放后调用。不得改变运行结局。"""


@dataclass(frozen=True)
class RunRequest:
    """一次运行的请求。"""

    tasks: tuple[TaskSpec, ...]
    """有序任务序列，顺序即执行顺序。"""
    error_policy: Literal['stop', 'continue'] = 'stop'
    """任务失败后的策略。取代 kaa 的 middleware 吞异常与 iaa 的配置项。"""
    stop_device_on_finish: bool = True
    """结束后是否释放设备。"""
    target_screenshot_interval: float | None = None
    """最小截图间隔（秒）。为 None 时不限制截图速度。"""
    hooks: RunHooks | None = None
    """app 侧钩子。"""


@runtime_checkable
class RunHandle(Protocol):
    """运行中任务的跨线程控制句柄。"""

    def interrupt(self) -> None:
        """请求中断。"""
        ...

    def pause(self) -> None:
        """请求暂停。"""
        ...

    def resume(self) -> None:
        """请求恢复。"""
        ...

    @property
    def is_running(self) -> bool:
        """是否仍在运行。"""
        ...

    @property
    def is_paused(self) -> bool:
        """是否处于暂停状态。"""
        ...

    @property
    def thread(self) -> threading.Thread | None:
        """运行线程，同步执行时为 None。"""
        ...

    def wait(self, timeout: float | None = None) -> RunOutcome:
        """阻塞等待至运行结束。

        :param timeout: 等待秒数，None 表示无限等待。
        :returns: 运行结局。
        :raises TimeoutError: 超时仍未结束。
        """
        ...


class _RunHandle:
    """RunHandle 的实现。基于事件等待，不使用轮询。"""

    def __init__(self) -> None:
        self.__done = threading.Event()
        self.__lock = threading.Lock()
        self.__flow: FlowController | None = None
        self.__interrupt_requested = False
        self.__pause_requested = False
        self.__outcome: RunOutcome | None = None
        self.__thread: threading.Thread | None = None

    def bind_flow(self) -> None:
        """在设备线程内绑定 FlowController，并回放绑定前收到的控制请求。"""
        ctx = get_context()
        if ctx is None:
            return
        with self.__lock:
            self.__flow = ctx.vars.flow
            if self.__interrupt_requested:
                self.__flow.request_interrupt()
            if self.__pause_requested:
                self.__flow.request_pause()

    def unbind_flow(self) -> None:
        """解除 FlowController 绑定。"""
        with self.__lock:
            self.__flow = None

    def set_thread(self, thread: threading.Thread) -> None:
        """记录运行线程。"""
        with self.__lock:
            self.__thread = thread

    def interrupt(self) -> None:
        """请求中断。设备就绪前调用同样有效。"""
        with self.__lock:
            self.__interrupt_requested = True
            if self.__flow is not None:
                self.__flow.request_interrupt()

    def pause(self) -> None:
        """请求暂停。设备就绪前调用同样有效。"""
        with self.__lock:
            self.__pause_requested = True
            if self.__flow is not None:
                self.__flow.request_pause()

    def resume(self) -> None:
        """请求恢复。"""
        with self.__lock:
            self.__pause_requested = False
            if self.__flow is not None:
                self.__flow.request_resume()

    @property
    def is_running(self) -> bool:
        """是否仍在运行。"""
        return not self.__done.is_set()

    @property
    def is_paused(self) -> bool:
        """是否处于暂停状态。"""
        with self.__lock:
            return self.__flow.is_paused if self.__flow is not None else False

    @property
    def thread(self) -> threading.Thread | None:
        """运行线程，同步执行时为 None。"""
        return self.__thread

    def settle(self, outcome: RunOutcome) -> None:
        """发布结局并唤醒所有等待方。"""
        with self.__lock:
            self.__outcome = outcome
        self.__done.set()

    def wait(self, timeout: float | None = None) -> RunOutcome:
        """阻塞等待至运行结束。

        :param timeout: 等待秒数，None 表示无限等待。
        :returns: 运行结局。
        :raises TimeoutError: 超时仍未结束。
        """
        if not self.__done.wait(timeout):
            raise TimeoutError('Timed out waiting for the run to finish.')
        assert self.__outcome is not None
        return self.__outcome


class TaskRunner:
    """运行编排器。持有设备工厂，每次运行创建独立的设备与上下文。"""

    def __init__(self, device_factory: Callable[[], Device]) -> None:
        """
        :param device_factory: 返回新设备实例的函数。
        """
        self.__device_factory = device_factory

    def run(self, request: RunRequest) -> RunOutcome:
        """在当前线程同步执行。

        :param request: 运行请求。
        :returns: 运行结局。
        """
        handle = _RunHandle()
        self.__execute(request, handle)
        return handle.wait()

    def start(self, request: RunRequest) -> RunHandle:
        """在新线程异步执行。

        :param request: 运行请求。
        :returns: 可控制、可等待的运行句柄。
        """
        handle = _RunHandle()
        thread = threading.Thread(target=self.__execute, args=(request, handle), name='kotonebot-runner', daemon=True)
        handle.set_thread(thread)
        thread.start()
        return handle

    @staticmethod
    def __call_hook(hook: Callable[..., None] | None, *args: Any) -> None:
        """调用观察者钩子。观察者异常只记录日志，不影响运行结局。"""
        if hook is None:
            return
        try:
            hook(*args)
        except Exception:
            logger.exception('Run hook raised an exception.')

    def __execute(self, request: RunRequest, handle: _RunHandle) -> None:
        """执行一次运行，保证任何退出路径都产生且只产生一个结局。"""
        hooks = request.hooks or RunHooks()
        results: list[TaskResult] = []
        reason: Literal['completed', 'user_request', 'error'] = 'completed'
        exception: Exception | None = None
        device: Device | None = None
        device_started = False
        try:
            self.__call_hook(hooks.on_thread_start)
            logger.info('Run started.')
            device = self.__device_factory()
            init_context(
                force=True,
                target_device=device,
                target_screenshot_interval=request.target_screenshot_interval,
            )
            device.start()
            device_started = True
            handle.bind_flow()
            self.__call_hook(hooks.on_context_ready)

            for spec in request.tasks:
                vars.flow.check()
                started_at = time.time()
                logger.info('=' * 20)
                logger.info('Task started: %s', spec.name)
                self.__call_hook(hooks.on_task_start, spec)
                task_error: Exception | None = None
                status: Literal['success', 'failed', 'skipped', 'interrupted']
                try:
                    spec.func()
                    status = 'success'
                except StopCurrentTask:
                    logger.info('Task skipped: %s', spec.name)
                    status = 'skipped'
                except KeyboardInterrupt:
                    logger.info('Task interrupted: %s', spec.name)
                    vars.flow.clear_interrupt()
                    status = 'interrupted'
                    reason = 'user_request'
                except Exception as e:
                    logger.exception('Task failed: %s', spec.name)
                    status = 'failed'
                    task_error = e
                    if exception is None:
                        exception = e
                    if request.error_policy == 'stop':
                        reason = 'error'

                result = TaskResult(spec, status, task_error, started_at, time.time())
                results.append(result)
                self.__call_hook(hooks.on_task_finish, result)
                if status == 'interrupted' or (status == 'failed' and request.error_policy == 'stop'):
                    break

            if any(result.status == 'failed' for result in results) and reason == 'completed':
                reason = 'error'
        except KeyboardInterrupt:
            logger.info('Run interrupted by user.')
            ctx = get_context()
            if ctx is not None:
                ctx.vars.flow.clear_interrupt()
            reason = 'user_request'
        except Exception as e:
            logger.exception('Run crashed.')
            reason = 'error'
            exception = e
        finally:
            if device_started and request.stop_device_on_finish:
                try:
                    device.stop()
                except Exception:
                    logger.exception('Failed to stop device.')
            ctx = get_context()
            if ctx is not None:
                ctx.vars.flow.clear_interrupt()
            handle.unbind_flow()
            outcome = RunOutcome(reason, tuple(results), exception)
            try:
                self.__call_hook(hooks.on_finish, outcome)
            finally:
                handle.settle(outcome)
