"""Windows 专用窗口合成与无边框窗口辅助函数。

非 Windows 平台上本模块仍可导入：DWM 相关入口全部退化为无操作，供外壳在
Linux/macOS 分支上安全引用。
"""

import ctypes
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Property, Signal
from PySide6.QtQuick import QQuickWindow

from .geometry import RESIZE_EDGE_WIDTH, TITLE_BAR_HEIGHT, WINDOW_BUTTON_WIDTH

IS_WINDOWS = sys.platform == 'win32'
"""当前平台是否支持本模块的原生行为。"""

# ── DWM 背景特效 ──────────────────────────────────────────────────────────────

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_SYSTEMBACKDROP_TYPE = 38

# 1 = 无, 2 = MainWindow (Mica), 3 = TransientWindow (类 Acrylic), 4 = TabbedWindow
DWM_SYSTEMBACKDROP_MAINWINDOW = 2

WNDCA_ACCENT_POLICY = 19

ACCENT_DISABLED = 0
ACCENT_ENABLE_BLURBEHIND = 3
ACCENT_ENABLE_ACRYLICBLURBEHIND = 4


class AccentPolicy(ctypes.Structure):
    """``SetWindowCompositionAttribute`` 的强调策略结构。"""

    _fields_ = [
        ('AccentState', ctypes.c_uint),
        ('AccentFlags', ctypes.c_uint),
        ('GradientColor', ctypes.c_uint),
        ('AnimationId', ctypes.c_uint),
    ]


class WindowCompositionAttribData(ctypes.Structure):
    """``SetWindowCompositionAttribute`` 的属性结构。"""

    _fields_ = [
        ('Attrib', ctypes.c_uint),
        ('pvData', ctypes.c_void_p),
        ('cbData', ctypes.c_size_t),
    ]


def is_windows_11() -> bool:
    """当前是否 Windows 11（build ≥ 22000）。"""
    return IS_WINDOWS and sys.getwindowsversion().build >= 22000


def is_windows_10_1803() -> bool:
    """当前是否 Windows 10 1803 及以上（build ≥ 17134）。"""
    return IS_WINDOWS and sys.getwindowsversion().build >= 17134


def enable_mica(hwnd: int) -> int:
    """启用 Mica 背景。"""
    if not IS_WINDOWS:
        return -1
    dwmapi = ctypes.windll.dwmapi
    value = ctypes.c_int(DWM_SYSTEMBACKDROP_MAINWINDOW)
    return dwmapi.DwmSetWindowAttribute(
        ctypes.c_void_p(hwnd),
        ctypes.c_uint(DWMWA_SYSTEMBACKDROP_TYPE),
        ctypes.byref(value),
        ctypes.sizeof(value),
    )


def set_dwm_frame(hwnd: int, left: int, right: int, top: int, bottom: int) -> int:
    """设置 DWM 帧向客户区扩展的范围。"""
    if not IS_WINDOWS:
        return -1
    margins = WinMargins(left, right, top, bottom)
    return ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))


def enable_blur(hwnd: int) -> int:
    """启用高斯模糊背景。"""
    if not IS_WINDOWS:
        return -1
    user32 = ctypes.windll.user32
    set_window_composition = user32.SetWindowCompositionAttribute
    set_window_composition.argtypes = [ctypes.c_void_p, ctypes.POINTER(WindowCompositionAttribData)]
    set_window_composition.restype = ctypes.c_bool

    # 模糊/Acrylic 需要 DWM 帧覆盖整个客户区以提供透明背景
    set_dwm_frame(hwnd, -1, -1, -1, -1)
    accent = AccentPolicy(ACCENT_ENABLE_BLURBEHIND, 0, 0, 0)
    data = WindowCompositionAttribData(
        WNDCA_ACCENT_POLICY, ctypes.addressof(accent), ctypes.sizeof(accent)
    )
    return 0 if set_window_composition(ctypes.c_void_p(hwnd), ctypes.byref(data)) else -1


