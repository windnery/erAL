"""玩家发起桌游或加入原有桌游组。"""
from __future__ import annotations

from typing import TYPE_CHECKING

from game_engine.activities.entertainment import TABLETOP_MINUTES, TABLETOP_ENERGY_PER_MINUTE, Tabletop
from game_engine.commands._common import new_source, source_proc, favor_trust_proc, say_chara_line
from game_engine.data_pipeline.common_src_modify import command_source
from game_engine.data_pipeline.social_source import with_group_source

from .._commands import register_cmd
from .._context import CommandContext

if TYPE_CHECKING:
    from game_engine.models.character import Character
    from game_engine.models.shipgirl import ShipGirl
    from world import World


def can_tabletop(world: World, npc: ShipGirl) -> bool:
    return world.activity_manager.tabletop_groups.can_player_play(npc)


def tabletop_options(world: World, target_id: str | None) -> list[dict]:
    """新局预选当前目标，加入已有局时只开放剩余的空位。"""
    nm, am = world.npc_manager, world.activity_manager
    npc = nm.shipgirls.get(target_id) if isinstance(target_id, str) else None
    if npc is None or not can_tabletop(world, npc):
        return []
    activity = am.activities[npc.id]
    joining = isinstance(activity, Tabletop)
    seated = list(activity.participants) if joining else []
    minutes = activity.duration if joining else TABLETOP_MINUTES
    loc = world.player.location
    guests = [
        {'id': sg.id, 'name': sg.name}
        for sg in nm.get_npcs_at(loc['region'], loc['node'])
        if am.tabletop_groups.can_invite(sg, minutes)
    ] if len(seated) + 1 < Tabletop.max_players else []
    return [{
        'key': 'tabletop', 'name': '加入桌游' if joining else '一起玩桌游',
        'player_name': world.player.name, 'max_players': Tabletop.max_players,
        'seated': [nm.shipgirls[sid].name for sid in seated], 'guests': guests,
        'value': {'target_id': npc.id, 'guest_ids': [], 'seated_ids': seated, 'minutes': minutes},
    }]


def _tabletop_source(group: Tabletop, chara: Character, player, minutes: int):
    # 只用提前结束的参与收益保底，完整结局和获胜的增量都按个人实际时长保留。
    baseline = {
        'achievement_source': 30 * minutes // TABLETOP_MINUTES,
        'happiness_source': 60 * minutes // TABLETOP_MINUTES,
    }
    base = baseline
    if group.finished:
        base = {
            'achievement_source': (120 if group.winner_id == chara.id else 40) * minutes // TABLETOP_MINUTES,
            'happiness_source': 100 * minutes // TABLETOP_MINUTES,
        }
    source = command_source(new_source(base), chara, player, minutes, social=True, baseline=baseline)
    return with_group_source(source, group.extra_guest_minutes.get(chara.id, 0))


@register_cmd('tabletop', '一起玩桌游', '日常', can=can_tabletop)
def tabletop(world: World, option: str | dict):
    target_id = option.get('target_id') if isinstance(option, dict) else option
    npc = world.npc_manager.shipgirls.get(target_id) if isinstance(target_id, str) else None
    if npc is None:
        return []
    player = world.player
    activities = world.activity_manager
    activity = activities.activities[npc.id]
    joining = isinstance(activity, Tabletop)
    guest_ids = []
    if isinstance(option, dict):
        # 菜单打开后如果已经换局、有人入座或时间变化，就让玩家重新选择。
        minutes = activity.duration if joining else TABLETOP_MINUTES
        if (option.get('seated_ids', []) != (activity.participants if joining else [])
                or option.get('minutes', minutes) != minutes):
            return []
        guest_ids = option.get('guest_ids')
    group = activities.tabletop_groups.start_or_join_player(npc, guest_ids)
    if group is None:
        return []
    ctx = CommandContext(world)
    guests = [world.npc_manager.shipgirls[sid].name for sid in guest_ids]
    if joining:
        who = '、'.join([player.name, *guests])
        ctx.say(f'{who}加入了{npc.name}等人的桌游。')
    else:
        who = '、'.join([npc.name, *guests])
        ctx.say(f'{player.name}和{who}开始玩桌游。')
    say_chara_line(npc, ctx, 'tabletop')
    started = world.time_manager.get_total_minutes()
    venue = world.map_manager.get_current_loc(player)
    try:
        ctx.advance_time(group.duration)
    finally:
        activities.tabletop_groups.leave_player(group)

    if not group.finished:
        ctx.say('桌游提前结束。')
    if not group.player_minutes:
        return ctx.result()
    people = '、'.join(f'{world.npc_manager.shipgirls[sid].name} {minutes}分'
                      for sid, minutes in group.shared_minutes.items() if minutes > 0)
    world.time_manager.journal.record(started, 'action:tabletop', venue,
                                      f'桌游 {group.player_minutes} 分钟 · {people}')

    # 玩家只支付实际参与的时间，组管理器已分别结算每位舰娘的消耗与完成心情。
    ctx.consume(energy=group.player_minutes * TABLETOP_ENERGY_PER_MINUTE)
    source = _tabletop_source(group, player, player, group.player_minutes)
    ctx.say_source(source, player.name)
    source_proc(source, player, player, ctx)

    # 每位舰娘只获得与玩家同局的互动收益，玩家的个人收益不因参赛人数重复累加。
    for member_id, minutes in group.shared_minutes.items():
        member = world.npc_manager.shipgirls.get(member_id)
        if member is None or not minutes:
            continue
        source = _tabletop_source(group, member, player, minutes)
        ctx.say_source(source, member.name)
        source_proc(source, member, member, ctx, apply_mood=False)
        favor_trust_proc(source, member, ctx)
    return ctx.result()
