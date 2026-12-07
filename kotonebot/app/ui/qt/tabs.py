"""tab 编排。

每个 tab 对应一个 profile 与一个应用会话；外壳持有生命周期（创建、启动、
切换、关闭），应用持有会话内部的一切。QML 只通过本对象访问 tab。
"""

import json
import logging
import threading
from dataclasses import dataclass, field
from typing import Callable

from PySide6.QtCore import QObject, Property, Qt, Signal, Slot

from ..contracts.manifest import ShellManifest
from ..contracts.session import SessionProtocol
from .run import RunController

logger = logging.getLogger(__name__)

SETTINGS_CONTROLLER_KEY = 'settings'
"""会话里负责"未保存修改"判定的控制器键。"""


class _MainThreadInvoker(QObject):
    """把回调搬回外壳所在线程（GUI 线程）执行。

    启动流水线的阶段在后台线程执行，阶段里打开 tab 会连带创建会话控制器。
    QObject 的线程亲和性在构造时确定：控制器若诞生在后台线程，QML 引擎连接
    其信号时会报 ``Illegal attempt to connect ... different thread``，随后在
    页面切换时直接 fail-fast 崩溃。因此任何创建控制器的 tab 操作都必须回到
    GUI 线程执行。
    """

    _invoke = Signal(object, object)

    def __init__(self, parent: QObject | None = None) -> None:
        """
        :param parent: 父对象。
        """
        super().__init__(parent)
        self._invoke.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    @Slot(object, object)
    def _deliver(self, fn: Callable[[], None], done: threading.Event | None) -> None:
        try:
            fn()
        except Exception:  # noqa: BLE001
            logger.exception('跨线程调用失败')
        finally:
            if done is not None:
                done.set()

    def call(self, fn: Callable[[], None], timeout: float = 120.0) -> bool:
        """在 GUI 线程执行 ``fn``，必要时等待其结束。

        :param fn: 待执行的回调。
        :param timeout: 等待秒数。
        :returns: 是否已执行完毕；超时返回 False。
        """
        if threading.current_thread() is threading.main_thread():
            fn()
            return True
        done = threading.Event()
        self._invoke.emit(fn, done)
        return done.wait(timeout)


@dataclass
class TabEntry:
    """一个 tab 的运行时状态。"""

    profile: str
    session: SessionProtocol
    controllers: dict[str, QObject] = field(default_factory=dict)

    def run_controller(self, parent: QObject | None = None) -> RunController:
        """取该 tab 的运行控制面包装。

        :param parent: 父对象；有父对象时 PySide 才不把返回值所有权转给 QML。
        """
        return RunController(self.session.run_control(), parent)


