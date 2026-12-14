"""定时调度：心跳由外壳持有，条目形状由应用决定。"""

import json
import logging
from datetime import datetime
from typing import Callable

from PySide6.QtCore import QObject, Property, QTimer, Signal, Slot

from kotonebot.app.schedule import (
    ScheduleEntry,
    compute_next_run,
    due_entries,
    format_trigger_desc,
)
from kotonebot.app.schedule import _parse_time

from ..contracts.schedule import ScheduleStore, ScheduleTarget

# 星期几到文案键后缀的映射（与核心 ``_WEEKDAY_NAMES`` 的编号一致）。
_WEEKDAY_KEYS = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')

logger = logging.getLogger(__name__)


class ScheduleTicker(QObject):
    """按固定间隔检查到期条目并驱动执行。"""

    entriesChanged = Signal()
    runningChanged = Signal(bool)

    def __init__(
        self,
        store: ScheduleStore,
        target: ScheduleTarget,
        interval_ms: int = 30_000,
        clock: Callable[[], datetime] | None = None,
        parent: QObject | None = None,
    ) -> None:
        """
        :param store: 条目读写面。
        :param target: 执行落点。
        :param interval_ms: 心跳间隔。
        :param clock: 时钟，便于测试注入。
        :param parent: 父对象。
        """
        super().__init__(parent)
        self._store = store
        self._target = target
        self._clock = clock or datetime.now
        self._running = False
        self._timer = QTimer(self)
        self._timer.setInterval(interval_ms)
        self._timer.timeout.connect(self.on_timeout)
        self._last_fired = 0

    @Property(int, constant=True)
    def intervalMs(self) -> int:
        """心跳间隔毫秒。"""
        return self._timer.interval()

    @Property(bool, notify=runningChanged)
    def running(self) -> bool:
        """是否在调度中。"""
        return self._running

    def start(self) -> None:
        """开始调度。重复调用安全。"""
        if self._running:
            return
        self._running = True
        self._timer.start()
        self.runningChanged.emit(True)

    def stop(self) -> None:
        """停止调度。重复调用安全。"""
        if not self._running:
            return
        self._running = False
        self._timer.stop()
        self.runningChanged.emit(False)

    @Slot()
    def on_timeout(self) -> None:
        """QTimer 超时入口。"""
        self.tick()

    def tick(self, now: datetime | None = None) -> int:
        """检查并触发到期条目。

        :param now: 当前时刻，None 表示取注入时钟。
        :returns: 实际触发的条目数。
        """
        if not self._running:
            return 0
        moment = now or self._clock()
        entries = list(self._store.read())
        due = due_entries(entries, moment)
        fired = 0
        changed = False
        for entry in due:
            try:
                if self._target.is_busy(entry.target):
                    continue
            except Exception:
                logger.exception('调度目标忙检查失败：%s', entry.target)
                continue
            updated = entry.model_copy(update={'last_attempt': moment.isoformat()})
            try:
                self._target.start(entry.target, entry.id)
            except Exception:
                logger.exception('定时执行失败：%s', entry.id)
                self._replace(entries, updated)
                changed = True
                continue
            updated = updated.model_copy(update={'last_run': moment.isoformat()})
            self._replace(entries, updated)
            changed = True
            fired += 1
        if changed:
            self._store.write(tuple(entries))
            self._last_fired = fired
            self.entriesChanged.emit()
        return fired

    @staticmethod
    def _replace(entries: list[ScheduleEntry], updated: ScheduleEntry) -> None:
        """按 id 就地替换条目。"""
        for index, entry in enumerate(entries):
            if entry.id == updated.id:
                entries[index] = updated
                return


