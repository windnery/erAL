"""同一日常指令的独自执行、邀请同室对象和中途加入。"""
from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING

from data.time.time_data import COMMAND_TIME_DATA
from game_engine.activities.outing import OUTINGS
from game_engine.commands._commands import REGISTER_CAN
from game_engine.commands._common import global_can
from game_engine.managers import ACTIVITY_REGISTRY
from game_engine.managers.MapManager import MapManager
from game_engine.models.schedule import first_schedule_offset

if TYPE_CHECKING:
    from game_engine.models.shipgirl import ShipGirl
    from world import World


# 保留原有共同指令的执行、口上及冷却键，只合并玩家看见的入口。
INVITABLE = frozenset((*OUTINGS, 'nature_watch', 'workout', 'sea_watch', 'arcade', 'fishing', 'eat'))
PAIRED = {key: key + '_together' for key in INVITABLE}
PAIRED.update(work='work_together', claw_machine='claw_together',
              cook='cook_together', brew_tea='brew_tea_together')
SOLO_KEY = {joint: solo for solo, joint in PAIRED.items()}


def available_companion(world: World, npc: ShipGirl, minutes: int) -> bool:
    """仅邀请同室、空闲且接下来有完整时间的对象，保留已承诺的活动及路线。"""
    manager = world.activity_manager
    if (world.is_training() or not MapManager.is_same_loc(world.player, npc)
            or (npc.location['region'] == 'home' and not world.npc_manager.can_access_player_home(npc))
            or npc.is_sleeping() or npc.is_working() or npc.is_resting()
            or npc.cflag.get('unconscious') or npc.move_steps or npc.meal_trip
            or manager.activities[npc.id].id != 'free'
            or manager.will_activities[npc.id] != 'free'
            or npc.id in manager.hosted_guests):
        return False
    home = world.npc_manager.shipgirls_db[npc.id]['location']
    now = world.time_manager.get_total_minutes()
    return first_schedule_offset(npc, home, now, minutes) is None


def can_invite(world: World, npc: ShipGirl, key: str) -> bool:
    """查询时只读活动配置，不实例化活动或提前抽取随机结果。"""
    if key not in INVITABLE or not global_can(world.player, npc):
        return False
    args = (world, npc) if key == 'eat' else (world,)
    if not REGISTER_CAN[key](*args):
        return False
    cls = ACTIVITY_REGISTRY[key]
    if not cls.can_start(npc, world.time_manager.hour):
        return False
    if key == 'eat' and not world.activity_manager.meal_weight(npc):
        return False
    minutes = COMMAND_TIME_DATA['eat'] if key == 'eat' else cls.duration_minutes
    return available_companion(world, npc, minutes)


@contextmanager
def invited_activity(world: World, npc: ShipGirl, key: str):
    """同步指令中临时开启完整一轮，和已开始的活动共用同一套结算。"""
    manager = world.activity_manager
    activity = ACTIVITY_REGISTRY[key](key, world.time_manager.get_total_minutes())
    if key == 'eat':
        # 双方从头一起吃时沿用玩家的标准用餐时间。
        activity.duration = activity.total_duration = COMMAND_TIME_DATA['eat']
    activity.on_start(npc)
    manager.activities[npc.id] = activity
    try:
        with manager.host(npc.id):
            yield
        if activity.duration == 0 or manager.activities.get(npc.id) is not activity:
            manager.last_activities[npc.id] = key
    finally:
        if manager.activities.get(npc.id) is activity:
            manager.reset_activity(npc.id)
