"""舰娘日程解析模块

统一处理舰娘的时间驱动行为判定：睡觉、固定日程活动、工作。
本模块只做查找与判定，不修改任何角色状态（cflag、位置等均由调用方处理）。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from config.cflag_config import NOT_MAPPING

if TYPE_CHECKING:
    from game_engine.models.shipgirl import ShipGirl


def time_check(hour: int, minute: int, start: list[int], end: list[int]) -> bool:
    """判断当前时间 (hour, minute) 是否在 [start, end) 时段内

    start/end: [时, 分] 列表，如 [8, 30]
    支持：常规时段（8:30-19:30）、同小时时段（9:00-9:30）、跨天时段（22:00-2:00）
    """
    cur = hour * 60 + minute
    s = start[0] * 60 + start[1]
    e = end[0] * 60 + end[1]
    if s <= e:  # 常规或同小时时段：左闭右开 [s, e)
        return s <= cur < e
    else:  # 跨天时段（如 22:00-2:00）：越过午夜
        return cur >= s or cur < e


@dataclass(frozen=True)
class ScheduleEntry:
    """一条日程条目

    kind: 日程类型，取值为 "sleep" / "activity" / "work"
    description: 日程描述文本（如“睡觉”“工作”或自定义描述）
    location: 地点信息 {"region": ..., "node": ...}
    start: 开始时间 [时, 分]
    end: 结束时间 [时, 分]
    """

    kind: str
    description: str
    location: dict[str, str]
    start: list[int]
    end: list[int]
    meal_on_duty: bool = False


def current_schedule(
    sg: ShipGirl, home: dict[str, str], hour: int, minute: int
) -> ScheduleEntry | None:
    """解析舰娘在当前时刻 (hour, minute) 的日程条目

    判定顺序（优先级从高到低）：
    1. sleep：睡觉时段（支持跨日，如 23:00-7:00），地点使用 home
    2. schedule["activities"]：固定日程活动列表，每条含 desc/location/time，
       优先于工作
    3. works：工作时段；保留 NOT_MAPPING["working"] 例外，
       即处于秘书/约会/休息状态的舰娘不安排工作

    return: 匹配到的 ScheduleEntry；无任何匹配时返回 None
    """
    # ---------- 1. 睡觉（优先级最高，支持跨日） ----------
    sleep_cfg: dict[str, Any] | None = sg.schedule.get("sleep")
    if sleep_cfg:
        sleep_start: list[int] = sleep_cfg["start"]
        sleep_end: list[int] = sleep_cfg["end"]
        if time_check(hour, minute, sleep_start, sleep_end):
            return ScheduleEntry(
                kind="sleep",
                description="睡觉",
                location=dict(home),
                start=sleep_start,
                end=sleep_end,
            )

    # ---------- 2. 固定日程活动（优先于工作） ----------
    for act in sg.schedule.get("activities") or ():
        act_time: dict[str, Any] = act["time"]
        act_start: list[int] = act_time["start"]
        act_end: list[int] = act_time["end"]
        if time_check(hour, minute, act_start, act_end):
            return ScheduleEntry(
                kind="activity",
                description=act.get("desc", "活动"),
                location=dict(act["location"]),
                start=act_start,
                end=act_end,
            )

    # ---------- 3. 工作（受 NOT_MAPPING["working"] 例外约束） ----------
    works = sg.schedule.get("works")
    if works and all(sg.cflag.get(key, False) is False for key in NOT_MAPPING["working"]):
        for work in works:
            work_time: dict[str, Any] = work["time"]
            work_start: list[int] = work_time["start"]
            work_end: list[int] = work_time["end"]
            if time_check(hour, minute, work_start, work_end):
                return ScheduleEntry(
                    kind="work",
                    description=work.get("desc", "工作"),
                    location=dict(work["location"]),
                    start=work_start,
                    end=work_end,
                    meal_on_duty=work.get('meal_on_duty') is True,
                )

    return None



def first_schedule_offset(
    sg: ShipGirl, home: dict[str, str], start: int, minutes: int
) -> int | None:
    """查找实际推进区间内最早开始生效的固定日程，返回与起点的分钟差。"""
    start_minute = start % 1440
    sleep = sg.schedule.get("sleep")
    # 多数舰娘只有睡眠日程，直接计算距离下次入睡的分钟数，避免每个分段重建候选集合。
    if not sg.schedule.get("activities") and not sg.schedule.get("works"):
        if not sleep or sleep["start"] == sleep["end"] or minutes < 0:
            return None
        hour, minute = divmod(start_minute, 60)
        if time_check(hour, minute, sleep["start"], sleep["end"]):
            return 0
        offset = (sleep["start"][0] * 60 + sleep["start"][1] - start_minute) % 1440
        return offset if offset <= minutes else None

    starts = []
    if sleep:
        starts.append(sleep["start"])
    for key in ("activities", "works"):
        starts.extend(entry["time"]["start"] for entry in sg.schedule.get(key) or [])
    offsets = {0}
    offsets.update((hour * 60 + minute - start_minute) % 1440 for hour, minute in starts)
    for offset in sorted(offsets):
        if offset > minutes:
            break
        hour, minute = divmod((start_minute + offset) % 1440, 60)
        if current_schedule(sg, home, hour, minute) is not None:
            return offset
    return None
