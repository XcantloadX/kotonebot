"""外壳 Qt 层单测。全部在 offscreen 平台运行。"""

import os
import threading
import unittest
from datetime import datetime

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtGui import QGuiApplication  # noqa: E402

from kotonebot.app.progress import ProgressHub, TaskReporter  # noqa: E402
from kotonebot.app.schedule import ScheduleEntry, ScheduleTrigger  # noqa: E402
from kotonebot.app.ui import BootStage, TaskLaunchPolicy, TaskItem  # noqa: E402
from kotonebot.app.ui.launch import TaskLauncher  # noqa: E402
from kotonebot.app.ui.platform import geometry, window  # noqa: E402
from kotonebot.app.ui.qt.boot import BootPipeline  # noqa: E402
from kotonebot.app.ui.qt.logging import LogBridge, LogRouter  # noqa: E402
from kotonebot.app.ui.qt.modal import ModalController, NoticeController  # noqa: E402
from kotonebot.app.ui.qt.progress import ProgressBridge  # noqa: E402
from kotonebot.app.ui.qt.run import RunController  # noqa: E402
from kotonebot.app.ui.qt.schedule import ScheduleTicker  # noqa: E402
from kotonebot.app.ui.qt.tabs import TabRegistry  # noqa: E402

from .fakes import (  # noqa: E402
    FakeRunControl,
    FakeScheduleStore,
    FakeScheduleTarget,
    FakeTaskSource,
    make_manifest,
)

APP = QGuiApplication.instance() or QGuiApplication([])
"""offscreen 应用实例，Qt 对象都要求它存在。"""


class TestRunController(unittest.TestCase):
    """运行控制的界面不变式。"""

    def test_idle_controls_are_noops(self) -> None:
        control = FakeRunControl()
        runner = RunController(control)
        runner.stop()
        runner.pause()
        runner.resume()
        self.assertEqual(control.stopped, 0)
        self.assertEqual(control.paused_calls, 0)
        self.assertEqual(control.resumed_calls, 0)

    def test_second_start_is_rejected(self) -> None:
        control = FakeRunControl()
        runner = RunController(control)
        runner.start_all()
        with self.assertRaises(RuntimeError):
            runner.start_all()


class TestTaskLauncher(unittest.TestCase):
    """三种启动形态。"""

    def _launcher(self, tasks: tuple[TaskItem, ...], **kwargs: object) -> tuple[TaskLauncher, FakeRunControl]:
        control = FakeRunControl()
        return TaskLauncher(FakeTaskSource(tasks), control, **kwargs), control  # type: ignore[arg-type]

    def test_direct_starts_immediately(self) -> None:
        launcher, control = self._launcher((TaskItem(id='a', name='A'),))
        launcher.launch('a')
        self.assertEqual(control.started_tasks, ['a'])

    def test_confirm_waits_for_callback(self) -> None:
        calls: list[tuple[str, str]] = []

        def confirm(title: str, content: str, action: object) -> None:
            calls.append((title, content))
            action()  # type: ignore[operator]

        launcher, control = self._launcher(
            (TaskItem(id='a', name='A', policy=TaskLaunchPolicy('confirm', 'ui.confirm', 'ui.unsaved.content')),),
            confirm=confirm,
        )
        launcher.launch('a')
        self.assertEqual(len(calls), 1)
        self.assertEqual(control.started_tasks, ['a'])

    def test_configure_without_port_raises(self) -> None:
        launcher, _ = self._launcher(
            (TaskItem(id='a', name='A', policy=TaskLaunchPolicy('configure', configure_component='x.qml')),)
        )
        with self.assertRaises(ValueError):
            launcher.launch('a')

    def test_toggleable_guard(self) -> None:
        launcher, _ = self._launcher((TaskItem(id='a', name='A'),))
        with self.assertRaises(ValueError):
            launcher.set_enabled('a', True)


