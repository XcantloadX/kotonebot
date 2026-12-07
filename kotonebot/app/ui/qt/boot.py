"""启动流水线。

阶段动作可能在后台线程执行（完整性校验、图像索引、更新检查），因此状态一律
经信号对外，QML 只读属性。
"""

import logging
import threading

from PySide6.QtCore import QObject, Property, Signal

from ..contracts.manifest import BootStage
from ..contracts.text import TextResolver

logger = logging.getLogger(__name__)

STATE_IDLE = 'idle'
STATE_RUNNING = 'running'
STATE_READY = 'ready'
STATE_FAILED = 'failed'


class BootPipeline(QObject):
    """按声明顺序执行启动阶段。"""

    progressChanged = Signal(float)
    stageChanged = Signal(str)
    stateChanged = Signal(str)
    failed = Signal(str)

    def __init__(
        self, stages: tuple[BootStage, ...], texts: TextResolver, parent: QObject | None = None
    ) -> None:
        """
        :param stages: 阶段序列。
        :param texts: 文案解析器，用于解析阶段标题。
        :param parent: 父对象。
        """
        super().__init__(parent)
        self._stages = list(stages)
        self._texts = texts
        self._state = STATE_IDLE
        self._progress = 0.0
        self._stage_title = ''
        self._thread: threading.Thread | None = None
        self._stopped = False

    def _emit(self, signal, *args: object) -> bool:
        """安全发信号。

        阶段在后台线程执行，事件循环结束/对象销毁时底层 C++ 对象可能已经没了，
        此时直接 emit 会抛 ``RuntimeError: Signal source has been deleted``。

        :param signal: 要发出的信号。
        :param args: 信号参数。
        :returns: 是否发出成功。
        """
        try:
            from shiboken6 import isValid

            if not isValid(self):
                return False
        except Exception:  # noqa: BLE001
            pass
        try:
            signal.emit(*args)
        except RuntimeError:
            return False
        return True

    def stop(self) -> None:
        """请求停止后台启动线程（不会打断正在执行的阶段）。"""
        self._stopped = True

    @Property(str, notify=stateChanged)
    def state(self) -> str:
        """流水线状态：``idle``/``running``/``ready``/``failed``。"""
        return self._state

    @Property(float, notify=progressChanged)
    def progress(self) -> float:
        """完成比例，0 到 1。"""
        return self._progress

    @Property(str, notify=stageChanged)
    def stageTitle(self) -> str:
        """当前阶段标题。"""
        return self._stage_title

    @Property(bool, notify=stateChanged)
    def ready(self) -> bool:
        """是否已完成全部阶段。"""
        return self._state == STATE_READY

    def set_state(self, state: str) -> None:
        """切换状态并通知。"""
        if self._state == state:
            return
        self._state = state
        self._emit(self.stateChanged, state)

    def add(self, stage: BootStage) -> None:
        """追加一个启动阶段，必须在启动前调用。

        :param stage: 阶段定义。
        """
        if self._state != STATE_IDLE:
            raise RuntimeError('启动流水线已启动，不能再追加阶段。')
        self._stages.append(stage)

    def run_now(self) -> bool:
        """同步执行全部阶段。

        :returns: 全部阶段是否成功（必需阶段失败时为 False）。
        """
        if self._state == STATE_RUNNING:
            raise RuntimeError('启动流水线已在运行。')
        self.set_state(STATE_RUNNING)
        total = len(self._stages)
        for index, stage in enumerate(self._stages):
            if self._stopped:
                return False
            title = self._texts.resolve(stage.title_key) if stage.title_key else stage.key
            self._stage_title = title
            self._emit(self.stageChanged, title)
            try:
                stage.run()
            except Exception as exc:  # noqa: BLE001
                if stage.required:
                    logger.exception('必需启动阶段失败：%s', stage.key)
                    self._emit(self.failed, f'{stage.key}: {exc}')
                    self.set_state(STATE_FAILED)
                    return False
                logger.warning('可选启动阶段失败：%s', stage.key, exc_info=exc)
            if self._stopped:
                return False
            self._progress = (index + 1) / total if total else 0.0
            self._emit(self.progressChanged, self._progress)
        self.set_state(STATE_READY)
        return True

    def start(self) -> None:
        """在后台线程执行全部阶段。"""
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self.run_now, name='shell-boot', daemon=True)
        self._thread.start()

    def wait(self, timeout: float | None = None) -> bool:
        """等待后台执行结束。

        :param timeout: 等待秒数，None 表示一直等到结束。
        :returns: 是否已结束。
        """
        if self._thread is None:
            return True
        self._thread.join(timeout)
        return not self._thread.is_alive()
