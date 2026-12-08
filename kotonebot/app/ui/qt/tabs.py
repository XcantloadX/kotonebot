"""tab 编排。

tab 分两种：一个 profile 的应用会话（``profile``），以及清单里固定声明的 tab
（``tab``，如总览与偏好）。两者共用同一份有序列表，外壳只按列表索引做激活与
关闭；tab 本身只是“标题 + 页面集合”，页面内容统一由 ``TabContent.qml`` 渲染。
QML 只通过本对象访问 tab。
"""

import json
import logging
import threading
from dataclasses import dataclass, field
from typing import Callable

from PySide6.QtCore import QObject, Property, Qt, Signal, Slot

from ..contracts.manifest import ShellManifest, ShellPage, ShellTab
from ..contracts.session import SessionProtocol
from .run import RunController

logger = logging.getLogger(__name__)

SETTINGS_CONTROLLER_KEY = 'settings'
"""会话里负责"未保存修改"判定的控制器键。"""

PROFILE_TAB = 'profile'
"""profile 会话 tab。"""

SHELL_TAB = 'tab'
"""清单固定声明的 tab。"""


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

    kind: str
    """tab 类型：``profile`` 或 ``tab``。"""
    key: str
    """profile 名称，或清单 tab 的 tab 键。"""
    title: str
    """tab 栏显示名。"""
    closable: bool
    """能否被关闭。"""
    session: SessionProtocol | None = None
    """profile tab 的应用会话；清单 tab 没有会话。"""
    tab: ShellTab | None = None
    """该 tab 对应的声明；profile tab 指向清单里的 per_profile 模板。"""
    run: RunController | None = None
    """缓存的运行控制面包装。"""
    controllers: dict[str, QObject] = field(default_factory=dict)

    def run_controller(self, parent: QObject | None = None) -> RunController | None:
        """取该 tab 的运行控制面包装。

        :param parent: 父对象；有父对象时 PySide 才不把返回值所有权转给 QML。
        """
        if self.session is None:
            return None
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
        self._batch_mode = ''
        self._batch_queue: list[int] = []
        self._stop_all_busy = False
        for tab in manifest.tabs:
            if tab.pinned:
                self._tabs.append(self.tab_entry(tab))
        self._active = 0 if self._tabs else -1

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
        """当前 tab 对应的 profile 名称；当前不是 profile tab 时为空串。"""
        if 0 <= self._active < len(self._tabs):
            entry = self._tabs[self._active]
            return entry.key if entry.kind == PROFILE_TAB else ''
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

    def tab_at(self, index: int) -> TabEntry | None:
        """按键取 tab，越界时返回 None。

        :param index: tab 索引。
        """
        if not 0 <= index < len(self._tabs):
            return None
        return self._tabs[index]

    def tab_spec(self, key: str) -> ShellTab | None:
        """按 tab 键取清单里的 tab 声明。

        :param key: tab 键。
        """
        for tab in self._manifest.tabs:
            if tab.key == key:
                return tab
        return None

    def tab_entry(self, tab: ShellTab) -> TabEntry:
        """为一个清单 tab 建 tab 状态。

        :param tab: tab 声明。
        """
        return TabEntry(
            kind=SHELL_TAB,
            key=tab.key,
            title=self._manifest.texts.resolve(tab.title_key),
            closable=tab.closable and not tab.pinned,
            tab=tab,
        )

    def page_info(self, key: str) -> dict[str, object]:
        """把一个页键描述成 QML 可用的页面条目。

        :param key: 页键。
        :returns: 含 ``key`` / ``title`` / ``props`` 的条目。
        """
        page = self._page(key)
        return {
            'key': key,
            'title': self._manifest.texts.resolve(page.title_key) if page is not None else key,
            'props': list(page.props) if page is not None else [],
        }

    def profile_template(self) -> ShellTab | None:
        """清单里 per_profile 的 tab 模板，没有则为 None。"""
        for tab in self._manifest.tabs:
            if tab.per_profile:
                return tab
        return None

    def pages_of(self, entry: TabEntry) -> list[dict[str, object]]:
        """取一个 tab 的页面条目。

        :param entry: tab 状态。
        :returns: 页面条目列表。
        """
        keys = entry.tab.pages if entry.tab is not None else ()
        return [self.page_info(key) for key in keys]

    def _page(self, key: str) -> ShellPage | None:
        """按页键取页面声明。

        :param key: 页键。
        """
        for page in self._manifest.pages:
            if page.key == key:
                return page
        return None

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
        template = self.profile_template()
        if template is None:
            logger.warning('清单没有 per_profile tab，无法打开 profile tab：%s', profile)
            return -1
        session.start()
        self._tabs.append(
            TabEntry(
                kind=PROFILE_TAB,
                key=profile,
                title=profile,
                closable=template.closable,
                session=session,
                tab=template,
            )
        )
        index = len(self._tabs) - 1
        self.tabsChanged.emit()
        self.activate(index)
        return index

    @Slot(str, result=int)
    def openProfile(self, profile: str) -> int:
        """``open`` 的 QML 入口。"""
        return self.open(profile)

    def open_tab(self, key: str) -> int:
        """打开一个清单 tab。

        :param key: tab 键。
        :returns: tab 索引；tab 键不在清单里时为 -1。
        """
        if threading.current_thread() is not threading.main_thread():
            box = {'index': -1}
            self._invoker.call(lambda: box.__setitem__('index', self.open_tab(key)))
            return box['index']
        tab = self.tab_spec(key)
        if tab is None:
            logger.warning('清单里没有这个 tab：%s', key)
            return -1
        if tab.per_profile:
            logger.warning('per_profile tab 只随 profile 打开：%s', key)
            return -1
        existing = self.index_of_tab(key)
        if existing >= 0:
            self.activate(existing)
            return existing
        self._tabs.append(self.tab_entry(tab))
        index = len(self._tabs) - 1
        self.tabsChanged.emit()
        self.activate(index)
        return index

    @Slot(str, result=int)
    def openShellTab(self, key: str) -> int:
        """``open_tab`` 的 QML 入口。"""
        return self.open_tab(key)

    def close(self, index: int) -> bool:
        """关闭一个 tab。

        :param index: tab 索引。
        :returns: 是否已关闭；索引越界或 tab 不可关闭时为 False。
        """
        if threading.current_thread() is not threading.main_thread():
            box = {'closed': False}
            self._invoker.call(lambda: box.__setitem__('closed', self.close(index)))
            return box['closed']
        entry = self.tab_at(index)
        if entry is None or not entry.closable:
            return False
        self._tabs.pop(index)
        if entry.session is not None:
            try:
                entry.session.shutdown()
            except Exception:
                logger.exception('关闭 tab 时会话释放失败：%s', entry.key)
        if index < self._active:
            self._active -= 1
        elif index == self._active:
            self._active = min(index, len(self._tabs) - 1)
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
            if entry.kind == PROFILE_TAB and entry.key == profile:
                return index
        return -1

    def index_of_tab(self, key: str) -> int:
        """按 tab 键查找 tab 索引。

        :param key: tab 键。
        :returns: 索引，未打开时为 -1。
        """
        for index, entry in enumerate(self._tabs):
            if entry.kind == SHELL_TAB and entry.key == key:
                return index
        return -1

    @Slot(int, result=str)
    def profileAt(self, index: int) -> str:
        """取一个 tab 的 profile 名称；清单 tab 为空串。"""
        entry = self.tab_at(index)
        if entry is None or entry.kind != PROFILE_TAB:
            return ''
        return entry.key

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
        entry = self.tab_at(index)
        if entry is None or entry.session is None:
            return None
        if key not in entry.controllers:
            entry.controllers[key] = self._session_controller(entry, key)
        return entry.controllers.get(key)

    @Slot(int, result=QObject)
    def runCtrlAt(self, index: int) -> QObject | None:
        """取一个 tab 的运行控制面。"""
        entry = self.tab_at(index)
        if entry is None or entry.session is None:
            return None
        if entry.run is None:
            entry.run = entry.run_controller(self)
        return entry.run

    def entry_by_key(self, tab_key: str) -> TabEntry | None:
        """按 tab 标识取 tab；标识是 profile 名称或清单 tab 的键。

        索引会随 tab 增删变化，标识不会。界面按标识取内容与控制器，才能在
        打开/关闭其它 tab 时不失效。

        :param tab_key: tab 标识。
        :returns: 对应 tab，不存在时为 None。
        """
        for entry in self._tabs:
            if entry.key == tab_key:
                return entry
        return None

    @Slot(str, str, result=QObject)
    def ctrlAtKey(self, tab_key: str, key: str) -> QObject | None:
        """按 tab 标识取该 tab 内应用注册的控制器。

        :param tab_key: tab 标识。
        :param key: 控制器键。
        :returns: 控制器对象，不存在时为 None。
        """
        entry = self.entry_by_key(tab_key)
        if entry is None or entry.session is None:
            return None
        if key not in entry.controllers:
            entry.controllers[key] = self._session_controller(entry, key)
        return entry.controllers.get(key)

    @Slot(str, result=QObject)
    def runCtrlAtKey(self, tab_key: str) -> QObject | None:
        """按 tab 标识取该 tab 的运行控制面。

        :param tab_key: tab 标识。
        :returns: 运行控制面，不存在时为 None。
        """
        entry = self.entry_by_key(tab_key)
        if entry is None or entry.session is None:
            return None
        if entry.run is None:
            entry.run = entry.run_controller(self)
        return entry.run

    @Slot(int, result=bool)
    def hasUnsavedChanges(self, index: int) -> bool:
        """该 tab 是否有未保存的配置修改。"""
        if self.tab_at(index) is None:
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
        return [entry.key for entry in self._tabs if entry.kind == PROFILE_TAB]

    @Property(bool, notify=runningChanged)
    def anyRunning(self) -> bool:
        """是否有任一 profile tab 正在运行。"""
        for entry in self._tabs:
            if entry.session is not None and entry.session.run_control().is_running:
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
        if self._batch_mode or not self._profile_indexes():
            return
        self._batch_mode = 'sequential' if sequential else 'parallel'
        self.batchModeChanged.emit()
        if sequential:
            self._batch_queue = self._profile_indexes()
            self._start_next_in_queue()
            return
        for index in self._profile_indexes():
            runner = self.runCtrlAt(index)
            if runner is None:
                continue
            try:
                runner.start_all()
            except Exception:
                logger.exception('批量启动失败：%s', self._tabs[index].key)

    def _profile_indexes(self) -> list[int]:
        """全部 profile tab 的索引。"""
        return [index for index, entry in enumerate(self._tabs) if entry.kind == PROFILE_TAB]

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
        entry = self.tab_at(index)
        runner = self.runCtrlAt(index)
        if entry is None or entry.session is None or runner is None:
            self._start_next_in_queue()
            return
        finished = getattr(entry.session.run_control(), 'finished', None)
        if finished is not None:
            finished.connect(lambda _result=None: self._start_next_in_queue())
        try:
            runner.start_all()
        except Exception:
            logger.exception('批量启动失败：%s', entry.key)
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
                logger.exception('停止失败：%s', self._tabs[index].key)
        self._stop_all_busy = False
        self.batchModeChanged.emit()

    @Slot(result=str)
    def tabsJson(self) -> str:
        """tab 列表的 JSON 表示，供 QML 的 ``JSON.parse`` 使用。"""
        entries = []
        for index, entry in enumerate(self._tabs):
            entries.append({
                'index': index,
                'kind': entry.kind,
                'key': entry.key,
                'title': entry.title,
                'icon': entry.tab.icon if entry.tab is not None else '',
                'configName': entry.key if entry.kind == PROFILE_TAB else '',
                'closable': entry.closable,
                'isActive': index == self._active,
                'pages': self.pages_of(entry),
            })
        return json.dumps(entries, ensure_ascii=False)

    @Slot(result=str)
    def allConfigsJson(self) -> str:
        """全部 profile 的 JSON 表示，带 tab 位置与运行状态。"""
        opened = {entry.key: index for index, entry in enumerate(self._tabs) if entry.kind == PROFILE_TAB}
        running = {entry.key: self._is_entry_running(index)
                   for index, entry in enumerate(self._tabs) if entry.kind == PROFILE_TAB}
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
        """判断一个 profile tab 是否在运行。

        :param index: tab 索引。
        :returns: 是否运行中。
        """
        entry = self.tab_at(index)
        if entry is None or entry.session is None:
            return False
        if entry.run is not None:
            return bool(entry.run.isRunning)
        return bool(entry.session.run_control().is_running)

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
        """请求关闭 tab；运行中或不可关闭则阻断，否则交给界面决定是否弹未保存确认。

        :param index: tab 索引。
        """
        entry = self.tab_at(index)
        if entry is None:
            return
        if not entry.closable:
            self.closeTabBlocked.emit('该页面固定在 tab 栏中，无法关闭')
            return
        if entry.session is not None and entry.session.run_control().is_running:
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
