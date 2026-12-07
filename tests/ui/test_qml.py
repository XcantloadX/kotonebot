"""QML 层单测：编译、文案键与整体加载。"""

import os
import re
import unittest
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent  # noqa: E402

from kotonebot.app.ui.i18n import DEFAULTS  # noqa: E402
from kotonebot.app.ui.shell import QML_DIR, Shell  # noqa: E402

from .fakes import make_manifest  # noqa: E402

APP = QGuiApplication.instance() or QGuiApplication([])
"""offscreen 应用实例。"""

QML_ROOT = Path(QML_DIR)
TR_CALL = re.compile(r'Tr\.t\("([^"]+)"\)')


class TestQmlInventory(unittest.TestCase):
    """每个 QML 文件都要能独立编译。"""

    def test_each_file_compiles(self) -> None:
        failures: list[str] = []
        for path in sorted(QML_ROOT.rglob('*.qml')):
            if path.name == 'FluentIcons.qml':
                continue  # 生成产物，9 千行属性，单独编译代价高
            component = QQmlComponent()
            component.setData(path.read_bytes(), path.as_uri())
            if component.isError():
                failures.append(f'{path.name}: {[error.toString() for error in component.errors()]}')
        self.assertEqual(failures, [])


class TestQmlText(unittest.TestCase):
    """文案键完整性。"""

    def test_all_keys_exist_in_defaults(self) -> None:
        missing: list[str] = []
        for path in sorted(QML_ROOT.rglob('*.qml')):
            for key in TR_CALL.findall(path.read_text(encoding='utf-8')):
                if key not in DEFAULTS:
                    missing.append(f'{path.name}: {key}')
        self.assertEqual(missing, [])

    def test_defaults_have_no_duplicate_keys(self) -> None:
        source = Path(DEFAULTS_SOURCE).read_text(encoding='utf-8')
        keys = re.findall(r"^\s{4}'([\w.]+)':", source, flags=re.MULTILINE)
        duplicated = sorted({key for key in keys if keys.count(key) > 1})
        self.assertEqual(duplicated, [])


DEFAULTS_SOURCE = str(Path(QML_ROOT).parent / 'i18n.py')


class TestShellLoad(unittest.TestCase):
    """整壳加载。"""

    def test_main_qml_loads(self) -> None:
        shell = Shell(make_manifest())
        engine = QQmlApplicationEngine()
        engine.addImportPath(QML_DIR)
        context = engine.rootContext()
        for name, value in shell.contexts().items():
            context.setContextProperty(name, value)
        engine.load(str(QML_ROOT / 'main.qml'))
        self.assertNotEqual(engine.rootObjects(), [])
        window = engine.rootObjects()[0]
        window.close()


if __name__ == '__main__':
    unittest.main()
