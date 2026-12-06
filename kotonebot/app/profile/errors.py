"""配置档案读写相关的异常。"""

from pathlib import Path


class ProfileLoadError(Exception):
    """配置文件存在但无法解析或字段校验失败时抛出。"""

    def __init__(self, path: Path, reason: str) -> None:
        """构造异常。

        :param path: 出错的配置文件路径。
        :param reason: 面向用户的失败原因。
        """
        self.path = path
        """出错的配置文件路径。"""
        self.reason = reason
        """面向用户的失败原因。"""
        super().__init__(f'配置文件 {path} 格式有误：{reason}')
