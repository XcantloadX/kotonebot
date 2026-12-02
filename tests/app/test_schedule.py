"""定时触发纯函数单测。"""

import unittest
from datetime import datetime

from kotonebot.app.schedule import (
    ScheduleEntry,
    ScheduleTrigger,
    compute_next_run,
    due_entries,
    format_trigger_desc,
    should_fire,
)


class TestSchedule(unittest.TestCase):
    """触发窗口与补跑策略。"""

    def test_compute_next_run(self) -> None:
        entry = ScheduleEntry(target='default', trigger=ScheduleTrigger(time='04:00'))
        self.assertEqual(
            compute_next_run(entry, datetime(2026, 1, 15, 10, 0)),
            datetime(2026, 1, 16, 4, 0),
        )

    def test_skip_outside_window(self) -> None:
        entry = ScheduleEntry(target='default', trigger=ScheduleTrigger(time='10:00'))
        self.assertFalse(should_fire(entry, datetime(2026, 1, 16, 10, 5)))

    def test_run_once_catches_up(self) -> None:
        entry = ScheduleEntry(target='default', trigger=ScheduleTrigger(time='10:00'), catch_up='run_once')
        self.assertTrue(should_fire(entry, datetime(2026, 1, 16, 10, 30)))

    def test_attempt_blocks_retry(self) -> None:
        entry = ScheduleEntry(
            target='default', trigger=ScheduleTrigger(time='10:00'),
            catch_up='run_once', last_attempt='2026-01-16T10:00:05',
        )
        self.assertFalse(should_fire(entry, datetime(2026, 1, 16, 10, 1)))

    def test_due_entries_preserves_order(self) -> None:
        a = ScheduleEntry(target='a', trigger=ScheduleTrigger(time='10:00'))
        b = ScheduleEntry(target='b', trigger=ScheduleTrigger(time='10:00'))
        now = datetime(2026, 1, 16, 10, 1)
        self.assertEqual(due_entries((a, b), now), (a, b))

    def test_format_trigger_desc(self) -> None:
        entry = ScheduleEntry(
            target='default', trigger=ScheduleTrigger(type='weekly', time='12:30', weekdays=[0, 4]),
        )
        self.assertEqual(format_trigger_desc(entry), '周一、周五 12:30')


if __name__ == '__main__':
    unittest.main()