class ScheduleController(QObject):
    """定时条目的界面侧增删改查。"""

    entriesChanged = Signal()

    def __init__(
        self,
        store: ScheduleStore,
        ticker: ScheduleTicker | None = None,
        profiles: object | None = None,
        parent: QObject | None = None,
        texts: object | None = None,
    ) -> None:
        """
        :param store: 条目读写面。
        :param ticker: 心跳，写回后由它统一发信号。
        :param profiles: 可选的 profile 列表来源，用于给对话框提供可选项。
        :param parent: 父对象。
        :param texts: 文案解析器，用于触发描述的本地化。
        """
        super().__init__(parent)
        self._store = store
        self._ticker = ticker
        self._profiles = profiles
        self._texts = texts

    def _trigger_desc(self, entry: ScheduleEntry) -> str:
        """触发描述：走文案键按当前语言生成，与 ``format_trigger_desc`` 的 zh 结果一致。"""
        hour, minute = _parse_time(entry.trigger.time)
        time_str = f'{hour:02d}:{minute:02d}'
        if self._texts is None:
            return format_trigger_desc(entry)
        if entry.trigger.type != 'daily':
            weekdays = sorted(entry.trigger.weekdays)
            if weekdays:
                names = [
                    self._texts.resolve(f'schedule.weekday.{_WEEKDAY_KEYS[d]}')
                    for d in weekdays
                    if 0 <= d <= 6
                ]
                return f'{self._texts.resolve("schedule.weekdaySep").join(names)} {time_str}'
        return f'{self._texts.resolve("schedule.trigger.daily")} {time_str}'

    def entries(self) -> list[ScheduleEntry]:
        """读取全部条目。"""
        return list(self._store.read())

    @Property(list, notify=entriesChanged)
    def entriesJson(self) -> list[dict[str, object]]:
        """供 QML 使用的条目列表。"""
        return [
            {
                'id': entry.id,
                'name': entry.name,
                'target': entry.target,
                'enabled': entry.enabled,
                'triggerText': self._trigger_desc(entry),
                'nextRun': compute_next_run(entry, datetime.now()).isoformat(timespec='minutes'),
            }
            for entry in self._store.read()
        ]

    @Property(list, notify=entriesChanged)
    def entries(self) -> list[dict[str, object]]:
        """对话框形状的条目列表：字段名保持应用既有约定。"""
        items: list[dict[str, object]] = []
        for entry in self._store.read():
            items.append({
                'id': entry.id,
                'name': entry.name,
                'enabled': entry.enabled,
                'profileName': entry.target,
                'triggerType': entry.trigger.type,
                'triggerTime': entry.trigger.time,
                'triggerWeekdays': list(entry.trigger.weekdays),
                'triggerDesc': self._trigger_desc(entry),
            })
        return items

    @Property(list, notify=entriesChanged)
    def profilesJson(self) -> list[str]:
        """可选执行目标列表。"""
        if self._profiles is None:
            return []
        try:
            return list(self._profiles.list())  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            logger.exception('读取 profile 列表失败')
            return []

    @Slot(str)
    def addEntry(self, payload: str) -> None:
        """按 JSON 载荷追加条目。

        :param payload: 形如 ``{"name":…,"profileName":…,"trigger":{…}}`` 的 JSON。
        """
        self.add(self._from_payload(json.loads(payload)))

    @Slot(str, str)
    def updateEntry(self, entry_id: str, payload: str) -> None:
        """按 JSON 载荷改写条目。

        :param entry_id: 条目 id。
        :param payload: 新的字段载荷。
        """
        parsed = self._from_payload(json.loads(payload))
        self.update(entry_id, **parsed.model_dump(exclude={'id', 'last_run', 'last_attempt', 'catch_up'}))

    @Slot(str)
    def removeEntry(self, entry_id: str) -> None:
        """删除条目。

        :param entry_id: 条目 id。
        """
        self.remove(entry_id)

    @Slot(str, bool)
    def setEntryEnabled(self, entry_id: str, enabled: bool) -> None:
        """切换条目启用状态。

        :param entry_id: 条目 id。
        :param enabled: 是否启用。
        """
        self.set_enabled(entry_id, enabled)

    @staticmethod
    def _from_payload(payload: dict[str, object]) -> 'ScheduleEntry':
        """把 QML 载荷转成条目模型。

        :param payload: 解析后的 JSON 对象。
        :returns: 条目模型。
        """
        from kotonebot.app.schedule import ScheduleTrigger

        trigger = payload.get('trigger') or {}
        return ScheduleEntry(
            name=str(payload.get('name') or ''),
            target=str(payload.get('profileName') or ''),
            trigger=ScheduleTrigger(
                type=str(trigger.get('type') or 'daily'),  # type: ignore[arg-type]
                time=str(trigger.get('time') or '04:00'),
                weekdays=[int(day) for day in (trigger.get('weekdays') or [])],  # type: ignore[union-attr]
            ),
        )

    def save(self, entries: list[ScheduleEntry]) -> None:
        """写入全部条目并通知。"""
        self._store.write(tuple(entries))
        self.entriesChanged.emit()
        if self._ticker is not None:
            self._ticker.entriesChanged.emit()

    def add(self, entry: ScheduleEntry) -> None:
        """追加一个条目。"""
        self.save([*self._store.read(), entry])

    def remove(self, entry_id: str) -> None:
        """删除一个条目。"""
        self.save([entry for entry in self._store.read() if entry.id != entry_id])

    def set_enabled(self, entry_id: str, enabled: bool) -> None:
        """切换一个条目的启用状态。"""
        entries = [
            entry.model_copy(update={'enabled': enabled}) if entry.id == entry_id else entry
            for entry in self._store.read()
        ]
        self.save(entries)

    def update(self, entry_id: str, **changes: object) -> None:
        """改写一个条目的字段。"""
        entries = [
            entry.model_copy(update=changes) if entry.id == entry_id else entry
            for entry in self._store.read()
        ]
        self.save(entries)
