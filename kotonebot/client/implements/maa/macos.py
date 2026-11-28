"""基于 Maa MacOSController 的 macOS 设备实现。"""

import logging
from typing import Literal

from cv2.typing import MatLike
from typing_extensions import override

from maa.controller import MacOSController
from maa.define import MaaMacOSInputMethodEnum, MaaMacOSScreencapMethodEnum

from ...protocol import (
    Lifecycle,
    MouseButton,
    MouseDriver,
    Screenshotable,
    SimpleInputDriver,
    Touchable,
)
from ....interop.window import WindowQuery
from ....util import macos_only
from ._library import ensure_maa_library
from .errors import MaaJobFailedError
from .resolve import resolve_window_id
from .sync import MaaSyncController

logger = logging.getLogger(__name__)

_DEFAULT_SWIPE_DURATION_MS = 500
"""swipe 未指定时长时使用的默认持续时间，单位毫秒。"""

_CONTACT_LEFT = 0
"""左键对应的触点编号。"""
_CONTACT_RIGHT = 1
"""右键对应的触点编号。"""
_CONTACT_MIDDLE = 2
"""中键对应的触点编号。"""


def _contact_for_button(button: MouseButton | None) -> int:
    """将鼠标按键映射为 Maa 触点编号。

    :param button: 鼠标按键，为 ``None`` 时视为左键。
    :returns: 触点编号。
    :raises ValueError: 按键取值非法时抛出。
    """
    if button is None or button == 'left':
        return _CONTACT_LEFT
    if button == 'right':
        return _CONTACT_RIGHT
    if button == 'middle':
        return _CONTACT_MIDDLE
    raise ValueError(f'Unsupported mouse button: {button!r}. Supported: left/right/middle.')


@macos_only('"MaaMacOSImpl" implementation')
class MaaMacOSImpl(Screenshotable, Touchable, SimpleInputDriver, MouseDriver, Lifecycle):
    """基于 Maa MacOSController 的 macOS 实现。

    截图走 ScreenCaptureKit，输入走系统事件注入。PlayCover 应用同样是标准
    macOS 窗口，因此与原生 macOS 应用共用本实现。

    :param window_query: 目标窗口查询条件。
    :param screencap_method: 截图方式，为 ``None`` 时使用 ScreenCaptureKit。
    :param input_method: 输入方式，为 ``None`` 时使用 GlobalEvent。
    """

    def __init__(
        self,
        window_query: WindowQuery,
        *,
        screencap_method: int | None = None,
        input_method: int | None = None,
    ) -> None:
        self._window_query: WindowQuery = window_query
        self._screencap_method: int | None = screencap_method
        self._input_method: int | None = input_method
        self._sync: MaaSyncController | None = None
        self._window_id: int = 0
        self._cursor: tuple[int, int] | None = None
        """最近一次移动记录的光标位置，未移动过时为 ``None``。"""
        self._pressed_contact: int | None = None
        """当前按下的触点编号，未按下时为 ``None``。"""

    @property
    def window_id(self) -> int:
        """目标窗口的 CGWindowNumber，未启动时为 0。"""
        return self._window_id

    def _require_sync(self) -> MaaSyncController:
        """返回已连接的同步控制器。

        :returns: 同步控制器。
        :raises MaaJobFailedError: 生命周期尚未启动时抛出。
        """
        if self._sync is None:
            raise MaaJobFailedError('lifecycle_not_started', f'window_id={self._window_id}')
        return self._sync

    @override
    def start(self) -> None:
        """初始化 Maa 控制器并连接目标窗口。

        幂等：已启动时直接返回。

        :raises MaaJobFailedError: 控制器构造或连接失败时抛出。
        """
        if self._sync is not None:
            return
        ensure_maa_library()
        window_id = resolve_window_id(self._window_query)
        screencap_method = (
            MaaMacOSScreencapMethodEnum.ScreenCaptureKit
            if self._screencap_method is None
            else self._screencap_method
        )
        input_method = (
            MaaMacOSInputMethodEnum.GlobalEvent
            if self._input_method is None
            else self._input_method
        )
        logger.debug(
            'Creating Maa MacOSController: window_id=%d screencap=%d input=%d.',
            window_id, int(screencap_method), int(input_method),
        )
        try:
            controller = MacOSController(
                window_id,
                screencap_method=int(screencap_method),
                input_method=int(input_method),
            )
        except RuntimeError as e:
            raise MaaJobFailedError('create_macos_controller', f'window_id={window_id}') from e
        # 关闭 Maa 侧截图缩放，坐标换算只保留 scaler.py 一处，避免双重 resize。
        if not controller.set_screenshot_use_raw_size(True):
            raise MaaJobFailedError('set_screenshot_use_raw_size', f'window_id={window_id}')
        sync = MaaSyncController(controller, address=f'window_id={window_id}')
        sync.connect()
        self._window_id = window_id
        self._sync = sync

    @override
    def stop(self) -> None:
        """将控制器置为非活跃状态。

        释放后可再次 :meth:`start` 重建连接，设备层的重连重试依赖此语义。
        未启动时为空操作。
        """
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
        logger.debug('Maa macOS frame size: width=%d height=%d.', width, height)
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
                'MaaMacOSImpl.button_down requires move(x, y) to be called first '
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
        contact = self._pressed_contact if self._pressed_contact is not None else _CONTACT_LEFT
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
