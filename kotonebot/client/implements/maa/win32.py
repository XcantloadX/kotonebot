"""基于 Maa Win32Controller 的 Windows 设备实现。"""

import logging
from enum import IntEnum
from typing import Literal

from cv2.typing import MatLike
from typing_extensions import override

from maa.controller import Win32Controller

from ...protocol import (
    KeyboardDriver,
    Lifecycle,
    MouseButton,
    MouseDriver,
    Screenshotable,
    SimpleInputDriver,
    Touchable,
)
from ....interop.window import WindowQuery
from ....util import windows_only
from ._library import ensure_maa_library
from ._selection import capture_maa_logs, report_win32_selection
from .errors import MaaJobFailedError
from .presets import Win32Masks
from .resolve import resolve_window_id
from .sync import MaaSyncController

logger = logging.getLogger(__name__)

_DEFAULT_SWIPE_DURATION_MS = 500
"""swipe 未指定时长时使用的默认持续时间，单位毫秒。"""


class Win32VirtualKey(IntEnum):
    """常用 Win32 虚拟键码。"""

    BACK = 0x08
    TAB = 0x09
    ENTER = 0x0D
    ESCAPE = 0x1B
    SPACE = 0x20
    END = 0x23
    HOME = 0x24
    LEFT = 0x25
    UP = 0x26
    RIGHT = 0x27
    DOWN = 0x28
    DELETE = 0x2E


def _resolve_win32_key(key: str) -> int:
    """将按键名称解析为 Win32 虚拟键码。

    :param key: 按键名称（不区分大小写），或单个 ASCII 字符，或纯数字键码字符串。
    :returns: Win32 虚拟键码。
    :raises ValueError: 按键名称为空或不受支持时抛出。
    """
    text = key.strip()
    if not text:
        raise ValueError('Key name must not be empty.')
    if text.isdigit():
        return int(text)
    if len(text) == 1:
        code = ord(text.upper())
        if 0x30 <= code <= 0x5A:
            return code
        raise ValueError(f'Unsupported single-character key: {key!r}. Supported: 0-9/A-Z.')
    try:
        return int(Win32VirtualKey[text.upper()])
    except KeyError as e:
        valid = ', '.join(sorted(Win32VirtualKey.__members__))
        raise ValueError(f'Unsupported Win32 key name: {key!r}. Supported names: {valid}.') from e


def _contact_for_button(button: MouseButton | None) -> int:
    """将鼠标按键映射为 Maa Win32 触点编号。

    Maa Win32 控制器约定：0 为左键，1 为右键，2 为中键。

    :param button: 鼠标按键，为 ``None`` 时视为左键。
    :returns: 触点编号。
    :raises ValueError: 按键取值非法时抛出。
    """
    if button is None or button == 'left':
        return 0
    if button == 'right':
        return 1
    if button == 'middle':
        return 2
    raise ValueError(f'Unsupported mouse button: {button!r}. Supported: left/right/middle.')


