from __future__ import annotations

from typing import TYPE_CHECKING

from data.time.time_data import COMMAND_TIME_DATA
from game_engine.commands._commands import register_cmd
from game_engine.commands._common import favor_trust_proc, global_can, new_source, source_proc
from game_engine.commands._context import CommandContext
from game_engine.data_pipeline.common_src_modify import common_src_modify
from game_engine.data_pipeline.exp_calc import exp_calc
from game_engine.models.shipgirl import ShipGirl
from game_engine.models.social_scene import may_interact, witnesses
from game_engine.utils.text_color import c_notice

if TYPE_CHECKING:
    from world import World


def can(world: World, npc: ShipGirl) -> bool:
    """低门槛言语/近距离挑逗：清醒同室可用，工作中需友好以上。"""
    if world.is_training() or not global_can(world.player, npc):
        return False
    if not may_interact(world, npc):
        return False
    if npc.is_working() and npc.get_talent_value('relationship') < 1:
        return False
    return True


@register_cmd('whisper_tease', '贴耳调戏', '性骚扰', can=can)
def whisper_tease(world: World, option: str):
    """凑近耳边低声调戏，借由话术与关系带动欲情与情绪变化。"""
    npc = world.npc_manager.get_npc_by_id(option)
    if not can(world, npc):
        return ''

    ctx = CommandContext(world)
    rel = npc.get_talent_value('relationship')
    is_lover = npc.has_talent('lover')
    talk_lv = world.player.abl['talk_abl']
    intimacy = npc.abl['intimacy_abl']

    ctx.say(f'凑到{npc.name}耳边，压低声音说了句轻佻的话……')

    with world.activity_manager.host(npc.id):
        ctx.advance_time(COMMAND_TIME_DATA['whisper_tease'])

    if rel >= 2 or is_lover:
        base = {
            'happiness_source': 180 + intimacy * 15,
            'love_source': 200 + intimacy * 20,
            'lust_source': 220 + talk_lv * 35,
            'exposure_source': 110,
            'passivity_source': 140 + npc.abl['obedience_abl'] * 40,
        }
        ctx.say(f'{npc.name}的耳根迅速泛红，缩了缩脖子，小声嘀咕着回应了你。')
    elif rel >= 1 or npc.favor >= 150:
        base = {
            'happiness_source': 100 + intimacy * 10,
            'love_source': 110 + intimacy * 10,
            'lust_source': 130 + talk_lv * 25,
            'exposure_source': 100,
            'passivity_source': 100 + npc.abl['obedience_abl'] * 30,
            'disgust_source': max(0, 140 - intimacy * 20 - talk_lv * 10),
        }
        ctx.say(f'{npc.name}被突如其来的耳语弄得浑身一颤，红着脸微微拉开了半步距离。')
    else:
        base = {
            'lust_source': 60 + talk_lv * 15,
            'exposure_source': 80,
            'passivity_source': 70,
            'disgust_source': max(80, 260 - talk_lv * 20),
            'escape_source': 80,
        }
        ctx.say(f'{npc.name}皱眉偏过头避开你的气息，显然对这种轻浮的举动有些抵触。')

    source = new_source(base)
    if witnesses(world, npc) and npc.abl['exposure_abl'] < 5 and npc.get_talent_value('sense_of_shame') > -1:
        source['exposure_source'] += 90
        source['lust_source'] += 40
        source['escape_source'] += 40
        ctx.say(c_notice(f'周围还有旁人在场，{npc.name}一边留意四周一边红了脸……'))

    source = common_src_modify(source, npc)
    ctx.say_source(source, npc.name)
    source_proc(source, world.player, npc, ctx)

    ctx.consume(energy=15, chara=world.player)
    ctx.consume(energy=20, chara=npc)

    favor_trust_proc(source, npc, ctx)
    ctx.say_exp(exp_calc('talk_exp', world.player))
    if npc.is_dating():
        ctx.say_exp(exp_calc('love_exp', world.player))
        ctx.say_exp(exp_calc('love_exp', npc))

    return ctx.result()
