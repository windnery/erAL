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
    """中低门槛身体骚扰：好感 ≥ 100 或友好以上解锁，衔接亲昵与高阶爱抚。"""
    if world.is_training() or not global_can(world.player, npc):
        return False
    if not may_interact(world, npc):
        return False
    if world.player.body_slots['hands'] == 0:
        return False
    if npc.is_working() and npc.get_talent_value('relationship') < 2:
        return False
    return npc.get_talent_value('relationship') >= 1 or npc.favor >= 100


@register_cmd('waist_caress', '搂腰摩挲', '性骚扰', can=can)
def waist_caress(world: World, option: str):
    """顺手揽住腰侧并隔衣摩挲，带出明显的亲密试探与羞涩反应。"""
    npc = world.npc_manager.get_npc_by_id(option)
    if not can(world, npc):
        return ''

    ctx = CommandContext(world)
    rel = npc.get_talent_value('relationship')
    is_lover = npc.has_talent('lover')
    intimacy = npc.abl['intimacy_abl']

    ctx.say(f'伸手揽住{npc.name}的细腰，指腹顺着腰侧轻轻摩挲……')

    with world.activity_manager.host(npc.id):
        ctx.advance_time(COMMAND_TIME_DATA['waist_caress'])

    base = {
        'happiness_source': 100 + intimacy * 15,
        'love_source': 120 + intimacy * 20,
        'lust_source': 90 + npc.abl['desire_abl'] * 40 + world.player.abl['finger_abl'] * 15,
        'exposure_source': 120,
        'passivity_source': 110 + npc.abl['obedience_abl'] * 60,
        'disgust_source': 0 if (rel >= 2 or is_lover) else max(0, 320 - intimacy * 35),
    }
    if rel >= 2 or is_lover:
        base['love_source'] += 140
        base['lust_source'] += 110
        ctx.say(f'{npc.name}轻颤了一下，顺势靠向你的怀侧，眼神变得有些柔和。')
    elif intimacy >= 3 or npc.favor >= 250:
        ctx.say(f'{npc.name}轻呼着按住你的手背，脸上泛起红晕，但动作并不算强硬。')
    else:
        ctx.say(f'{npc.name}僵硬了一下，有些别扭地拨开了你停留在腰侧的手。')

    source = new_source(base)
    if witnesses(world, npc) and npc.abl['exposure_abl'] < 5 and npc.get_talent_value('sense_of_shame') > -1:
        source['exposure_source'] += 120
        source['escape_source'] += 70
        ctx.say(c_notice(f'有旁人在场，{npc.name}显得格外在意周围的视线……'))

    source = common_src_modify(source, npc)
    ctx.say_source(source, npc.name)
    source_proc(source, world.player, npc, ctx)

    ctx.consume(energy=20, chara=world.player)
    ctx.consume(energy=30, chara=npc)

    favor_trust_proc(source, npc, ctx)
    if npc.is_dating():
        ctx.say_exp(exp_calc('love_exp', world.player))
        ctx.say_exp(exp_calc('love_exp', npc))

    return ctx.result()
