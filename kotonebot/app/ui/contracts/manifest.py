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
    """一个应用页面。"""

    key: str
    """页键，导航与 tab 都以它引用页面。"""
    title_key: str
    """页标题文案键。"""
    source: str
    """QML 文件的绝对路径。"""
    props: tuple[str, ...] = ()
    """该页需要注入的初始属性名：控制器键（``runCtrl`` 等）与对话框（``configManagerDialog`` 等）。"""


@dataclass(frozen=True)
class ShellTab:
    """tab 栏里的一个 tab：图标 + 标题 + 一组有序页面。"""

    key: str
    """tab 键。"""
    title_key: str = ''
    """tab 标题文案键；``per_profile`` 的 tab 不用它，标题取 profile 名。"""
    icon: str = ''
    """tab 图标：``FluentIcons`` 里的图标名；留空则不显示图标。"""
    pages: tuple[str, ...] = ()
    """该 tab 展示的页面键，按顺序。"""
    closable: bool = True
    """能否被关闭。"""
    pinned: bool = False
    """启动时就存在，且不可关闭。"""
    per_profile: bool = False
    """每个 profile 各实例化一个 tab（此时 ``key`` / ``title_key`` 只作标识）。"""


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
class AboutLink:
    """关于页里的一个外链。"""

    label: str
    """链接文案。"""
    href: str
    """链接地址。"""
    label_key: str = ''
    """链接文案的文案键；非空时外壳按当前语言解析，``label`` 仅作兜底。"""


@dataclass(frozen=True)
class AboutInfoLine:
    """关于页里的一行附加信息。

    取值优先级：清单声明的 ``value``；否则从应用注入的全局对象 ``context``
    的 ``attr`` 属性读取；两者都为空时展示 ``fallback``，``fallback`` 也为空则整行省略。
    """

    label: str
    """行标题，如 ``游戏数据``。"""
    context: str = ''
    """额外全局对象名（``extra_contexts`` 的键）；留空表示使用静态 ``value``。"""
    attr: str = ''
    """从全局对象读取的属性名。"""
    value: str = ''
    """静态信息值；``context`` 留空时生效。"""
    fallback: str = ''
    """取值为空时的兜底文案，如 ``未安装``。"""


@dataclass(frozen=True)
class PreferenceSection:
    """偏好页里由应用提供的一个分节。"""

    key: str
    """分节键。"""
    source: str
    """分节 QML 文件的绝对路径。"""
    props: tuple[str, ...] = ()
    """分节需要注入的初始属性名。"""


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
    """展示用图标文件路径：QML 里的品牌位图与关于页都用它，宜给单帧 PNG。"""
    window_icon_path: str = ''
    """窗口图标文件路径；留空则沿用 ``icon_path``。

    ``QIcon`` 支持多尺寸 ICO，而 QML 的 ``Image`` 加载 ICO 时通常只取到最小的那一帧，
    再放大就糊。两者需要不同资源时用这个字段分开给。
    """
    qml_root: str
    """应用 QML 所在目录。"""
    resource_root: str
    """应用资源根目录（必填）：QML 里相对资源路径由 ``Shell.resourceUrl`` 按它投影。"""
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
    """应用的全部页面。"""
    tabs: tuple[ShellTab, ...] = ()
    """tab 栏的全部 tab；其中最多一个 ``per_profile``，作为 profile tab 的模板。"""
    settings_sections: tuple[SettingsSection, ...] = ()
    """设置页的应用分节。"""
    preference_sections: tuple[PreferenceSection, ...] = ()
    """偏好页里由应用提供的分节。"""
    about_links: tuple[AboutLink, ...] = ()
    """关于页展示的外链列表。"""
    about_info_lines: tuple[AboutInfoLine, ...] = ()
    """关于页展示的附加信息行。"""
    about_subtitle: str = ''
    """关于页品牌名下方的副标题（如一句标语）；留空则不占位。"""
    about_image_path: str = ''
    """关于页品牌主图的绝对路径；留空则复用 ``icon_path``。"""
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
    preferences_controller: object | None = None
    """应用偏好控制器；外壳仅按不透明对象投影给 QML。"""
    telemetry_consent_enabled: 'Callable[[], bool] | None' = None
    """是否允许外壳询问遥测同意；``None`` 表示从不询问。"""

    def __post_init__(self) -> None:
        for name in REQUIRED_FIELDS:
            if not getattr(self, name):
                raise ValueError(f'缺少必填字段：{name}')

        page_keys = [page.key for page in self.pages]
        if len(set(page_keys)) != len(page_keys):
            duplicated = sorted({key for key in page_keys if page_keys.count(key) > 1})
            raise ValueError(f'页面键重复：{", ".join(duplicated)}')

        known_pages = set(page_keys)
        tab_keys = [tab.key for tab in self.tabs]
        if len(set(tab_keys)) != len(tab_keys):
            duplicated = sorted({key for key in tab_keys if tab_keys.count(key) > 1})
            raise ValueError(f'tab 键重复：{", ".join(duplicated)}')
        if sum(1 for tab in self.tabs if tab.per_profile) > 1:
            raise ValueError('清单里最多只能有一个 per_profile tab。')
        for tab in self.tabs:
            if not tab.pages:
                raise ValueError(f'tab 未声明任何页面：{tab.key}')
            if tab.pinned and tab.per_profile:
                raise ValueError(f'per_profile tab 不能固定：{tab.key}')
            if not tab.per_profile and not tab.title_key:
                raise ValueError(f'tab 缺少标题文案键：{tab.key}')
            for key in tab.pages:
                if key not in known_pages:
                    raise ValueError(f'tab {tab.key} 引用了不存在的页面：{key}')

        section_keys = [section.key for section in self.settings_sections]
        if len(set(section_keys)) != len(section_keys):
            duplicated = sorted({key for key in section_keys if section_keys.count(key) > 1})
            raise ValueError(f'设置分节键重复：{", ".join(duplicated)}')

        preference_keys = [section.key for section in self.preference_sections]
        if len(set(preference_keys)) != len(preference_keys):
            duplicated = sorted({key for key in preference_keys if preference_keys.count(key) > 1})
            raise ValueError(f'偏好分节键重复：{", ".join(duplicated)}')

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
