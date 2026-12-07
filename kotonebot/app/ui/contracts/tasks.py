"""任务在 UI 层的投影，以及单任务启动形态。

执行语义（任务函数、启用判断的求值时机）仍在 :mod:`kotonebot.app.task`；
本模块只描述"界面上怎么显示、点下去以后走哪条路径"。
"""

from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable

LaunchMode = Literal['direct', 'confirm', 'configure']
"""单任务启动形态。

* ``direct``：点击即启动。
* ``confirm``：先弹确认框，确认后启动。
* ``configure``：先打开应用提供的配置界面，提交后启动。
"""


@dataclass(frozen=True)
class TaskLaunchPolicy:
    """单任务的启动形态描述。"""

    mode: LaunchMode = 'direct'
    """启动形态。"""
    confirm_title_key: str | None = None
    """``confirm`` 形态的确认框标题键。"""
    confirm_content_key: str | None = None
    """``confirm`` 形态的确认框正文键。"""
    configure_component: str | None = None
    """``configure`` 形态的配置界面 QML 文件绝对路径。"""

    def __post_init__(self) -> None:
        if self.mode == 'configure' and not self.configure_component:
            raise ValueError('configure 形态必须提供 configure_component。')
        if self.mode == 'confirm' and not (self.confirm_title_key and self.confirm_content_key):
            raise ValueError('confirm 形态必须提供 confirm_title_key 与 confirm_content_key。')


@dataclass(frozen=True)
class TaskItem:
    """一个任务在界面上的投影。"""

    id: str
    """任务 id，作为唯一索引键。"""
    name: str
    """展示名称。"""
    description: str = ''
    """展示描述。"""
    policy: TaskLaunchPolicy = TaskLaunchPolicy()
    """启动形态。"""
    enabled: bool | None = None
    """当前启用状态。为 None 表示该任务没有启用开关（如仅手动任务）。"""

    @property
    def toggleable(self) -> bool:
        """是否有启用开关。"""
        return self.enabled is not None


@runtime_checkable
class TaskViewSource(Protocol):
    """应用提供给任务页的数据来源。"""

    def tasks(self) -> tuple[TaskItem, ...]:
        """返回全部任务，顺序即展示顺序与批量执行顺序。"""
        ...

    def set_enabled(self, task_id: str, enabled: bool) -> None:
        """写入某个任务的启用状态。"""
        ...