@windows_only('"MaaWin32Impl" implementation')
class MaaWin32Impl(
    Screenshotable,
    Touchable,
    SimpleInputDriver,
    MouseDriver,
    KeyboardDriver,
    Lifecycle,
):
    """基于 Maa Win32Controller 的 Windows 实现。

    鼠标按下/抬起按 Maa 约定映射为触点操作（左 0 / 右 1 / 中 2）；
    ``button_down`` 之前必须先调用 ``move`` 确定光标位置。

    :param window_query: 目标窗口查询条件。
    :param masks: 截图与输入方式组合。为 ``None`` 时使用 Maa 默认值。
    """

    def __init__(self, window_query: WindowQuery, *, masks: Win32Masks | None = None) -> None:
        self._window_query: WindowQuery = window_query
        self._masks: Win32Masks | None = masks
        self._sync: MaaSyncController | None = None
        self._hwnd: int = 0
        self._active: bool = False
        """生命周期是否已启动。启动后才会按需连接窗口。"""
        self._cursor: tuple[int, int] | None = None
        """最近一次移动记录的光标位置，未移动过时为 ``None``。"""
        self._pressed_contact: int | None = None
        """当前按下的触点编号，未按下时为 ``None``。"""

    @property
    def hwnd(self) -> int:
        """目标窗口句柄，尚未连接时为 0。"""
        return self._hwnd

    def _require_sync(self) -> MaaSyncController:
        """返回已连接的同步控制器，尚未连接时先建立连接。

        :returns: 同步控制器。
        :raises MaaJobFailedError: 生命周期尚未启动，或窗口解析/连接失败时抛出。
        """
        if not self._active:
            raise MaaJobFailedError('lifecycle_not_started', f'hwnd={self._hwnd}')
        if self._sync is None:
            self._connect()
        sync = self._sync
        assert sync is not None
        return sync

    def _connect(self) -> None:
        """解析目标窗口并建立 Maa 连接。

        已连接时为空操作。

        :raises MaaJobFailedError: 控制器构造或连接失败时抛出。
        """
        if self._sync is not None:
            return
        hwnd = resolve_window_id(self._window_query)
        ensure_maa_library()
        kwargs: dict[str, int] = {}
        if self._masks is not None:
            if self._masks.screencap_method is not None:
                kwargs['screencap_method'] = self._masks.screencap_method
            if self._masks.mouse_method is not None:
                kwargs['mouse_method'] = self._masks.mouse_method
            if self._masks.keyboard_method is not None:
                kwargs['keyboard_method'] = self._masks.keyboard_method
        logger.debug('Creating Maa Win32Controller: hwnd=%d masks_provided=%s.', hwnd, self._masks is not None)
        try:
            controller = Win32Controller(hwnd, **kwargs)
        except RuntimeError as e:
            raise MaaJobFailedError('create_win32_controller', f'hwnd={hwnd}') from e
        # 关闭 Maa 侧截图缩放，坐标换算只保留 scaler.py 一处，避免双重 resize。
        if not controller.set_screenshot_use_raw_size(True):
            raise MaaJobFailedError('set_screenshot_use_raw_size', f'hwnd={hwnd}')
        sync = MaaSyncController(controller, address=f'hwnd={hwnd}')
        with capture_maa_logs() as capture:
            sync.connect()
        report_win32_selection(
            capture.text(),
            hwnd=hwnd,
            mouse_method=None if self._masks is None else self._masks.mouse_method,
            keyboard_method=None if self._masks is None else self._masks.keyboard_method,
        )
        self._hwnd = hwnd
        self._sync = sync

    @override
    def start(self) -> None:
        """标记生命周期已启动，不解析窗口。
        幂等：已启动时直接返回。
        """
        self._active = True

    @override
    def stop(self) -> None:
        """将控制器置为非活跃状态并断开连接。

        释放后可再次 :meth:`start` 重建连接，设备层的重连重试依赖此语义。
        未启动时为空操作。
        """
        self._active = False
        if self._sync is None:
            return
        self._sync.inactive()
        self._sync = None
        self._cursor = None
        self._pressed_contact = None

    @property
    @override
    def screen_size(self) -> tuple[int, int]:
        """实时截图的宽高，格式为 ``(width, height)``。

        每次调用都重新截图查询，Maa 未提供独立的尺寸查询接口。

        :returns: 截图的宽高。
        :raises ValueError: 截图为空或尺寸非法时抛出。
        """
        frame = self._require_sync().screencap()
        height, width = int(frame.shape[0]), int(frame.shape[1])
        if width <= 0 or height <= 0:
            raise ValueError(f'Invalid Maa frame size: width={width} height={height}.')
        logger.debug('Maa Win32 frame size: width=%d height=%d.', width, height)
        return (width, height)

    @override
    def detect_orientation(self) -> Literal['portrait', 'landscape'] | None:
        """按实时截图宽高比判断方向。

        :returns: 宽大于高时为 ``'landscape'``，否则为 ``'portrait'``。
        """
        width, height = self.screen_size
        if width > height:
            return 'landscape'
        return 'portrait'

    @override
    def screenshot(self) -> MatLike:
        """截取目标窗口。

        :returns: BGR 格式的截图数据。
        """
        return self._require_sync().screencap()

    def _require_cursor(self) -> tuple[int, int]:
        """返回已记录的光标位置。

        :returns: 光标位置。
        :raises ValueError: 尚未调用过 ``move`` 时抛出。
        """
        if self._cursor is None:
            raise ValueError(
                'MaaWin32Impl.button_down requires move(x, y) to be called first '
                'to set the cursor position.'
            )
        return self._cursor

    @override
    def move(self, x: int, y: int) -> None:
        """将鼠标移动到窗口坐标 (x, y)。

        按下状态下调用时按拖拽语义转发，保持当前按下的触点编号。

        :param x: 横坐标。
        :param y: 纵坐标。
        """
        contact = self._pressed_contact if self._pressed_contact is not None else 0
        self._require_sync().touch_move(x, y, contact)
        self._cursor = (x, y)

    @override
    def button_down(self, button: MouseButton | None = None) -> None:
        """在当前光标位置按下指定按键。

        :param button: 鼠标按键，默认为左键。
        """
        contact = _contact_for_button(button)
        x, y = self._require_cursor()
        self._require_sync().touch_down(x, y, contact)
        self._pressed_contact = contact

    @override
    def button_up(self, button: MouseButton | None = None) -> None:
        """在当前光标位置抬起指定按键。

        :param button: 鼠标按键，默认为左键。
        """
        contact = _contact_for_button(button)
        self._require_sync().touch_up(contact)
        if self._pressed_contact == contact:
            self._pressed_contact = None

    @override
    def scroll(self, dx: int = 0, dy: int = 0) -> None:
        """在当前光标位置滚动。

        :param dx: 水平滚动量。
        :param dy: 垂直滚动量。
        """
        self._require_sync().scroll(dx, dy)

    @override
    def click(self, x: int, y: int) -> None:
        """在窗口坐标 (x, y) 处执行左键单击。

        :param x: 横坐标。
        :param y: 纵坐标。
        """
        self._require_sync().click(x, y)
        self._cursor = (x, y)

    @override
    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration: float | None = None) -> None:
        """从窗口坐标 (x1, y1) 拖拽到 (x2, y2)。

        :param x1: 起点横坐标。
        :param y1: 起点纵坐标。
        :param x2: 终点横坐标。
        :param y2: 终点纵坐标。
        :param duration: 拖拽时长，单位秒；为 ``None`` 时使用默认时长。
        """
        duration_ms = _DEFAULT_SWIPE_DURATION_MS if duration is None else int(duration * 1000)
        self._require_sync().swipe(x1, y1, x2, y2, duration_ms)
        self._cursor = (x2, y2)

    @override
    def key_down(self, key: str) -> None:
        """按下指定按键。

        :param key: 按键名称，见 :class:`Win32VirtualKey`。
        """
        self._require_sync().key_down(_resolve_win32_key(key))

    @override
    def key_up(self, key: str) -> None:
        """抬起指定按键。

        :param key: 按键名称，见 :class:`Win32VirtualKey`。
        """
        self._require_sync().key_up(_resolve_win32_key(key))

    @override
    def type_text(self, text: str) -> None:
        """输入一段文本。

        :param text: 待输入的文本。
        """
        self._require_sync().input_text(text)
