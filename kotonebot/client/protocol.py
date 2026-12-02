"""设备与输入能力的抽象基类。"""

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Literal, Protocol, runtime_checkable

from typing_extensions import deprecated

from cv2.typing import MatLike

from kotonebot.primitives import Rect
if TYPE_CHECKING:
    from .device import Device


@runtime_checkable
class ClickableObjectProtocol(Protocol):
    """
    可点击对象的协议
    """
    @property
    def rect(self) -> Rect:
        ...


class Commandable(ABC):
    """应用命令能力。"""

    def __init__(self, device: 'Device') -> None: ...

    @abstractmethod
    def launch_app(self, package_name: str) -> None: ...

    @abstractmethod
    def current_package(self) -> str | None: ...


class AndroidCommandable(ABC):
    """定义 Android 平台的特定命令"""

    @abstractmethod
    def launch_app(self, package_name: str) -> None: ...

    @abstractmethod
    def current_package(self) -> str | None: ...

    @abstractmethod
    def adb_shell(self, cmd: str) -> str: ...

    @abstractmethod
    def install_apk(self, path: str) -> None: ...


class WindowsCommandable(ABC):
    """定义 Windows 平台的特定命令"""

    @abstractmethod
    def get_foreground_window(self) -> tuple[int, str]: ...

    @abstractmethod
    def exec_command(self, command: str) -> tuple[int, str, str]: ...


class Screenshotable(ABC):
    """截图能力。"""

    def __init__(self, device: 'Device') -> None: ...

    @property
    @abstractmethod
    def screen_size(self) -> tuple[int, int]:
        """
        屏幕尺寸。格式为 `(width, height)`。

        **注意**： 此属性返回的分辨率会随设备方向变化。
        如果 `self.orientation` 为 `landscape`，则返回的分辨率是横屏下的分辨率，
        否则返回竖屏下的分辨率。

        `self.orientation` 属性默认为竖屏。如果需要自动检测，
        调用 `self.detect_orientation()` 方法。
        如果已知方向，也可以直接设置 `self.orientation` 属性。
        """
        ...

    @abstractmethod
    def detect_orientation(self) -> Literal['portrait', 'landscape'] | None: ...

    @abstractmethod
    def screenshot(self) -> MatLike: ...


@deprecated('Use TouchDriver or MouseDriver instead')
class Touchable(ABC):
    """触控能力。"""

    def __init__(self, device: 'Device') -> None: ...

    @abstractmethod
    def click(self, x: int, y: int) -> None: ...

    @abstractmethod
    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration: float | None = None) -> None: ...


class Lifecycle(ABC):
    """组件生命周期。"""

    @abstractmethod
    def start(self) -> None: ...

    @abstractmethod
    def stop(self) -> None: ...


@deprecated('Inerit from TouchDriver or MouseDriver instead')
class MultiTouchable(Touchable):
    """多点触控能力。"""

    @abstractmethod
    def multi_touch_down(self, x: int, y: int, pointer_id: int) -> None:
        """以指定的 pointer_id 按下坐标 (x, y)。

        可以在同一 pointer_id 上传入不同的坐标调用多次以模拟拖动。

        :param x: 横坐标
        :param y: 纵坐标
        :param pointer_id: 触点 ID
        """

    @abstractmethod
    def multi_touch_up(self, x: int, y: int, pointer_id: int) -> None:
        """抬起指定 pointer_id 的触摸点。

        :param x: 横坐标
        :param y: 纵坐标
        :param pointer_id: 触点 ID
        """


class Driver(ABC):
    """输入驱动基类。"""


MouseButton = Literal['left', 'right', 'middle']


class MouseDriver(Driver):
    """鼠标驱动。"""

    @abstractmethod
    def move(self, x: int, y: int) -> None: ...

    @abstractmethod
    def button_down(self, button: MouseButton | None = None) -> None: ...

    @abstractmethod
    def button_up(self, button: MouseButton | None = None) -> None: ...

    @abstractmethod
    def scroll(self, dx: int = 0, dy: int = 0) -> None: ...


class TouchDriver(Driver):
    """触控驱动。"""

    max_contacts: int

    @abstractmethod
    def touch_down(self, x: int, y: int, contact_id: int = 0) -> None: ...

    @abstractmethod
    def touch_move(self, x: int, y: int, contact_id: int = 0) -> None: ...

    @abstractmethod
    def touch_up(self, x: int, y: int, contact_id: int = 0) -> None: ...


class KeyboardDriver(Driver):
    """键盘驱动。"""

    @abstractmethod
    def key_down(self, key: str) -> None: ...

    @abstractmethod
    def key_up(self, key: str) -> None: ...

    @abstractmethod
    def type_text(self, text: str) -> None: ...


class SimpleInputDriver(Driver):
    """简化输入驱动。"""

    @abstractmethod
    def click(self, x: int, y: int) -> None: ...

    @abstractmethod
    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration: float | None = None) -> None: ...
