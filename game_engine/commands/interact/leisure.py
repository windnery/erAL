"""运动区与海滨休闲区的日常活动指令。"""
from __future__ import annotations

from typing import TYPE_CHECKING

from config.cflag_config import NOT_MAPPING
from config.map_config import CAN_SEA_WATCH_LOC, CAN_WORKOUT_LOC
from data.time.time_data import COMMAND_TIME_DATA
from game_engine.activities.leisure import (
    SEA_WATCH_MINUTES,
    WORKOUT_ENERGY_COST,
    WORKOUT_MINUTES,
    WORKOUT_STAMINA_COST,
    SeaWatch,
    Workout,
    grow_workout,
    workout_ready,
)
from game_engine.commands._common import (
    favor_trust_proc,
    new_source,
    say_chara_line,
    source_proc,
)
from game_engine.data_pipeline.common_src_modify import common_src_modify
from game_engine.data_pipeline.mood.mood_calc import apply_activity_completion_mood
from game_engine.models.schedule import current_schedule
from game_engine.utils.text_color import c_recover

from .._commands import register_cmd
from .._context import CommandContext
from .activity_together import _can_join, _finish

if TYPE_CHECKING:
    from game_engine.models.character import Character
    from game_engine.models.shipgirl import ShipGirl
    from world import World


SEA_WATCH_TOGETHER_MINUTES = COMMAND_TIME_DATA['sea_watch_together']


def _at_location(chara: Character, locations) -> bool:
    loc = chara.location
    return loc['node'] in locations.get(loc['region'], [])


def _joinable(world: World, npc: ShipGirl, activity_id: str, minutes: int) -> bool:
    """共同活动必须在舰娘下一次固定日程之前完成。"""
    if minutes <= 0 or not _can_join(world, npc, activity_id):
        return False
    if any(npc.cflag.get(flag, False) for flag in NOT_MAPPING['activity']):
        return False
    home = world.npc_manager.shipgirls_db[npc.id]['location']
    start = world.time_manager.get_total_minutes()
    for minute in range(start, start + minutes + 1):
        hour, minute_of_hour = divmod(minute % 1440, 60)
        if current_schedule(npc, home, hour, minute_of_hour) is not None:
            return False
    return True


def _solo_source(ctx: CommandContext, base: dict):
    player = ctx.world.player
    source = common_src_modify(new_source(base), player)
    ctx.say_source(source, player.name)
    source_proc(source, player, player, ctx)


def _show_growth(
    ctx: CommandContext, chara: Character, together: bool = False,
    minutes: int = WORKOUT_MINUTES,
):
    stamina, energy = grow_workout(chara, together, minutes=minutes)
    _show_growth_delta(ctx, chara, stamina, energy)


def _show_growth_delta(ctx: CommandContext, chara: Character, stamina: int, energy: int):
    ctx.say_block(
        'stamina', f'最大体力+{stamina} ({chara.name})',
        f'最大气力+{energy} ({chara.name})',
    )


def can_workout(world: World, npc=None) -> bool:
    return _at_location(world.player, CAN_WORKOUT_LOC) and workout_ready(world.player)


@register_cmd('workout', '锻炼', '日常', can=can_workout, needs_target=False)
def workout(world: World, option=None):
    if not can_workout(world):
        return []
    ctx = CommandContext(world)
    player = world.player
    location = dict(player.location)
    ctx.say(f'{player.name}开始锻炼。')
    ctx.consume(WORKOUT_STAMINA_COST, WORKOUT_ENERGY_COST)
    ctx.advance_time(WORKOUT_MINUTES)
    if player.location != location:
        ctx.say('锻炼被打断了。')
        return ctx.result()
    _solo_source(ctx, {'achievement_source': 100, 'happiness_source': 60})
    _show_growth(ctx, player)
    return ctx.result()


def _joint_costs(activity: Workout) -> tuple[tuple[int, int], tuple[int, int]]:
    """玩家按剩余时间支付；舰娘扣除原训练尚未支付的部分。"""
    minutes = activity.duration
    elapsed = activity.total_duration - minutes
    totals = WORKOUT_STAMINA_COST, WORKOUT_ENERGY_COST
    player_costs = tuple(
        (cost * minutes + WORKOUT_MINUTES - 1) // WORKOUT_MINUTES for cost in totals
    )
    npc_costs = tuple(
        activity.progress_delta(cost, elapsed, minutes, activity.total_duration)
        for cost in totals
    )
    return player_costs, npc_costs


