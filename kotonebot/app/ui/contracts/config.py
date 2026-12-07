"""配置档案的界面侧访问面。

外壳不直接读写磁盘：所有落盘都经应用实现的适配器，从而保证"磁盘配置兼容"
这一不变式只由应用掌握。
"""

from typing import Any, Mapping, Protocol, runtime_checkable


@runtime_checkable
class ConfigAdapter(Protocol):
    """配置档案适配器。"""

    def list(self) -> list[str]:
        """列出全部 profile 名称。"""
        ...

    def read_raw(self, name: str) -> Mapping[str, Any]:
        """读取一个 profile 的原始 JSON。"""
        ...

    def create(self, name: str) -> None:
        """以默认值创建一个 profile。"""
        ...

    def remove(self, name: str) -> None:
        """删除一个 profile。"""
        ...

    def rename(self, old_name: str, new_name: str) -> None:
        """重命名一个 profile。"""
        ...

    def read_shared(self) -> object:
        """读取共享偏好模型（支持属性访问的对象）。"""
        ...

    def write_shared(self, shared: object) -> None:
        """写入共享偏好模型。"""
        ...
