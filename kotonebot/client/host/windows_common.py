from abc import ABC
from typing import Literal
from typing_extensions import assert_never

from kotonebot import logging
from kotonebot.client.device import WindowsDevice
from kotonebot.util import require_windows
from .protocol import Device, MaaWin32HostConfig, WindowsHostConfig

logger = logging.getLogger(__name__)
WindowsRecipes = Literal['maa_win32']

# Windows 相关的配置类型联合
WindowsHostConfigs = WindowsHostConfig | MaaWin32HostConfig

class CommonWindowsCreateDeviceMixin(ABC):
    """
    通用 Windows 创建设备的 Mixin。
    该 Mixin 定义了创建 Windows 设备的通用接口。
    """
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        require_windows('CommonWindowsCreateDeviceMixin', self.__class__)
    
    def create_device(self, recipe: WindowsRecipes, config: WindowsHostConfigs) -> Device:
        """
        创建 Windows 设备。

        :param recipe: 连接方式配方名称。
        :param config: Windows 主机配置。截图与输入方式由配置中的掩码决定，
            未指定时使用 Maa 默认值。
        """
        require_windows('CommonWindowsCreateDeviceMixin.create_device', self.__class__)
        from kotonebot.client.implements import MaaWin32Impl, Win32Masks

        match recipe:
            case 'maa_win32':
                masks: Win32Masks | None = None
                if isinstance(config, MaaWin32HostConfig):
                    masks = Win32Masks(
                        screencap_method=None if config.screencap_method is None else int(config.screencap_method),
                        mouse_method=None if config.mouse_method is None else int(config.mouse_method),
                        keyboard_method=None if config.keyboard_method is None else int(config.keyboard_method),
                    )
                d = WindowsDevice()
                d.setup(components=[MaaWin32Impl(config.window_query, masks=masks)])
                return d
            case _:
                assert_never(recipe)
