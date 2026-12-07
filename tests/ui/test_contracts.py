"""契约层单测。不依赖 Qt。"""

import unittest

from kotonebot.app.progress import ErrorRef, MessageRef, ProgressHub
from kotonebot.app.ui import TaskItem, TaskLaunchPolicy, TextResolver
from kotonebot.app.ui.i18n import DEFAULTS

from .fakes import FakeScheduleStore, FakeTaskSource, make_manifest


class TestManifest(unittest.TestCase):
    """清单校验。"""

    def test_missing_app_id_rejected(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            make_manifest(app_id='')
        self.assertIn('app_id', str(ctx.exception))

    def test_duplicate_page_key_rejected(self) -> None:
        from kotonebot.app.ui import ShellPage

        with self.assertRaises(ValueError):
            make_manifest(pages=(
                ShellPage(key='a', title_key='nav.overview', source='a.qml'),
                ShellPage(key='a', title_key='nav.tasks', source='b.qml'),
            ))

    def test_schedule_pair_must_be_complete(self) -> None:
        with self.assertRaises(ValueError):
            make_manifest(schedule_store=FakeScheduleStore())

    def test_page_lookup(self) -> None:
        manifest = make_manifest()
        self.assertEqual(manifest.page('overview').source, 'overview.qml')


class TestTaskProjection(unittest.TestCase):
    """任务投影与启动形态。"""

    def test_declaration_order_is_preserved(self) -> None:
        source = FakeTaskSource()
        self.assertEqual([item.id for item in source.tasks()], ['a', 'b', 'c'])

    def test_configure_without_component_rejected(self) -> None:
        with self.assertRaises(ValueError):
            TaskLaunchPolicy(mode='configure')

    def test_confirm_without_texts_rejected(self) -> None:
        with self.assertRaises(ValueError):
            TaskLaunchPolicy(mode='confirm')

    def test_missing_enabled_means_not_toggleable(self) -> None:
        self.assertFalse(TaskItem(id='c', name='C').toggleable)
        self.assertTrue(TaskItem(id='a', name='A', enabled=True).toggleable)


class TestTextResolver(unittest.TestCase):
    """文案解析。"""

    def setUp(self) -> None:
        self.resolver = TextResolver(DEFAULTS, {'zh_CN': {'test.name': '测试应用'}})

    def test_unknown_key_returns_key(self) -> None:
        self.assertEqual(self.resolver.resolve('no.such.key'), 'no.such.key')

    def test_overlay_wins_over_defaults(self) -> None:
        resolver = TextResolver({'ui.ok': 'shell'}, {'zh_CN': {'ui.ok': 'app'}})
        self.assertEqual(resolver.resolve('ui.ok'), 'app')

    def test_language_falls_back_to_default(self) -> None:
        resolver = TextResolver(DEFAULTS, {'en_US': {'ui.ok': 'OK'}})
        resolver.set_language('en_US')
        self.assertEqual(resolver.resolve('ui.ok'), 'OK')
        self.assertEqual(resolver.resolve('ui.cancel'), '取消')
        resolver.set_language('fr_FR')
        self.assertEqual(resolver.resolve('ui.cancel'), '取消')

    def test_message_ref_renders_params(self) -> None:
        ref = MessageRef('progress.phase_started', {'name': '抽卡'})
        self.assertEqual(self.resolver.resolve_ref(ref), '进入 抽卡')

    def test_nested_ref_is_resolved(self) -> None:
        ref = MessageRef('progress.phase_started', {'name': MessageRef('test.name')})
        self.assertEqual(self.resolver.resolve_ref(ref), '进入 测试应用')

    def test_error_ref_shares_rendering(self) -> None:
        ref = ErrorRef('progress.phase_started', {'name': '抽卡'})
        self.assertEqual(
            self.resolver.resolve_ref(ref),
            self.resolver.resolve_ref(MessageRef('progress.phase_started', {'name': '抽卡'})),
        )


class TestProgressHubContract(unittest.TestCase):
    """外壳消费进度事件的前置条件。"""

    def test_hub_snapshot_tracks_latest_event(self) -> None:
        from kotonebot.app.progress import TaskReporter

        hub = ProgressHub()
        reporter = TaskReporter(hub, 'run', 'task')
        reporter.started()
        with reporter.phase(MessageRef('test.name'), total=2) as phase:
            phase.step()
        snapshot = hub.snapshot()['task']
        self.assertEqual(snapshot.phase.key, 'test.name')
        self.assertEqual(snapshot.current_steps, 1)
        self.assertEqual(snapshot.total_steps, 2)


if __name__ == '__main__':
    unittest.main()
