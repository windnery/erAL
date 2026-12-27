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
from game_engine.models.social_scene import PRIVATE_ACTIVITIES

if TYPE_CHECKING:
    from game_engine.models.shipgirl import ShipGirl
    from world import World


# 保留原有共同指令的执行、口上及冷却键，只合并玩家看见的入口。
INVITABLE = frozenset((*OUTINGS, 'nature_watch', 'workout', 'sea_watch', 'arcade', 'fishing', 'eat'))
PAIRED = {key: key + '_together' for key in INVITABLE}
PAIRED.update(work='work_together', claw_machine='claw_together', stroll='stroll_together',
              ring_toss='ring_toss_together', stone_stack='stone_stack_together',
              clean_room='clean_room_together', garden='garden_together',
              window_shop='window_shop_together',
              animal_care='animal_care_together', reading='reading_together',
              cook='cook_together', brew_tea='brew_tea_together')
SOLO_KEY = {joint: solo for solo, joint in PAIRED.items()}

# 与原有主动邀请共用同一条指令。记录原活动，避免旧按钮把已结束的活动重新发起。
JOIN_LABELS = {
    'think': '询问在想什么', 'play': '一起玩', 'eat': '一起吃饭',
    'clean_room': '帮忙打扫', 'relax': '一起放松', 'drink': '陪同喝酒',
}


def current_join(world, npc, command):
    activity = world.activity_manager.activities.get(npc.id)
    if not activity or not activity.duration:
        return None
    key = 'eat' if activity.id == 'home_eat' else activity.id
    if key not in JOIN_LABELS or command != key + '_together':
        return None
    return {'target_id': npc.id, 'join_activity': activity.id, 'start': activity.start_time,
            'remaining': activity.duration, 'name': JOIN_LABELS[key]}


def participation_hint(world, npc) -> str:
    """角色面板使用真实指令条件，展示当前是否可参加及参与效果。"""
    manager = world.activity_manager
    activity = manager.activities.get(npc.id)
    if npc.is_sleeping():
        return '正在睡觉，暂不打扰。'
    if npc.cflag.get('unconscious'):
        return '失去意识，暂时无法互动。'
    if npc.id in manager.scheduled or npc.is_working():
        return '当前有固定日程，不能加入。'
    if activity is None or activity.id == 'free':
        if npc.move_steps:
            return f"正在赶路，还需{sum(step['time'] for step in npc.move_steps)}分钟。"
        return '当前没有进行中的自由活动。'
    name = getattr(activity, 'activity_name', '') or '活动'
    label = f'{name}还剩{activity.duration}分钟。'
    if activity.id in PRIVATE_ACTIVITIES:
        return label + '正在独处，暂不聊天或加入。'
    if activity.id.startswith('refreshment_'):
        return label + '自主消费期间不能加入。'
    if activity.id == 'gathering':
        return label + ('可直接参加，每分钟恢复2点气力。' if manager.gatherings.player_round()
                        else '需要至少一名参与者能留到本场结束。')
    if activity.id == 'tabletop':
        return label + ('可加入，最多8人，每分钟消耗1点气力。' if manager.tabletop_groups.can_player_play(npc)
                        else '需要空位、足够气力及共同时间。')
    key = 'eat' if activity.id == 'home_eat' else activity.id
    can = REGISTER_CAN.get(key + '_together')
    if not can:
        return label + '本项活动不能中途加入。'
    if not can(world, npc):
        return label + '当前不满足同室、日程、体力或活动条件。'
    if key in OUTINGS or key == 'nature_watch':
        stamina, energy = activity.resource_delta(world.player, 0, activity.duration)
        return label + f'可加入，剩余时段体力{stamina:+d}，气力{energy:+d}。'
    return label + '可加入，只结算剩余时段。'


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
