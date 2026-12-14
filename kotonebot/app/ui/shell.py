"""外壳装配入口。应用的唯一入口是 :func:`run`。"""

import json
import logging
import os
import sys
from typing import Mapping

from PySide6.QtCore import QObject, Property, Signal, Slot
from PySide6.QtGui import QFontDatabase, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtWidgets import QApplication

from kotonebot.app.progress import ProgressHub

from .contracts.manifest import BootStage, ShellManifest
from .contracts.run import RunControl
from .launch import TaskLauncher
from .platform import window
from .qt.boot import BootPipeline
from .qt.bridges import GeometryBridge, WindowBridge
from .qt.config import AppearanceController, ConfigManager
from .qt.logging import LogRouter
from .qt.modal import ModalController, NoticeController
from .qt.progress import ProgressBridge
from .qt.schedule import ScheduleController, ScheduleTicker
from .qt.tabs import TabRegistry
from .qt.tasks import TaskController
from .qt.text import TextBridge

logger = logging.getLogger(__name__)

QML_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'qml')
"""外壳 QML 目录。"""

FONT_FILE = os.path.join(QML_DIR, 'fonts', 'FluentSystemIcons-Regular.ttf')
"""图标字体文件。"""

PREFERENCES_KEY = 'preferences'
"""偏好 tab 的 tab 键：它作为一个普通 tab 打开，不进入左侧导航。"""


class ActiveTabRunControl(QObject):
    """把运行控制转发给当前 tab。

    QML 与任务页只看到"当前标签页的运行"，跨 tab 的批量操作由 TabRegistry 负责。
    """

    def __init__(self, tabs: TabRegistry) -> None:
        super().__init__()
        self._tabs = tabs

    def _control(self) -> RunControl | None:
        """当前 tab 的运行控制面。"""
        entries = self._tabs.entries()
        index = self._tabs.activeIndex
        if not 0 <= index < len(entries):
            return None
        return entries[index].session.run_control()

    @property
    def is_running(self) -> bool:
        control = self._control()
        return bool(control and control.is_running)

    @property
    def is_paused(self) -> bool:
        control = self._control()
        return bool(control and control.is_paused)

    @property
    def is_stopping(self) -> bool:
        control = self._control()
        return bool(control and control.is_stopping)

    @property
    def current_task_name(self) -> str:
        control = self._control()
        return control.current_task_name if control else ''

    def start_all(self) -> None:
        control = self._control()
        if control is not None:
            control.start_all()

    def start_task(self, task_id: str) -> None:
        control = self._control()
        if control is not None:
            control.start_task(task_id)

    def stop(self) -> None:
        control = self._control()
        if control is not None:
            control.stop()

    def pause(self) -> None:
        control = self._control()
        if control is not None:
            control.pause()

    def resume(self) -> None:
        control = self._control()
        if control is not None:
            control.resume()


