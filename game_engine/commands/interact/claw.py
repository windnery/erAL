"""抓娃娃小游戏指令。"""
from __future__ import annotations

import random
import uuid
from typing import TYPE_CHECKING

from config.map_config import CAN_ARCADE_LOC
from config.time_config import DATING_END_TIME
from data.time.time_data import COMMAND_TIME_DATA
from game_engine.commands._common import favor_trust_proc, new_source, source_proc
from game_engine.commands._context import CommandContext
from game_engine.data_pipeline.common_src_modify import command_source
from game_engine.data_pipeline.mood.mood_calc import apply_activity_completion_mood
from game_engine.managers.MapManager import MapManager
from game_engine.models.collection import PLUSH
from game_engine.models.schedule import first_schedule_offset

from .._commands import register_cmd

if TYPE_CHECKING:
    from game_engine.models.shipgirl import ShipGirl
    from world import World


COLUMNS = 7
ROWS = 3
CLAW_COST = 20
ENERGY_COST = 5
CLAW_MINUTES = COMMAND_TIME_DATA['claw_machine']


def _at_arcade(world: World) -> bool:
    """玩家是否在游戏厅地点。"""
    loc = world.player.location
    return loc['node'] in CAN_ARCADE_LOC.get(loc['region'], [])


def _dating_ok(world: World, npc: ShipGirl) -> bool:
    """共同抓娃娃的约会与状态校验（不含资源）。"""
    if not _at_arcade(world) or world.is_training():
        return False
    if not world.player.is_dating() or not npc.is_dating():
        return False
    if not MapManager.is_same_loc(world.player, npc):
        return False
    if not npc.cflag.get('dating_following') or not npc.is_following():
        return False
    if npc.is_sleeping() or npc.is_working() or npc.is_resting() or npc.cflag.get('unconscious', False):
        return False
    now = world.time_manager.get_total_minutes()
    home = world.npc_manager.shipgirls_db[npc.id]['location']
    if first_schedule_offset(npc, home, now, CLAW_MINUTES) is not None:
        return False
    dating_day = npc.cflag.get('dating_day')
    if dating_day is None:
        dating_day = world.time_manager.day
    end_time = (dating_day - 1) * 1440 + DATING_END_TIME
    return dating_day == world.time_manager.day and now + CLAW_MINUTES <= end_time


def _resource_reason(world: World, npc: ShipGirl | None = None) -> str:
    """返回资源不足原因，足够时为空字符串。"""
    if world.player.get_money() < CLAW_COST:
        return '资金不足'
    if world.player.get_energy() <= ENERGY_COST:
        return '气力不足'
    if npc is not None and npc.get_energy() <= ENERGY_COST:
        return f'{npc.name}气力不足'
    return ''


def can_claw(world: World) -> bool:
    """单人抓娃娃仅要求位于游戏厅且不在训练中。"""
    return _at_arcade(world) and not world.is_training()


def can_claw_together(world: World, npc: ShipGirl) -> bool:
    """共同抓娃娃仅要求位于游戏厅且满足约会条件。"""
    if npc is None:
        return False
    return _dating_ok(world, npc)


def _wish_for(world: World, npc_id: str) -> str:
    """按日期与角色 id 稳定选取当日心愿玩偶。"""
    rng = random.Random(f'claw-wish:{world.time_manager.day}:{npc_id}')
    return rng.choice(list(PLUSH))


def open_board(world: World, target_id=None) -> dict | None:
    """生成并保存一局抓娃娃临时棋盘，返回副本。"""
    if not can_claw(world):
        return None
    npc: ShipGirl | None = None
    if target_id is not None:
        if not isinstance(target_id, str) or not target_id:
            return None
        npc = world.npc_manager.shipgirls.get(target_id)
        if npc is None or not _dating_ok(world, npc):
            return None
    wish = _wish_for(world, target_id) if npc is not None else None
    # 每行恰两只，每列至多一只，每种恰一次。
    columns = random.sample(range(COLUMNS), len(PLUSH))
    ids = list(PLUSH)
    random.shuffle(ids)
    prizes: list[dict] = []
    for row in range(ROWS):
        for offset in range(2):
            plush_id = ids[row * 2 + offset]
            prizes.append({
                'id': plush_id,
                'name': PLUSH[plush_id],
                'x': columns[row * 2 + offset],
                'y': row,
            })
    round_id = uuid.uuid4().hex
    world.command_manager.claw_round = {
        'round_id': round_id,
        'prizes': prizes,
        'start_minutes': world.time_manager.get_total_minutes(),
        'target_id': target_id,
        'wish': wish,
    }
    return {
        'round_id': round_id,
        'columns': COLUMNS,
        'rows': ROWS,
        'minutes': CLAW_MINUTES,
        'cost': CLAW_COST,
        'energy_cost': ENERGY_COST,
        'money': world.player.get_money(),
        'reason': _resource_reason(world, npc),
        'target_id': target_id,
        'target_name': npc.name if npc is not None else '',
        'wish': wish,
        'prizes': [dict(prize) for prize in prizes],
    }


