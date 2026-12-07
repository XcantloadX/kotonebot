"""任务页的 QML 控制器。"""

import logging
from typing import Callable

from PySide6.QtCore import QObject, Property, Signal, Slot

from ..contracts.tasks import TaskItem, TaskViewSource
from ..launch import TaskLauncher

logger = logging.getLogger(__name__)


class TaskController(QObject):
    """任务列表与单任务启动。"""

    tasksChanged = Signal()
    configureRequested = Signal(str, str)

    def __init__(
        self, source: TaskViewSource, launcher: TaskLauncher, parent: QObject | None = None
    ) -> None:
        """
        :param source: 任务数据来源。
        :param launcher: 启动分发器。
        :param parent: 父对象。
        """
        super().__init__(parent)
        self._source = source
        self._launcher = launcher
        self._pending_configure: tuple[str, Callable[[], None]] | None = None
        launcher.attach_configure_port(self.request_configure)

    def items(self) -> tuple[TaskItem, ...]:
        """返回任务投影序列，顺序即展示顺序。"""
        return self._source.tasks()

    @Property(list, notify=tasksChanged)
    def tasksJson(self) -> list[dict[str, object]]:
        """供 QML 使用的任务列表。"""
        return [
            {
                'id': item.id,
                'name': item.name,
                'description': item.description,
                'kind': item.policy.mode,
                'toggleable': item.toggleable,
                'enabled': bool(item.enabled),
            }
            for item in self.items()
        ]

    @Slot()
    def refresh(self) -> None:
        """任务列表变化后通知。"""
        self.tasksChanged.emit()

    @Slot(str)
    def launch(self, task_id: str) -> None:
        """按启动形态启动一个任务。

        :param task_id: 任务标识。
        """
        try:
            self._launcher.launch(task_id)
        except Exception:
            logger.exception('启动任务失败：%s', task_id)

    @Slot(str, bool)
    def setEnabled(self, task_id: str, enabled: bool) -> None:
        """写入任务的启用状态。

        :param task_id: 任务标识。
        :param enabled: 目标状态。
        """
        try:
            self._launcher.set_enabled(task_id, enabled)
        except ValueError:
            logger.warning('任务没有启用开关：%s', task_id)
            return
        self.tasksChanged.emit()

    def request_configure(self, task_id: str, component: str, commit: Callable[[], None]) -> None:
        """由启动分发器调用：请求打开配置界面。"""
        self._pending_configure = (task_id, commit)
        self.configureRequested.emit(task_id, component)

    @Slot()
    def commitConfigure(self) -> None:
        """配置界面提交后继续启动。"""
        pending = self._pending_configure
        self._pending_configure = None
        if pending is None:
            return
        pending[1]()
