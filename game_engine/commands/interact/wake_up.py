from __future__ import annotations

from typing import TYPE_CHECKING

from data.time.time_data import COMMAND_TIME_DATA
from game_engine.commands._commands import register_cmd
from game_engine.commands._common import favor_trust_proc, new_source, source_proc
from game_engine.commands._context import CommandContext
from game_engine.data_pipeline.common_src_modify import common_src_modify
from game_engine.models.schedule import sleep_window_end
from game_engine.models.shipgirl import ShipGirl
from game_engine.utils.text_color import c_notice

if TYPE_CHECKING:
    from world import World


def is_napping(world: World, npc: ShipGirl) -> bool:
    """判断舰娘当前是否处于自由活动小憩中。"""
    activity = world.activity_manager.activities.get(npc.id)
    return activity is not None and activity.id == 'nap'


def can(world: World, npc: ShipGirl) -> bool:
    """仅在目标同室、未失去意识且处于定时睡眠或小憩状态时可叫醒。"""
    if world.is_training() or world.player.is_energy_empty():
        return False
    if npc.location != world.player.location:
        return False
    if npc.cflag.get('unconscious', False):
        return False
    return npc.is_sleeping() or is_napping(world, npc)


def _wake_up_source(npc: ShipGirl, *, from_sleep: bool) -> dict[str, int]:
    """按关系阶段与睡眠类型构造基础 source，再交由通用管线修正。"""
    rel = npc.get_talent_value('relationship')
    is_close = npc.has_talent('lover') or rel >= 2
    if is_close:
        base = (
            {'happiness_source': 60, 'love_source': 50, 'passivity_source': 60}
            if from_sleep
            else {'happiness_source': 70, 'love_source': 40, 'passivity_source': 40}
        )
    elif rel == 1:
        base = (
            {'passivity_source': 40, 'disgust_source': 80, 'depression_source': 40}
            if from_sleep
            else {'passivity_source': 40, 'disgust_source': 30}
        )
    else:
        base = (
            {'passivity_source': 30, 'disgust_source': 140, 'depression_source': 60}
            if from_sleep
            else {'passivity_source': 30, 'disgust_source': 70}
        )
    return common_src_modify(new_source(base), npc)


@register_cmd('wake_up', '叫醒', '日常', can=can)
def wake_up(world: World, option: str):
    """叫醒正在定时睡眠或闭目小憩的舰娘。"""
    npc = world.npc_manager.get_npc_by_id(option)
    if not can(world, npc):
        return ''

    ctx = CommandContext(world)
    was_sleeping = npc.is_sleeping()
    now = world.time_manager.get_total_minutes()

    if was_sleeping:
        end = sleep_window_end(npc, now)
        if end is not None:
            npc.awake_until = end
        npc.cflag['sleeping'] = False
        scheduled = world.activity_manager.scheduled.get(npc.id)
        if scheduled is not None and scheduled.kind == 'sleep':
            world.activity_manager.scheduled.pop(npc.id, None)

    # 提前中止小憩或清空残留活动，不发放活动完成奖励。
    world.activity_manager.reset_activity(npc.id)
    world.activity_manager.reset_will_activity(npc.id)
    npc.move_steps = []

    rel = npc.get_talent_value('relationship')
    is_close = npc.has_talent('lover') or rel >= 2
    if was_sleeping:
        ctx.say(f'轻声呼唤并拍了拍熟睡中的{npc.name}……')
        if is_close:
            ctx.say(f'{npc.name}揉了揉眼睛醒了过来，虽然还带着困意，还是坐起身看着你。')
        elif rel == 1:
            ctx.say(f'{npc.name}迷迷糊糊地睁开眼，打了个哈欠后勉强清醒了过来。')
        else:
            ctx.say(f'{npc.name}皱着眉头醒了过来，对睡觉时被打扰显得有些不满。')
        if npc.awake_until is not None:
            ctx.say(c_notice(f'{npc.name}暂时清醒了过来，本次睡眠时段内不会立刻睡去。'))
    else:
        ctx.say(f'轻声叫醒了正在小憩的{npc.name}……')
        if is_close:
            ctx.say(f'{npc.name}眨了眨眼，很快回过神来，朝你点了点头。')
        elif rel == 1:
            ctx.say(f'{npc.name}揉了揉眼角，结束了小憩。')
        else:
            ctx.say(f'{npc.name}不太情愿地睁开眼，停下了休息。')

    # 推进耗时期间托管目标，避免刚醒就被自由调度立刻移走或再次小憩。
    with world.activity_manager.host(npc.id):
        ctx.advance_time(COMMAND_TIME_DATA['wake_up'])

    source = _wake_up_source(npc, from_sleep=was_sleeping)
    ctx.say_source(source, npc.name)
    source_proc(source, world.player, npc, ctx)

    # 叫醒属于轻量动作，仅消耗少量气力。
    ctx.consume(energy=5, chara=world.player)
    ctx.consume(energy=5, chara=npc)

    favor_trust_proc(source, npc, ctx)
    return ctx.result()
