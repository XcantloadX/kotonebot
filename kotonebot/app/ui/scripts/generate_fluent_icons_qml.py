"""从 FluentSystemIcons-Regular.json 生成外壳的 FluentIcons.qml 单例。

用法::

    python -m kotonebot.app.ui.scripts.generate_fluent_icons_qml

输入：``kotonebot/app/ui/qml/fonts/FluentSystemIcons-Regular.json``
输出：``kotonebot/app/ui/qml/KotonebotUi/FluentIcons.qml``
"""

from __future__ import annotations

import json
import re
from pathlib import Path

QML_DIR = Path(__file__).resolve().parents[1] / 'qml'
"""外壳 QML 目录。"""

JSON_PATH = QML_DIR / 'fonts' / 'FluentSystemIcons-Regular.json'
"""图标码点表。"""

OUT_PATH = QML_DIR / 'KotonebotUi' / 'FluentIcons.qml'
"""生成的单例文件。"""

PREFIX_RE = re.compile(r'^ic_fluent_')


def to_property_name(key: str) -> str:
    """把图标键转换为 QML 属性名。"""
    return PREFIX_RE.sub('', key)


def to_escape(codepoint: int) -> str:
    """把码点写成 QML 字符串里的转义形式。"""
    return f'\\u{codepoint:04X}'


def generate(json_path: Path = JSON_PATH, out_path: Path = OUT_PATH) -> int:
    """生成单例文件。

    :param json_path: 码点表路径。
    :param out_path: 输出路径。
    :returns: 生成的图标数量。
    """
    icons: dict[str, int] = json.loads(json_path.read_text(encoding='utf-8'))

    lines = [
        '// AUTO-GENERATED — do not edit.',
        '// Regenerate: python -m kotonebot.app.ui.scripts.generate_fluent_icons_qml',
        'pragma Singleton',
        'import QtQuick',
        '',
        'QtObject {',
        '    readonly property string family: "FluentSystemIcons-Regular"',
    ]
    for key, codepoint in sorted(icons.items()):
        lines.append(f'    readonly property string {to_property_name(key)}: "{to_escape(codepoint)}"')
    lines.append('}')
    out_path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return len(icons)


if __name__ == '__main__':
    count = generate()
    print(f'Wrote {OUT_PATH} ({count} icons)')
