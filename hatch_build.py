"""Hatchling build hook：构建 devtools 前端并拷贝进包目录。

前端产物 `kotonebot/devtools/web/dist` 在 .gitignore 里，所以：
  - 构建期由本 hook 生成
  - 打包期靠 pyproject 的 `artifacts` 声明才能进入 wheel / sdist

设置 KOTONEBOT_SKIP_FRONTEND=1 可跳过 npm 构建，但要求 dist 已存在，
否则构建直接失败（避免打出一个没有前端产物的空壳包）。
"""

import os
import shutil
import subprocess
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

ROOT = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT / 'js' / 'apps' / 'devtools-app'
FRONTEND_DIST = FRONTEND_DIR / 'dist'
PACKAGE_DIST = ROOT / 'kotonebot' / 'devtools' / 'web' / 'dist'


def _resolve_npm_command() -> str:
    for name in ('npm', 'npm.cmd'):
        found = shutil.which(name)
        if found:
            return found
    raise FileNotFoundError('npm executable not found in PATH')


def _run(cmd: list[str], cwd: Path) -> None:
    subprocess.run(cmd, cwd=cwd, check=True)


def _build_frontend() -> None:
    lock_file = FRONTEND_DIR / 'package-lock.json'
    if not lock_file.exists():
        raise FileNotFoundError(f'Missing lock file: {lock_file}')

    npm = _resolve_npm_command()
    _run([npm, 'install'], cwd=FRONTEND_DIR)
    _run([npm, 'run', 'build'], cwd=FRONTEND_DIR)

    if not FRONTEND_DIST.exists():
        raise FileNotFoundError(f'Frontend build output not found: {FRONTEND_DIST}')

    if PACKAGE_DIST.exists():
        shutil.rmtree(PACKAGE_DIST)
    shutil.copytree(FRONTEND_DIST, PACKAGE_DIST)


class Hook(BuildHookInterface):
    PLUGIN_NAME = 'custom'

    def initialize(self, version: str, build_data: dict) -> None:
        if os.environ.get('KOTONEBOT_SKIP_FRONTEND') == '1':
            self.app.display_info('skip devtools frontend build (KOTONEBOT_SKIP_FRONTEND=1)')
        elif (FRONTEND_DIR / 'package-lock.json').exists():
            self.app.display_info('building devtools frontend')
            _build_frontend()

        if not PACKAGE_DIST.exists():
            raise FileNotFoundError(
                f'Packaged frontend dist not found: {PACKAGE_DIST}\n'
                '构建前端后仍缺失，检查 js/apps/devtools-app 的构建输出。'
            )