class TabRegistry(QObject):
    """tab 的创建、切换与关闭。"""

    tabsChanged = Signal()
    activeIndexChanged = Signal(int)
    activeTabChanged = Signal()
    """切换 tab 的无参通知，兼容只关心“变了”的监听方。"""
    closeTabBlocked = Signal(str)
    """请求关闭被拒绝，参数为原因。"""
    readyToCloseTab = Signal(int)
    """关闭请求已通过占用检查，参数为 tab 索引；界面据此决定是否弹未保存确认。"""
    batchModeChanged = Signal()
    runningChanged = Signal()

    def __init__(self, manifest: ShellManifest, parent: QObject | None = None) -> None:
        """
        :param manifest: 应用清单。
        :param parent: 父对象。
        """
        super().__init__(parent)
        self._manifest = manifest
        self._invoker = _MainThreadInvoker(self)
        self._tabs: list[TabEntry] = []
        self._active = -1
        self._run_controllers: dict[int, RunController] = {}
        self._batch_mode = ''
        self._batch_queue: list[int] = []
        self._stop_all_busy = False

    @Property(int, notify=tabsChanged)
    def count(self) -> int:
        """tab 数量。"""
        return len(self._tabs)

    @Property(int, notify=activeIndexChanged)
    def activeIndex(self) -> int:
        """当前 tab 索引，无 tab 时为 -1。"""
        return self._active

    @Property(str, notify=activeIndexChanged)
    def activeConfigName(self) -> str:
        """当前 tab 的 profile 名称，无 tab 时为空串。"""
        return self.activeProfile or ''

    @Property(str, notify=activeIndexChanged)
    def activeProfile(self) -> str:
        """当前 tab 对应的 profile 名称。"""
        if 0 <= self._active < len(self._tabs):
            return self._tabs[self._active].profile
        return ''

    def entries(self) -> list[TabEntry]:
        """返回全部 tab 状态。"""
        return list(self._tabs)

    def entry_at(self, index: int) -> TabEntry:
        """取一个 tab。

        :param index: tab 索引。
        :raises IndexError: 索引越界时抛出。
        """
        if not 0 <= index < len(self._tabs):
            raise IndexError(f'tab 索引越界：{index}')
        return self._tabs[index]

    def open(self, profile: str) -> int:
        """打开一个 profile 的 tab。

        :param profile: profile 名称。
        :returns: 新 tab 的索引。已打开时返回既有索引。
        """
        if threading.current_thread() is not threading.main_thread():
            box = {'index': -1}
            self._invoker.call(lambda: box.__setitem__('index', self.open(profile)))
            return box['index']
        existing = self.index_of(profile)
        if existing >= 0:
            self.activate(existing)
            return existing
        session = self._manifest.sessions(profile)
        session.start()
        self._tabs.append(TabEntry(profile=profile, session=session))
        index = len(self._tabs) - 1
        self.tabsChanged.emit()
        self.activate(index)
        return index

    @Slot(str, result=int)
    def openTab(self, profile: str) -> int:
        """``open`` 的 QML 入口。"""
        return self.open(profile)

    def close(self, index: int) -> bool:
        """关闭一个 tab。

        :param index: tab 索引。
        :returns: 是否已关闭；索引越界时为 False。
        """
        if threading.current_thread() is not threading.main_thread():
            box = {'closed': False}
            self._invoker.call(lambda: box.__setitem__('closed', self.close(index)))
            return box['closed']
        if not 0 <= index < len(self._tabs):
            return False
        entry = self._tabs.pop(index)
        self._run_controllers.pop(index, None)
        try:
            entry.session.shutdown()
        except Exception:
            logger.exception('关闭 tab 时会话释放失败：%s', entry.profile)
        if self._active >= len(self._tabs):
            self._active = len(self._tabs) - 1
        self.tabsChanged.emit()
        self.activeIndexChanged.emit(self._active)
        self.activeTabChanged.emit()
        return True

    @Slot(int, result=bool)
    def closeTab(self, index: int) -> bool:
        """``close`` 的 QML 入口。"""
        return self.close(index)

    def activate(self, index: int) -> None:
        """切换当前 tab。

        :param index: tab 索引，越界时忽略。
        """
        if not 0 <= index < len(self._tabs):
            return
        if self._active == index:
            return
        self._active = index
        self.activeIndexChanged.emit(index)
        self.activeTabChanged.emit()

    @Slot(int)
    def activateTab(self, index: int) -> None:
        """``activate`` 的 QML 入口。"""
        self.activate(index)

    def index_of(self, profile: str) -> int:
        """按 profile 名称查找 tab 索引。

        :param profile: profile 名称。
        :returns: 索引，未打开时为 -1。
        """
        for index, entry in enumerate(self._tabs):
            if entry.profile == profile:
                return index
        return -1

    @Slot(int, result=str)
    def profileAt(self, index: int) -> str:
        """取一个 tab 的 profile 名称。"""
        if 0 <= index < len(self._tabs):
            return self._tabs[index].profile
        return ''

    @Slot(str, result=int)
    def indexFor(self, profile: str) -> int:
        """按 profile 名称查找索引，未打开时返回 -1。"""
        return self.index_of(profile)

    @Slot(int, str, result=QObject)
    def ctrlAt(self, index: int, key: str) -> QObject | None:
        """取一个 tab 内应用注册的控制器。

        :param index: tab 索引。
        :param key: 控制器键。
        :returns: 控制器对象，不存在时为 None。
        """
        if not 0 <= index < len(self._tabs):
            return None
        entry = self._tabs[index]
        if key not in entry.controllers:
            entry.controllers[key] = self._session_controller(entry, key)
        return entry.controllers.get(key)

    @Slot(int, result=QObject)
    def runCtrlAt(self, index: int) -> QObject | None:
        """取一个 tab 的运行控制面。"""
        if not 0 <= index < len(self._tabs):
            return None
        if index not in self._run_controllers:
            self._run_controllers[index] = self._tabs[index].run_controller(self)
        return self._run_controllers[index]

    @Slot(int, result=bool)
    def hasUnsavedChanges(self, index: int) -> bool:
        """该 tab 是否有未保存的配置修改。"""
        if not 0 <= index < len(self._tabs):
            return False
        controller = self.ctrlAt(index, SETTINGS_CONTROLLER_KEY)
        return bool(getattr(controller, 'isDirty', False))

    def restore(self, profiles: list[str], active: str | None = None) -> None:
        """按名称恢复一批 tab。

        :param profiles: profile 名称序列。
        :param active: 恢复后激活的 profile，None 表示最后一个。
        """
        self._invoker.call(lambda: self._restore_now(profiles, active))

    def _restore_now(self, profiles: list[str], active: str | None) -> None:
        """``restore`` 的实现，只在 GUI 线程执行。"""
        last = -1
        for profile in profiles:
            try:
                last = self.open(profile)
            except Exception:
                logger.exception('恢复 tab 失败：%s', profile)
        if active is not None:
            index = self.index_of(active)
            if index >= 0:
                self.activate(index)
        elif last >= 0:
            self.activate(last)

    def stop_all(self) -> None:
        """对全部 tab 请求停止。"""
        for index in range(len(self._tabs)):
            runner = self.runCtrlAt(index)
            if runner is not None:
                runner.stop()

    def open_profiles(self) -> list[str]:
        """返回已打开 tab 的 profile 名称。"""
        return [entry.profile for entry in self._tabs]

    @Property(bool, notify=runningChanged)
    def anyRunning(self) -> bool:
        """是否有任一 tab 正在运行。"""
        for entry in self._tabs:
            if entry.session.run_control().is_running:
                return True
        return False

    @Property(str, notify=batchModeChanged)
    def batchMode(self) -> str:
        """批量运行模式：``''``、``sequential`` 或 ``parallel``。"""
        return self._batch_mode

    @Property(bool, notify=batchModeChanged)
    def stopAllBusy(self) -> bool:
        """是否正在批量停止。"""
        return self._stop_all_busy

    def start_all(self, *, sequential: bool) -> None:
        """按模式批量启动。

        :param sequential: 是否顺序启动。
        """
        if self._batch_mode or not self._tabs:
            return
        self._batch_mode = 'sequential' if sequential else 'parallel'
        self.batchModeChanged.emit()
        if sequential:
            self._batch_queue = list(range(len(self._tabs)))
            self._start_next_in_queue()
            return
        for index in range(len(self._tabs)):
            runner = self.runCtrlAt(index)
            if runner is None:
                continue
            try:
                runner.start_all()
            except Exception:
                logger.exception('批量启动失败：%s', self._tabs[index].profile)

    @Slot()
    def startAllSequential(self) -> None:
        """顺序批量启动的 QML 入口。"""
        logger.info('顺序批量启动')
        self.start_all(sequential=True)

    @Slot()
    def startAllParallel(self) -> None:
        """并行批量启动的 QML 入口。"""
        logger.info('并行批量启动')
        self.start_all(sequential=False)

    def _start_next_in_queue(self) -> None:
        self._batch_queue = [index for index in self._batch_queue if index < len(self._tabs)]
        if not self._batch_queue:
            self._batch_mode = ''
            self.batchModeChanged.emit()
            return
        index = self._batch_queue.pop(0)
        runner = self.runCtrlAt(index)
        if runner is None:
            self._start_next_in_queue()
            return
        finished = getattr(self._tabs[index].session.run_control(), 'finished', None)
        if finished is not None:
            finished.connect(lambda _result=None: self._start_next_in_queue())
        try:
            runner.start_all()
        except Exception:
            logger.exception('批量启动失败：%s', self._tabs[index].profile)
            self._start_next_in_queue()

    @Slot()
    def stopAll(self) -> None:
        """停止全部 tab 的运行。"""
        if self.anyRunning is False and self._batch_mode == '':
            return
        self._batch_mode = ''
        self._batch_queue.clear()
        self._stop_all_busy = True
        self.batchModeChanged.emit()
        for index in range(len(self._tabs)):
            runner = self.runCtrlAt(index)
            if runner is None:
                continue
            try:
                runner.stop()
            except Exception:
                logger.exception('停止失败：%s', self._tabs[index].profile)
        self._stop_all_busy = False
        self.batchModeChanged.emit()

    @Slot(result=str)
    def tabsJson(self) -> str:
        """tab 列表的 JSON 表示，供 QML 的 ``JSON.parse`` 使用。"""
        return json.dumps(
            [
                {'index': index, 'configName': entry.profile, 'isActive': index == self._active}
                for index, entry in enumerate(self._tabs)
            ],
            ensure_ascii=False,
        )

    @Slot(result=str)
    def allConfigsJson(self) -> str:
        """全部 profile 的 JSON 表示，带 tab 位置与运行状态。"""
        opened = {entry.profile: index for index, entry in enumerate(self._tabs)}
        running = {entry.profile: self._is_entry_running(index) for index, entry in enumerate(self._tabs)}
        return json.dumps(
            [
                {
                    'configName': name,
                    'tabIndex': opened.get(name, -1),
                    'isActive': opened.get(name, -1) == self._active and name in opened,
                    'isRunning': running.get(name, False),
                }
                for name in self._manifest.profiles.list()
            ],
            ensure_ascii=False,
        )

    def _is_entry_running(self, index: int) -> bool:
        """判断一个 tab 是否在运行。

        :param index: tab 索引。
        :returns: 是否运行中。
        """
        controller = self._run_controllers.get(index)
        if controller is not None:
            return bool(controller.isRunning)
        if 0 <= index < len(self._tabs):
            return bool(self._tabs[index].session.run_control().is_running)
        return False

    @Slot(result=str)
    def availableConfigsJson(self) -> str:
        """尚未打开的 profile 的 JSON 表示。"""
        opened = set(self.open_profiles())
        return json.dumps(
            [name for name in self._manifest.profiles.list() if name not in opened],
            ensure_ascii=False,
        )

    @Slot(int)
    def setActiveTab(self, index: int) -> None:
        """``activate`` 的 kaa 兼容入口。"""
        self.activate(index)

    @Slot(int)
    def requestCloseTab(self, index: int) -> None:
        """请求关闭 tab；运行中则阻断，否则交给界面决定是否弹未保存确认。

        :param index: tab 索引。
        """
        if not 0 <= index < len(self._tabs):
            return
        if self._tabs[index].session.run_control().is_running:
            self.closeTabBlocked.emit('请先停止正在运行的任务')
            return
        self.readyToCloseTab.emit(index)

    @Slot(int, result=QObject)
    def settingsCtrlAt(self, index: int) -> QObject | None:
        """取该 tab 的设置控制器。"""
        return self.ctrlAt(index, 'settings')

    @Slot(int, result=QObject)
    def produceCtrlAt(self, index: int) -> QObject | None:
        """取该 tab 产出方案控制器。"""
        return self.ctrlAt(index, 'produce')

    @Slot(int, result=QObject)
    def progressBridgeAt(self, index: int) -> QObject | None:
        """取该 tab 进度桥。"""
        return self.ctrlAt(index, 'progress')

    @Slot(int, result=QObject)
    def logBridgeAt(self, index: int) -> QObject | None:
        """取该 tab 日志桥。"""
        return self.ctrlAt(index, 'log')

    @Slot(int, result=QObject)
    def updateCtrlAt(self, index: int) -> QObject | None:
        """取该 tab 更新控制器。"""
        return self.ctrlAt(index, 'update')

    @Slot(int, result=QObject)
    def feedbackCtrlAt(self, index: int) -> QObject | None:
        """取该 tab 反馈控制器。"""
        return self.ctrlAt(index, 'feedback')

    @Property(QObject, notify=activeIndexChanged)
    def activeSettingsController(self) -> QObject | None:
        """当前 tab 的设置控制器。"""
        return self.ctrlAt(self._active, 'settings') if self._active >= 0 else None

    @Property(QObject, notify=activeIndexChanged)
    def activeProduceController(self) -> QObject | None:
        """当前 tab 产出方案控制器。"""
        return self.ctrlAt(self._active, 'produce') if self._active >= 0 else None

    @Property(int, notify=activeIndexChanged)
    def activeTabIndex(self) -> int:
        """``activeIndex`` 的 kaa 兼容别名。"""
        return self._active

    def _session_controller(self, entry: TabEntry, key: str) -> QObject | None:
        """向会话索取一个控制器。"""
        value = entry.session.controllers().get(key)
        if value is None or not isinstance(value, QObject):
            return None
        return value
