"""定时触发的纯函数模型。库不持有线程或定时器。"""

from datetime import datetime, timedelta
from typing import Literal, NewType, Sequence

from pydantic import BaseModel

ProfileId = NewType('ProfileId', str)
"""执行目标的不透明标识。语义由配置层定义，调度模块不感知。"""


class ScheduleTrigger(BaseModel):
    """触发条件。"""

    type: Literal['daily', 'weekly'] = 'daily'
    """触发类型。"""
    time: str = '04:00'
    """每天触发时刻，HH:MM。"""
    weekdays: list[int] = []
    """0=周一 … 6=周日，daily 时忽略。"""


class ScheduleEntry(BaseModel):
    """单条定时任务条目。"""

    id: str = ''
    """条目 id。为空时由 model_post_init 生成 uuid。"""
    enabled: bool = True
    """是否启用。"""
    name: str = ''
    """展示名称。"""
    target: ProfileId
    """执行目标。"""
    trigger: ScheduleTrigger = ScheduleTrigger()
    """触发条件。"""
    last_run: str | None = None
    """最近一次成功执行时间，ISO 格式。"""
    last_attempt: str | None = None
    """最近一次尝试时间，无论成败。用于避免失败后的重试风暴。"""
    catch_up: Literal['skip', 'run_once'] = 'skip'
    """错过触发窗口后的行为。"""

    def model_post_init(self, __context: object) -> None:
        if not self.id:
            from uuid import uuid4
            self.id = str(uuid4())


_WEEKDAY_NAMES = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
_FIRE_WINDOW_MINUTES = 2


def _parse_time(time_str: str) -> tuple[int, int]:
    """解析 HH:MM 为 (hour, minute)。"""
    parts = time_str.split(':')
    if len(parts) != 2:
        raise ValueError(f'Invalid time format: {time_str!r}, expected \'HH:MM\'')
    return int(parts[0]), int(parts[1])


def _compute_current_planned(entry: ScheduleEntry, now: datetime) -> datetime:
    """计算当前周期的计划触发时刻（最近一次已过或正在的时刻）。"""
    hour, minute = _parse_time(entry.trigger.time)

    if entry.trigger.type == 'daily':
        candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate > now:
            candidate -= timedelta(days=1)
        return candidate

    target_weekdays = set(entry.trigger.weekdays)
    if not target_weekdays:
        candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate > now:
            candidate -= timedelta(days=1)
        return candidate

    candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    for _ in range(7):
        if candidate.weekday() in target_weekdays and candidate <= now:
            return candidate
        candidate -= timedelta(days=1)

    return candidate


def compute_next_run(entry: ScheduleEntry, now: datetime) -> datetime:
    """计算 entry 的下一个触发时刻（不含 last_run 去重）。"""
    hour, minute = _parse_time(entry.trigger.time)

    if entry.trigger.type == 'daily':
        candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= now:
            candidate += timedelta(days=1)
        return candidate

    target_weekdays = set(entry.trigger.weekdays)
    if not target_weekdays:
        candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= now:
            candidate += timedelta(days=1)
        return candidate

    candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    for _ in range(7):
        if candidate.weekday() in target_weekdays and candidate > now:
            return candidate
        candidate += timedelta(days=1)

    return candidate + timedelta(days=1)


def should_fire(entry: ScheduleEntry, now: datetime) -> bool:
    """判断 entry 是否应在当前时刻触发。

    条件：启用、计划时刻已过、本轮未尝试过；skip 策略还要求落在 2 分钟窗口内。
    """
    if not entry.enabled:
        return False

    planned = _compute_current_planned(entry, now)
    if planned > now:
        return False

    if entry.catch_up == 'skip' \
            and (now - planned).total_seconds() > _FIRE_WINDOW_MINUTES * 60:
        return False

    for value in (entry.last_run, entry.last_attempt):
        if value is None:
            continue
        try:
            previous = datetime.fromisoformat(value)
        except ValueError:
            continue
        if previous >= planned:
            return False

    return True


def due_entries(
    entries: Sequence[ScheduleEntry], now: datetime
) -> tuple[ScheduleEntry, ...]:
    """返回当前应触发的条目，保持输入顺序。"""
    return tuple(entry for entry in entries if should_fire(entry, now))


def format_trigger_desc(entry: ScheduleEntry) -> str:
    """格式化触发描述，如 '每天 04:00' / '周一、周五 12:30'。"""
    hour, minute = _parse_time(entry.trigger.time)
    time_str = f'{hour:02d}:{minute:02d}'

    if entry.trigger.type == 'daily':
        return f'每天 {time_str}'

    weekdays = sorted(entry.trigger.weekdays)
    if not weekdays:
        return f'每天 {time_str}'

    names = [_WEEKDAY_NAMES[d] for d in weekdays if 0 <= d <= 6]
    return f'{"、".join(names)} {time_str}'
