"""玩家发起桌游或加入原有桌游组。"""
from __future__ import annotations

from typing import TYPE_CHECKING

from game_engine.activities.entertainment import TABLETOP_MINUTES, TABLETOP_ENERGY_PER_MINUTE, Tabletop
from game_engine.commands._common import new_source, source_proc, favor_trust_proc, say_chara_line
from game_engine.data_pipeline.common_src_modify import common_src_modify

from .._commands import register_cmd
from .._context import CommandContext

if TYPE_CHECKING:
    from game_engine.models.character import Character
    from game_engine.models.shipgirl import ShipGirl
    from world import World


def can_tabletop(world: World, npc: ShipGirl) -> bool:
    return world.activity_manager.tabletop_groups.can_player_play(npc)


def _tabletop_source(group: Tabletop, chara: Character, minutes: int):
    if group.finished:
        achievement = 120 if group.winner_id == chara.id else 40
        happiness = 100
    else:
        achievement, happiness = 30, 60
    return common_src_modify(new_source({
        'achievement_source': achievement * minutes // TABLETOP_MINUTES,
        'happiness_source': happiness * minutes // TABLETOP_MINUTES,
    }), chara)


@register_cmd('tabletop', '一起玩桌游', '日常', can=can_tabletop)
def tabletop(world: World, option: str):
    npc = world.npc_manager.shipgirls.get(option)
    if npc is None or not can_tabletop(world, npc):
        return []
    player = world.player
    activities = world.activity_manager
    joining = isinstance(activities.activities[npc.id], Tabletop)
    group = activities.tabletop_groups.start_or_join_player(npc)
    if group is None:
        return []
    ctx = CommandContext(world)
    ctx.say(
        f'{player.name}加入了{npc.name}等人的桌游。'
        if joining else f'{player.name}和{npc.name}开始玩桌游。'
    )
    say_chara_line(npc, ctx, 'tabletop')
    try:
        ctx.advance_time(group.duration)
    finally:
        activities.tabletop_groups.leave_player(group)

    if not group.finished:
        ctx.say('桌游提前结束。')
    if not group.player_minutes:
        return ctx.result()

    # 玩家只支付实际参与的时间，组管理器已分别结算每位舰娘的消耗与完成心情。
    ctx.consume(energy=group.player_minutes * TABLETOP_ENERGY_PER_MINUTE)
    source = _tabletop_source(group, player, group.player_minutes)
    ctx.say_source(source, player.name)
    source_proc(source, player, player, ctx)

    # 每位舰娘只获得与玩家同局的互动收益，玩家的个人收益不因参赛人数重复累加。
    for member_id, minutes in group.shared_minutes.items():
        member = world.npc_manager.shipgirls.get(member_id)
        if member is None or not minutes:
            continue
        source = _tabletop_source(group, member, minutes)
        ctx.say_source(source, member.name)
        source_proc(source, member, member, ctx, apply_mood=False)
        favor_trust_proc(source, member, ctx)
    return ctx.result()