class Shell(QObject):
    """一次外壳装配的全部对象与状态。"""

    changed = Signal()
    configManagerOpenChanged = Signal()
    languageChanged = Signal()

    def __init__(self, manifest: ShellManifest) -> None:
        """
        :param manifest: 应用清单。
        """
        super().__init__()
        self._config_manager_open = False
        self._close_allowed = False
        self._text_revision = 0
        self.manifest = manifest
        """应用清单。"""
        preferences_controller = manifest.preferences_controller
        if isinstance(preferences_controller, QObject) and preferences_controller.parent() is None:
            preferences_controller.setParent(self)
        self.texts = manifest.texts
        """文案解析器。"""
        self._telemetry_state: tuple[bool, bool, bool, bool] | None = None
        self.hub = ProgressHub()
        """进度事件总线。"""
        self.log_router = LogRouter()
        """日志路由。"""

        language = manifest.appearance.language()
        if language and language != 'auto':
            self.texts.set_language(language)

        dark = False
        try:
            from PySide6.QtCore import Qt
            from PySide6.QtGui import QGuiApplication

            dark = QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
        except Exception:  # noqa: BLE001
            dark = False

        self.geometry = GeometryBridge(self)
        self.window_bridge = WindowBridge(manifest.appearance.window_style(), dark, self)
        self.tabs = TabRegistry(manifest, self)
        self.tabs.activeIndexChanged.connect(self._refresh_log_default)
        self.tabs.tabsChanged.connect(self._refresh_log_default)
        self.boot = BootPipeline(manifest.boot_stages, self.texts, self)
        self.modal = ModalController(self)
        self.notice = NoticeController(self)
        self.config_manager = ConfigManager(manifest.profiles, self)
        self.appearance = AppearanceController(manifest.appearance, self)
        self.text = TextBridge(self.texts, self)
        self.run_control = ActiveTabRunControl(self.tabs)
        self.launcher = TaskLauncher(
            manifest.tasks,
            self.run_control,
            confirm=lambda title, content, action: self.modal.show(
                self.texts.resolve(title) if title else '',
                self.texts.resolve(content) if content else '',
                [{'text': self.texts.resolve('ui.confirm'), 'value': 'ok'},
                 {'text': self.texts.resolve('ui.cancel'), 'value': 'cancel'}],
                dismiss_value='cancel',
                callback=lambda value: action() if value == 'ok' else None,
            ),
        )
        self.tasks = TaskController(manifest.tasks, self.launcher, self)
        self.ticker = (
            ScheduleTicker(manifest.schedule_store, manifest.schedule_target,
                           manifest.tick_interval_ms, parent=self)
            if manifest.schedule_store is not None and manifest.schedule_target is not None
            else None
        )
        self.schedule = (
            ScheduleController(manifest.schedule_store, self.ticker, manifest.profiles, self, self.texts)
            if manifest.schedule_store is not None
            else None
        )
        self.tab_bar_bridge = window.TabBarHitTestBridge(self)
        self.max_hover_bridge = window.MaxHoverBridge()
        self.event_filter: window.WindowEventFilter | None = None
        self.window: QQuickWindow | None = None

    @Property(bool, constant=True)
    def hasSchedule(self) -> bool:
        """清单是否声明了定时调度；未声明时界面不创建日程管理对话框。"""
        return self.schedule is not None

    @Property(str, notify=changed)
    def appName(self) -> str:
        """应用展示名。"""
        return self.texts.resolve(self.manifest.app_name_key)

    @Property(str, constant=True)
    def version(self) -> str:
        """应用版本号。"""
        return self.manifest.version

    @Property(bool, notify=configManagerOpenChanged)
    def configManagerOpen(self) -> bool:
        """配置管理对话框是否打开。"""
        return self._config_manager_open

    @Slot()
    def openConfigManager(self) -> None:
        """打开配置管理对话框。"""
        self._set_config_manager_open(True)

    @Property(bool, notify=changed)
    def closeAllowed(self) -> bool:
        """当前是否允许窗口直接关闭（关闭确认流程通过后置位）。"""
        return self._close_allowed

    @Slot()
    def requestClose(self) -> None:
        """请求关闭窗口；有任务在跑时先确认并停止。"""
        if self.tabs.anyRunning:
            self.modal.show(
                self.texts.resolve('ui.close'),
                self.texts.resolve('ui.close.runningHint'),
                [
                    {'text': self.texts.resolve('ui.cancel'), 'value': 'cancel'},
                    {'text': self.texts.resolve('ui.close'), 'value': 'ok'},
                ],
                dismiss_value='cancel',
                callback=self._close_after_confirm,
                text_format='richText',
                width=520,
            )
            return
        self._close_window()

    def _close_after_confirm(self, value: str) -> None:
        if value != 'ok':
            return
        self.tabs.stop_all()
        self._close_window()

    def _close_window(self) -> None:
        self._close_allowed = True
        self.changed.emit()
        if self.window is not None:
            self.window.close()

    @Slot()
    def closeConfigManager(self) -> None:
        """关闭配置管理对话框。"""
        self._set_config_manager_open(False)

    def _set_config_manager_open(self, value: bool) -> None:
        if self._config_manager_open == value:
            return
        self._config_manager_open = value
        self.configManagerOpenChanged.emit()

    @Property(list, notify=changed)
    def pages(self) -> list[dict[str, str]]:
        """全部页面声明，含 tab 级页面。"""
        return [self._page_entry(page) for page in self.manifest.pages]

    @Slot(str, result=str)
    def pageSource(self, key: str) -> str:
        """取一个页面的 QML 地址。

        :param key: 页键。
        :returns: 文件 URL；页键不存在时为空串。
        """
        return self._page_source(key)

    @Slot()
    def openPreferences(self) -> None:
        """打开偏好 tab；已打开时切到它。"""
        self.tabs.open_tab(PREFERENCES_KEY)

    @Property(str, constant=True)
    def iconPath(self) -> str:
        """展示用图标的 QML 地址（侧栏品牌位、tab 图标）。"""
        return 'file:///' + self.manifest.icon_path.replace(os.sep, '/').lstrip('/')

    @Property(str, constant=True)
    def aboutImagePath(self) -> str:
        """关于页品牌主图的 QML 地址；未单独声明时回落到展示用图标。"""
        path = self.manifest.about_image_path or self.manifest.icon_path
        return 'file:///' + path.replace(os.sep, '/').lstrip('/')

    @Property(str, constant=True)
    def resourceRootUrl(self) -> str:
        """资源根目录的 QML 地址；清单未声明时为空串（不猜其它目录）。"""
        root = self.manifest.resource_root
        if not root:
            return ''
        return 'file:///' + root.replace(os.sep, '/').lstrip('/')

    @Slot(str, result=str)
    def resourceUrl(self, relative: str) -> str:
        """把相对资源路径投影成 QML 可加载的地址。

        空串返回资源根；绝对路径、``qrc:`` 或带 scheme 的地址原样返回；
        声明了 ``resource_root`` 时按它拼成 ``file:///`` 绝对地址，未声明时
        原样返回相对路径（由 QML 相对自身组件解析）。
        """
        if not relative:
            return self.resourceRootUrl
        source = str(relative)
        if os.path.isabs(source) or '://' in source or source.startswith('qrc:'):
            return source
        root = self.resourceRootUrl
        if not root:
            return source
        return root + '/' + source.replace(os.sep, '/').lstrip('/')

    @Property(QObject, constant=True)
    def preferencesCtrl(self) -> QObject | None:
        """应用注入的不透明偏好控制器。"""
        return self.manifest.preferences_controller

    @Property(int, notify=languageChanged)
    def textRevision(self) -> int:
        """文案修订号：语言切换后自增，供 QML 绑定显式依赖、触发页面重建。"""
        return self._text_revision

    @Slot(str)
    def setLanguage(self, language: str) -> None:
        """切换界面语言：更新文案解析器、持久化到应用配置，并通知整窗刷新。"""
        if self.text.language == language:
            return
        self.text.setLanguage(language)
        save = getattr(self.manifest.appearance, 'save_language', None)
        if callable(save):
            try:
                save(language)
            except Exception:  # noqa: BLE001
                logger.warning('持久化界面语言失败。', exc_info=True)
        self._text_revision += 1
        self.languageChanged.emit()
        self.changed.emit()

    def _load_telemetry(self) -> None:
        """惰性读取遥测同意状态；配置损坏时按不询问、不上报缓存。"""
        if self._telemetry_state is not None:
            return
        try:
            shared = self.manifest.profiles.read_shared()
            telemetry = getattr(shared, 'telemetry', None)
            sentry = getattr(telemetry, 'sentry', None) is True
            screenshot = getattr(telemetry, 'upload_screenshot', None) is True
            statics = getattr(telemetry, 'statics', None) is True
            pending = any(
                getattr(telemetry, attr, None) is None
                for attr in ('sentry', 'upload_screenshot', 'statics')
            )
            consent_enabled = self.manifest.telemetry_consent_enabled
            required = pending and bool(consent_enabled and consent_enabled())
            self._telemetry_state = (required, sentry, screenshot, statics)
        except Exception:
            logger.warning('读取遥测同意配置失败；按不询问、不上报处理。', exc_info=True)
            self._telemetry_state = (False, False, False, False)

    @Property(bool, notify=changed)
    def telemetryConsentRequired(self) -> bool:
        """是否需要首次询问遥测同意。"""
        self._load_telemetry()
        return self._telemetry_state[0]

    @Property(bool, notify=changed)
    def sentryEnabled(self) -> bool:
        """错误上报开关当前值。"""
        self._load_telemetry()
        return self._telemetry_state[1]

    @Property(bool, notify=changed)
    def screenshotEnabled(self) -> bool:
        """错误截图上传开关当前值。"""
        self._load_telemetry()
        return self._telemetry_state[2]

    @Property(bool, notify=changed)
    def staticsEnabled(self) -> bool:
        """匿名统计开关当前值。"""
        self._load_telemetry()
        return self._telemetry_state[3]

    @Slot(bool, bool, bool)
    def setTelemetryConsent(self, sentry: bool, screenshot: bool, statics: bool) -> None:
        """写入遥测同意的三个开关，并清除待询问状态。"""
        try:
            shared = self.manifest.profiles.read_shared()
            telemetry = getattr(shared, 'telemetry', None)
            if telemetry is not None:
                telemetry.sentry = bool(sentry)
                telemetry.upload_screenshot = bool(screenshot)
                telemetry.statics = bool(statics)
                self.manifest.profiles.write_shared(shared)
        except Exception:
            logger.warning('写入遥测同意配置失败。', exc_info=True)
            return
        self._telemetry_state = (False, bool(sentry), bool(screenshot), bool(statics))
        self.changed.emit()

    @Property(str, notify=changed)
    def aboutSubtitle(self) -> str:
        """关于页品牌名下方的副标题；声明为文案键时按当前语言解析，未声明时为空串。"""
        subtitle = self.manifest.about_subtitle
        return self.texts.resolve(subtitle) if subtitle else ''

    @Property(str, notify=changed)
    def aboutLinksJson(self) -> str:
        """关于页展示的外链列表（JSON）；声明了文案键的链接按当前语言解析。"""
        return json.dumps(
            [
                {
                    'label': self.texts.resolve(link.label_key) if link.label_key else link.label,
                    'href': link.href,
                }
                for link in self.manifest.about_links
            ],
            ensure_ascii=False,
        )

    @Property(str, notify=changed)
    def aboutInfoLinesJson(self) -> str:
        """关于页展示的附加信息行（JSON）；取值在外壳侧解析，QML 不直接接触应用全局对象。"""
        lines: list[dict[str, str]] = []
        for line in self.manifest.about_info_lines:
            value = line.value
            if line.context:
                owner = self.manifest.extra_contexts.get(line.context)
                if owner is not None and line.attr:
                    try:
                        value = str(getattr(owner, line.attr) or '')
                    except Exception:  # noqa: BLE001
                        value = ''
            if not value:
                value = line.fallback
            if not value:
                continue
            lines.append({'label': line.label, 'value': value})
        return json.dumps(lines, ensure_ascii=False)

    @Property(str, constant=True)
    def preferenceSectionsJson(self) -> str:
        """偏好页里由应用提供的分节（JSON）。"""
        sections = [
            {
                'key': section.key,
                'source': self._source_url(section.source),
                'props': list(section.props),
            }
            for section in self.manifest.preference_sections
        ]
        return json.dumps(sections, ensure_ascii=False)

    @Property(str, constant=True)
    def languageOptionsJson(self) -> str:
        """界面语言选项（JSON）：``auto`` 加清单声明的语言集。"""
        options: list[dict[str, str]] = [
            {'label': self.texts.resolve('preferences.language.auto'), 'value': 'auto'}
        ]
        for language in self.manifest.languages:
            if language and language != 'auto':
                key = f'language.{language}'
                label = self.texts.resolve(key)
                if label == key:
                    label = language
                options.append({'label': label, 'value': language})
        return json.dumps(options, ensure_ascii=False)

    @Property(str, constant=True)
    def splashSource(self) -> str:
        """应用自带启动画面的 QML 地址；留空表示用外壳默认画面。"""
        if not self.manifest.splash_source:
            return ''
        return self._source_url(self.manifest.splash_source)

    def _page_source(self, key: str) -> str:
        for page in self.manifest.pages:
            if page.key == key:
                return self._source_url(page.source)
        return ''

    def _page_entry(self, page: object) -> dict[str, str]:
        return {
            'key': page.key,
            'title': self.texts.resolve(page.title_key),
            'source': self._source_url(page.source),
            'props': list(page.props),
        }

    @Property(list, notify=changed)
    def settingsSections(self) -> list[dict[str, str]]:
        """设置页的应用分节。"""
        return [
            {
                'key': section.key,
                'title': self.texts.resolve(section.title_key),
                'source': self._source_url(section.source),
            }
            for section in self.manifest.settings_sections
        ]

    def _source_url(self, relative: str) -> str:
        """把清单里的相对路径转成 QML 可加载的文件 URL。

        :param relative: 相对应用 ``qml_root`` 的路径。
        :returns: 文件 URL。
        """
        path = relative if os.path.isabs(relative) else os.path.join(self.manifest.qml_root, relative)
        return 'file:///' + path.replace(os.sep, '/').lstrip('/')

    def contexts(self) -> Mapping[str, QObject]:
        """注册给 QML 的全局对象。"""
        values: dict[str, QObject] = {
            'Shell': self,
            'TabManager': self.tabs,
            'TextBridge': self.text,
            'Geometry': self.geometry,
            'WindowBridge': self.window_bridge,
            'Boot': self.boot,
            'Modal': self.modal,
            'Notice': self.notice,
            'ConfigManager': self.config_manager,
            'Appearance': self.appearance,
            'Tasks': self.tasks,
            'maxHoverBridge': self.max_hover_bridge,
            'tabBarBridge': self.tab_bar_bridge,
        }
        if self.schedule is not None:
            values['Schedule'] = self.schedule
        for name, value in self.manifest.extra_contexts.items():
            values[name] = value  # type: ignore[assignment]
        return values

    def _refresh_log_default(self) -> None:
        """把未绑定线程的日志兜底桥指向当前激活 tab 的日志桥。"""
        index = self.tabs.activeIndex
        bridge = self.tabs.logBridgeAt(index) if index >= 0 else None
        self.log_router.default_bridge = bridge

    def progress_bridge(self, hub: ProgressHub | None = None) -> ProgressBridge:
        """为一个 tab 创建进度桥。"""
        return ProgressBridge(hub or self.hub, self.texts)

    def attach_window(self, target: QQuickWindow) -> None:
        """接管主窗口的原生行为。"""
        self.window = target
        hwnd = int(target.winId())
        window.setup_frameless_window(hwnd)
        self.window_bridge.apply(hwnd)
        self.event_filter = window.WindowEventFilter(target, self.max_hover_bridge, self.tab_bar_bridge)
        QApplication.instance().installNativeEventFilter(self.event_filter)  # type: ignore[union-attr]

    def add_boot_stage(self, stage: BootStage) -> None:
        """追加启动阶段，应用在 ``run()`` 之前调用。

        :param stage: 阶段定义。
        """
        self.boot.add(stage)

    def run(self) -> int:
        """创建 QML 引擎并在主窗口上跑事件循环。
        :returns: 进程退出码。
        """
        app = QApplication.instance() or QApplication(sys.argv)
        app.setApplicationName(self.manifest.app_id)
        app.setWindowIcon(QIcon(self.manifest.window_icon_path or self.manifest.icon_path))
        if os.path.exists(FONT_FILE):
            QFontDatabase.addApplicationFont(FONT_FILE)

        from .qt.logging import LogInstaller

        LogInstaller(self.log_router).install()

        engine = QQmlApplicationEngine()
        engine.addImportPath(QML_DIR)
        root = engine.rootContext()
        for name, value in self.contexts().items():
            root.setContextProperty(name, value)
        engine.load(os.path.join(QML_DIR, 'main.qml'))
        objects = engine.rootObjects()
        if not objects:
            logger.error('外壳 QML 加载失败：%s', os.path.join(QML_DIR, 'main.qml'))
            return 1
        target = objects[0]
        if isinstance(target, QQuickWindow):
            self.attach_window(target)
        target.show()
        self.boot.start()
        if self.ticker is not None:
            self.ticker.start()
        try:
            return app.exec()
        finally:
            # 事件循环退出后启动线程可能仍在跑，先让它停手再析构，
            # 否则会向已销毁的 QObject 发信号。
            self.boot.stop()
            self.boot.wait(5.0)


def run(manifest: ShellManifest) -> int:
    """启动外壳。

    :param manifest: 应用清单。
    :returns: 进程退出码。
    """
    return Shell(manifest).run()
