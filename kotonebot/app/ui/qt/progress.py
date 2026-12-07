"""进度桥：把 :class:`ProgressHub` 的快照渲染成三段文案。"""

import logging

from PySide6.QtCore import QObject, Property, Signal

from kotonebot.app.progress import ProgressHub, TaskProgressEvent, TaskProgressSnapshot

from ..contracts.text import TextResolver

logger = logging.getLogger(__name__)

STATUS_FINISHED = 'finished'
STATUS_FAILED = 'failed'


class ProgressBridge(QObject):
    """单个 tab 的进度展示。"""

    changed = Signal()

    def __init__(
        self, hub: ProgressHub, texts: TextResolver, parent: QObject | None = None
    ) -> None:
        """
        :param hub: 进度事件总线。
        :param texts: 文案解析器。
        :param parent: 父对象。
        """
        super().__init__(parent)
        self._hub = hub
        self._texts = texts
        self._snapshot: TaskProgressSnapshot | None = None
        self._unsubscribe = hub.subscribe(self.on_event)

    @Property(str, notify=changed)
    def statusText(self) -> str:
        """当前状态文案：阶段与步数，或失败原因。"""
        snapshot = self._snapshot
        if snapshot is None:
            return ''
        if snapshot.status == STATUS_FAILED and snapshot.error is not None:
            return self._texts.resolve_ref(snapshot.error)
        parts: list[str] = []
        if snapshot.phase is not None:
            phase = self._texts.resolve_ref(snapshot.phase)
            if snapshot.total_steps:
                phase = f'{phase} {snapshot.current_steps or 0}/{snapshot.total_steps}'
            elif snapshot.current_steps:
                phase = f'{phase} {snapshot.current_steps}'
            parts.append(phase)
        if snapshot.message is not None:
            message = self._texts.resolve_ref(snapshot.message)
            if message and message not in parts:
                parts.append(message)
        return ' · '.join(parts)

    @Property(int, notify=changed)
    def progressPercent(self) -> int:
        """任务内百分比。"""
        if self._snapshot is None or self._snapshot.percent is None:
            return 0
        return int(self._snapshot.percent)

    @Property(str, notify=changed)
    def lastErrorText(self) -> str:
        """最近一次失败原因，未失败时为空串。"""
        snapshot = self._snapshot
        if snapshot is None or snapshot.status != STATUS_FAILED or snapshot.error is None:
            return ''
        return self._texts.resolve_ref(snapshot.error)

    @Property(str, notify=changed)
    def phaseText(self) -> str:
        """当前阶段名，未进入阶段时为空串。"""
        snapshot = self._snapshot
        if snapshot is None or snapshot.phase is None:
            return ''
        return self._texts.resolve_ref(snapshot.phase)

    @Property(int, notify=changed)
    def steps(self) -> int:
        """当前阶段已执行步数。"""
        if self._snapshot is None:
            return 0
        return self._snapshot.current_steps or 0

    @Property(int, notify=changed)
    def totalSteps(self) -> int:
        """当前阶段总步数，未知时为 0。"""
        if self._snapshot is None:
            return 0
        return self._snapshot.total_steps or 0

    def on_event(self, event: TaskProgressEvent) -> None:
        """接收一条进度事件。序号跳号不做校验，只按最新事件更新。"""
        self._snapshot = self._hub.snapshot().get(event.task_id)
        self.changed.emit()

    def set_language(self, language: str) -> None:
        """切换语言后立即重渲染，不需要新事件。

        :param language: 目标语言。
        """
        self._texts.set_language(language)
        self.changed.emit()

    def detach(self) -> None:
        """取消订阅。"""
        self._unsubscribe()
