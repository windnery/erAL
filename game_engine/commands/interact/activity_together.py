from __future__ import annotations

from typing import TYPE_CHECKING

from game_engine.commands._common import (
    favor_trust_proc,
    global_can,
    new_source,
    say_chara_line,
    source_proc,
)
from game_engine.data_pipeline.common_src_modify import command_source
from game_engine.activities.companionship import Pastime
from game_engine.managers.MapManager import MapManager
from game_engine.models.activity_route import is_activity_location
from game_engine.models.schedule import first_schedule_offset
from game_engine.utils.text_color import c_resource_delta

from .._commands import register_cmd
from .._context import CommandContext

if TYPE_CHECKING:
    from game_engine.models.shipgirl import ShipGirl
    from world import World


def _can_join(world: World, npc: ShipGirl, activity_id: str | tuple[str, ...]) -> bool:
    """目标同室且正在进行对应的自由活动时才可以参与。"""
    activity = world.activity_manager.activities.get(npc.id)
    activity_ids = (activity_id,) if isinstance(activity_id, str) else activity_id
    return (
        global_can(world.player, npc)
        and MapManager.is_same_loc(world.player, npc)
        and activity is not None
        and activity.id in activity_ids
        and bool(activity.duration)
    )


def _joinable(world: World, npc: ShipGirl, activity_id: str | tuple[str, ...]) -> bool:
    """共同参与原活动的剩余时长，固定日程优先。"""
    if not _can_join(world, npc, activity_id):
        return False
    if world.activity_manager.activity_blocked(npc):
        return False
    activity = world.activity_manager.activities[npc.id]
    home = world.npc_manager.shipgirls_db[npc.id]['location']
    start = world.time_manager.get_total_minutes()
    return first_schedule_offset(npc, home, start, activity.duration) is None


def can_eat(world: World, npc: ShipGirl) -> bool:
    """普通吃饭和居家用餐均允许同室玩家按剩余时长参与。"""
    return world.player.can_eat() and _joinable(world, npc, ("eat", "home_eat"))


# 一起阅读每分钟消耗1点气力。
def _read_cost(world: World, npc: ShipGirl) -> int:
    return world.activity_manager.activities[npc.id].duration


def can_read(world: World, npc: ShipGirl) -> bool:
    """同室且对方正在阅读，玩家气力足以支付实际参与时长的消耗。"""
    return _joinable(world, npc, "read") and world.player.get_energy() >= _read_cost(world, npc)


def _finish(ctx: CommandContext, npc: ShipGirl, minutes: int):
    """共享活动使用按时间修正的日常互动结算。"""
    source = new_source(
        {"happiness_source": 80 * minutes // 10, "passivity_source": 30 * minutes // 10}
    )
    source = command_source(source, npc, ctx.world.player, minutes, social=True)
    ctx.say_source(source, npc.name)
    # 底层日常活动正常完成时统一结算一次心情，这里不再叠加 source 概率判定。
    source_proc(source, ctx.world.player, npc, ctx, apply_mood=False)
    favor_trust_proc(source, npc, ctx)
    ctx.advance_time(minutes)


@register_cmd("eat_together", "一起吃饭", "日常", can=can_eat)
def eat_together(world: World, option: str):
    npc = world.npc_manager.get_npc_by_id(option)
    if not can_eat(world, npc):
        return []
    ctx = CommandContext(world)
    player = world.player
    activity = world.activity_manager.activities[npc.id]
    minutes = activity.duration
    ctx.say(f"{player.name}和{npc.name}一起享用餐点。")
    if npc.id not in world.activity_manager.hosted_guests:
        say_chara_line(npc, ctx, "eat_together")

    # 玩家从自己的参与起点开始结算，舰娘此前已经独立获得前段收益。
    stamina_delta, energy_delta = activity.resource_delta(player, 0, minutes)
    hunger_reduction = (player.hungry + activity.total_duration) * minutes // activity.total_duration
    ctx.recover(stamina=stamina_delta, energy=energy_delta)
    # 显示原始计算恢复量（即使已满值也照常显示）
    ctx.say_block(
        "stamina",
        f"{player.name} {c_resource_delta('体力', stamina_delta)} "
        f"{c_resource_delta('气力', energy_delta)}",
    )
    _finish(ctx, npc, minutes)
    # 只减少实际进食时长的饥饿量，保留自然增长及未食用部分。
    player.hungry = max(0, player.hungry - hunger_reduction)
    return ctx.result()


@register_cmd("read_together", "一起阅读", "日常", can=can_read)
def read_together(world: World, option: str):
    npc = world.npc_manager.get_npc_by_id(option)
    if not can_read(world, npc):
        return []
    ctx = CommandContext(world)
    activity = world.activity_manager.activities[npc.id]
    minutes = activity.duration
    ctx.say(f"{world.player.name}和{npc.name}一起安静地阅读。")
    say_chara_line(npc, ctx, "read_together")

    # 按实际参与时长结算并展示气力消耗。
    energy_cost = _read_cost(world, npc)
    ctx.consume(energy=energy_cost)
    _finish(ctx, npc, minutes)
    return ctx.result()


def _can_share(world, npc, key):
    if not _joinable(world, npc, key) or npc.move_steps:
        return False
    activity = world.activity_manager.activities[npc.id]
    if not isinstance(activity, Pastime) or not is_activity_location(npc, type(activity)):
        return False
    if key == 'drink' and npc.get_talent_value('wine_tolerance') <= -2:
        return False
    for chara in (world.player, npc):
        elapsed = activity.total_duration - activity.duration if chara is npc else 0
        _, energy = activity.resource_delta(chara, elapsed, activity.duration)
        if chara.get_energy() < -energy:
            return False
    return True


def _share(world, npc, text):
    """指挥官只结算自己参加的时间，舰娘沿原有活动时钟继续。"""
    activity = world.activity_manager.activities[npc.id]
    minutes = activity.duration
    ctx = CommandContext(world)
    ctx.say(text)
    _, energy = activity.resource_delta(world.player, 0, minutes)
    ctx.consume(energy=-energy)
    _finish(ctx, npc, minutes)
    return ctx.result()


@register_cmd('think_together', '询问在想什么', '日常', can=lambda w, n: _can_share(w, n, 'think'))
def ask_thoughts(world, option):
    npc = world.npc_manager.get_npc_by_id(option)
    if npc.get_energy() * 2 < npc.get_max_energy():
        topic = '最近的疲惫和休息安排'
    elif npc.hungry >= 180:
        topic = '下一餐想吃的东西'
    else:
        topic = '今天剩下的时间怎么安排'
    return _share(world, npc, f'问了问{npc.name}在想什么，两人聊起了{topic}。')


@register_cmd('play_together', '一起玩', '日常', can=lambda w, n: _can_share(w, n, 'play'))
def play_together(world, option):
    npc = world.npc_manager.get_npc_by_id(option)
    return _share(world, npc, f'和{npc.name}轮流玩掌机，一起挑战游戏里的关卡。')


@register_cmd('drink_together', '陪同喝酒', '日常', can=lambda w, n: _can_share(w, n, 'drink'))
def drink_together(world, option):
    npc = world.npc_manager.get_npc_by_id(option)
    drink = '以茶代酒' if world.player.get_talent_value('wine_tolerance') <= -2 else '举杯'
    return _share(world, npc, f'{world.player.name}{drink}，陪{npc.name}小酌了一会儿。')
