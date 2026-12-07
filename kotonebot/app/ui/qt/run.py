"""运行控制的界面侧包装。

应用实现的 :class:`RunControl` 只描述能力；这里补上"一次只能跑一个"的界面
不变式，并把状态转成 QML 可读的属性。
"""

import logging

from PySide6.QtCore import QObject, Property, Signal, Slot

from ..contracts.run import RunControl

logger = logging.getLogger(__name__)


class RunController(QObject):
    """运行控制面。"""

    stateChanged = Signal()

    def __init__(self, control: RunControl, parent: QObject | None = None) -> None:
        """
        :param control: 应用实现的运行控制面。
        :param parent: 父对象。
        """
        super().__init__(parent)
        self._control = control

    @Property(bool, notify=stateChanged)
    def isRunning(self) -> bool:
        return self._control.is_running

    @Property(bool, notify=stateChanged)
    def isPaused(self) -> bool:
        return self._control.is_paused

    @Property(bool, notify=stateChanged)
    def isStopping(self) -> bool:
        return self._control.is_stopping

    @Property(str, notify=stateChanged)
    def currentTaskName(self) -> str:
        return self._control.current_task_name

    @Slot()
    def refresh(self) -> None:
        """状态可能已由后台线程改变，通知一次状态变化。"""
        self.stateChanged.emit()

    @Slot()
    def start_all(self) -> None:
        """启动全部启用任务。

        :raises RuntimeError: 已有任务在运行时抛出。
        """
        if self._control.is_running:
            raise RuntimeError('已有任务在运行。')
        self._control.start_all()
        self.stateChanged.emit()

    @Slot(str)
    def start_task(self, task_id: str) -> None:
        """启动一个任务。

        :param task_id: 任务标识。
        :raises RuntimeError: 已有任务在运行时抛出。
        """
        if self._control.is_running:
            raise RuntimeError('已有任务在运行。')
        self._control.start_task(task_id)
        self.stateChanged.emit()

    @Slot()
    def stop(self) -> None:
        """请求停止。空闲时为空操作。"""
        if not (self._control.is_running or self._control.is_stopping):
            return
        self._control.stop()
        self.stateChanged.emit()

    @Slot()
    def pause(self) -> None:
        """请求暂停。空闲时为空操作。"""
        if not self._control.is_running:
            return
        self._control.pause()
        self.stateChanged.emit()

    @Slot()
    def resume(self) -> None:
        """请求恢复。空闲时为空操作。"""
        if not self._control.is_running:
            return
        self._control.resume()
        self.stateChanged.emit()
