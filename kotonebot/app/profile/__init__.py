"""配置档案的存储、迁移与校验。

本包只提供机制：档案目录布局、读写、迁移链、共享偏好与校验结果模型。
具体有哪些字段、有哪些迁移步骤，由各应用自行定义。
"""

from .errors import ProfileLoadError
from .migration import (
    MigrationChain,
    MigrationContext,
    MigrationMessage,
    MigrationStep,
    add_deferred_messages,
    get_deferred_messages,
)
from .model import ConfigModel, Profile
from .paths import (
    DEFAULT_PROFILES_DIRNAME,
    DEFAULT_ROOT,
    DEFAULT_SHARED_FILENAME,
    ProfilePaths,
)
from .shared import (
    CustomPush,
    DiscordPush,
    HotkeySettings,
    InterfaceSettings,
    NotifySettings,
    ProfilesSettings,
    PushData,
    PushSettings,
    SharedSettings,
    TelemetrySettings,
)
from .store import ProfileStore
from .validation import ConfigIssue, ConfigValidationError

__all__ = [
    'ProfileLoadError',
    'MigrationChain',
    'MigrationContext',
    'MigrationMessage',
    'MigrationStep',
    'add_deferred_messages',
    'get_deferred_messages',
    'ConfigModel',
    'Profile',
    'DEFAULT_PROFILES_DIRNAME',
    'DEFAULT_ROOT',
    'DEFAULT_SHARED_FILENAME',
    'ProfilePaths',
    'CustomPush',
    'DiscordPush',
    'HotkeySettings',
    'InterfaceSettings',
    'NotifySettings',
    'ProfilesSettings',
    'PushData',
    'PushSettings',
    'SharedSettings',
    'TelemetrySettings',
    'ProfileStore',
    'ConfigIssue',
    'ConfigValidationError',
]
