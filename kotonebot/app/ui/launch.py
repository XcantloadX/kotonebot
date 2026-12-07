"""单任务启动形态的分发。与 Qt 无关，便于直接单测。"""

import logging
from typing import Callable

from .contracts.run import RunControl
from .contracts.tasks import TaskLaunchPolicy, TaskItem, TaskViewSource

logger = logging.getLogger(__name__)

ConfirmRequest = Callable[[str, str, Callable[[], None]], None]
"""请求确认框：标题、正文、确认后的动作。"""

ConfigureRequest = Callable[[str, str, Callable[[], None]], None]
"""请求打开配置界面：任务 id、组件路径、提交后的动作。"""


class TaskLauncher:
    """按 :class:`TaskLaunchPolicy` 分发单任务启动。"""

    def __init__(
        self,
        source: TaskViewSource,
        run_control: RunControl,
        *,
        confirm: ConfirmRequest | None = None,
        configure: ConfigureRequest | None = None,
    ) -> None:
        """
        :param source: 任务数据来源。
        :param run_control: 运行控制面。
        :param confirm: 确认框请求入口。``confirm`` 形态缺失时报错。
        :param configure: 配置界面请求入口。``configure`` 形态缺失时报错。
        """
        self._source = source
        self._run_control = run_control
        self._confirm = confirm
        self._configure = configure

    def attach_configure_port(self, port: ConfigureRequest) -> None:
        """在分发器创建之后再接上配置界面入口。

        :param port: 配置界面请求入口。
        """
        self._configure = port

    def item(self, task_id: str) -> TaskItem:
        """按键取任务投影。

        :raises KeyError: 任务不存在时抛出。
        """
        for task in self._source.tasks():
            if task.id == task_id:
                return task
        raise KeyError(task_id)

    def launch(self, task_id: str) -> None:
        """按任务的启动形态分发。

        :param task_id: 任务标识。
        :raises ValueError: 形态所需的入口未提供时抛出。
        """
        item = self.item(task_id)
        policy = item.policy
        if policy.mode == 'direct':
            self._run_control.start_task(task_id)
            return
        if policy.mode == 'confirm':
            if self._confirm is None:
                raise ValueError('confirm 形态需要提供 confirm 入口。')
            self._confirm(
                policy.confirm_title_key or item.name,
                policy.confirm_content_key or item.description,
                lambda: self._run_control.start_task(task_id),
            )
            return
        if self._configure is None:
            raise ValueError('configure 形态需要提供 configure 入口。')
        self._configure(task_id, policy.configure_component or '', lambda: self.configured(task_id))

    def configured(self, task_id: str) -> None:
        """配置界面提交后启动任务。

        :param task_id: 任务标识。
        """
        self._run_control.start_task(task_id)

    def set_enabled(self, task_id: str, enabled: bool) -> None:
        """写入启用状态。

        :param task_id: 任务标识。
        :param enabled: 目标状态。
        :raises ValueError: 任务没有启用开关时抛出。
        """
        if not self.item(task_id).toggleable:
            raise ValueError(f"任务 '{task_id}' 没有启用开关。")
        self._source.set_enabled(task_id, enabled)

    def policy(self, task_id: str) -> TaskLaunchPolicy:
        """返回任务的启动形态。"""
        return self.item(task_id).policy