class TestTabRegistry(unittest.TestCase):
    """tab 生命周期与编排水面。"""

    def test_session_lifecycle_order(self) -> None:
        events: list[str] = []
        manifest = make_manifest(sessions=lambda profile: self._session(profile, events))
        tabs = TabRegistry(manifest)
        index = tabs.open('default')
        self.assertEqual(index, 0)
        self.assertTrue(tabs.close(0))
        self.assertEqual(events, ['start:default', 'shutdown:default'])

    def test_open_same_profile_twice_reuses_tab(self) -> None:
        manifest = make_manifest()
        tabs = TabRegistry(manifest)
        first = tabs.open('default')
        second = tabs.open('default')
        self.assertEqual(first, second)
        self.assertEqual(tabs.count, 1)

    def test_missing_controller_returns_none(self) -> None:
        tabs = TabRegistry(make_manifest())
        tabs.open('default')
        self.assertIsNone(tabs.ctrlAt(0, 'settings'))
        self.assertFalse(tabs.hasUnsavedChanges(0))

    @staticmethod
    def _session(profile: str, events: list[str]) -> object:
        from .fakes import FakeSession

        return FakeSession(profile, events)


class TestBootPipeline(unittest.TestCase):
    """启动阶段语义。"""

    def _pipeline(self, stages: tuple[BootStage, ...]) -> BootPipeline:
        return BootPipeline(stages, make_manifest().texts)

    def test_required_failure_stops_pipeline(self) -> None:
        ran: list[str] = []

        def boom() -> None:
            raise RuntimeError('坏')

        pipeline = self._pipeline((
            BootStage(key='first', run=boom, required=True),
            BootStage(key='second', run=lambda: ran.append('second')),
        ))
        ready: list[bool] = []
        pipeline.stateChanged.connect(lambda state: ready.append(state == 'ready'))
        self.assertFalse(pipeline.run_now())
        self.assertEqual(ran, [])
        self.assertEqual(pipeline.state, 'failed')
        self.assertNotIn(True, ready)

    def test_optional_failure_continues(self) -> None:
        ran: list[str] = []

        def boom() -> None:
            raise RuntimeError('坏')

        pipeline = self._pipeline((
            BootStage(key='first', run=boom),
            BootStage(key='second', run=lambda: ran.append('second')),
        ))
        self.assertTrue(pipeline.run_now())
        self.assertEqual(ran, ['second'])
        self.assertEqual(pipeline.state, 'ready')

    def test_ready_only_after_all_stages(self) -> None:
        order: list[str] = []

        pipeline = self._pipeline((
            BootStage(key='a', run=lambda: order.append('a')),
            BootStage(key='b', run=lambda: order.append('b')),
        ))
        pipeline.stateChanged.connect(lambda state: order.append(state))
        pipeline.run_now()
        self.assertEqual(order[-1], 'ready')
        self.assertEqual(order.count('ready'), 1)
        self.assertEqual([item for item in order if item in ('a', 'b')], ['a', 'b'])


class TestModalAndNotice(unittest.TestCase):
    """弹窗与轻提示的队列语义。"""

    def test_second_modal_waits_in_queue(self) -> None:
        modal = ModalController()
        modal.show('t1', 'c1')
        modal.show('t2', 'c2')
        self.assertEqual(modal.title, 't1')
        self.assertEqual(modal.pending(), 1)
        modal.respond('ok')
        self.assertEqual(modal.title, 't2')

    def test_callback_receives_button_value(self) -> None:
        modal = ModalController()
        received: list[str] = []
        modal.show('t', 'c', [{'text': 'OK', 'value': 'ok'}, {'text': '不', 'value': 'no'}], callback=received.append)
        modal.respond('no')
        self.assertEqual(received, ['no'])

    def test_dismiss_uses_dismiss_value(self) -> None:
        modal = ModalController()
        received: list[str] = []
        modal.show('t', 'c', dismiss_value='cancel', callback=received.append)
        modal.dismiss()
        self.assertEqual(received, ['cancel'])

    def test_notice_drops_oldest_beyond_limit(self) -> None:
        notice = NoticeController()
        for index in range(6):
            notice.show(f'n{index}')
        self.assertEqual(notice.items, ['n1', 'n2', 'n3', 'n4', 'n5'])


