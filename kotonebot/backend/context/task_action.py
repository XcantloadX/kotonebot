import logging
import warnings
from contextvars import ContextVar
from dataclasses import dataclass
from typing_extensions import deprecated
from typing import Callable, ParamSpec, TypeVar, overload, Literal, Protocol

from .context import ContextStackVars, ScreenshotMode
from ...errors import TaskAlreadyRegisteredError

P = ParamSpec('P')
R = TypeVar('R')
logger = logging.getLogger(__name__)


@dataclass
class Task:
    name: str
    id: str
    description: str
    func: Callable

    def __hash__(self) -> int:
        return hash(self.id)

@dataclass
class Action:
    name: str
    description: str
    func: Callable
    priority: int
    """
    动作优先级，数字越大优先级越高。
    """


class TaskFuncProtocol(Protocol[P, R]):
    @property
    def task(self) -> Task: ...
    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> R: ...


_task_ids: set[str] = set()
action_registry: dict[str, Action] = {}
_current_callstack_cv: ContextVar[list[Task|Action] | None] = ContextVar('_current_callstack', default=None)


def _get_callstack() -> list[Task|Action]:
    s = _current_callstack_cv.get()
    if s is None:
        s = []
        _current_callstack_cv.set(s)
    return s



def _placeholder():
    raise NotImplementedError('Placeholder function')

def task(
    name: str,
    task_id: str|None = None,
    description: str|None = None,
    *,
    pass_through: bool = False,
    screenshot_mode: ScreenshotMode = 'auto',
):
    """
    `task` 装饰器，用于标记一个函数为任务函数。

    :param name: 任务名称
    :param task_id: 任务 ID。如果为 None，则使用函数名称作为 ID。
    :param description: 任务描述。如果为 None，则使用函数的 docstring 作为描述。
    :param pass_through: 
        默认情况下， @task 装饰器会包裹任务函数，跟踪其执行情况。
        如果不想跟踪，则设置此参数为 False。
    """
    # 设置 ID
    # 获取 caller 信息
    def _task_decorator(func: Callable[P, R]) -> TaskFuncProtocol[P, R]:
        nonlocal description, task_id
        description = description or func.__doc__ or ''
        task_id = task_id or func.__name__
        if task_id in _task_ids:
            raise TaskAlreadyRegisteredError(task_id)
        _task_ids.add(task_id)
        task = Task(name, task_id, description, _placeholder)
        logger.debug(f'Task "{name}" registered.')
        if pass_through:
            return func
        else:
            class TaskWrapper:
                def __init__(self, task_def: Task) -> None:
                    self.task = task_def
                
                def __call__(self, *args: P.args, **kwargs: P.kwargs) -> R:
                    # 异常时也必须退栈，否则截图模式与调用栈会泄漏到后续任务。
                    _get_callstack().append(task)
                    ContextStackVars.push(screenshot_mode=screenshot_mode)
                    try:
                        return func(*args, **kwargs)
                    finally:
                        ContextStackVars.pop()
                        _get_callstack().pop()
            wrapper = TaskWrapper(task)
            task.func = wrapper
            return wrapper
    return _task_decorator

@overload
def action(func: Callable[P, R]) -> Callable[P, R]: ...

@deprecated('Use `action` with screenshot_mode=`manual` instead.')
@overload
def action(
    name: str,
    *,
    description: str|None = None,
    pass_through: bool = False,
    priority: int = 0,
    screenshot_mode: Literal['manual-inherit'],
) -> Callable[[Callable[P, R]], Callable[P, R]]: ...

@overload
def action(
    name: str,
    *,
    description: str|None = None,
    pass_through: bool = False,
    priority: int = 0,
    screenshot_mode: ScreenshotMode | None = None,
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """
    `action` 装饰器，用于标记一个函数为动作函数。

    :param name: 动作名称。如果为 None，则使用函数的名称作为名称。
    :param description: 动作描述。如果为 None，则使用函数的 docstring 作为描述。
    :param pass_through: 
        默认情况下， @action 装饰器会包裹动作函数，跟踪其执行情况。
        如果不想跟踪，则设置此参数为 False。
    :param priority: 动作优先级，数字越大优先级越高。
    :param screenshot_mode: 截图模式。
    """
    ...

def action(*args, **kwargs):
    def _register(func: Callable, name: str, description: str|None = None, priority: int = 0) -> Action:
        description = description or func.__doc__ or ''
        action = Action(name, description, func, priority)
        action_registry[name] = action
        logger.debug(f'Action "{name}" registered.')
        return action

    if len(args) == 1 and isinstance(args[0], Callable):
        func = args[0]
        action = _register(_placeholder, func.__name__, func.__doc__)
        def _wrapper(*args: P.args, **kwargs: P.kwargs):
            _get_callstack().append(action)
            vars = ContextStackVars.push()
            try:
                return func(*args, **kwargs)
            finally:
                ContextStackVars.pop()
                _get_callstack().pop()
        action.func = _wrapper
        return _wrapper
    else:
        name = args[0]
        description = kwargs.get('description', None)
        pass_through = kwargs.get('pass_through', False)
        priority = kwargs.get('priority', 0)
        screenshot_mode = kwargs.get('screenshot_mode', None)
        if screenshot_mode == 'manual-inherit':
            warnings.warn('`screenshot_mode=manual-inherit` is deprecated. Use `screenshot_mode=manual` instead.')
        def _action_decorator(func: Callable):
            nonlocal pass_through
            action = _register(_placeholder, name, description)
            pass_through = kwargs.get('pass_through', False)
            if pass_through:
                return func
            else:
                def _wrapper(*args: P.args, **kwargs: P.kwargs):
                    _get_callstack().append(action)
                    vars = ContextStackVars.push(screenshot_mode=screenshot_mode)
                    try:
                        return func(*args, **kwargs)
                    finally:
                        ContextStackVars.pop()
                        _get_callstack().pop()
                action.func = _wrapper
                return _wrapper
        return _action_decorator

