from __future__ import annotations

from random import random
from typing import TYPE_CHECKING

from config.mood_config import MOOD_BAD
from data.time.time_data import COMMAND_TIME_DATA
from game_engine.commands._commands import register_cmd
from game_engine.commands._common import favor_trust_proc, new_source, source_proc
from game_engine.commands._context import CommandContext
from game_engine.commands.interact.wake_up import is_napping
from game_engine.data_pipeline.common_src_modify import common_src_modify
from game_engine.models.schedule import sleep_window_end
from game_engine.models.shipgirl import ShipGirl
from game_engine.models.social_scene import witnesses
from game_engine.utils.text_color import c_notice

if TYPE_CHECKING:
    from world import World


def can(world: World, npc: ShipGirl) -> bool:
    """目标处于定时睡眠或小憩、且当前房间没有其他清醒旁观者时可用。"""
    if world.is_training() or world.player.is_energy_empty():
        return False
    if world.player.body_slots['hands'] == 0:
        return False
    if npc.location != world.player.location:
        return False
    if npc.cflag.get('unconscious', False):
        return False
    if not (npc.is_sleeping() or is_napping(world, npc)):
        return False
    if witnesses(world, npc):
        return False
    return True


def wake_chance(world: World, npc: ShipGirl, *, from_sleep: bool) -> float:
    """计算趁睡恶作剧惊醒对方的概率：深睡较低，小憩较高，指技可小幅降低风险。"""
    base = 0.25 if from_sleep else 0.45
    reduction = world.player.abl['finger_abl'] * 0.04
    return max(0.05, base - reduction)


def _wake_target(world: World, npc: ShipGirl, *, was_sleeping: bool, now: int) -> None:
    """被惊醒时解除睡眠或小憩状态，并在本次睡眠时段保留清醒豁免。"""
    if was_sleeping:
        end = sleep_window_end(npc, now)
        if end is not None:
            npc.awake_until = end
        npc.cflag['sleeping'] = False
        scheduled = world.activity_manager.scheduled.get(npc.id)
        if scheduled is not None and scheduled.kind == 'sleep':
            world.activity_manager.scheduled.pop(npc.id, None)
    world.activity_manager.reset_activity(npc.id)
    world.activity_manager.reset_will_activity(npc.id)
    npc.move_steps = []


@register_cmd('sleep_tease', '趁睡恶作剧', '性骚扰', can=can)
def sleep_tease(world: World, option: str):
    """趁舰娘熟睡或小憩时悄悄动手动脚，存在把对方惊醒的风险。"""
    npc = world.npc_manager.get_npc_by_id(option)
    if not can(world, npc):
        return ''

    ctx = CommandContext(world)
    was_sleeping = npc.is_sleeping()
    now = world.time_manager.get_total_minutes()
    finger_lv = world.player.abl['finger_abl']
    woke_up = random() < wake_chance(world, npc, from_sleep=was_sleeping)

    ctx.say(f'趁着四下无人，悄悄凑到正在{"熟睡" if was_sleeping else "小憩"}的{npc.name}身旁动起了手脚……')

    if woke_up:
        _wake_target(world, npc, was_sleeping=was_sleeping, now=now)

    with world.activity_manager.host(npc.id):
        ctx.advance_time(COMMAND_TIME_DATA['sleep_tease'])

    if not woke_up:
        ctx.say(f'{npc.name}呼吸微微一乱，翻了个身却没有醒来……')
        source = common_src_modify(new_source({
            'b_pleasure_source': 40 + finger_lv * 10,
            'c_pleasure_source': 30 + finger_lv * 10,
            'lust_source': 120,
            'exposure_source': 100,
            'passivity_source': 80,
        }), npc)
        ctx.say_source(source, npc.name)
        source_proc(source, world.player, npc, ctx, apply_mood=False)
        ctx.consume(energy=25, chara=world.player)
        ctx.consume(energy=15, chara=npc)
        return ctx.result()

    # 惊醒分支：按关系区分容忍与动怒
    rel = npc.get_talent_value('relationship')
    is_close = npc.has_talent('lover') or rel >= 2
    if is_close:
        ctx.say(f'{npc.name}迷糊地睁开眼撞见了你的举动，满脸通红地按住了你的手……')
        base = {
            'love_source': 100,
            'lust_source': 120,
            'exposure_source': 180,
            'disgust_source': 120,
            'passivity_source': 100,
        }
    else:
        ctx.say(f'{npc.name}猛地惊醒并一把打掉了你的手！', c_notice(f'{npc.name}非常生气！'))
        npc.set_mood(MOOD_BAD)
        base = {
            'exposure_source': 240,
            'disgust_source': 800,
            'escape_source': 300,
            'fear_source': 120,
        }

    if was_sleeping and npc.awake_until is not None:
        ctx.say(c_notice(f'{npc.name}已经被彻底惊醒了。'))

    source = common_src_modify(new_source(base), npc)
    ctx.say_source(source, npc.name)
    source_proc(source, world.player, npc, ctx)

    ctx.consume(stamina=20, energy=40, chara=world.player)
    ctx.consume(energy=40, chara=npc)
    favor_trust_proc(source, npc, ctx)
    return ctx.result()
