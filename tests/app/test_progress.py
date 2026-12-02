"""进度上报单测。"""

import unittest

from kotonebot.app.progress import (
    ErrorRef,
    MessageRef,
    PhaseRef,
    ProgressHub,
    TaskProgressEvent,
    TaskReporter,
)


class TestProgress(unittest.TestCase):
    """进度事件只携带引用，快照保留最新状态。"""

    def test_message_and_phase(self) -> None:
        hub = ProgressHub()
        events: list[TaskProgressEvent] = []
        hub.subscribe(events.append)
        reporter = TaskReporter(hub, 'run', 'a')
        with reporter.phase(MessageRef('phase.test'), total=2) as phase:
            phase.step(MessageRef('step.one'))
        reporter.finished()
        self.assertEqual(
            tuple(event.kind for event in events),
            ('phase_enter', 'step', 'phase_exit', 'finished'),
        )
        self.assertEqual([event.seq for event in events], [1, 2, 3, 4])
        snapshot = hub.snapshot()['a']
        self.assertEqual(snapshot.status, 'finished')
        self.assertEqual(snapshot.percent, 100)
        self.assertEqual(snapshot.phase_path, (PhaseRef(MessageRef('phase.test'), 1, 2),))

    def test_failed_carries_error_ref(self) -> None:
        hub = ProgressHub()
        reporter = TaskReporter(hub, 'run', 'a')
        reporter.started(run_total_tasks=1, run_completed_tasks=0)
        reporter.failed(ErrorRef('error.test', {'text': 'boom'}))
        snapshot = hub.snapshot()['a']
        self.assertEqual(snapshot.status, 'failed')
        self.assertEqual(snapshot.error, ErrorRef('error.test', {'text': 'boom'}))

    def test_subscriber_exception_is_isolated(self) -> None:
        hub = ProgressHub()

        def bad(_event: TaskProgressEvent) -> None:
            raise RuntimeError('bad subscriber')

        received: list[TaskProgressEvent] = []
        hub.subscribe(bad)
        hub.subscribe(received.append)
        hub.publish(TaskProgressEvent('run', 'a', 'started', 1, 0.0))
        self.assertEqual(len(received), 1)


if __name__ == '__main__':
    unittest.main()
