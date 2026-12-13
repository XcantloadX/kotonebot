"""UI 外壳。

契约与数据结构在 :mod:`kotonebot.app.ui.contracts`，不依赖 Qt；Qt 层在
:mod:`kotonebot.app.ui.qt`；应用入口是 :func:`kotonebot.app.ui.shell.run`。
"""

from .contracts.appearance import AppearanceSource
from .contracts.config import ConfigAdapter
from .contracts.manifest import (
    REQUIRED_FIELDS,
    AboutInfoLine,
    AboutLink,
    BootStage,
    PreferenceSection,
    SettingsSection,
    ShellManifest,
    ShellPage,
    ShellTab,
)
from .contracts.run import RunControl
from .contracts.schedule import ScheduleStore, ScheduleTarget
from .contracts.session import SessionProtocol
from .contracts.tasks import LaunchMode, TaskItem, TaskLaunchPolicy, TaskViewSource
from .contracts.text import DEFAULT_LANGUAGE, TextResolver
from .i18n import DEFAULTS

__all__ = [
    'DEFAULTS',
    'DEFAULT_LANGUAGE',
    'REQUIRED_FIELDS',
    'AppearanceSource',
    'AboutInfoLine',
    'AboutLink',
    'BootStage',
    'ConfigAdapter',
    'LaunchMode',
    'PreferenceSection',
    'RunControl',
    'ScheduleStore',
    'ScheduleTarget',
    'SessionProtocol',
    'SettingsSection',
    'ShellManifest',
    'ShellPage',
    'ShellTab',
    'TaskItem',
    'TaskLaunchPolicy',
    'TaskViewSource',
    'TextResolver',
]


def __getattr__(name: str) -> object:
    """按需暴露 Qt 层的入口，保证契约层可以在无 Qt 环境导入。"""
    if name in ('run', 'Shell'):
        from . import shell

        return getattr(shell, name)
    raise AttributeError(name)
