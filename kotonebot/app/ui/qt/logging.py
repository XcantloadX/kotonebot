"""日志路由：把工作线程的日志送到所属 tab 的日志页。"""

import contextvars
import logging
from collections import deque

from PySide6.QtCore import QObject, Property, Signal, Slot

bridge_var: contextvars.ContextVar['LogBridge | None'] = contextvars.ContextVar(
    'shell_log_bridge', default=None
)
"""当前线程绑定的日志桥。"""


class LogBridge(QObject):
    """一个 tab 的日志接收端。"""

    textWritten = Signal(str, str)
    bufferChanged = Signal()

    MAX_BUFFER_CHARS = 200_000
    """保留的最大字符数，超出后丢弃最早的一半。"""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._buffer = ''
        self._entries: deque[tuple[str, str]] = deque(maxlen=5000)

    @Property(str, notify=bufferChanged)
    def text(self) -> str:
        """累计日志文本。"""
        return self._buffer

    @Slot(result='QVariantList')
    def bufferedEntries(self) -> list[dict[str, str]]:
        """按行缓冲的全部日志条目（供日志页在创建后回填）。"""
        return [{'text': text, 'stream': stream} for text, stream in self._entries]

    def write_text(self, text: str, stream: str = 'normal') -> None:
        """追加一段文本。

        :param text: 文本。
        :param stream: 文本流名称，便于界面区分样式。
        """
        if not text:
            return
        self._entries.append((text, stream))
        self._buffer += text
        if len(self._buffer) > self.MAX_BUFFER_CHARS:
            self._buffer = self._buffer[len(self._buffer) // 2:]
        self.textWritten.emit(text, stream)
        self.bufferChanged.emit()


class LogRouter(logging.Handler):
    """把 logging 记录路由到当前线程绑定的 :class:`LogBridge`。

    线程没有显式绑定日志桥时（主线程、启动阶段），落到 ``default_bridge``，
    由外壳指向当前激活 tab 的日志桥，模拟重构前“全局日志桥”的行为。
    """

    def __init__(self, level: int = logging.INFO) -> None:
        super().__init__(level)
        self.default_bridge: 'LogBridge | None' = None
        """未绑定线程的兜底日志桥。"""
        self.setFormatter(
            logging.Formatter(
                '%(asctime)s [%(levelname)s] %(name)s: %(message)s',
                '%H:%M:%S',
            )
        )

    def emit(self, record: logging.LogRecord) -> None:
        bridge = bridge_var.get() or self.default_bridge
        if bridge is None:
            return
        try:
            bridge.write_text(self.format(record) + '\n', 'logging')
        except Exception:  # noqa: BLE001
            self.handleError(record)

    def bind(self, bridge: LogBridge) -> contextvars.Token:
        """把当前线程绑定到某个日志桥。

        :param bridge: 目标日志桥。
        :returns: 供 :meth:`unbind` 使用的令牌。
        """
        return bridge_var.set(bridge)

    def unbind(self, token: contextvars.Token) -> None:
        """解除当前线程的绑定。

        :param token: :meth:`bind` 返回的令牌。
        """
        bridge_var.reset(token)


class LogInstaller:
    """把 :class:`LogRouter` 装进 logging 与 Qt 消息系统。"""

    def __init__(self, router: LogRouter | None = None) -> None:
        self.router = router or LogRouter()

    def install(self, level: int = logging.INFO) -> None:
        """安装路由处理器（重复调用安全）。"""
        root = logging.getLogger()
        if self.router not in root.handlers:
            root.addHandler(self.router)
        if root.level > level:
            root.setLevel(level)

    def uninstall(self) -> None:
        """摘除路由处理器。"""
        logging.getLogger().removeHandler(self.router)
