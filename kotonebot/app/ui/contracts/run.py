"""一次运行的界面侧控制面。

真正的执行编排在 :mod:`kotonebot.app.runner`；本模块只声明界面需要的那部分，
由应用把 ``TaskRunner`` 与 ``RunHandle`` 包一层实现。
"""

from typing import Protocol, runtime_checkable


@runtime_checkable
class RunControl(Protocol):
    """运行控制面。所有方法均应在界面线程调用。"""

    @property
    def is_running(self) -> bool:
        """是否有任务正在运行。"""
        ...

    @property
    def is_paused(self) -> bool:
        """是否处于暂停状态。"""
        ...

    @property
    def is_stopping(self) -> bool:
        """是否已请求停止、尚未结束。"""
        ...

    @property
    def current_task_name(self) -> str:
        """当前任务名，空闲时为空串。"""
        ...

    def start_all(self) -> None:
        """启动全部启用任务。"""
        ...

    def start_task(self, task_id: str) -> None:
        """单独启动一个任务。"""
        ...

    def stop(self) -> None:
        """请求停止。"""
        ...

    def pause(self) -> None:
        """请求暂停。"""
        ...

    def resume(self) -> None:
        """请求恢复。"""
        ...
