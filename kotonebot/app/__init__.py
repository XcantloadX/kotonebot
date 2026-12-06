"""做一个自动化应用所需的骨架：任务声明、执行编排、进度上报、定时触发与配置档案。

与现有包的分工：

* ``backend/``、``client/``：设备、截图、输入、感知。
* ``core/``：实体抽象（Prefab / GameObject）。
* ``app/``：做一个自动化应用所需的骨架，任务执行入口为 runner。
* ``runtime/``：库运行时参数，不落盘；用户可见的配置档案在 ``app/profile/``。

本包保持零 Qt 依赖，定时触发由 app 侧驱动。
"""

from .task import TaskCatalog, TaskFuncProtocol, TaskSpec
from .progress import (
    DummyPhase,
    DummyTaskReporter,
    ErrorRef,
    MessageRef,
    Phase,
    PhaseRef,
    ProgressHub,
    TaskProgressEvent,
    TaskProgressSnapshot,
    TaskReporter,
)
from .schedule import (
    ProfileId,
    ScheduleEntry,
    ScheduleTrigger,
    compute_next_run,
    due_entries,
    format_trigger_desc,
    should_fire,
)
from .runner import (
    RunHandle,
    RunHooks,
    RunOutcome,
    RunRequest,
    TaskResult,
    TaskRunner,
)
from .profile import (
    ConfigIssue,
    ConfigModel,
    ConfigValidationError,
    MigrationChain,
    MigrationContext,
    MigrationMessage,
    MigrationStep,
    Profile,
    ProfileLoadError,
    ProfilePaths,
    ProfileStore,
    SharedSettings,
)

__all__ = [
    'TaskCatalog',
    'TaskFuncProtocol',
    'TaskSpec',
    'DummyPhase',
    'DummyTaskReporter',
    'ErrorRef',
    'MessageRef',
    'Phase',
    'PhaseRef',
    'ProgressHub',
    'TaskProgressEvent',
    'TaskProgressSnapshot',
    'TaskReporter',
    'ProfileId',
    'ScheduleEntry',
    'ScheduleTrigger',
    'compute_next_run',
    'due_entries',
    'format_trigger_desc',
    'should_fire',
    'RunHandle',
    'RunHooks',
    'RunOutcome',
    'RunRequest',
    'TaskResult',
    'TaskRunner',
    'ConfigIssue',
    'ConfigModel',
    'ConfigValidationError',
    'MigrationChain',
    'MigrationContext',
    'MigrationMessage',
    'MigrationStep',
    'Profile',
    'ProfileLoadError',
    'ProfilePaths',
    'ProfileStore',
    'SharedSettings',
]
