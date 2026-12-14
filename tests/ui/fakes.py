"""外壳测试共用的假实现。全部与 Qt 无关，Qt 用例另行组装。"""

from dataclasses import dataclass, field
from typing import Any

from kotonebot.app.progress import ProgressHub
from kotonebot.app.schedule import ScheduleEntry
from kotonebot.app.ui import (
    AppearanceSource,
    BootStage,
    ShellManifest,
    ShellPage,
    ShellTab,
    TaskItem,
    TaskLaunchPolicy,
    TextResolver,
)
from kotonebot.app.ui.i18n import DEFAULTS


class FakeRunControl:
    """记录调用并可模拟"已在运行"的运行控制面。"""

    def __init__(self) -> None:
        self.running = False
        self.paused = False
        self.stopping = False
        self.started_all = 0
        self.started_tasks: list[str] = []
        self.stopped = 0
        self.paused_calls = 0
        self.resumed_calls = 0

    @property
    def is_running(self) -> bool:
        return self.running

    @property
    def is_paused(self) -> bool:
        return self.paused

    @property
    def is_stopping(self) -> bool:
        return self.stopping

    @property
    def current_task_name(self) -> str:
        return 'task' if self.running else ''

    def start_all(self) -> None:
        if self.running:
            raise RuntimeError('已有任务在运行。')
        self.running = True
        self.started_all += 1

    def start_task(self, task_id: str) -> None:
        if self.running:
            raise RuntimeError('已有任务在运行。')
        self.running = True
        self.started_tasks.append(task_id)

    def stop(self) -> None:
        self.running = False
        self.stopping = True
        self.stopped += 1

    def pause(self) -> None:
        self.paused = True
        self.paused_calls += 1

    def resume(self) -> None:
        self.paused = False
        self.resumed_calls += 1


class FakeSession:
    """记录生命周期的会话。"""

    def __init__(self, profile: str, events: list[str] | None = None) -> None:
        self.profile = profile
        self.events = events if events is not None else []
        self.control = FakeRunControl()
        self._controllers: dict[str, object] = {}

    @property
    def profile_name(self) -> str:
        return self.profile

    def start(self) -> None:
        self.events.append(f'start:{self.profile}')

    def shutdown(self) -> None:
        self.events.append(f'shutdown:{self.profile}')

    def run_control(self) -> FakeRunControl:
        return self.control

    def controllers(self) -> dict[str, object]:
        return self._controllers


class FakeTaskSource:
    """任务数据来源。"""

    def __init__(self, tasks: tuple[TaskItem, ...] | None = None) -> None:
        self._tasks = tasks or (
            TaskItem(id='a', name='A', enabled=True),
            TaskItem(id='b', name='B', enabled=False),
            TaskItem(id='c', name='C'),
        )
        self.writes: list[tuple[str, bool]] = []

    def tasks(self) -> tuple[TaskItem, ...]:
        return self._tasks

    def set_enabled(self, task_id: str, enabled: bool) -> None:
        self.writes.append((task_id, enabled))


@dataclass
class FakeInterface:
    """共享偏好的 interface 节。"""

    language: str = 'auto'
    color_scheme: str = 'auto'
    theme_color: str | None = None
    window_style: str = ''


@dataclass
class FakeNotify:
    """共享偏好的 notify 节。"""

    system: bool = True


@dataclass
class FakeTelemetry:
    """共享偏好的 telemetry 节。"""

    sentry: bool = True


@dataclass
class FakeShared:
    """共享偏好模型替身。"""

    interface: FakeInterface = field(default_factory=FakeInterface)
    notify: FakeNotify = field(default_factory=FakeNotify)
    telemetry: FakeTelemetry = field(default_factory=FakeTelemetry)


class FakeConfigAdapter:
    """内存版配置档案适配器。"""

    def __init__(self, profiles: list[str] | None = None) -> None:
        self._profiles = list(profiles or ['default'])
        self.shared_model = FakeShared()
        self.written = 0

    def list(self) -> list[str]:
        return list(self._profiles)

    def read_raw(self, name: str) -> dict[str, Any]:
        return {'name': name}

    def create(self, name: str) -> None:
        self._profiles.append(name)

    def remove(self, name: str) -> None:
        self._profiles.remove(name)

    def rename(self, old_name: str, new_name: str) -> None:
        self._profiles[self._profiles.index(old_name)] = new_name

    def read_shared(self) -> object:
        return self.shared_model

    def write_shared(self, shared: object) -> None:
        self.shared_model = shared  # type: ignore[assignment]
        self.written += 1


class FakeAppearance(AppearanceSource):
    """外观来源替身。"""

    def __init__(self, style: str = 'mica', scheme: str = 'dark', language: str = 'zh_CN') -> None:
        self.style = style
        self.scheme = scheme
        self.language_value = language

    def window_style(self) -> str:
        return self.style

    def color_scheme(self) -> str:
        return self.scheme

    def theme_color(self) -> str | None:
        return None

    def language(self) -> str:
        return self.language_value


class FakeScheduleStore:
    """内存版定时条目存储。"""

    def __init__(self, entries: tuple[ScheduleEntry, ...] = ()) -> None:
        self.entries = entries
        self.writes = 0

    def read(self) -> tuple[ScheduleEntry, ...]:
        return self.entries

    def write(self, entries: tuple[ScheduleEntry, ...]) -> None:
        self.entries = entries
        self.writes += 1


class FakeScheduleTarget:
    """定时执行落点替身。"""

    def __init__(self, busy: set[str] | None = None, fail: bool = False) -> None:
        self.busy = busy or set()
        self.fail = fail
        self.starts: list[tuple[str, str]] = []

    def is_busy(self, profile_name: str) -> bool:
        return profile_name in self.busy

    def start(self, profile_name: str, entry_id: str) -> None:
        self.starts.append((profile_name, entry_id))
        if self.fail:
            raise RuntimeError('启动失败')


def make_manifest(**overrides: Any) -> ShellManifest:
    """构造一份可用的假清单。

    :param overrides: 需要覆盖的字段。
    :returns: 清单。
    """
    sessions_events: list[str] = []

    def factory(profile: str) -> FakeSession:
        return FakeSession(profile, sessions_events)

    defaults: dict[str, Any] = {
        'app_id': 'test-app',
        'app_name_key': 'test.name',
        'title_key': 'test.title',
        'icon_path': 'icon.ico',
        'qml_root': 'qml',
        'resource_root': 'assets',
        'sessions': factory,
        'profiles': FakeConfigAdapter(),
        'appearance': FakeAppearance(),
        'texts': TextResolver(DEFAULTS, {'zh_CN': {'test.name': '测试应用', 'test.title': '测试'}}),
        'tasks': FakeTaskSource(),
        'pages': (
            ShellPage(key='overview', title_key='nav.overview', source='overview.qml'),
        ),
        'tabs': (
            ShellTab(key='profile', pages=('overview',), per_profile=True),
        ),
        'boot_stages': (
            BootStage(key='index', run=lambda: sessions_events.append('boot:index'), title_key='boot.preparing'),
        ),
    }
    defaults.update(overrides)
    return ShellManifest(**defaults)


def make_hub() -> ProgressHub:
    """新建一个进度总线。"""
    return ProgressHub()
