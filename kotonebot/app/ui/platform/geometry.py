"""标题栏几何常量。

QML 与 Win32 hit-test 共用这一份数值：``TitleBar.qml`` 的高度、``platform.window``
的命中区域划分、以及窗口控件宽度都从这里取，不再各写一遍。
"""

TITLE_BAR_STRIP_HEIGHT = 8
"""标题栏顶部的拖拽条高度（逻辑像素）。"""

TITLE_BAR_ROW_HEIGHT = 34
"""拖拽条下方的 tab 行高度（逻辑像素）。"""

TITLE_BAR_HEIGHT = TITLE_BAR_STRIP_HEIGHT + TITLE_BAR_ROW_HEIGHT
"""标题栏总高度（逻辑像素）。"""

WINDOW_BUTTON_WIDTH = 46
"""窗口控件按钮（最小化/最大化/关闭）宽度（逻辑像素）。"""

RESIZE_EDGE_WIDTH = 4
"""窗口四边调整大小的命中区域宽度（逻辑像素）。"""
