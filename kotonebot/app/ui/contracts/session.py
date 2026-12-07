"""一个 profile 的界面侧会话。

外壳按 tab 管理会话：打开 tab 时创建、关闭 tab 时销毁。应用负责在会话里装配
自己的设备工厂、任务目录、控制器与服务。
"""

from typing import Mapping, Protocol, runtime_checkable

from .run import RunControl


@runtime_checkable
class SessionProtocol(Protocol):
    """一个 profile 的会话。"""

    @property
    def profile_name(self) -> str:
        """会话对应的 profile 名称。"""
        ...

    def start(self) -> None:
        """初始化会话。可能耗时，外壳在后台线程调用。"""
        ...

    def shutdown(self) -> None:
        """释放会话持有的设备与线程。重复调用安全。"""
        ...

    def run_control(self) -> RunControl:
        """返回运行控制面。"""
        ...

    def controllers(self) -> Mapping[str, object]:
        """返回挂在 tab 内的应用控制器，键由应用与页面约定（如 ``settings``、``progress``）。

        :returns: 键到 Qt 对象（或任意可注册给 QML 的对象）的映射。
        """
        ...
