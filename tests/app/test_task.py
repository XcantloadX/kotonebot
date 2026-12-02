"""任务目录单测。"""

import unittest

from kotonebot.app import TaskCatalog, TaskSpec
from kotonebot.errors import TaskAlreadyRegisteredError, TaskNotFoundError


class TestTaskCatalog(unittest.TestCase):
    """任务目录按 id 索引、按注册顺序解析。"""

    def setUp(self) -> None:
        self.catalog = TaskCatalog()

    def test_get_by_id(self) -> None:
        spec = TaskSpec('a', '任务A', '', lambda: None)
        self.catalog.register(spec)
        self.assertIs(self.catalog.get('a'), spec)
        with self.assertRaises(TaskNotFoundError):
            self.catalog.get('missing')

    def test_duplicate_id_is_rejected(self) -> None:
        self.catalog.register(TaskSpec('a', '任务A', '', lambda: None))
        with self.assertRaises(TaskAlreadyRegisteredError):
            self.catalog.register(TaskSpec('a', '任务B', '', lambda: None))

    def test_resolve_filters_manual_and_disabled(self) -> None:
        self.catalog.register(TaskSpec('a', 'A', '', lambda: None))
        self.catalog.register(TaskSpec('b', 'B', '', lambda: None, enabled=lambda config: config))
        self.catalog.register(TaskSpec('c', 'C', '', lambda: None, enabled=lambda config: not config))
        self.catalog.register(TaskSpec('d', 'D', '', lambda: None, manual=True))
        self.assertEqual(
            tuple(spec.id for spec in self.catalog.resolve(True)),
            ('a', 'b'),
        )
        self.assertEqual(
            tuple(spec.id for spec in self.catalog.resolve(False)),
            ('a', 'c'),
        )

    def test_all_preserves_registration_order(self) -> None:
        self.catalog.register(TaskSpec('b', 'B', '', lambda: None))
        self.catalog.register(TaskSpec('a', 'A', '', lambda: None))
        self.assertEqual(tuple(spec.id for spec in self.catalog.all()), ('b', 'a'))


if __name__ == '__main__':
    unittest.main()
