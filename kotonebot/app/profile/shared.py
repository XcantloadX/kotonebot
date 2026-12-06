"""跨档案共享的偏好设置模型。

应用继承 :class:`SharedSettings` 并追加自己的分节（如更新渠道、游戏数据），
框架只负责公共分节的读写。
"""

from typing import Annotated, Literal

from pydantic import Field

from .model import ConfigModel


class ProfilesSettings(ConfigModel):
    """档案列表的界面状态。"""

    last_used: str | None = None
    """上次使用的档案名称。"""
    open_tabs: list[str] = []
    """已打开的档案标签页。"""


class InterfaceSettings(ConfigModel):
    """界面外观与启动行为。"""

    window_style: str = ''
    """窗口样式标识。"""
    theme_color: str | None = None
    """主题色。"""
    color_scheme: Literal['auto', 'light', 'dark'] = 'auto'
    """配色方案。"""
    startup_page: Literal['overview', 'last_opened'] = 'last_opened'
    """启动时显示的页面。"""
    language: Literal['auto', 'zh_CN', 'en_US'] = 'auto'
    """界面语言。"""


class TelemetrySettings(ConfigModel):
    """遥测与统计的同意状态。"""

    sentry: bool | None = None
    """是否上报错误到 Sentry。"""
    upload_screenshot: bool | None = None
    """是否在错误上报时自动上传截图。"""
    statics: bool | None = None
    """是否允许匿名收集统计数据。"""


class CustomPush(ConfigModel):
    """自定义命令推送。"""

    type: Literal['custom'] = 'custom'
    """推送类型。"""
    command: str = ''
    """执行推送的命令行。"""


class DiscordPush(ConfigModel):
    """Discord Webhook 推送。"""

    type: Literal['discord'] = 'discord'
    """推送类型。"""
    webhook_url: str = ''
    """Webhook 地址。"""


PushData = Annotated[CustomPush | DiscordPush, Field(discriminator='type')]
"""推送渠道的配置数据。"""


class PushSettings(ConfigModel):
    """推送通知配置。"""

    enabled: bool = False
    """是否启用推送。"""
    data: PushData = Field(default_factory=CustomPush)
    """推送渠道配置。"""


class NotifySettings(ConfigModel):
    """通知配置。"""

    system: bool = True
    """是否启用系统通知。"""
    push: PushSettings = PushSettings()
    """推送通知配置。"""


class HotkeySettings(ConfigModel):
    """全局热键。"""

    start: str | None = None
    """启动任务的热键。"""
    stop: str | None = None
    """停止任务的热键。"""


class SharedSettings(ConfigModel):
    """跨档案共享的偏好设置。

    应用继承本类并给出 ``version`` 默认值，再追加自己的分节。
    """

    version: int
    """共享偏好的 schema 版本。由各应用定义。"""
    profiles: ProfilesSettings = ProfilesSettings()
    """档案列表的界面状态。"""
    interface: InterfaceSettings = InterfaceSettings()
    """界面外观与启动行为。"""
    telemetry: TelemetrySettings = TelemetrySettings()
    """遥测与统计的同意状态。"""
    notify: NotifySettings = NotifySettings()
    """通知配置。"""
    hotkeys: HotkeySettings = HotkeySettings()
    """全局热键。"""
