"""基于 MaaFramework 控制器的设备实现。

本包把 Maa 的 ``AdbController`` / ``Win32Controller`` / ``MacOSController``
封装为 kotonebot 的设备协议实现，与其余实现一同由各 host 的
``create_device()`` 装配。
"""

from .adb import MaaAdbImpl
from .errors import (
    MaaDeviceNotFoundError,
    MaaJobFailedError,
    MaaLibraryLoadError,
    MaaLibraryNotFoundError,
)
from .macos import MaaMacOSImpl
from .presets import (
    ADB_EMULATOR_EXTRAS,
    WIN32_BACKGROUND,
    WIN32_FOREGROUND,
    AdbMasks,
    Win32Masks,
)
from .sync import MaaSyncController
from .win32 import MaaWin32Impl

from maa.define import (
    MaaAdbInputMethodEnum,
    MaaAdbScreencapMethodEnum,
    MaaMacOSInputMethodEnum,
    MaaMacOSScreencapMethodEnum,
    MaaWin32InputMethodEnum,
    MaaWin32ScreencapMethodEnum,
)

__all__ = [
    'MaaAdbImpl',
    'MaaWin32Impl',
    'MaaMacOSImpl',
    'MaaSyncController',
    'AdbMasks',
    'Win32Masks',
    'ADB_EMULATOR_EXTRAS',
    'WIN32_FOREGROUND',
    'WIN32_BACKGROUND',
    'MaaDeviceNotFoundError',
    'MaaJobFailedError',
    'MaaLibraryLoadError',
    'MaaLibraryNotFoundError',
    'MaaAdbInputMethodEnum',
    'MaaAdbScreencapMethodEnum',
    'MaaWin32InputMethodEnum',
    'MaaWin32ScreencapMethodEnum',
    'MaaMacOSInputMethodEnum',
    'MaaMacOSScreencapMethodEnum',
]
