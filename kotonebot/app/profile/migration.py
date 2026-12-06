"""配置档案的迁移框架：步骤、链、上下文与延迟消息。

迁移步骤应当是幂等的：重复执行的结果必须一致。链在每次启动时全量跑一遍，
由各步骤自行用 ``version`` 字段判断是否需要执行。
"""

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from .paths import ProfilePaths

JsonObject = dict[str, Any]
"""迁移过程中的原始 JSON 对象。

历史版本的配置没有对应的模型定义，迁移步骤只能以原始结构读写，
故此处使用 ``dict[str, Any]``。这是本包唯一允许裸露 dict 的位置。
"""


@dataclass
class MigrationMessage:
    """迁移消息，向用户展示迁移过程中的说明。"""

    text: str
    """面向用户的说明文本。"""
    level: Literal['info', 'warning'] = 'info'
    """消息级别。"""
    old_version: str | None = None
    """迁移前的版本标识。"""
    new_version: str | None = None
    """迁移后的版本标识。"""


@dataclass
class MigrationContext:
    """迁移上下文，链中每个步骤共享。"""

    paths: ProfilePaths
    """配置目录布局。"""
    profiles: list[Path]
    """本次迁移开始时的全部档案文件。"""
    messages: list[MigrationMessage] = field(default_factory=list)
    """收集到的迁移消息。"""

    @property
    def root(self) -> Path:
        """配置根目录。"""
        return self.paths.root

    @property
    def shared(self) -> Path:
        """共享偏好文件路径。"""
        return self.paths.shared_file

    def read(self, path: Path) -> JsonObject:
        """读取原始 JSON。

        :param path: 文件路径。
        :returns: 解析后的原始对象。
        :raises json.JSONDecodeError: 内容不是合法 JSON 时抛出。
        """
        return json.loads(path.read_text(encoding='utf-8'))

    def write(self, path: Path, data: JsonObject) -> None:
        """写入原始 JSON。

        :param path: 文件路径。
        :param data: 待写入的原始对象。
        """
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


class MigrationStep(ABC):
    """迁移步骤基类。"""

    @abstractmethod
    def check_needed(self, ctx: MigrationContext) -> bool:
        """检查此步骤是否需要执行。

        :param ctx: 迁移上下文。
        :returns: 需要执行时返回 True。
        """

    @abstractmethod
    def apply(self, ctx: MigrationContext) -> None:
        """执行迁移，并把说明追加到 ``ctx.messages``。

        :param ctx: 迁移上下文。
        """


class MigrationChain:
    """按顺序执行的迁移链。"""

    def __init__(self, *, steps: list[MigrationStep]) -> None:
        """构造迁移链。

        :param steps: 迁移步骤，按执行顺序排列。
        """
        self._steps = list(steps)

    def run(self, paths: ProfilePaths) -> list[MigrationMessage]:
        """执行所有迁移步骤。

        :param paths: 配置目录布局。
        :returns: 迁移过程中产生的消息。
        """
        ctx = MigrationContext(paths=paths, profiles=paths.iter_profile_files())
        for step in self._steps:
            if step.check_needed(ctx):
                step.apply(ctx)
        return ctx.messages


_deferred_messages: list[MigrationMessage] = []


def add_deferred_messages(messages: list[MigrationMessage]) -> None:
    """暂存迁移消息，供界面在启动后统一展示。

    :param messages: 待展示的消息。
    """
    _deferred_messages.extend(messages)


def get_deferred_messages() -> list[MigrationMessage]:
    """取出并清空全部暂存的迁移消息。

    :returns: 尚未展示的消息。
    """
    global _deferred_messages
    result = list(_deferred_messages)
    _deferred_messages = []
    return result