def enable_acrylic(hwnd: int) -> int:
    """启用 Acrylic 背景。"""
    if not IS_WINDOWS:
        return -1
    user32 = ctypes.windll.user32
    set_window_composition = user32.SetWindowCompositionAttribute
    set_window_composition.argtypes = [ctypes.c_void_p, ctypes.POINTER(WindowCompositionAttribData)]
    set_window_composition.restype = ctypes.c_bool

    # 模糊/Acrylic 需要 DWM 帧覆盖整个客户区以提供透明背景
    set_dwm_frame(hwnd, -1, -1, -1, -1)
    accent = AccentPolicy(ACCENT_ENABLE_ACRYLICBLURBEHIND, 0, 0, 0)
    data = WindowCompositionAttribData(
        WNDCA_ACCENT_POLICY, ctypes.addressof(accent), ctypes.sizeof(accent)
    )
    return 0 if set_window_composition(ctypes.c_void_p(hwnd), ctypes.byref(data)) else -1


def disable_blur(hwnd: int) -> int:
    """关闭模糊，恢复不透明客户区。"""
    if not IS_WINDOWS:
        return -1
    user32 = ctypes.windll.user32
    set_window_composition = user32.SetWindowCompositionAttribute
    set_window_composition.argtypes = [ctypes.c_void_p, ctypes.POINTER(WindowCompositionAttribData)]
    set_window_composition.restype = ctypes.c_bool

    accent = AccentPolicy(ACCENT_DISABLED, 0, 0, 0)
    data = WindowCompositionAttribData(
        WNDCA_ACCENT_POLICY, ctypes.addressof(accent), ctypes.sizeof(accent)
    )
    ret = 0 if set_window_composition(ctypes.c_void_p(hwnd), ctypes.byref(data)) else -1

    # solid 样式下将 DWM 帧收缩为仅保留底部 1px（维持窗口阴影），
    # 使客户区恢复不透明。这是 Windows 10 最大化/还原闪烁的根本修复：
    # setup_frameless_window 设置的 (-1,-1,-1,-1) 会令整个客户区成为透明
    # DWM 缓冲区，最大化/还原时 DWM 重建缓冲区的那一帧会透出背后窗口；
    # 缩回到 (0,0,0,1) 后客户区由 Qt 自行渲染，不再有透明空隙。
    set_dwm_frame(hwnd, 0, 0, 0, 1)
    return ret


def resolve_window_style(style: str) -> str:
    """把样式名解析为当前系统实际可用的样式。"""
    if style in ('mica', 'acrylic', 'blur', 'solid'):
        return style
    if is_windows_11():
        return 'mica'
    return 'solid'


def apply_window_style(hwnd: int, style: str) -> None:
    """按解析后的样式应用背景。"""
    resolved = resolve_window_style(style)
    if resolved == 'mica':
        enable_mica(hwnd)
    elif resolved == 'acrylic':
        enable_acrylic(hwnd)
    elif resolved == 'blur':
        enable_blur(hwnd)
    elif resolved == 'solid':
        disable_blur(hwnd)


def apply_dark_mode(hwnd: int, dark: bool) -> None:
    """切换 DWM 深色标题栏。"""
    if not IS_WINDOWS:
        return
    value = ctypes.c_int(1 if dark else 0)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(
        hwnd, ctypes.c_uint(DWMWA_USE_IMMERSIVE_DARK_MODE), ctypes.byref(value), ctypes.sizeof(value)
    )


# ── 无边框窗口 + 贴靠布局支持 ────────────────────────────────────────────────
#
# 思路：Qt.FramelessWindowHint 会移除 WS_CAPTION/WS_THICKFRAME；
# 我们通过 SetWindowLong 恢复这两个样式以保留拖拽边框和贴靠布局，
# 再调用 DwmExtendFrameIntoClientArea 恢复 DWM 阴影。
# WM_NCHITTEST 负责命中区域划分：
#   HTCAPTION（拖拽）、HTMAXBUTTON（贴靠布局弹出 + 系统最大化）、
#   HTCLIENT（最小化/关闭按钮，由 QML 处理点击）、以及八个调整大小的边缘。

