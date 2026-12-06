"""配置目录的路径常量与拼接。

所有配置路径都从这里派生，禁止在其它模块中直接拼接 ``conf`` 等字面量。
"""

from dataclasses import dataclass
from pathlib import Path

DEFAULT_ROOT = Path('./conf')
"""默认配置根目录，相对于进程工作目录。"""
DEFAULT_PROFILES_DIRNAME = 'profiles'
"""档案子目录名。"""
DEFAULT_SHARED_FILENAME = '_shared.json'
"""共享偏好文件名。"""


@dataclass(frozen=True)
class ProfilePaths:
    """一个配置目录的布局。

    :param root: 配置根目录。
    :param profiles_dirname: 档案子目录名；为 None 表示档案直接放在根目录下。
    :param shared_filename: 共享偏好文件名。
    """

    root: Path
    """配置根目录。"""
    profiles_dirname: str | None = DEFAULT_PROFILES_DIRNAME
    """档案子目录名；为 None 表示平铺在根目录下。"""
    shared_filename: str = DEFAULT_SHARED_FILENAME
    """共享偏好文件名。"""

    @classmethod
    def of(
        cls,
        root: str | Path,
        *,
        profiles_dirname: str | None = DEFAULT_PROFILES_DIRNAME,
        shared_filename: str = DEFAULT_SHARED_FILENAME,
    ) -> 'ProfilePaths':
        """以字符串或路径构造布局。

        :param root: 配置根目录。
        :param profiles_dirname: 档案子目录名；为 None 表示平铺。
        :param shared_filename: 共享偏好文件名。
        :returns: 配置目录布局。
        """
        return cls(
            root=Path(root),
            profiles_dirname=profiles_dirname,
            shared_filename=shared_filename,
        )

    @property
    def profiles_dir(self) -> Path:
        """档案所在目录。平铺布局下与 :attr:`root` 相同。"""
        if self.profiles_dirname is None:
            return self.root
        return self.root / self.profiles_dirname

    @property
    def shared_file(self) -> Path:
        """共享偏好文件路径。"""
        return self.root / self.shared_filename

    def profile_file(self, name: str) -> Path:
        """返回指定档案的文件路径。

        :param name: 档案名称。
        :returns: 档案文件路径。
        """
        return self.profiles_dir / f'{name}.json'

    def ensure_dirs(self) -> None:
        """创建档案目录（含父目录）。"""
        self.profiles_dir.mkdir(parents=True, exist_ok=True)

    def iter_profile_files(self) -> list[Path]:
        """列出全部档案文件，按文件名排序。

        以 ``_`` 开头的文件是框架保留的旁挂文件（如 ``_shared.json``），
        不计入档案。

        :returns: 档案文件路径列表。
        """
        d = self.profiles_dir
        if not d.exists():
            return []
        return sorted(p for p in d.glob('*.json') if not p.name.startswith('_'))
