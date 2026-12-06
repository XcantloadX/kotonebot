"""库运行时的全局参数：设备默认值与循环回调。

这些参数由宿主应用在启动时设置，不落盘、不参与配置迁移。用户可见的
配置档案见 :mod:`kotonebot.app.profile`。
"""

from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Callable

from kotonebot.primitives import Size

if TYPE_CHECKING:
    from kotonebot import Loop
    from kotonebot.client.scaler import AbstractScaler


@dataclass
class DeviceRetryConfig:
    """读操作重连重试配置。"""

    attempts: int = 3
    """读操作重连重试总次数（含首次执行）。"""
    interval: float = 1.0
    """每次重试前等待的秒数，固定间隔，不退避。"""

    def __post_init__(self) -> None:
        if self.attempts < 1:
            raise ValueError(f'DeviceRetryConfig.attempts must be >= 1, got {self.attempts}.')
        if self.interval < 0:
            raise ValueError(f'DeviceRetryConfig.interval must be >= 0, got {self.interval}.')


@dataclass
class DeviceDefaults:
    """Device 实例的默认构造参数。"""

    default_scaler_factory: 'Callable[[], AbstractScaler]'
    """Device 类默认使用缩放方法类的构造器。

    构造 Device 实例时，可以在构造方法中指定 scaler。若未指定，则使用此处的默认值。
    默认使用的 scaler 为 :class:`ProportionalScaler`，即等比例缩放。对于非等比例缩放，
    会直接抛出异常。
    """
    default_logic_resolution: Size | None
    """Device 默认逻辑分辨率。

    若为 None，则不进行缩放。
    """
    retry: DeviceRetryConfig = field(default_factory=DeviceRetryConfig)
    """读操作重连重试配置。"""


@dataclass
class LoopConfig:
    """Loop 的全局配置。"""

    loop_callbacks: 'list[Callable[[Loop], bool]]' = field(default_factory=list)
    """全局 Loop 回调函数。

    每次 Loop 循环一次时，都会调用此处的处理函数。
    可以在这里放置一些需要全局处理的内容，如网络错误等。
    """


@dataclass
class RuntimeConfig:
    """库运行时的全局参数集合。"""

    device: DeviceDefaults
    """设备默认构造参数。"""
    loop: LoopConfig
    """Loop 全局配置。"""


_global_config: ContextVar[RuntimeConfig | None] = ContextVar('kotonebot_runtime_config', default=None)


def runtime_config(*, auto_create: bool = True) -> RuntimeConfig:
    """获取全局运行时参数。

    :param auto_create: 未初始化时是否创建默认值。
    :returns: 全局运行时参数。
    :raises RuntimeError: ``auto_create`` 为 False 且尚未初始化时抛出。
    """
    c = _global_config.get()
    if c is None:
        if not auto_create:
            raise RuntimeError('Runtime config is not set.')
        from kotonebot.client.scaler import ProportionalScaler  # noqa: PLC0415

        c = RuntimeConfig(
            device=DeviceDefaults(
                default_scaler_factory=lambda: ProportionalScaler(),
                default_logic_resolution=None,
            ),
            loop=LoopConfig(),
        )
        _global_config.set(c)
    return c
