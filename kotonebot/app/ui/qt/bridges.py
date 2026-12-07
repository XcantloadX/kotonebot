"""设计常量与窗口外观的 QML 桥。"""

from PySide6.QtCore import QObject, Property, Signal

from ..platform import geometry, window


class GeometryBridge(QObject):
    """把 :mod:`kotonebot.app.ui.platform.geometry` 暴露给 QML。"""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)

    @Property(int, constant=True)
    def titleBarStripHeight(self) -> int:
        return geometry.TITLE_BAR_STRIP_HEIGHT

    @Property(int, constant=True)
    def titleBarRowHeight(self) -> int:
        return geometry.TITLE_BAR_ROW_HEIGHT

    @Property(int, constant=True)
    def titleBarHeight(self) -> int:
        return geometry.TITLE_BAR_HEIGHT

    @Property(int, constant=True)
    def windowButtonWidth(self) -> int:
        return geometry.WINDOW_BUTTON_WIDTH

    @Property(int, constant=True)
    def resizeEdgeWidth(self) -> int:
        return geometry.RESIZE_EDGE_WIDTH


class WindowBridge(QObject):
    """窗口合成样式与 DWM 状态的 QML 桥。"""

    darkChanged = Signal(bool)

    def __init__(self, style: str, dark: bool, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._style = style
        self._dark = dark

    def set_dark(self, dark: bool) -> None:
        """更新深色状态并通知 QML。

        :param dark: 是否深色。
        """
        if self._dark == dark:
            return
        self._dark = dark
        self.darkChanged.emit(dark)

    @Property(bool, constant=True)
    def supported(self) -> bool:
        """当前平台是否支持原生窗口合成。"""
        return window.IS_WINDOWS

    @Property(str, constant=True)
    def resolvedStyle(self) -> str:
        """系统实际使用的背景样式。"""
        return window.resolve_window_style(self._style)

    @Property(bool, notify=darkChanged)
    def dark(self) -> bool:
        return self._dark

    def apply(self, hwnd: int) -> None:
        """应用背景样式与深色标题栏。

        :param hwnd: 窗口句柄。
        """
        window.apply_window_style(hwnd, self._style)
        window.apply_dark_mode(hwnd, self._dark)