WM_NCHITTEST = 0x0084
WM_NCCALCSIZE = 0x0083
WM_NCLBUTTONDOWN = 0x00A1
WM_NCLBUTTONUP = 0x00A2
WM_NCMOUSEMOVE = 0x00A0
WM_NCMOUSELEAVE = 0x02A2
WM_SYSCOMMAND = 0x0112

SC_RESTORE = 0xF120
SC_MAXIMIZE = 0xF030

# WM_NCHITTEST 返回值
HTCLIENT = 1
HTCAPTION = 2
HTMINBUTTON = 8
HTMAXBUTTON = 9
HTLEFT = 10
HTRIGHT = 11
HTTOP = 12
HTTOPLEFT = 13
HTTOPRIGHT = 14
HTBOTTOM = 15
HTBOTTOMLEFT = 16
HTBOTTOMRIGHT = 17
HTCLOSE = 20

# SetWindowLong / 窗口样式常量
GWL_STYLE = -16
WS_CAPTION = 0x00C00000  # DWM 最小化/最大化动画所需
WS_THICKFRAME = 0x00040000
WS_MAXIMIZEBOX = 0x00010000
WS_MINIMIZEBOX = 0x00020000
WS_SYSMENU = 0x00080000

SM_CYSIZEFRAME = 33
SM_CXPADDEDBORDER = 92
SWP_NOMOVE = 0x0001
SWP_NOSIZE = 0x0002
SWP_NOZORDER = 0x0004
SWP_FRAMECHANGED = 0x0020

WM_GETMINMAXINFO = 0x0024


class WinPoint(ctypes.Structure):
    """Win32 ``POINT``。"""

    _fields_ = [('x', ctypes.c_long), ('y', ctypes.c_long)]


class NativeMessage(ctypes.Structure):
    """Win32 ``MSG``。"""

    _fields_ = [
        ('hWnd', ctypes.c_void_p),
        ('message', ctypes.c_uint),
        ('wParam', ctypes.c_size_t),
        ('lParam', ctypes.c_ssize_t),
        ('time', ctypes.c_ulong),
        ('pt', WinPoint),
    ]


class WinRect(ctypes.Structure):
    """Win32 ``RECT``。"""

    _fields_ = [
        ('left', ctypes.c_long),
        ('top', ctypes.c_long),
        ('right', ctypes.c_long),
        ('bottom', ctypes.c_long),
    ]


class NcCalcSizeParams(ctypes.Structure):
    """Win32 ``NCCALCSIZE_PARAMS``。"""

    _fields_ = [('rgrc', WinRect * 3), ('lppos', ctypes.c_void_p)]


class WinMargins(ctypes.Structure):
    """Win32 ``MARGINS``。"""

    _fields_ = [
        ('cxLeftWidth', ctypes.c_int),
        ('cxRightWidth', ctypes.c_int),
        ('cyTopHeight', ctypes.c_int),
        ('cyBottomHeight', ctypes.c_int),
    ]


class MinMaxInfo(ctypes.Structure):
    """Win32 ``MINMAXINFO``。"""

    _fields_ = [
        ('ptReserved', WinPoint),
        ('ptMaxSize', WinPoint),
        ('ptMaxPosition', WinPoint),
        ('ptMinTrackSize', WinPoint),
        ('ptMaxTrackSize', WinPoint),
    ]


class TabBarHitTestBridge(QObject):
    """QML 通过此对象将 tab 区域右边界（逻辑像素）实时同步给 Win32 hit-test。"""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._tab_interactive_end: int = 0

    @Property(int)
    def tabInteractiveEnd(self) -> int:
        return self._tab_interactive_end

    @tabInteractiveEnd.setter
    def tabInteractiveEnd(self, value: int) -> None:
        self._tab_interactive_end = value


class MaxHoverBridge(QObject):
    """将最大化按钮的 WM_NCMOUSEMOVE/WM_NCMOUSELEAVE 转发给 QML。"""

    hoveredChanged = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self._hovered = False

    def set_hovered(self, value: bool) -> None:
        if self._hovered != value:
            self._hovered = value
            self.hoveredChanged.emit(value)


