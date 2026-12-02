"""任务声明与任务目录。由 app 显式注册任务，装饰器只提供元信息。"""

from dataclasses import dataclass
from typing import Any, Callable, Protocol

from kotonebot.errors import TaskAlreadyRegisteredError, TaskNotFoundError


class TaskFuncProtocol(Protocol):
    """任务函数协议。"""

    def __call__(self) -> object:
        """执行任务。"""
        ...


@dataclass(frozen=True)
class TaskSpec:
    """任务的运行时描述。"""

    id: str
    """唯一标识。所有索引、查表、单跑均以此为准。"""
    name: str
    """展示名称。"""
    description: str
    """任务描述。"""
    func: TaskFuncProtocol
    """任务函数。"""
    enabled: Callable[[Any], bool] | None = None
    """启用判断。由 app 注入，库不感知配置结构。为 None 表示始终启用。"""
    manual: bool = False
    """仅可单独运行，不参与批量执行。对应 iaa 的 ``kind == 'manual'``。"""


class TaskCatalog:
    """按 id 索引的任务目录。"""

    def __init__(self) -> None:
        self.__tasks: dict[str, TaskSpec] = {}

    def register(self, spec: TaskSpec) -> None:
        """注册任务。

        :param spec: 任务描述。
        :raises TaskAlreadyRegisteredError: id 已注册时抛出，避免静默覆盖。
        """
        if spec.id in self.__tasks:
            raise TaskAlreadyRegisteredError(spec.id)
        self.__tasks[spec.id] = spec

    def get(self, task_id: str) -> TaskSpec:
        """按 id 取任务。

        :param task_id: 任务 id。
        :returns: 任务描述。
        :raises TaskNotFoundError: id 不存在时抛出。
        """
        try:
            return self.__tasks[task_id]
        except KeyError:
            raise TaskNotFoundError(task_id) from None

    def all(self) -> tuple[TaskSpec, ...]:
        """返回全部已注册任务，按注册顺序排列。"""
        return tuple(self.__tasks.values())

    def resolve(self, config: Any) -> tuple[TaskSpec, ...]:
        """返回当前配置下参与批量执行的任务，按注册顺序排列。

        :param config: app 侧配置对象，原样传给每个 ``enabled`` 判断。
        :returns: 过滤掉手动任务与未启用任务后的有序任务序列。
        """
        return tuple(
            spec for spec in self.__tasks.values()
            if not spec.manual and (spec.enabled is None or spec.enabled(config))
        )
