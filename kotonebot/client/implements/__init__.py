from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .scrcpy import ScrcpyImpl, ScrcpyConfig, VirtualDisplayConfig, ScrcpySession
    from .maa import (
        MaaAdbImpl, MaaWin32Impl, MaaMacOSImpl,
        AdbMasks, Win32Masks,
        ADB_EMULATOR_EXTRAS, WIN32_FOREGROUND, WIN32_BACKGROUND,
        MaaAdbInputMethodEnum, MaaAdbScreencapMethodEnum,
        MaaWin32InputMethodEnum, MaaWin32ScreencapMethodEnum,
        MaaMacOSInputMethodEnum, MaaMacOSScreencapMethodEnum,
    )


def _require_maa():
    global MaaAdbImpl, MaaWin32Impl, MaaMacOSImpl
    global AdbMasks, Win32Masks
    global ADB_EMULATOR_EXTRAS, WIN32_FOREGROUND, WIN32_BACKGROUND
    global MaaAdbInputMethodEnum, MaaAdbScreencapMethodEnum
    global MaaWin32InputMethodEnum, MaaWin32ScreencapMethodEnum
    global MaaMacOSInputMethodEnum, MaaMacOSScreencapMethodEnum

    from .maa import (
        MaaAdbImpl, MaaWin32Impl, MaaMacOSImpl,
        AdbMasks, Win32Masks,
        ADB_EMULATOR_EXTRAS, WIN32_FOREGROUND, WIN32_BACKGROUND,
        MaaAdbInputMethodEnum, MaaAdbScreencapMethodEnum,
        MaaWin32InputMethodEnum, MaaWin32ScreencapMethodEnum,
        MaaMacOSInputMethodEnum, MaaMacOSScreencapMethodEnum,
    )

def _require_scrcpy():
    global ScrcpyImpl, ScrcpyConfig, VirtualDisplayConfig, ScrcpySession

    from .scrcpy import ScrcpyImpl, ScrcpyConfig, VirtualDisplayConfig, ScrcpySession

_IMPORT_NAMES = [
    (_require_maa, [
        'MaaAdbImpl', 'MaaWin32Impl', 'MaaMacOSImpl',
        'AdbMasks', 'Win32Masks',
        'ADB_EMULATOR_EXTRAS', 'WIN32_FOREGROUND', 'WIN32_BACKGROUND',
        'MaaAdbInputMethodEnum', 'MaaAdbScreencapMethodEnum',
        'MaaWin32InputMethodEnum', 'MaaWin32ScreencapMethodEnum',
        'MaaMacOSInputMethodEnum', 'MaaMacOSScreencapMethodEnum',
    ]),
    (_require_scrcpy, [
        'ScrcpyImpl', 'ScrcpyConfig', 'VirtualDisplayConfig', 'ScrcpySession',
    ]),
]


def __getattr__(name: str):
    for item in _IMPORT_NAMES:
        if name in item[1]:
            item[0]()
            break
    try:
        return globals()[name]
    except KeyError:
        raise AttributeError(name=name)

__all__ = [
    # maa
    'MaaAdbImpl', 'MaaWin32Impl', 'MaaMacOSImpl',
    'AdbMasks', 'Win32Masks',
    'ADB_EMULATOR_EXTRAS', 'WIN32_FOREGROUND', 'WIN32_BACKGROUND',
    'MaaAdbInputMethodEnum', 'MaaAdbScreencapMethodEnum',
    'MaaWin32InputMethodEnum', 'MaaWin32ScreencapMethodEnum',
    'MaaMacOSInputMethodEnum', 'MaaMacOSScreencapMethodEnum',
    # scrcpy
    'ScrcpyImpl', 'ScrcpyConfig', 'VirtualDisplayConfig', 'ScrcpySession',
]
