from __future__ import annotations

from config.base_config import TALK_FATIGUE_THRESHOLD
from game_engine.commands._common import say_chara_line
from game_engine.utils.text_color import c_danger, c_notice
from typing import TYPE_CHECKING

from game_engine.commands._common import global_can, favor_trust_proc, source_proc
from game_engine.data_pipeline.common_src_modify import talk_source
from game_engine.models.social_scene import may_interact
from ...data_pipeline.exp_calc import exp_calc
from ...models.shipgirl import ShipGirl

if TYPE_CHECKING:
    from world import World

from .._commands import register_cmd
from .._context import CommandContext
from data.time.time_data import COMMAND_TIME_DATA


def can(world: World, npc: ShipGirl):
    """执行判定"""
    # 通用判定
    if not global_can(world.player, npc):
        return False
    if not may_interact(world, npc):
        return False
    # 会话疲劳判定 如果不是喜欢以上或恋人且已疲劳
    if npc.is_talk_fatigue and npc.get_talent_value('relationship') < 2 and not npc.has_talent('lover'):
        return False

    return True


@register_cmd('talk', '会话', '日常', can=can)
def talk(world: World, option: str):
    """会话
    world: 游戏世界对象
    option: 指令对象"""
    ctx = CommandContext(world)
    npc = world.npc_manager.get_npc_by_id(option)
    ctx.say(f'和{npc.name}聊了一会儿……')

    say_chara_line(npc, ctx, 'talk')

    # 推进时间
    ctx.advance_time(COMMAND_TIME_DATA['talk'])

    source = talk_source(world.player, npc)
    ctx.say_source(source, npc.name)

    # source转换过程统一处理
    source_proc(source, world.player, npc, ctx)

    # 体力和气力消耗
    energy_cost = 10
    ctx.consume(energy=energy_cost, chara=world.player)
    ctx.consume(energy=energy_cost, chara=npc)

    # 处理好感和信赖
    favor_trust_proc(source, npc, ctx)

    # 获得经验处理
    if npc.is_dating():
        ctx.say_exp(exp_calc('love_exp', world.player))
        ctx.say_exp(exp_calc('love_exp', npc))
    ctx.say_exp(exp_calc('talk_exp', world.player))
    ctx.say_exp(exp_calc('talk_exp', npc))

    # 会话疲劳值更新
    # 如果不是喜欢以上或恋人
    if npc.get_talent_value('relationship') < 2 and not npc.has_talent('lover'):
        base = 100 if npc.is_dating() else 200
        talk_failure = base // (4 + npc.abl['talk_abl'])
        if npc.talk_fatigue + talk_failure >= TALK_FATIGUE_THRESHOLD:
            npc.is_talk_fatigue = True
            ctx.say(
                f'{npc.name} 会话疲劳值 {npc.talk_fatigue}+{talk_failure}={c_danger(str(npc.talk_fatigue + talk_failure))}')
        else:
            ctx.say(f'{npc.name} 会话疲劳值 {npc.talk_fatigue}+{talk_failure}={npc.talk_fatigue + talk_failure}')
        npc.talk_fatigue += talk_failure
    elif npc.has_talent('lover'):
        ctx.say(c_notice(f'作为{npc.name}的[恋人]，她和你好像有说不完的话！'))
    elif npc.get_talent_value('relationship') >= 2:
        ctx.say(c_notice(f'由于和{npc.name}的关系非凡({npc.get_talent_name("relationship")})，她和你好像有说不完的话！'))

    return ctx.result()
