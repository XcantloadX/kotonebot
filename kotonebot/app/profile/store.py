"""配置档案的磁盘读写入口。

档案 CRUD、共享偏好读写与迁移触发都收敛在 :class:`ProfileStore`。实例不持有
模块级状态，因此同一进程内可以安全地存在多个指向不同目录的 store。
"""

import json
import logging
import os
from pathlib import Path
from typing import Generic, Literal, TypeVar, overload

from pydantic import BaseModel, ValidationError

from .errors import ProfileLoadError
from .migration import JsonObject, MigrationChain, add_deferred_messages
from .model import Profile
from .paths import ProfilePaths
from .shared import SharedSettings

logger = logging.getLogger(__name__)

ProfileT = TypeVar('ProfileT', bound=Profile)
SharedT = TypeVar('SharedT', bound=SharedSettings)
ModelT = TypeVar('ModelT', bound=BaseModel)


def _read_json(path: Path) -> JsonObject:
    """读取 JSON 文件。

    :param path: 文件路径。
    :returns: 解析后的原始对象。
    :raises ProfileLoadError: 文件不是合法 UTF-8 JSON 时抛出。
    """
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except json.JSONDecodeError as e:
        raise ProfileLoadError(
            path,
            f'第 {e.lineno} 行第 {e.colno} 列不是合法的 JSON（{e.msg}）',
        ) from e
    except UnicodeDecodeError as e:
        raise ProfileLoadError(path, f'文件不是 UTF-8 编码（{e}）') from e