class TestProgressBridge(unittest.TestCase):
    """进度渲染。"""

    def setUp(self) -> None:
        self.hub = ProgressHub()
        self.texts = make_manifest().texts
        self.bridge = ProgressBridge(self.hub, self.texts)
        self.reporter = TaskReporter(self.hub, 'run', 'task')

    def test_phase_and_percent_then_finished(self) -> None:
        self.reporter.started()
        with self.reporter.phase('抽卡', total=2) as phase:
            phase.step()
            phase.step()
        self.assertIn('抽卡', self.bridge.statusText)
        self.assertIn('2/2', self.bridge.statusText)
        self.reporter.finished()
        self.assertEqual(self.bridge.progressPercent, 100)
        self.assertEqual(self.bridge.lastErrorText, '')

    def test_language_switch_rerenders_without_event(self) -> None:
        self.reporter.started()
        with self.reporter.phase('抽卡', total=1):
            pass
        before = self.bridge.statusText
        self.texts.overlay['en_US'] = {
            'progress.phase_completed': '{name} finished',
            'progress.phase_started': '{name} started',
        }
        self.bridge.set_language('en_US')
        self.assertNotEqual(before, self.bridge.statusText)
        self.assertIn('finished', self.bridge.statusText)

    def test_seq_gap_is_tolerated(self) -> None:
        from kotonebot.app.progress import MessageRef, TaskProgressEvent

        self.reporter.started()
        event = TaskProgressEvent(
            run_id='run', task_id='task', kind='message', seq=9, at=0.0,
            message=MessageRef('text.literal', {'text': '跳号'}), percent=40,
        )
        self.hub.publish(event)
        self.assertEqual(self.bridge.progressPercent, 40)
        self.assertIn('跳号', self.bridge.statusText)


