"""游戏厅指令，支持加入舰娘本轮街机挑战的剩余时间。"""
from __future__ import annotations

import random
from typing import TYPE_CHECKING

from config.map_config import CAN_ARCADE_LOC
from game_engine.activities.entertainment import (
    ARCADE_ENERGY_COST,
    ARCADE_MINUTES,
    ARCADE_STAMINA_COST,
    ARCADE_SUCCESS_RATE,
    arcade_ready,
)
from game_engine.commands._common import favor_trust_proc, new_source, say_chara_line, source_proc
from game_engine.data_pipeline.common_src_modify import command_source

from .._commands import register_cmd
from .._context import CommandContext
from .activity_together import _joinable

if TYPE_CHECKING:
    from game_engine.models.shipgirl import ShipGirl
    from world import World


def _at_arcade(world: World) -> bool:
    loc = world.player.location
    return loc['node'] in CAN_ARCADE_LOC.get(loc['region'], [])


def can_arcade(world: World) -> bool:
    return _at_arcade(world) and arcade_ready(world.player)


def _arcade_baseline(minutes: int) -> dict[str, int]:
    """单人未达标作为共同基准，保留挑战成功和共同参加的额外奖励。"""
    return {
        'achievement_source': 30 * minutes // ARCADE_MINUTES,
        'happiness_source': 40 * minutes // ARCADE_MINUTES,
    }


@register_cmd('arcade', '玩街机', '日常', can=can_arcade, needs_target=False)
def arcade(world: World, option=None):
    if not can_arcade(world):
        return []
    ctx = CommandContext(world)
    player = world.player
    ctx.say(f'{player.name}开始挑战街机。')
    ctx.consume(ARCADE_STAMINA_COST, ARCADE_ENERGY_COST)
    ctx.advance_time(ARCADE_MINUTES)
    success = random.random() < ARCADE_SUCCESS_RATE
    ctx.say('挑战成功！' if success else '未能达到目标分数。')
    baseline = _arcade_baseline(ARCADE_MINUTES)
    base = {'achievement_source': 100, 'happiness_source': 80} if success else baseline
    source = command_source(new_source(base), player, player, ARCADE_MINUTES, baseline=baseline)
    ctx.say_source(source, player.name)
    source_proc(source, player, player, ctx)
    return ctx.result()


def can_arcade_together(world: World, npc: ShipGirl) -> bool:
    if not _at_arcade(world) or not _joinable(world, npc, 'arcade'):
        return False
    activity = world.activity_manager.activities[npc.id]
    player_costs = activity.resource_delta(world.player, 0, activity.duration)
    npc_costs = activity.resource_delta(npc, activity.total_duration - activity.duration, activity.duration)
    return arcade_ready(world.player, -player_costs[0], -player_costs[1]) and arcade_ready(
        npc, -npc_costs[0], -npc_costs[1]
    )


@register_cmd('arcade_together', '一起玩街机', '日常', can=can_arcade_together)
def arcade_together(world: World, option: str):
    npc = world.npc_manager.shipgirls.get(option)
    if npc is None or not can_arcade_together(world, npc):
        return []
    ctx = CommandContext(world)
    player = world.player
    activity = world.activity_manager.activities[npc.id]
    minutes = activity.duration
    if npc.id in world.activity_manager.hosted_guests:
        ctx.say(f'{player.name}和{npc.name}开始挑战街机。')
    else:
        ctx.say(f'{player.name}加入了{npc.name}的街机挑战。')
        say_chara_line(npc, ctx, 'arcade_together')
    stamina, energy = activity.resource_delta(player, 0, minutes)
    ctx.consume(-stamina, -energy)
    ctx.advance_time(minutes)
    if activity.success is None:
        ctx.say('街机挑战提前结束。')
        return ctx.result()
    base = new_source({
        'achievement_source': (150 if activity.success else 50) * minutes // ARCADE_MINUTES,
        'happiness_source': (120 if activity.success else 60) * minutes // ARCADE_MINUTES,
    })
    baseline = _arcade_baseline(minutes)
    player_source = command_source(dict(base), player, player, minutes, baseline=baseline)
    ctx.say_source(player_source, player.name)
    source_proc(player_source, player, player, ctx)
    npc_source = command_source(dict(base), npc, player, minutes, social=True, baseline=baseline)
    ctx.say_source(npc_source, npc.name)
    source_proc(npc_source, npc, npc, ctx, apply_mood=False)
    favor_trust_proc(npc_source, npc, ctx)
    return ctx.result()
