"""文案解析。外壳持有默认表，应用持有覆盖表。"""

from typing import Mapping

from kotonebot.app.progress import ErrorRef, MessageRef

DEFAULT_LANGUAGE = 'zh_CN'
"""缺省语言。外壳默认表只提供这一种语言。"""


class TextResolver:
    """按键与语言解析文案。

    解析顺序：``overlay[language][key]`` → ``defaults[key]`` →
    ``overlay[fallback][key]`` → 键名本身。缺译文返回键名而不是空串，便于定位漏键。
    """

    def __init__(
        self,
        defaults: Mapping[str, object],
        overlay: Mapping[str, Mapping[str, str]] | None = None,
        *,
        language: str = DEFAULT_LANGUAGE,
        fallback: str = DEFAULT_LANGUAGE,
    ) -> None:
        """
        :param defaults: 外壳默认表，键到文案；条目可以是纯字符串（仅回退语言），
            也可以是 ``{语言: 文案}`` 字典，按当前语言取值、缺译回退到回退语言。
        :param overlay: 应用覆盖表，语言到（键到文案）。
        :param language: 当前语言。
        :param fallback: 回退语言。
        """
        self.defaults = dict(defaults)
        """外壳默认表。"""
        self.overlay = {lang: dict(table) for lang, table in (overlay or {}).items()}
        """应用覆盖表。"""
        self.language = language
        """当前语言。"""
        self.fallback = fallback
        """回退语言。"""

    def set_language(self, language: str) -> None:
        """切换当前语言。"""
        self.language = language

    def available_languages(self) -> tuple[str, ...]:
        """返回可用语言，含默认语言与覆盖表语言。"""
        return (self.fallback, *sorted(set(self.overlay) - {self.fallback}))

    def resolve(self, key: str, language: str | None = None, **params: object) -> str:
        """解析一个键。

        :param key: 文案键。
        :param language: 目标语言，None 表示当前语言。
        :param params: 代入占位符的参数。
        :returns: 解析后的文案；无译文时返回键名。
        """
        lang = language or self.language
        text = self.lookup(key, lang)
        if text is None:
            return key
        if not params:
            return text
        try:
            return text.format(**params)
        except (KeyError, IndexError, ValueError):
            return text

    def lookup(self, key: str, language: str) -> str | None:
        """按解析顺序取原文。"""
        text = self.overlay.get(language, {}).get(key)
        if text is not None:
            return text
        text = self.defaults.get(key)
        if isinstance(text, dict):
            text = text.get(language) or text.get(self.fallback)
        if text is not None:
            return str(text)
        return self.overlay.get(self.fallback, {}).get(key)

    def resolve_ref(
        self, value: MessageRef | ErrorRef | str, language: str | None = None
    ) -> str:
        """渲染消息引用。嵌套引用先递归解析。"""
        if isinstance(value, str):
            return value
        params = {
            key: (self.resolve_ref(item, language) if isinstance(item, (MessageRef, ErrorRef)) else item)
            for key, item in value.params.items()
        }
        if value.key == 'literal':
            zh = params.get('zh_CN')
            en = params.get('en_US')
            if zh is not None and en is not None:
                lang = language or self.language
                return str(en if lang.startswith('en') else zh)
            return str(params.get('text', ''))
        if value.key in ('text.literal', 'error.literal'):
            return str(params.get('text', ''))
        return self.resolve(value.key, language, **params)
