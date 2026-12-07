"""应用清单。外壳只认这一份声明，其余能力都由它注入。"""

from dataclasses import dataclass, field
from typing import Callable

from .appearance import AppearanceSource
from .config import ConfigAdapter
from .schedule import ScheduleStore, ScheduleTarget
from .session import SessionProtocol
from .tasks import TaskViewSource
from .text import DEFAULT_LANGUAGE, TextResolver

REQUIRED_FIELDS = (
    'app_id',
    'app_name_key',
    'title_key',
    'icon_path',
    'qml_root',
    'sessions',
    'profiles',
    'appearance',
    'texts',
    'tasks',
)
"""必须由应用提供的字段。"""


@dataclass(frozen=True)
class ShellPage:
    """挂在 tab 内的一个应用页面。"""

    key: str
    """页键，导航以此为准。"""
    title_key: str
    """页标题文案键。"""
    source: str
    """QML 文件的绝对路径。"""
    props: tuple[str, ...] = ()
    """该页需要注入的初始属性名：控制器键（``runCtrl`` 等）与对话框（``configManagerDialog`` 等）。"""


@dataclass(frozen=True)
class SettingsSection:
    """设置页里的一个应用分节。"""

    key: str
    """分节键。"""
    title_key: str
    """分节标题文案键。"""
    source: str
    """QML 文件的绝对路径。"""


@dataclass(frozen=True)
class BootStage:
    """启动流水线的一个阶段。"""

    key: str
    """阶段键。"""
    run: Callable[[], None]
    """阶段动作，在后台线程执行。"""
    required: bool = False
    """失败是否中止后续阶段。"""
    title_key: str = ''
    """阶段进行时展示的文案键。"""


@dataclass(frozen=True, kw_only=True)
class ShellManifest:
    """一份应用的界面清单。"""

    app_id: str
    """应用标识。"""
    app_name_key: str
    """应用名文案键。"""
    title_key: str
    """窗口标题文案键。"""
    icon_path: str
    """窗口图标文件路径。"""
    qml_root: str
    """应用 QML 所在目录。"""
    sessions: Callable[[str], SessionProtocol]
    """按 profile 名称创建会话。"""
    profiles: ConfigAdapter
    """配置档案适配器。"""
    appearance: AppearanceSource
    """外观来源。"""
    texts: TextResolver
    """文案解析器。"""
    tasks: TaskViewSource
    """任务数据来源。"""
    pages: tuple[ShellPage, ...] = ()
    """tab 内的应用页面。"""
    settings_sections: tuple[SettingsSection, ...] = ()
    """设置页的应用分节。"""
    schedule_store: ScheduleStore | None = None
    """定时条目读写面。"""
    schedule_target: ScheduleTarget | None = None
    """定时执行落点。"""
    boot_stages: tuple[BootStage, ...] = ()
    """启动阶段。"""
    splash_source: str = ''
    """应用自带启动画面 QML 的绝对路径；留空则用外壳默认画面。"""
    version: str = ''
    """应用版本号，用于关于页展示。"""
    tick_interval_ms: int = 30_000
    """定时调度心跳间隔。"""
    languages: tuple[str, ...] = (DEFAULT_LANGUAGE,)
    """声明支持的界面语言。"""
    extra_contexts: 'dict[str, object]' = field(default_factory=dict)
    """应用额外注册给 QML 的全局对象，名称到对象。"""

    def __post_init__(self) -> None:
        for name in REQUIRED_FIELDS:
            if not getattr(self, name):
                raise ValueError(f'缺少必填字段：{name}')

        page_keys = [page.key for page in self.pages]
        if len(set(page_keys)) != len(page_keys):
            duplicated = sorted({key for key in page_keys if page_keys.count(key) > 1})
            raise ValueError(f'页面键重复：{", ".join(duplicated)}')

        section_keys = [section.key for section in self.settings_sections]
        if len(set(section_keys)) != len(section_keys):
            duplicated = sorted({key for key in section_keys if section_keys.count(key) > 1})
            raise ValueError(f'设置分节键重复：{", ".join(duplicated)}')

        if (self.schedule_store is None) != (self.schedule_target is None):
            raise ValueError('schedule_store 与 schedule_target 必须同时提供或同时省略。')

        stage_keys = [stage.key for stage in self.boot_stages]
        if len(set(stage_keys)) != len(stage_keys):
            raise ValueError('启动阶段键重复。')

        if self.tick_interval_ms <= 0:
            raise ValueError('tick_interval_ms 必须大于 0。')

    def page(self, key: str) -> ShellPage:
        """按键取页面。

        :param key: 页键。
        :returns: 页面声明。
        :raises KeyError: 页键不存在时抛出。
        """
        for page in self.pages:
            if page.key == key:
                return page
        raise KeyError(key)