def _write_json(path: Path, data: JsonObject) -> None:
    """原子写入 JSON 文件。

    先写同目录临时文件再替换，避免进程中断时留下半个文件。

    :param path: 目标文件路径。
    :param data: 待写入的原始对象。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, path)


def _load_model(path: Path, model: type[ModelT]) -> ModelT:
    """读取并校验 JSON 文件为模型。

    :param path: 文件路径。
    :param model: 目标模型。
    :returns: 校验后的模型实例。
    :raises ProfileLoadError: 文件不可读、不是合法 JSON 或字段校验失败时抛出。
    """
    data = _read_json(path)
    try:
        return model.model_validate(data)
    except ValidationError as e:
        raise ProfileLoadError(path, f'配置字段校验失败：{e}') from e


class ProfileStore(Generic[ProfileT, SharedT]):
    """一个配置目录的读写入口。"""

    def __init__(
        self,
        *,
        paths: ProfilePaths,
        profile_model: type[ProfileT],
        shared_model: type[SharedT],
        migration_chain: MigrationChain | None = None,
    ) -> None:
        """构造 store。

        :param paths: 配置目录布局。
        :param profile_model: 档案根模型。
        :param shared_model: 共享偏好模型。
        :param migration_chain: 迁移链；为 None 表示不做迁移。
        """
        self.paths = paths
        """配置目录布局。"""
        self._profile_model = profile_model
        self._shared_model = shared_model
        self._migration_chain = migration_chain
        self._shared: SharedT | None = None
        self._migrated = False

    def _ensure_migrated(self) -> None:
        """惰性执行一次迁移链。"""
        if self._migrated:
            return
        # 先置位，避免迁移步骤回读时递归触发。
        self._migrated = True
        if self._migration_chain is None:
            return
        messages = self._migration_chain.run(self.paths)
        if messages:
            add_deferred_messages(messages)
            logger.info('配置迁移完成，共 %d 条消息。', len(messages))

    def list(self) -> list[str]:
        """列出全部档案名称，按名称排序。

        :returns: 档案名称列表。
        """
        return [p.stem for p in self.paths.iter_profile_files()]

    def exists(self, name: str) -> bool:
        """判断档案是否存在。

        :param name: 档案名称。
        :returns: 存在时返回 True。
        """
        return self.paths.profile_file(name).exists()

    def read_raw(self, name: str) -> JsonObject:
        """读取档案的原始 JSON，不做字段校验。

        供配置修复等需要保留未知字段的场景使用。

        :param name: 档案名称。
        :returns: 原始对象。
        :raises FileNotFoundError: 档案不存在时抛出。
        :raises ProfileLoadError: 文件不可解析时抛出。
        """
        path = self.paths.profile_file(name)
        if not path.exists():
            raise FileNotFoundError(f"档案 '{name}' 不存在")
        return _read_json(path)

    def write_raw(self, name: str, data: JsonObject) -> None:
        """写入档案的原始 JSON，不做字段校验。

        :param name: 档案名称。
        :param data: 待写入的原始对象。
        """
        _write_json(self.paths.profile_file(name), data)

    @overload
    def read(self, name: str, *, not_exist: Literal['raise', 'create'] | ProfileT = 'raise') -> ProfileT: ...

    @overload
    def read(self, name: str, *, not_exist: None) -> ProfileT | None: ...

    def read(
        self,
        name: str,
        *,
        not_exist: Literal['raise', 'create'] | ProfileT | None = 'raise',
    ) -> ProfileT | None:
        """读取一个档案。

        :param name: 档案名称。
        :param not_exist: 档案不存在时的行为。``'raise'`` 抛异常，``'create'``
            创建默认档案后返回，``None`` 返回 None，传入模型实例则原样返回。
        :returns: 档案对象，或按 ``not_exist`` 约定返回 None。
        :raises FileNotFoundError: ``not_exist`` 为 ``'raise'`` 且档案不存在时抛出。
        :raises ProfileLoadError: 档案存在但不可解析时抛出。
        """
        self._ensure_migrated()

        path = self.paths.profile_file(name)
        if not path.exists():
            if not_exist == 'raise':
                raise FileNotFoundError(f"档案 '{name}' 不存在")
            if not_exist == 'create':
                return self.create(name, exist='ok')
            if not_exist is None:
                return None
            if isinstance(not_exist, Profile):
                return not_exist
            raise ValueError(f'无效的 not_exist 取值：{not_exist!r}')

        return _load_model(path, self._profile_model)

    def write(self, name: str, profile: ProfileT) -> None:
        """写入一个档案。

        :param name: 档案名称。
        :param profile: 档案对象。
        """
        _write_json(self.paths.profile_file(name), profile.model_dump())

    def create(self, name: str, *, exist: Literal['raise', 'ok'] = 'raise') -> ProfileT:
        """以默认值创建一个档案。

        :param name: 档案名称。
        :param exist: 档案已存在时的行为。
        :returns: 创建出的档案对象。
        :raises FileExistsError: ``exist`` 为 ``'raise'`` 且档案已存在时抛出。
        """
        path = self.paths.profile_file(name)
        if path.exists():
            if exist == 'raise':
                raise FileExistsError(f"档案 '{name}' 已存在")
            return _load_model(path, self._profile_model)

        profile = self._profile_model.model_validate({'name': name})
        self.write(name, profile)
        return profile

    def remove(self, name: str, *, not_exist: Literal['raise', 'ok'] = 'raise') -> None:
        """删除一个档案。

        :param name: 档案名称。
        :param not_exist: 档案不存在时的行为。
        :raises FileNotFoundError: ``not_exist`` 为 ``'raise'`` 且档案不存在时抛出。
        """
        path = self.paths.profile_file(name)
        if not path.exists():
            if not_exist == 'raise':
                raise FileNotFoundError(f"档案 '{name}' 不存在")
            return
        path.unlink()

    def rename(self, old_name: str, new_name: str) -> None:
        """重命名一个档案，并同步文件内的 ``name`` 字段。

        :param old_name: 原名称。
        :param new_name: 新名称。
        :raises FileNotFoundError: 原档案不存在时抛出。
        :raises FileExistsError: 新名称已被占用时抛出。
        """
        old_path = self.paths.profile_file(old_name)
        new_path = self.paths.profile_file(new_name)
        if not old_path.exists():
            raise FileNotFoundError(f"档案 '{old_name}' 不存在")
        if new_path.exists():
            raise FileExistsError(f"档案 '{new_name}' 已存在")

        data = _read_json(old_path)
        data['name'] = new_name
        _write_json(new_path, data)
        old_path.unlink()

    def read_shared(self) -> SharedT:
        """读取共享偏好，首次调用后缓存。

        :returns: 共享偏好对象。
        :raises ProfileLoadError: 文件存在但不可解析时抛出。
        """
        self._ensure_migrated()
        if self._shared is not None:
            return self._shared

        path = self.paths.shared_file
        if not path.exists():
            shared = self._shared_model.model_validate({})
            self.write_shared(shared)
            return shared

        self._shared = _load_model(path, self._shared_model)
        return self._shared

    def write_shared(self, shared: SharedT) -> None:
        """写入共享偏好，同时更新内存缓存。

        :param shared: 共享偏好对象。
        """
        self._shared = shared
        _write_json(self.paths.shared_file, shared.model_dump())

    def read_document(self, filename: str, model: type[ModelT]) -> ModelT:
        """读取配置根目录下的独立文档。

        用于与档案无关、但同处配置目录的单文件配置（如定时任务条目）。
        文档不参与档案迁移，版本演进由调用方自行处理。

        :param filename: 文档文件名，相对于配置根目录。
        :param model: 文档模型。
        :returns: 文档对象。
        :raises FileNotFoundError: 文档不存在时抛出。
        :raises ProfileLoadError: 文档不可解析时抛出。
        """
        path = self.paths.root / filename
        if not path.exists():
            raise FileNotFoundError(f'配置文件 {path} 不存在')
        return _load_model(path, model)

    def write_document(self, filename: str, document: BaseModel) -> None:
        """写入配置根目录下的独立文档。

        :param filename: 文档文件名，相对于配置根目录。
        :param document: 文档对象。
        """
        _write_json(self.paths.root / filename, document.model_dump())
