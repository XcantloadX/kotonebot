"""文案的 QML 桥。QML 里写作 ``Tr.t("ui.ok")``。"""

from PySide6.QtCore import QObject, Property, Signal, Slot

from ..contracts.text import TextResolver


class TextBridge(QObject):
    """把 :class:`TextResolver` 暴露给 QML。"""

    languageChanged = Signal()

    def __init__(self, resolver: TextResolver, parent: QObject | None = None) -> None:
        """
        :param resolver: 文案解析器。
        :param parent: 父对象。
        """
        super().__init__(parent)
        self._resolver = resolver

    @Property(str, notify=languageChanged)
    def language(self) -> str:
        """当前语言。"""
        return self._resolver.language

    @Slot(str)
    def setLanguage(self, language: str) -> None:
        """切换语言。"""
        if self._resolver.language == language:
            return
        self._resolver.set_language(language)
        self.languageChanged.emit()

    @Slot(str, result=str)
    def t(self, key: str) -> str:
        """解析一个键。"""
        return self._resolver.resolve(key)

    @Slot(str, dict, result=str)
    def tf(self, key: str, params: dict) -> str:
        """带占位符参数的解析。"""
        return self._resolver.resolve(key, **params)

    @Property(list, constant=True)
    def languages(self) -> list[str]:
        """可用语言。"""
        return list(self._resolver.available_languages())
