"""外观来源。

外壳的 ``AppTheme`` 与 DWM 分支需要知道窗口样式、配色方案与主题色，但不该知道
这些值存在哪个配置模型里，因此由应用以只读来源的形式注入。
"""

from typing import Protocol, runtime_checkable


@runtime_checkable
class AppearanceSource(Protocol):
    """外观来源。所有方法均为只读，界面改动后由应用自己写回配置。"""

    def window_style(self) -> str:
        """窗口背景样式。

        :returns: ``''``（自动）、``mica``、``acrylic``、``blur`` 或 ``solid``。
        """
        ...

    def color_scheme(self) -> str:
        """配色方案：``auto`` / ``light`` / ``dark``。"""
        ...

    def theme_color(self) -> str | None:
        """主题色，``#RRGGBB`` 形式；None 表示跟随系统。"""
        ...

    def language(self) -> str:
        """当前界面语言标识。"""
        ...
