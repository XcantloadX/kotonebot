"""配置档案的公共模型基类。"""

from pydantic import BaseModel, ConfigDict


class ConfigModel(BaseModel):
    """所有配置模型的基类。

    统一启用属性 docstring 作为字段说明，使 ``model_json_schema()`` 与
    生成的 JSON Schema 中带上中文字段描述。
    """

    model_config = ConfigDict(use_attribute_docstrings=True)


class Profile(ConfigModel):
    """一个配置档案的公共头。

    应用在自己的根模型上继承本类并给出 ``version`` 与 ``name`` 的默认值，
    其余业务字段由应用自行声明。
    """

    version: int
    """档案 schema 版本。由各应用定义，用于驱动迁移。"""
    name: str
    """档案名称，与磁盘文件名一致。"""
    description: str = ''
    """档案描述。"""
