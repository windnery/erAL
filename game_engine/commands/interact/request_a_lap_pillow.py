from __future__ import annotations
from game_engine.commands._common import say_chara_line
from typing import TYPE_CHECKING

from config.map_config import CAN_SIT_LOC
from game_engine.commands._commands import register_cmd
from game_engine.commands._common import new_source, global_can, favor_trust_proc, source_proc
from game_engine.commands._context import CommandContext
from game_engine.commands.interact.participation import available_companion
from game_engine.models.home_life import place
from data.time.time_data import COMMAND_TIME_DATA
from game_engine.data_pipeline.common_src_modify import command_source
from game_engine.data_pipeline.exp_calc import exp_calc
from game_engine.managers.NpcManager import NpcManager
from game_engine.models.shipgirl import ShipGirl
from game_engine.utils.text_color import c_notice

if TYPE_CHECKING:
    from world import World


def can(world: World, npc: ShipGirl):
    """执行判定"""
    # 通用判定
    if not global_can(world.player, npc):
        return False
    # 工作中且陷落阶段在“爱”以下
    if npc.is_working() and npc.get_talent_value('relationship') < 3:
        return False
    region = world.player.location['region']
    node = world.player.location['node']
    if node not in CAN_SIT_LOC.get(region, []):
        return False
    # 陷落阶段在喜欢以上
    if npc.get_talent_value('relationship') >= 2:
        return True
    # 好感度低
    if npc.favor < 300:
        return False
    # 亲密低
    if npc.abl['intimacy_abl'] < 5:
        return False

    return True

@register_cmd('request_a_lap_pillow', '索求膝枕', '亲昵', can=can)
def request_a_lap_pillow(world: World, option: str):
    """索求膝枕
    world: 游戏世界对象
    option: 指令对象"""
    ctx = CommandContext(world)
    npc = world.npc_manager.get_npc_by_id(option)
    source: dict[str, int] = new_source({
        'love_source': 170,  # 情爱
        'exposure_source': 55,  # 露出
        'disgust_source': 50,  # 反感
    })
    ctx.say(f'向{npc.name}请求膝枕……')

    say_chara_line(npc, ctx, 'request_a_lap_pillow')

    # 推进时间
    minutes = COMMAND_TIME_DATA['request_a_lap_pillow']
    if available_companion(world, npc, minutes):
        with world.activity_manager.host(npc.id):
            ctx.advance_time(minutes)
        npc.set_cmd_cooldown('lap_follow:' + place(world.player.location),
                             world.time_manager.get_total_minutes() + 15)
    else:
        ctx.advance_time(minutes)

    # ABL: 亲密
    if npc.abl['intimacy_abl'] <= 1:
        source['love_source'] += npc.abl['intimacy_abl'] * 20
    elif npc.abl['intimacy_abl'] <= 3:
        source['love_source'] += 200 + npc.abl['intimacy_abl'] * 20
    elif npc.abl['intimacy_abl'] <= 5:
        source['love_source'] += 400 + npc.abl['intimacy_abl'] * 20
    elif npc.abl['intimacy_abl'] <= 8:
        source['love_source'] += 600 + npc.abl['intimacy_abl'] * 30
        source['exposure_source'] += 200 + npc.abl['intimacy_abl'] * 10
    elif npc.abl['intimacy_abl'] <= 11:
        source['love_source'] += 800 + npc.abl['intimacy_abl'] * 30
        source['exposure_source'] += 300 + npc.abl['intimacy_abl'] * 10
    else:
        source['love_source'] += 1800 + npc.abl['intimacy_abl'] * 20
        source['exposure_source'] += 700 + npc.abl['intimacy_abl'] * 10

    # 好感度
    if npc.favor <= 500:
        source['love_source'] += npc.favor // 2
        source['obedience_source'] += npc.favor // 5
    elif npc.favor <= 5000:
        source['love_source'] += 400 + (npc.favor - 500) // 5
        source['obedience_source'] += 150 + npc.favor // 20
        source['happiness_source'] += 400 + (npc.favor - 500) // 4
    else:
        source['love_source'] += 1200 + (npc.favor - 5000) // 7
        source['obedience_source'] += 400 + npc.favor // 100
        source['happiness_source'] += 1200 + (npc.favor - 5000) // 4

    source['passivity_source'] = 120 + 240 * npc.abl['obedience_abl']

    # 旁人在场
    if (
        NpcManager.with_mob(npc.location['region'], npc.location['node'])
        and npc.abl['exposure_abl'] < 5  # abl:露出 < 5
        and npc.get_talent_value('sense_of_shame') > -1  # talent:不知羞耻
    ):
        source['exposure_source'] += 150
        source['escape_source'] += 100
        ctx.say(c_notice(f"有旁人在场，{npc.name}似乎有些害羞……"))


    # 通用source修正
    source = command_source(source, npc, world.player, ctx.elapsed_minutes, social=True)

    ctx.say_source(source)


    # source转换过程统一处理
    source_proc(source, world.player, npc, ctx)

    # 体力和气力消耗
    p_energy_cost = 50
    n_energy_cost = 100
    ctx.consume(energy=p_energy_cost, chara=world.player)
    ctx.consume(energy=n_energy_cost, chara=npc)

    # 好感和信赖处理
    favor_trust_proc(source, npc, ctx, True)

    # 经验
    if npc.is_dating():
        ctx.say_exp(exp_calc('love_exp', world.player))
        ctx.say_exp(exp_calc('love_exp', npc))

    return ctx.result()