class WindowEventFilter(QAbstractNativeEventFilter):
    """为无边框 Qt 窗口处理 WM_NCHITTEST，使得：

    * 四边调整大小手柄正常工作。
    * 最大化按钮返回 HTMAXBUTTON，Windows 11 可显示贴靠布局弹出窗口，
      并由系统驱动最大化/还原。
    * 标题栏拖拽区返回 HTCAPTION，支持原生拖动及双击切换最大化。
    * 最小化和关闭按钮区返回 HTCLIENT，由 QML 处理悬停高亮和点击。
    * HTMAXBUTTON 上的 WM_NCMOUSEMOVE/WM_NCMOUSELEAVE 转发给
      maxHoverBridge，供 QML 渲染悬停高亮。
    """

    def __init__(
        self,
        window: QQuickWindow,
        max_hover_bridge: MaxHoverBridge,
        tab_bar_bridge: TabBarHitTestBridge,
    ) -> None:
        super().__init__()
        self._hwnd = int(window.winId())
        self.max_hover_bridge = max_hover_bridge
        self._tab_bar_bridge = tab_bar_bridge
        self._max_down_zoomed: bool | None = None

    def nativeEventFilter(self, eventType: bytes, message: int) -> tuple[bool, int]:
        if eventType != b'windows_generic_MSG' or not IS_WINDOWS:
            return False, 0
        msg = ctypes.cast(int(message), ctypes.POINTER(NativeMessage)).contents
        if msg.hWnd != self._hwnd:
            return False, 0
        if msg.message == WM_NCCALCSIZE and msg.wParam:
            # 将 NCA 折叠为零以隐藏原生标题栏，同时保留 WS_CAPTION（DWM 动画需要）。
            # 最大化时系统会将窗口矩形向四周各扩展一个调整大小边框的宽度使边框超出屏幕，
            # 因此缩减建议客户区矩形的顶边，使内容从屏幕顶部开始而不是被遮挡。
            if ctypes.windll.user32.IsZoomed(msg.hWnd):
                params = ctypes.cast(msg.lParam, ctypes.POINTER(NcCalcSizeParams)).contents
                border = ctypes.windll.user32.GetSystemMetrics(SM_CYSIZEFRAME)
                padded = ctypes.windll.user32.GetSystemMetrics(SM_CXPADDEDBORDER)
                params.rgrc[0].top += border + padded
            return True, 0
        if msg.message == WM_NCHITTEST:
            return self.hit_test(msg)
        if msg.message == WM_NCMOUSEMOVE:
            self.max_hover_bridge.set_hovered(msg.wParam == HTMAXBUTTON)
            return False, 0
        if msg.message == WM_NCMOUSELEAVE:
            self.max_hover_bridge.set_hovered(False)
            return False, 0
        # ── 最大化按钮点击处理 ──────────────────────────────────────────
        # NC 区域已被 WM_NCCALCSIZE 压缩为零，若让 DefWindowProc 收到
        # WM_NCLBUTTONDOWN(HTMAXBUTTON)，它会在错误位置绘制经典按下态
        # artifact 并进入追踪循环，导致视觉错乱且最大化不触发。
        # 拦截 DOWN 阻止上述行为，在 UP 手动触发最大化/还原。
        if msg.message == WM_NCLBUTTONDOWN and msg.wParam == HTMAXBUTTON:
            self._max_down_zoomed = ctypes.windll.user32.IsZoomed(msg.hWnd)
            return True, 0  # 阻止 DefWindowProc 绘制经典按下态 artifact
        if msg.message == WM_NCLBUTTONUP and msg.wParam == HTMAXBUTTON:
            was_zoomed = self._max_down_zoomed
            self._max_down_zoomed = None
            if was_zoomed is not None and ctypes.windll.user32.IsZoomed(msg.hWnd) == was_zoomed:
                cmd = SC_RESTORE if was_zoomed else SC_MAXIMIZE
                ctypes.windll.user32.SendMessageW(msg.hWnd, WM_SYSCOMMAND, cmd, 0)
                return True, 0
            return False, 0
        return False, 0

    def hit_test(self, msg: NativeMessage) -> tuple[bool, int]:
        """按窗口本地坐标划分命中区域。"""
        # lParam 以两个有符号 16 位值存储屏幕坐标
        sx = ctypes.c_short(msg.lParam & 0xFFFF).value
        sy = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value

        wr = WinRect()
        ctypes.windll.user32.GetWindowRect(msg.hWnd, ctypes.byref(wr))

        # 转换为窗口本地物理像素坐标
        wx = sx - wr.left
        wy = sy - wr.top
        ww = wr.right - wr.left
        wh = wr.bottom - wr.top

        # 根据窗口 DPI 将逻辑尺寸换算为物理像素
        dpi = ctypes.windll.user32.GetDpiForWindow(msg.hWnd)
        scale = dpi / 96.0
        tb_h = round(TITLE_BAR_HEIGHT * scale)
        border = round(RESIZE_EDGE_WIDTH * scale)
        is_max = bool(ctypes.windll.user32.IsZoomed(msg.hWnd))

        # ── 调整大小边框（最大化时禁用）────────────────────────────────────
        if not is_max:
            top_e = wy < border
            bottom_e = wy >= wh - border
            left_e = wx < border
            right_e = wx >= ww - border
            if top_e and left_e:
                return True, HTTOPLEFT
            if top_e and right_e:
                return True, HTTOPRIGHT
            if bottom_e and left_e:
                return True, HTBOTTOMLEFT
            if bottom_e and right_e:
                return True, HTBOTTOMRIGHT
            if top_e:
                return True, HTTOP
            if bottom_e:
                return True, HTBOTTOM
            if left_e:
                return True, HTLEFT
            if right_e:
                return True, HTRIGHT

        # ── TitleBar 区域 ────────────────────────────────────────────────────
        # Chrome 风格：从右向左声明固定按钮区（HTCLIENT），其余空白为拖拽区（HTCAPTION），
        # tab 按钮区由 QML 实时更新 tabInteractiveEnd 以确保 HTCLIENT。
        if wy < tb_h:
            # 右侧固定窗口控件：close(46) | max(46) | min(46)
            # + 和 ⚙ 按钮紧跟最后一个 tab，已包含在 tabInteractiveEnd 内
            btn_w = round(WINDOW_BUTTON_WIDTH * scale)
            if wx >= ww - btn_w:
                return False, 0  # close → HTCLIENT，由 QML 处理
            if wx >= ww - btn_w * 2:
                return True, HTMAXBUTTON  # max → 系统处理贴靠布局 + 切换
            if wx >= ww - btn_w * 3:
                return False, 0  # min → HTCLIENT，由 QML 处理

            # tab + + + ⚙ 交互区（左侧，宽度由 QML 通过 tabBarBridge 实时同步）
            tab_end = round(self._tab_bar_bridge.tabInteractiveEnd * scale)
            if wx < tab_end:
                return False, 0  # tab/+/⚙ → HTCLIENT，由 QML 处理

            return True, HTCAPTION  # 空白区域 → 拖拽 / 双击最大化

        return False, 0


def setup_frameless_window(hwnd: int) -> None:
    """恢复无边框窗口的原生样式与阴影。

    Qt 通过 FramelessWindowHint 移除 WS_THICKFRAME/WS_MAXIMIZEBOX 后：
      1. 恢复这些样式以支持调整大小手柄和贴靠布局。
      2. 调用 DwmExtendFrameIntoClientArea 恢复 DWM 阴影
         （FramelessWindowHint/WS_POPUP 默认会禁用阴影）。
      3. 触发 SWP_FRAMECHANGED 使系统重新计算非客户区。
    """
    if not IS_WINDOWS:
        return
    user32 = ctypes.windll.user32
    style = user32.GetWindowLongW(hwnd, GWL_STYLE)
    style |= WS_CAPTION | WS_THICKFRAME | WS_MAXIMIZEBOX | WS_MINIMIZEBOX | WS_SYSMENU
    user32.SetWindowLongW(hwnd, GWL_STYLE, style)

    # 将 DWM 帧扩展到整个客户区，以恢复阴影并允许 Mica/Acrylic 覆盖整个窗口
    margins = WinMargins(-1, -1, -1, -1)
    ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))

    user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED)
