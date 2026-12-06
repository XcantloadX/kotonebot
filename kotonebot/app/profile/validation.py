"""配置业务规则校验的结果模型与聚合异常。

与 Pydantic 的字段类型校验互补：这里只表达跨字段、跨选项的业务规则。
"""

from typing import Literal

from .model import ConfigModel


class ConfigIssue(ConfigModel):
    """配置校验结果条目。

    结果不直接抛出，而是以结构化列表返回，由服务层决定如何展示与拦截。
    """

    severity: Literal['error', 'warning'] = 'warning'
    """严重程度：error 阻止保存与运行，warning 仅提示。"""
    field: str | None = None
    """关联字段的 dot path，供界面定位。"""
    message: str = ''
    """面向用户的提示文本。"""


class ConfigValidationError(ValueError):
    """配置业务规则校验失败（存在 error 级问题）。"""

    def __init__(self, issues: list[ConfigIssue]) -> None:
        """构造异常。

        :param issues: 全部校验问题；只有 error 级会进入异常消息。
        """
        self.issues = issues
        """全部校验问题。"""
        errors = [i for i in issues if i.severity == 'error']
        super().__init__('；'.join(i.message for i in errors))
