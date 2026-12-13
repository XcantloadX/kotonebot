"""模态对话框。队列语义与回调都在 Python 侧，QML 只负责渲染。"""

import logging
from collections import deque
from dataclasses import dataclass, field
from typing import Callable

from PySide6.QtCore import QObject, Property, Signal, Slot

logger = logging.getLogger(__name__)

ButtonCallback = Callable[[str], None]


@dataclass
class ModalRequest:
    """一次弹窗请求。"""

    title: str
    content: str
    buttons: list[dict[str, str]] = field(default_factory=list)
    dismiss_value: str = ''
    callback: ButtonCallback | None = None
    text_format: str = 'plainText'
    width: int = 520
    close_policy: str = 'auto'


class ModalController(QObject):
    """串行弹窗。同一时刻只显示一个，其余排队。"""

    currentChanged = Signal()
    buttonChosen = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._queue: deque[ModalRequest] = deque()
        self._current: ModalRequest | None = None

    @Property(bool, notify=currentChanged)
    def visible(self) -> bool:
        """当前是否有弹窗。"""
        return self._current is not None

    @Property(str, notify=currentChanged)
    def title(self) -> str:
        """当前弹窗标题。"""
        return self._current.title if self._current else ''

    @Property(str, notify=currentChanged)
    def content(self) -> str:
        """当前弹窗正文。"""
        return self._current.content if self._current else ''

    @Property(list, notify=currentChanged)
    def buttons(self) -> list[dict[str, str]]:
        """当前弹窗按钮，元素含 ``text`` 与 ``value``。"""
        return self._current.buttons if self._current else []

    @Property(str, notify=currentChanged)
    def textFormat(self) -> str:
        """当前弹窗正文文本格式。"""
        return self._current.text_format if self._current else 'plainText'

    @Property(int, notify=currentChanged)
    def modalWidth(self) -> int:
        """当前弹窗建议宽度。"""
        return self._current.width if self._current else 520

    @Property(str, notify=currentChanged)
    def closePolicy(self) -> str:
        """当前弹窗关闭策略。"""
        return self._current.close_policy if self._current else 'auto'

    def show(
        self,
        title: str,
        content: str,
        buttons: list[dict[str, str]] | None = None,
        *,
        dismiss_value: str = '',
        callback: ButtonCallback | None = None,
        text_format: str = 'plainText',
        width: int = 520,
        close_policy: str = 'auto',
    ) -> None:
        """请求弹窗。

        :param title: 标题。
        :param content: 正文。
        :param buttons: 按钮，元素含 ``text`` 与 ``value``；None 表示只有一个"确定"。
        :param dismiss_value: 非按钮路径（Esc、点遮罩）关闭时回传的值。
        :param callback: 关闭后的回调，收到所选按钮的 ``value``。
        """
        request = ModalRequest(
            title=title,
            content=content,
            buttons=list(buttons or [{'text': 'OK', 'value': 'ok'}]),
            dismiss_value=dismiss_value,
            callback=callback,
            text_format=text_format,
            width=width,
            close_policy=close_policy,
        )
        if self._current is None:
            self._current = request
            self.currentChanged.emit()
        else:
            self._queue.append(request)

    @Slot(str)
    def respond(self, value: str) -> None:
        """以某个按钮的值关闭当前弹窗。

        :param value: 按钮值。
        """
        current = self._current
        if current is None:
            return
        self._advance()
        self._dispatch(current, value)

    @Slot()
    def dismiss(self) -> None:
        """非按钮路径关闭当前弹窗。"""
        current = self._current
        if current is None:
            return
        self._advance()
        self._dispatch(current, current.dismiss_value)

    def pending(self) -> int:
        """队列中尚未展示的弹窗数量。"""
        return len(self._queue)

    def _advance(self) -> None:
        self._current = self._queue.popleft() if self._queue else None
        self.currentChanged.emit()

    def _dispatch(self, request: ModalRequest, value: str) -> None:
        self.buttonChosen.emit(value)
        if request.callback is None:
            return
        try:
            request.callback(value)
        except Exception:
            logger.exception('模态回调抛出异常。')


class NoticeController(QObject):
    """轻提示。队列上限固定，超出时丢弃最旧一条。"""

    MAX_VISIBLE_ITEMS = 5

    itemsChanged = Signal()
    showNotification = Signal(str, str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._items: deque[tuple[str, str]] = deque(maxlen=self.MAX_VISIBLE_ITEMS)

    @Property(list, notify=itemsChanged)
    def items(self) -> list[str]:
        """当前保留的提示文本。"""
        return [text for _kind, text in self._items]

    @Slot(str)
    @Slot(str, str)
    def show(self, first: str, second: str = '') -> None:
        """追加一条提示。

        支持两种调用：``show(text)`` 与 ``show(kind, text)``，后者兼容既有应用
        习惯的（severity, message）参数顺序。

        :param first: 提示文本，或严重级别。
        :param second: 提示文本，给出时 ``first`` 视为级别。
        """
        kind = 'info'
        text = first
        if second:
            kind, text = first, second
        if not text:
            return
        self._items.append((kind, text))
        self.itemsChanged.emit()
        self.showNotification.emit(kind, text)

    @Slot()
    def clear(self) -> None:
        """清除全部提示。"""
        self._items.clear()
        self.itemsChanged.emit()
