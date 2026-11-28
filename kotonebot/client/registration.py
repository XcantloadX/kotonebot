from dataclasses import dataclass
from typing import Literal

from ..errors import KotonebotError

AdbBasedImpl = Literal['maa_adb', 'scrcpy']
DeviceImpl = str | AdbBasedImpl | Literal['nemu_ipc', 'maa_win32']

# --- 核心类型定义 ---

class ImplRegistrationError(KotonebotError):
    """与 impl 注册相关的错误"""
    pass

@dataclass
class ImplConfig:
    """所有设备实现配置模型的名义上的基类，便于类型约束。"""
    pass
