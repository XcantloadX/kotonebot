"""Maa 控制器掩码预设。

各 host 按 recipe 选用此处预设，把「慢但兼容」「模拟器专有加速」这类意图
固化为具名常量，避免掩码数字散落在 host 与实现类中。
"""

from pydantic import BaseModel, Field

from maa.define import (
    MaaAdbInputMethodEnum,
    MaaAdbScreencapMethodEnum,
    MaaWin32InputMethodEnum,
    MaaWin32ScreencapMethodEnum,
)


class AdbMasks(BaseModel):
    """ADB 控制器的截图与输入掩码组合。

    字段为 ``None`` 表示该项不指定，由 Maa Toolkit 发现的取值决定。
    """

    screencap_methods: int | None = Field(default=None, description='截图方式位掩码，可按位或。')
    input_methods: int | None = Field(default=None, description='输入方式位掩码，可按位或。')


class Win32Masks(BaseModel):
    """Win32 控制器的截图与输入方式组合。

    字段为 ``None`` 表示该项不指定，由 Maa 默认值决定。
    """

    screencap_method: int | None = Field(default=None, description='截图方式位掩码，可按位或。')
    mouse_method: int | None = Field(default=None, description='鼠标输入方式，单选。')
    keyboard_method: int | None = Field(default=None, description='键盘输入方式，单选。')


ADB_EMULATOR_EXTRAS: AdbMasks = AdbMasks(
    screencap_methods=int(MaaAdbScreencapMethodEnum.EmulatorExtras),
    input_methods=int(MaaAdbInputMethodEnum.EmulatorExtras),
)
"""模拟器专有加速通道，相当于原先 MuMu 的 external_renderer_ipc。

仅限 Maa 支持的模拟器（MuMu 12、LDPlayer 9、Androws）。初始化失败直接抛错，
不退回慢速通道，以免静默降级掩盖配置问题。
"""

WIN32_FOREGROUND: Win32Masks = Win32Masks(
    screencap_method=int(MaaWin32ScreencapMethodEnum.GDI | MaaWin32ScreencapMethodEnum.DXGI_DesktopDup_Window),
    mouse_method=int(MaaWin32InputMethodEnum.Seize),
    keyboard_method=int(MaaWin32InputMethodEnum.Seize),
)
"""前台方案：窗口必须可见，输入会抢占鼠标键盘。"""

WIN32_BACKGROUND: Win32Masks = Win32Masks(
    screencap_method=int(MaaWin32ScreencapMethodEnum.FramePool | MaaWin32ScreencapMethodEnum.PrintWindow),
    mouse_method=int(MaaWin32InputMethodEnum.SendMessage),
    keyboard_method=int(MaaWin32InputMethodEnum.SendMessage),
)
"""后台方案：窗口可被遮挡，输入以窗口消息投递，不抢占鼠标键盘。"""
