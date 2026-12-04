"""执行编排单测：终态保证、错误策略、等待与控制。"""

import threading
import unittest
from typing import cast

from kotonebot.app import RunHooks, RunOutcome, RunRequest, TaskResult, TaskRunner, TaskSpec
from kotonebot.backend.context import get_context, init_context, vars
from kotonebot.client import Device
from kotonebot.errors import StopCurrentTask


class _StubDevice:
    """只记录生命周期的假设备。"""

    def __init__(self, start_error: Exception | None = None) -> None:
        self.start_error = start_error
        self.started = False
        self.stopped = False

    def start(self) -> None:
        if self.start_error is not None:
            raise self.start_error
        self.started = True

    def stop(self) -> None:
        self.stopped = True


def _spec(task_id: str, func) -> TaskSpec:
    return TaskSpec(task_id, task_id, '', func)


class TestTaskRunner(unittest.TestCase):
    """runner 的终态保证与错误策略。"""

    def setUp(self) -> None:
        self.device = _StubDevice()
        init_context(force=True, target_device=cast(Device, self.device))
        vars.flow.reset()

    def _runner(self, device: _StubDevice | None = None) -> TaskRunner:
        return TaskRunner(lambda: cast(Device, device or self.device))

    def test_run_success_and_hooks(self) -> None:
        order: list[str] = []
        finished: list[RunOutcome] = []
        request = RunRequest(
            tasks=(_spec('a', lambda: order.append('a')), _spec('b', lambda: order.append('b'))),
            hooks=RunHooks(
                on_thread_start=lambda: order.append('thread'),
                on_context_ready=lambda: order.append('context'),
                on_task_start=lambda spec: order.append(f'start:{spec.id}'),
                on_task_finish=lambda result: order.append(f'finish:{result.task.id}'),
                on_finish=finished.append,
            ),
        )
        outcome = self._runner().run(request)
        self.assertEqual(outcome.reason, 'completed')
        self.assertEqual(tuple(result.status for result in outcome.results), ('success', 'success'))
        self.assertEqual(order[0], 'thread')
        self.assertIn('context', order)
        self.assertTrue(self.device.started)
        self.assertTrue(self.device.stopped)
        self.assertEqual(len(finished), 1)
        self.assertIs(finished[0], outcome)

    def test_target_screenshot_interval_reaches_context(self) -> None:
        seen: list[float | None] = []

        def check_interval() -> None:
            context = get_context()
            assert context is not None
            seen.append(context.device.target_screenshot_interval)

        outcome = self._runner().run(RunRequest(
            tasks=(_spec('a', check_interval),),
            target_screenshot_interval=0.5,
        ))
        self.assertEqual(outcome.reason, 'completed')
        self.assertEqual(seen, [0.5])

    def test_device_factory_failure_still_settles(self) -> None:
        error = ValueError('factory failed')
        finished: list[RunOutcome] = []

        def fail_factory() -> Device:
            raise error

        runner = TaskRunner(fail_factory)
        outcome = runner.run(RunRequest(tasks=(), hooks=RunHooks(on_finish=finished.append)))
        self.assertEqual(outcome.reason, 'error')
        self.assertIs(outcome.exception, error)
        self.assertEqual(len(finished), 1)
        with self.assertRaises(ValueError):
            outcome.raise_if_failed()

    def test_device_start_failure_still_settles(self) -> None:
        error = OSError('start failed')
        device = _StubDevice(start_error=error)
        finished: list[RunOutcome] = []
        outcome = self._runner(device).run(RunRequest(tasks=(), hooks=RunHooks(on_finish=finished.append)))
        self.assertEqual(outcome.reason, 'error')
        self.assertIs(outcome.exception, error)
        self.assertEqual(len(finished), 1)

    def test_error_policy_stop(self) -> None:
        executed: list[str] = []
        failure = RuntimeError('boom')

        def fail() -> None:
            executed.append('a')
            raise failure

        request = RunRequest(
            tasks=(_spec('a', fail), _spec('b', lambda: executed.append('b'))),
            error_policy='stop',
        )
        outcome = self._runner().run(request)
        self.assertEqual(executed, ['a'])
        self.assertEqual(outcome.reason, 'error')
        self.assertEqual(tuple(result.status for result in outcome.results), ('failed',))
        self.assertIs(outcome.results[0].error, failure)
        with self.assertRaises(RuntimeError):
            outcome.raise_if_failed()

    def test_error_policy_continue(self) -> None:
        executed: list[str] = []

        def fail() -> None:
            executed.append('a')
            raise RuntimeError('boom')

        request = RunRequest(
            tasks=(_spec('a', fail), _spec('b', lambda: executed.append('b'))),
            error_policy='continue',
        )
        outcome = self._runner().run(request)
        self.assertEqual(executed, ['a', 'b'])
        self.assertEqual(outcome.reason, 'error')
        self.assertEqual(
            tuple(result.status for result in outcome.results),
            ('failed', 'success'),
        )

    def test_stop_current_task_is_skipped(self) -> None:
        def skip() -> None:
            raise StopCurrentTask()

        outcome = self._runner().run(RunRequest(tasks=(_spec('a', skip), _spec('b', lambda: None))))
        self.assertEqual(outcome.reason, 'completed')
        self.assertEqual(
            tuple(result.status for result in outcome.results),
            ('skipped', 'success'),
        )

    def test_hook_exception_does_not_affect_outcome(self) -> None:
        def bad_hook(_spec: TaskSpec) -> None:
            raise RuntimeError('hook failed')

        outcome = self._runner().run(RunRequest(
            tasks=(_spec('a', lambda: None),),
            hooks=RunHooks(on_task_start=bad_hook),
        ))
        self.assertEqual(outcome.reason, 'completed')
        self.assertEqual(outcome.results[0].status, 'success')

    def test_wait_timeout(self) -> None:
        gate = threading.Event()
        handle = self._runner().start(RunRequest(tasks=(_spec('a', gate.wait),)))
        try:
            with self.assertRaises(TimeoutError):
                handle.wait(0.01)
            self.assertTrue(handle.is_running)
        finally:
            gate.set()
        outcome = handle.wait(5)
        self.assertEqual(outcome.reason, 'completed')
        self.assertFalse(handle.is_running)

    def test_interrupt_before_context_ready(self) -> None:
        gate = threading.Event()
        executed: list[str] = []

        def factory() -> Device:
            gate.wait(5)
            return cast(Device, self.device)

        handle = TaskRunner(factory).start(RunRequest(tasks=(_spec('a', lambda: executed.append('a')),)))
        handle.interrupt()
        gate.set()
        outcome = handle.wait(5)
        self.assertEqual(outcome.reason, 'user_request')
        self.assertEqual(executed, [])

    def test_result_is_frozen(self) -> None:
        result = TaskResult(_spec('a', lambda: None), 'success', None, 0.0, 1.0)
        with self.assertRaises(Exception):
            result.status = 'failed'  # type: ignore[misc]


if __name__ == '__main__':
    unittest.main()
