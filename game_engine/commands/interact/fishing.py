"""垂钓指令，支持加入舰娘本轮垂钓的剩余时间。"""
from __future__ import annotations

import random
from typing import TYPE_CHECKING

from config.map_config import CAN_FISH_LOC
from game_engine.activities.fishing import (
    FISHING_ENERGY_COST,
    FISHING_MINUTES,
    FISHING_STAMINA_COST,
    fishing_ready,
)
from game_engine.commands._common import favor_trust_proc, new_source, source_proc
from game_engine.data_pipeline.common_src_modify import command_source
from game_engine.data_pipeline.practice import apply_practice_bonus, practice
from game_engine.models.fishing import FISH, SPOT_NAMES, roll_catches

from .._commands import register_cmd
from .._context import CommandContext
from .activity_together import _joinable

if TYPE_CHECKING:
    from game_engine.models.shipgirl import ShipGirl
    from world import World


def _at_spot(world: World) -> bool:
    loc = world.player.location
    return loc['node'] in CAN_FISH_LOC.get(loc['region'], [])


def can_fish(world: World) -> bool:
    return _at_spot(world) and not world.is_training() and fishing_ready(world.player)


def _fishing_source(world: World, chara, minutes: int, catch_count: int) -> dict[str, int]:
    """玩家和舰娘各自结算本段的渔获与钓鱼能力，空手也有练习收益。"""
    source = command_source(new_source({
        'happiness_source': 3 * minutes,
        'achievement_source': 25 * catch_count,
    }), chara, world.player, minutes, social=chara is not world.player,
        baseline={'happiness_source': 3 * minutes})
    apply_practice_bonus(source, chara, 'fishing')
    return source


def _settle_player_fishing(
    ctx: CommandContext,
    world: World,
    spot: str,
    start_time: int,
    minutes: int,
    upgraded: bool,
) -> None:
    """时间推进后结算玩家垂钓：判定、登记图鉴与数值效果。"""
    catches = roll_catches(
        spot, start_time, minutes, random.getrandbits(63), upgraded
    )
    if not catches:
        ctx.say('这次没有钓到鱼。')
    for offset, fish_id, size in catches:
        first = world.collection.record_fish(fish_id, size, start_time + offset, spot)
        name = FISH[fish_id]['name']
        ctx.say(f'钓到了{name}（{size} cm）。' + ('首次收录！' if first else ''))
    _, message = practice(world.player, 'fishing', minutes)
    ctx.say_exp(message)
    source = _fishing_source(world, world.player, minutes, len(catches))
    ctx.say_source(source, world.player.name)
    source_proc(source, world.player, world.player, ctx, apply_mood=False)


@register_cmd('fishing', '垂钓', '日常', can=can_fish, needs_target=False)
def fishing(world: World, option=None):
    if not can_fish(world):
        return []
    spot = world.player.location['node']
    start_time = world.time_manager.get_total_minutes()
    upgraded = world.item_manager.has_item('fishing_rod')
    rod_name = '轻量海竿' if upgraded else '普通竿'
    ctx = CommandContext(world)
    player = world.player
    ctx.say(f'{player.name}在{SPOT_NAMES[spot]}使用{rod_name}垂钓。')
    ctx.consume(FISHING_STAMINA_COST, FISHING_ENERGY_COST)
    ctx.advance_time(FISHING_MINUTES)
    _settle_player_fishing(
        ctx, world, spot, start_time, FISHING_MINUTES, upgraded
    )
    return ctx.result()


def can_fish_together(world: World, npc: ShipGirl) -> bool:
    if not _at_spot(world) or world.is_training() or not _joinable(world, npc, 'fishing'):
        return False
    activity = world.activity_manager.activities[npc.id]
    player_stamina, player_energy = activity.resource_delta(world.player, 0, activity.duration)
    npc_stamina, npc_energy = activity.resource_delta(
        npc, activity.total_duration - activity.duration, activity.duration
    )
    return fishing_ready(
        world.player, -player_stamina, -player_energy
    ) and fishing_ready(npc, -npc_stamina, -npc_energy)


@register_cmd('fishing_together', '一起垂钓', '日常', can=can_fish_together)
def fishing_together(world: World, option: str):
    npc = world.npc_manager.shipgirls.get(option)
    if npc is None or not can_fish_together(world, npc):
        return []
    activity = world.activity_manager.activities[npc.id]
    minutes = activity.duration
    elapsed = activity.total_duration - minutes
    spot = world.player.location['node']
    npc_catches = activity.catches_between(spot, elapsed, minutes)
    start_time = world.time_manager.get_total_minutes()
    upgraded = world.item_manager.has_item('fishing_rod')
    stamina, energy = activity.resource_delta(world.player, 0, minutes)
    ctx = CommandContext(world)
    player = world.player
    rod_name = '轻量海竿' if upgraded else '普通竿'
    if npc.id in world.activity_manager.hosted_guests:
        ctx.say(f'{player.name}和{npc.name}在{SPOT_NAMES[spot]}开始垂钓，使用{rod_name}。')
    else:
        ctx.say(f'{player.name}加入了{npc.name}在{SPOT_NAMES[spot]}的垂钓，使用{rod_name}。')
    ctx.consume(-stamina, -energy)
    ctx.advance_time(minutes)
    _settle_player_fishing(ctx, world, spot, start_time, minutes, upgraded)
    npc_source = _fishing_source(world, npc, minutes, len(npc_catches))
    ctx.say_source(npc_source, npc.name)
    source_proc(npc_source, npc, npc, ctx, apply_mood=False)
    favor_trust_proc(npc_source, npc, ctx)
    return ctx.result()
