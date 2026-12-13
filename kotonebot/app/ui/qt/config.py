"""配置档案与偏好的界面侧控制器。"""

import logging

from PySide6.QtCore import QObject, Property, Signal, Slot

from ..contracts.appearance import AppearanceSource
from ..contracts.config import ConfigAdapter

logger = logging.getLogger(__name__)


class ConfigManager(QObject):
    """profile 的增删改查。"""

    profilesChanged = Signal()

    def __init__(self, adapter: ConfigAdapter, parent: QObject | None = None) -> None:
        """
        :param adapter: 配置档案适配器。
        :param parent: 父对象。
        """
        super().__init__(parent)
        self._adapter = adapter

    @Property(list, notify=profilesChanged)
    def profiles(self) -> list[str]:
        """全部 profile 名称。"""
        return self._adapter.list()

    @Slot()
    def refresh(self) -> None:
        """重新读取并通知。"""
        self.profilesChanged.emit()

    @Slot(str, result=bool)
    def create(self, name: str) -> bool:
        """新建 profile。

        :param name: 名称。
        :returns: 是否成功。
        """
        try:
            self._adapter.create(name)
        except Exception:
            logger.exception('创建 profile 失败：%s', name)
            return False
        self.profilesChanged.emit()
        return True

    @Slot(str, result=bool)
    def remove(self, name: str) -> bool:
        """删除 profile。

        :param name: 名称。
        :returns: 是否成功。
        """
        try:
            self._adapter.remove(name)
        except Exception:
            logger.exception('删除 profile 失败：%s', name)
            return False
        self.profilesChanged.emit()
        return True

    @Slot(str, str, result=bool)
    def rename(self, old_name: str, new_name: str) -> bool:
        """重命名 profile。

        :param old_name: 原名称。
        :param new_name: 新名称。
        :returns: 是否成功。
        """
        try:
            self._adapter.rename(old_name, new_name)
        except Exception:
            logger.exception('重命名 profile 失败：%s -> %s', old_name, new_name)
            return False
        self.profilesChanged.emit()
        return True


class AppearanceController(QObject):
    """外观来源的 QML 只读投影。"""

    changed = Signal()

    def __init__(self, source: AppearanceSource, parent: QObject | None = None) -> None:
        """
        :param source: 应用提供的外观来源。
        :param parent: 父对象。
        """
        super().__init__(parent)
        self._source = source

    @Property(str, notify=changed)
    def windowStyle(self) -> str:
        """窗口背景样式。"""
        return self._source.window_style()

    @Property(str, notify=changed)
    def colorScheme(self) -> str:
        """配色方案。"""
        return self._source.color_scheme()

    @Property(str, notify=changed)
    def themeColor(self) -> str:
        """主题色，空串表示跟随系统。"""
        return self._source.theme_color() or ''

    @Property(str, notify=changed)
    def language(self) -> str:
        """界面语言。"""
        return self._source.language()

    def refresh(self) -> None:
        """配置改动后通知 QML。"""
        self.changed.emit()