def _settle(world: World, option, together: bool) -> list:
    """两条抓娃娃指令共用的结算，校验通过后立即清理本轮。"""
    if not isinstance(option, dict):
        return []
    stored = world.command_manager.claw_round
    round_id = option.get('round_id')
    if not stored or not round_id or round_id != stored.get('round_id'):
        return []
    if world.time_manager.get_total_minutes() != stored['start_minutes']:
        return []
    x, y = option.get('x'), option.get('y')
    if type(x) is not int or type(y) is not int or not (0 <= x < COLUMNS and 0 <= y < ROWS):
        return []

    target_id = stored['target_id']
    if option.get('target_id') != target_id or together != (target_id is not None):
        return []
    npc = world.npc_manager.shipgirls.get(target_id) if together else None
    if together and (npc is None or not _dating_ok(world, npc)):
        return []
    if not can_claw(world) or _resource_reason(world, npc):
        return []

    # 只认本轮机台的格子，先取走轮次标识再扣款，防止重复落爪。
    if stored.pop('round_id', None) != round_id:
        return []
    world.command_manager.claw_round = None
    plush_id = next((p['id'] for p in stored['prizes'] if (p['x'], p['y']) == (x, y)), None)
    hit = plush_id is not None
    wish_hit = hit and plush_id == stored['wish']

    player = world.player
    ctx = CommandContext(world)
    if npc is not None:
        ctx.say(f'{player.name}和{npc.name}来到抓娃娃机前。')
    else:
        ctx.say(f'{player.name}来到抓娃娃机前。')
    ctx.consume(energy=ENERGY_COST)
    if npc is not None:
        ctx.consume(energy=ENERGY_COST, chara=npc)
    player.set_money(player.get_money() - CLAW_COST)
    ctx.say_block('work', f'资金-{CLAW_COST}（剩余{player.get_money()}）')
    # 约会对象完成本局后才可以离队用餐，独自游玩不占用其他同行者的时间。
    guests = (npc.id,) if npc is not None else ()
    with world.activity_manager.host(*guests):
        ctx.advance_time(CLAW_MINUTES)
    if hit:
        first = world.collection.record_plush(plush_id, world.time_manager.get_total_minutes())
        world.item_manager.gain_items('gift_plush', 1)
        ctx.say(f'抓到了{PLUSH[plush_id]}！' + ('首次收录！' if first else ''))
        ctx.say('获得毛绒玩偶 ×1，可在送礼时使用。')
        if wish_hit:
            ctx.say(f'这是{npc.name}今天想要的玩偶。')
    else:
        ctx.say('抓手落在了空位上。')

    # 以落空时的来源保底，命中和实现心愿各保留原有增量。
    baseline = {'achievement_source': 10, 'happiness_source': 20}
    base = {'achievement_source': 60, 'happiness_source': 40} if hit else baseline
    player_source = command_source(new_source(base), player, player, CLAW_MINUTES, baseline=baseline)
    ctx.say_source(player_source, player.name)
    source_proc(player_source, player, player, ctx, apply_mood=False)
    if npc is not None:
        npc_baseline = baseline | {'love_source': 10}
        npc_base = base | {'love_source': 20} if hit else npc_baseline
        if wish_hit:
            npc_base = {'achievement_source': 80, 'happiness_source': 50, 'love_source': 30}
        npc_source = command_source(new_source(npc_base), npc, player, CLAW_MINUTES,
                                    social=True, baseline=npc_baseline)
        ctx.say_source(npc_source, npc.name)
        source_proc(npc_source, player, npc, ctx, apply_mood=False)
        favor_trust_proc(npc_source, npc, ctx, ex_favor=5 if wish_hit else 0, ex_trust=2 if wish_hit else 0)
        apply_activity_completion_mood(npc)
    return ctx.result()


@register_cmd('claw_machine', '抓娃娃', '日常', can=can_claw, needs_target=False, frontend=True)
def claw_machine(world: World, option=None):
    """单人抓娃娃结算。"""
    return _settle(world, option, together=False)


@register_cmd('claw_together', '一起抓娃娃', '日常', can=can_claw_together, frontend=True)
def claw_together(world: World, option=None):
    """共同抓娃娃结算。"""
    return _settle(world, option, together=True)
