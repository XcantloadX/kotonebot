"""定时调度的两个宿主契约。

触发规则仍是 :mod:`kotonebot.app.schedule` 的纯函数；外壳只负责持有定时器、
判定到期、驱动执行与写回时间戳。条目读写的形状与存放位置由应用决定。
"""

from typing import Protocol, runtime_checkable

from kotonebot.app.schedule import ScheduleEntry


@runtime_checkable
class ScheduleStore(Protocol):
    """定时条目的读写面。"""

    def read(self) -> tuple[ScheduleEntry, ...]:
        """读取全部条目。文件缺失时返回空序列，不抛异常。"""
        ...

    def write(self, entries: tuple[ScheduleEntry, ...]) -> None:
        """覆盖写入全部条目。"""
        ...


@runtime_checkable
class ScheduleTarget(Protocol):
    """定时执行的落点。"""

    def is_busy(self, profile_name: str) -> bool:
        """该 profile 当前是否已被占用（运行中或由调度器占用）。"""
        ...

    def start(self, profile_name: str, entry_id: str) -> None:
        """启动该 profile 的批量运行。方法应在后台线程安全调用。"""
        ...