class TestLogRouter(unittest.TestCase):
    """按线程路由。"""

    def test_logs_go_to_bound_bridge(self) -> None:
        import logging

        router = LogRouter()
        router.setFormatter(logging.Formatter('%(message)s'))
        logger = logging.getLogger('shell-test-router')
        logger.addHandler(router)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        first = LogBridge()
        second = LogBridge()
        seen: dict[str, list[str]] = {'first': [], 'second': []}
        first.textWritten.connect(lambda text, stream: seen['first'].append(text))
        second.textWritten.connect(lambda text, stream: seen['second'].append(text))

        def worker(bridge: LogBridge, name: str) -> None:
            token = router.bind(bridge)
            logger.info(name)
            router.unbind(token)

        threads = [
            threading.Thread(target=worker, args=(first, 'one')),
            threading.Thread(target=worker, args=(second, 'two')),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        APP.processEvents()
        self.assertEqual(seen['first'], ['one\n'])
        self.assertEqual(seen['second'], ['two\n'])
        logger.removeHandler(router)

    def test_unbound_thread_is_silent(self) -> None:
        import logging

        router = LogRouter()
        bridge = LogBridge()
        received: list[str] = []
        bridge.textWritten.connect(lambda text, stream: received.append(text))
        router.emit(logging.LogRecord('x', logging.INFO, __file__, 1, 'no bridge', None, None))
        self.assertEqual(received, [])


class TestScheduleTicker(unittest.TestCase):
    """定时心跳。"""

    def _ticker(self, entries: tuple[ScheduleEntry, ...], target: FakeScheduleTarget,
                now: datetime, interval: int = 30_000) -> tuple[ScheduleTicker, FakeScheduleStore]:
        store = FakeScheduleStore(entries)
        ticker = ScheduleTicker(store, target, interval, clock=lambda: now)
        return ticker, store

    def test_interval_is_thirty_seconds(self) -> None:
        entry = ScheduleEntry(target='default', trigger=ScheduleTrigger(time='04:00'))
        ticker, _ = self._ticker((entry,), FakeScheduleTarget(), datetime(2026, 1, 15, 10, 0))
        self.assertEqual(ticker.intervalMs, 30_000)

    def test_skip_outside_window(self) -> None:
        entry = ScheduleEntry(target='default', trigger=ScheduleTrigger(time='10:00'))
        target = FakeScheduleTarget()
        ticker, _ = self._ticker((entry,), target, datetime(2026, 1, 15, 10, 30))
        ticker.start()
        self.assertEqual(ticker.tick(), 0)

    def test_success_writes_last_run(self) -> None:
        entry = ScheduleEntry(target='default', trigger=ScheduleTrigger(time='10:00'))
        target = FakeScheduleTarget()
        now = datetime(2026, 1, 15, 10, 1)
        ticker, store = self._ticker((entry,), target, now)
        ticker.start()
        self.assertEqual(ticker.tick(), 1)
        self.assertIsNotNone(store.entries[0].last_run)
        self.assertGreaterEqual(datetime.fromisoformat(store.entries[0].last_run), now)

    def test_failure_writes_attempt_only(self) -> None:
        entry = ScheduleEntry(target='default', trigger=ScheduleTrigger(time='10:00'))
        target = FakeScheduleTarget(fail=True)
        now = datetime(2026, 1, 15, 10, 1)
        ticker, store = self._ticker((entry,), target, now)
        ticker.start()
        self.assertEqual(ticker.tick(), 0)
        self.assertIsNotNone(store.entries[0].last_attempt)
        self.assertIsNone(store.entries[0].last_run)

    def test_busy_profile_is_skipped_others_continue(self) -> None:
        busy = ScheduleEntry(target='default', trigger=ScheduleTrigger(time='10:00'))
        free = ScheduleEntry(target='other', trigger=ScheduleTrigger(time='10:00'))
        target = FakeScheduleTarget(busy={'default'})
        ticker, _ = self._ticker((busy, free), target, datetime(2026, 1, 15, 10, 1))
        ticker.start()
        self.assertEqual(ticker.tick(), 1)
        self.assertEqual([item[0] for item in target.starts], ['other'])

    def test_entries_changed_after_write(self) -> None:
        entry = ScheduleEntry(target='default', trigger=ScheduleTrigger(time='10:00'))
        ticker, store = self._ticker((entry,), FakeScheduleTarget(), datetime(2026, 1, 15, 10, 1))
        counter: list[int] = []
        ticker.entriesChanged.connect(lambda: counter.append(store.writes))
        ticker.start()
        ticker.tick()
        self.assertEqual(counter, [1])

    def test_stop_prevents_firing(self) -> None:
        entry = ScheduleEntry(target='default', trigger=ScheduleTrigger(time='10:00'))
        target = FakeScheduleTarget()
        ticker, _ = self._ticker((entry,), target, datetime(2026, 1, 15, 10, 1))
        ticker.start()
        ticker.stop()
        self.assertEqual(ticker.tick(), 0)
        self.assertEqual(target.starts, [])


class TestPlatform(unittest.TestCase):
    """平台层与几何常量。"""

    def test_title_bar_height_is_sum_of_parts(self) -> None:
        self.assertEqual(
            geometry.TITLE_BAR_HEIGHT,
            geometry.TITLE_BAR_STRIP_HEIGHT + geometry.TITLE_BAR_ROW_HEIGHT,
        )

    def test_geometry_values(self) -> None:
        self.assertEqual(geometry.TITLE_BAR_STRIP_HEIGHT, 8)
        self.assertEqual(geometry.TITLE_BAR_ROW_HEIGHT, 34)
        self.assertEqual(geometry.TITLE_BAR_HEIGHT, 42)
        self.assertEqual(geometry.WINDOW_BUTTON_WIDTH, 46)
        self.assertEqual(geometry.RESIZE_EDGE_WIDTH, 4)

    def test_window_module_exports_are_safe_to_reference(self) -> None:
        self.assertEqual(window.resolve_window_style('solid'), 'solid')
        self.assertEqual(window.resolve_window_style('unknown'), 'mica' if window.is_windows_11() else 'solid')


if __name__ == '__main__':
    unittest.main()
