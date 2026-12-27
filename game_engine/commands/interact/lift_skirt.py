from __future__ import annotations

from typing import TYPE_CHECKING

from config.mood_config import MOOD_BAD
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

# 日常衣橱中明确属于裤装的下装编号，穿着这些时不可掀起裙子。
PANTS_ITEMS = frozenset({'blue_jeans', 'linen_shorts'})


def _wearing_pants(world: World, npc: ShipGirl) -> bool:
    """检查日常衣橱是否明确穿着裤装；未换装或穿裙装/连身装按可掀裙处理。"""
    wardrobe = getattr(world, 'wardrobe_manager', None)
    if wardrobe is None:
        return False
    outfit = wardrobe.worn.get(npc.id) or {}
    return outfit.get('bottom') in PANTS_ITEMS


def can(world: World, npc: ShipGirl) -> bool:
    """低门槛恶作剧/性骚扰：不设好感硬锁，但需清醒、有手、未穿裤装。"""
    if world.is_training() or not global_can(world.player, npc):
        return False
    if not may_interact(world, npc):
        return False
    if world.player.body_slots['hands'] == 0:
        return False
    if npc.is_working() and npc.get_talent_value('relationship') < 2:
        return False
    if _wearing_pants(world, npc):
        return False
    return True


@register_cmd('lift_skirt', '掀起裙子', '性骚扰', can=can)
def lift_skirt(world: World, option: str):
    """掀起裙子（参照 eraTW COM330）：低好感会遭反击与生气，高好感转为羞涩与刺激。"""
    npc = world.npc_manager.get_npc_by_id(option)
    if not can(world, npc):
        return ''

    ctx = CommandContext(world)
    rel = npc.get_talent_value('relationship')
    is_lover = npc.has_talent('lover')
    has_witness = bool(witnesses(world, npc))
    intimacy = npc.abl['intimacy_abl']

    ctx.say(f'趁着{npc.name}不备，伸手掀起了她的裙摆……')

    with world.activity_manager.host(npc.id):
        ctx.advance_time(COMMAND_TIME_DATA['lift_skirt'])

    source = new_source({
        'exposure_source': 300,
        'disgust_source': 650,
        'passivity_source': 100 + 120 * npc.abl['obedience_abl'],
        'conquest_source': 80 + 100 * npc.abl['sadism_abl'],
    })

    # 好感与亲密阶梯修正：关系越亲近，反感越低，情爱与欲情越高。
    if npc.favor >= 1500 or rel >= 3 or is_lover:
        source['love_source'] += 240 + intimacy * 25
        source['happiness_source'] += 200 + intimacy * 20
        source['lust_source'] += 180 + intimacy * 20
        source['exposure_source'] += intimacy * 20
        source['disgust_source'] -= intimacy * (45 if is_lover else 30) + 300
    elif npc.favor >= 500 or rel >= 2:
        source['love_source'] += 100 + intimacy * 15
        source['happiness_source'] += 100 + intimacy * 15
        source['lust_source'] += 90 + intimacy * 12
        source['exposure_source'] += intimacy * 15
        source['disgust_source'] -= intimacy * 20 + 150
    elif npc.favor >= 150 or rel >= 1:
        source['love_source'] += 30
        source['disgust_source'] -= intimacy * 10

    source['disgust_source'] = max(source['disgust_source'], 0)

    # 独处与旁人在场修正
    if not has_witness:
        source['lust_source'] = int(source['lust_source'] * 1.2)
        source['exposure_source'] = int(source['exposure_source'] * 0.8)
    elif npc.abl['exposure_abl'] < 5 and npc.get_talent_value('sense_of_shame') > -1:
        source['lust_source'] = int(source['lust_source'] * 0.5)
        source['exposure_source'] = int(source['exposure_source'] * 1.8)
        source['disgust_source'] = int(source['disgust_source'] * 1.3)
        source['escape_source'] += 120
        ctx.say(c_notice(f'周围还有旁人在场，{npc.name}窘迫得满脸通红！'))

    # 反应描述与低好感反击
    p_stamina_cost = 0
    if npc.favor < 150 and rel < 1:
        ctx.say(f'{npc.name}立刻按住裙摆狠狠推开了你，眼神充满戒备与怒意！')
        npc.set_mood(MOOD_BAD)
        p_stamina_cost = 40
    elif npc.favor < 400 and rel < 2:
        ctx.say(f'{npc.name}慌忙压住裙摆后退一步，瞪着你表达不满。')
        p_stamina_cost = 15
    elif rel >= 2 or is_lover:
        ctx.say(f'{npc.name}红着脸轻声嗔怪着按住裙摆，却没有真的推开你。')
    else:
        ctx.say(f'{npc.name}惊呼一声按住裙摆，显得既羞恼又有些手足无措。')

    source = common_src_modify(source, npc)
    ctx.say_source(source, npc.name)
    source_proc(source, world.player, npc, ctx)

    ctx.consume(stamina=p_stamina_cost, energy=20, chara=world.player)
    ctx.consume(energy=30, chara=npc)

    favor_trust_proc(source, npc, ctx)

    if npc.is_dating():
        ctx.say_exp(exp_calc('love_exp', world.player))
        ctx.say_exp(exp_calc('love_exp', npc))

    return ctx.result()