def can_workout_together(world: World, npc: ShipGirl) -> bool:
    if not _at_location(world.player, CAN_WORKOUT_LOC) or not _can_join(world, npc, 'workout'):
        return False
    activity = world.activity_manager.activities[npc.id]
    player_costs, npc_costs = _joint_costs(activity)
    return (
        workout_ready(world.player, *player_costs)
        and workout_ready(npc, *npc_costs)
        and _joinable(world, npc, 'workout', activity.duration)
    )


@register_cmd('workout_together', '一起锻炼', '日常', can=can_workout_together)
def workout_together(world: World, option: str):
    npc = world.npc_manager.shipgirls.get(option)
    if npc is None or not can_workout_together(world, npc):
        return []
    ctx = CommandContext(world)
    player = world.player
    activities = world.activity_manager
    location = dict(player.location)
    activity = activities.activities[npc.id]
    minutes = activity.duration
    player_costs, npc_costs = _joint_costs(activity)
    ctx.say(f'{player.name}加入了{npc.name}正在进行的锻炼。')
    say_chara_line(npc, ctx, 'workout_together')

    # 补齐旧存档尚未结算的独自锻炼成长，再接管原训练剩余时间。
    previous_growth = activity.settle_growth(npc)
    activities.reset_activity(npc.id)
    activities.reset_will_activity(npc.id)
    npc.move_steps.clear()
    activities.hosted_guests.add(npc.id)
    try:
        ctx.consume(*player_costs, chara=player)
        ctx.consume(*npc_costs, chara=npc)
        ctx.advance_time(minutes)
    finally:
        activities.hosted_guests.discard(npc.id)

    if any(previous_growth):
        _show_growth_delta(ctx, npc, *previous_growth)
    if (
        player.location != location or npc.location != location
        or any(npc.cflag.get(flag, False) for flag in NOT_MAPPING['activity'])
    ):
        ctx.say('共同锻炼被打断了。')
        return ctx.result()
    source = common_src_modify(
        new_source({
            'achievement_source': 200 * minutes // WORKOUT_MINUTES,
            'happiness_source': 120 * minutes // WORKOUT_MINUTES,
        }), npc
    )
    ctx.say_source(source, npc.name)
    # 心情由活动完成判定统一结算一次，避免 source 概率再次叠加。
    source_proc(source, player, npc, ctx, apply_mood=False)
    favor_trust_proc(source, npc, ctx)
    apply_activity_completion_mood(npc)
    _show_growth(ctx, player, together=True, minutes=minutes)
    _show_growth(ctx, npc, together=True, minutes=minutes)
    return ctx.result()


def can_sea_watch(world: World, npc=None) -> bool:
    return _at_location(world.player, CAN_SEA_WATCH_LOC)


@register_cmd('sea_watch', '看海', '日常', can=can_sea_watch, needs_target=False)
def sea_watch(world: World, option=None):
    if not can_sea_watch(world):
        return []
    ctx = CommandContext(world)
    player = world.player
    ctx.say(f'{player.name}静静地看着海。')
    energy = SeaWatch.resource_totals(player)[1]
    ctx.recover(energy=energy)
    ctx.say_block('stamina', f'{player.name} ' + c_recover(f'气力+{energy}'))
    _solo_source(ctx, {'happiness_source': 100, 'passivity_source': 30})
    ctx.advance_time(SEA_WATCH_MINUTES)
    return ctx.result()


def can_sea_watch_together(world: World, npc: ShipGirl) -> bool:
    if not can_sea_watch(world) or not _can_join(world, npc, 'sea_watch'):
        return False
    activity = world.activity_manager.activities[npc.id]
    return _joinable(world, npc, 'sea_watch', min(activity.duration, SEA_WATCH_TOGETHER_MINUTES))


@register_cmd('sea_watch_together', '一起看海', '日常', can=can_sea_watch_together)
def sea_watch_together(world: World, option: str):
    npc = world.npc_manager.shipgirls.get(option)
    if npc is None or not can_sea_watch_together(world, npc):
        return []
    ctx = CommandContext(world)
    player = world.player
    activity = world.activity_manager.activities[npc.id]
    minutes = min(activity.duration, SEA_WATCH_TOGETHER_MINUTES)
    ctx.say(f'{player.name}陪{npc.name}一起看海。')
    say_chara_line(npc, ctx, 'sea_watch_together')

    # 玩家只恢复实际陪同份额，舰娘的原活动继续正常推进。
    energy = activity.progress_delta(
        SeaWatch.resource_totals(player)[1],
        activity.total_duration - activity.duration, minutes, activity.total_duration,
    )
    ctx.recover(energy=energy)
    ctx.say_block('stamina', f'{player.name} ' + c_recover(f'气力+{energy}'))
    _finish(ctx, npc, minutes)
    return ctx.result()
