from __future__ import annotations
from game_engine.commands._common import say_chara_line
from typing import TYPE_CHECKING

from game_engine.commands._commands import register_cmd
from game_engine.commands._common import new_source, favor_trust_proc, source_proc
from game_engine.commands._context import CommandContext
from data.time.time_data import COMMAND_TIME_DATA
from game_engine.data_pipeline.common_src_modify import command_source
from game_engine.data_pipeline.exp_calc import exp_calc
from game_engine.managers.NpcManager import NpcManager
from game_engine.models.shipgirl import ShipGirl
from game_engine.models.social_scene import may_interact
from game_engine.utils.text_color import c_notice

if TYPE_CHECKING:
    from world import World


def can(world: World, npc: ShipGirl):
    """执行判定"""
    if world.player.is_energy_empty() or not may_interact(world, npc):
        return False
    # 陷落阶段在喜欢以上 必定可用
    if npc.get_talent_value('relationship') >= 2:
        return True
    # 工作中
    if npc.is_working():
        return False
    # 好感度低
    if npc.favor < 120:
        return False
    # 亲密低
    if npc.abl['intimacy_abl'] < 3:
        return False

    return True


@register_cmd('rub_the_head', '摸头', '亲昵', can=can)
def rub_the_head(world: World, option: str):
    """摸头
    world: 游戏世界对象
    option: 指令对象"""
    ctx = CommandContext(world)
    npc = world.npc_manager.get_npc_by_id(option)
    source: dict[str, int] = new_source({
        'happiness_source': 150,  # 欢乐
        'love_source': 150,  # 情爱
        'disgust_source': 80,  # 反感
    })
    ctx.say(f'摸了摸{npc.name}的头……')

    say_chara_line(npc, ctx, 'rub_the_head')

    # 推进时间
    ctx.advance_time(COMMAND_TIME_DATA['rub_the_head'])

    # abl对source修正
    # abl: 亲密
    if npc.abl['intimacy_abl'] <= 3:
        source['happiness_source'] += 150 + npc.abl['intimacy_abl'] * 50
        source['love_source'] += 180 + npc.abl['intimacy_abl'] * 40
    elif npc.abl['intimacy_abl'] <= 5:
        source['happiness_source'] += 500 + npc.abl['intimacy_abl'] * 50
        source['love_source'] += 450 + npc.abl['intimacy_abl'] * 30
    elif npc.abl['intimacy_abl'] <= 8:
        source['happiness_source'] += 800 + npc.abl['intimacy_abl'] * 50
        source['love_source'] += 700 + npc.abl['intimacy_abl'] * 50
    elif npc.abl['intimacy_abl'] <= 11:
        source['happiness_source'] += 1000 + npc.abl['intimacy_abl'] * 90
        source['love_source'] += 900 + npc.abl['intimacy_abl'] * 50
    else:
        source['happiness_source'] += 1800 + npc.abl['intimacy_abl'] * 40
        source['love_source'] += 2000 + npc.abl['intimacy_abl'] * 20

    source['lust_source'] += 50 + npc.abl['desire_abl'] * 150
    source['passivity_source'] += 100 + npc.abl['obedience_abl'] * 200

    # 好感度->source
    favor = npc.favor
    if favor <= 500:
        source['happiness_source'] += favor
    elif favor <= 5000:
        source['happiness_source'] += 500 + (favor - 500) // 3
    else:
        source['happiness_source'] += 2000 + (favor - 5000) // 5

    # 睡眠中
    if npc.is_sleeping():
        source['happiness_source'] //= 2
        source['love_source'] //= 2

    # 旁人在场
    if (
        NpcManager.with_mob(npc.location['region'], npc.location['node'])
        and npc.abl['exposure_abl'] < 4  # abl:露出 < 4
        and npc.get_talent_value('sense_of_shame') > -1  # talent:不知羞耻
    ):
        source['exposure_source'] += 50
        source['escape_source'] += 30
        ctx.say(c_notice(f"有旁人在场，{npc.name}似乎有些害羞……"))

    # 通用source修正
    source = command_source(source, npc, world.player, ctx.elapsed_minutes, social=True)

    ctx.say_source(source)

    # source转换过程统一处理
    source_proc(source, world.player, npc, ctx)

    # 体力和气力消耗
    p_energy_cost = 50
    n_energy_cost = 50
    ctx.consume(energy=p_energy_cost, chara=world.player)
    ctx.consume(energy=n_energy_cost, chara=npc)

    # 处理好感和信赖
    favor_trust_proc(source, npc, ctx, True, ex_trust=1)

    # 经验
    if npc.is_dating():
        ctx.say_exp(exp_calc('love_exp', world.player))
        ctx.say_exp(exp_calc('love_exp', npc))

    return ctx.result()
