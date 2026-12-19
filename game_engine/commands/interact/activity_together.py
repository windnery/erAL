from __future__ import annotations

from typing import TYPE_CHECKING

from data.time.time_data import COMMAND_TIME_DATA
from game_engine.commands._common import favor_trust_proc, global_can, new_source, say_chara_line, source_proc
from game_engine.data_pipeline.common_src_modify import common_src_modify
from game_engine.managers.MapManager import MapManager
from game_engine.utils.text_color import c_recover

from .._commands import register_cmd
from .._context import CommandContext

if TYPE_CHECKING:
    from game_engine.models.shipgirl import ShipGirl
    from world import World


def _can_join(world: World, npc: ShipGirl, activity_id: str) -> bool:
    """目标同室且正在进行对应的自由活动时才可以参与。"""
    activity = world.activity_manager.activities.get(npc.id)
    return (global_can(world.player, npc) and MapManager.is_same_loc(world.player, npc)
            and activity is not None and activity.id == activity_id and bool(activity.duration))


def can_eat(world: World, npc: ShipGirl) -> bool:
    """同时支持普通吃饭(eat)与在家吃饭(home_eat)活动，且玩家饥饿度达标。"""
    activity = world.activity_manager.activities.get(npc.id)
    return (world.player.can_eat()
            and global_can(world.player, npc) and MapManager.is_same_loc(world.player, npc)
            and activity is not None and activity.id in ('eat', 'home_eat') and bool(activity.duration))


# 一起阅读30分钟的双项消耗基准（体力15、气力20）
READ_STAMINA_BASE = 15
READ_ENERGY_BASE = 20


def _read_cost(world: World, npc: ShipGirl) -> tuple[int, int]:
    """按实际参与时长计算一起阅读的体力/气力消耗（向上取整）。"""
    activity = world.activity_manager.activities[npc.id]
    minutes = min(activity.duration, COMMAND_TIME_DATA['read_together'])
    stamina = (READ_STAMINA_BASE * minutes + 29) // 30
    energy = (READ_ENERGY_BASE * minutes + 29) // 30
    return stamina, energy


def can_read(world: World, npc: ShipGirl) -> bool:
    """同室且对方正在阅读，玩家体力与气力足以支付本次消耗。"""
    if not _can_join(world, npc, 'read'):
        return False
    stamina, energy = _read_cost(world, npc)
    return (world.player.get_stamina() >= stamina
            and world.player.get_energy() >= energy)


def _finish(ctx: CommandContext, npc: ShipGirl, minutes: int):
    """共享活动使用按时间修正的日常互动结算。"""
    source = new_source({'happiness_source': 80 * minutes // 10,
                         'passivity_source': 30 * minutes // 10})
    source = common_src_modify(source, npc)
    ctx.say_source(source, npc.name)
    source_proc(source, ctx.world.player, npc, ctx)
    favor_trust_proc(source, npc, ctx)
    ctx.advance_time(minutes)


@register_cmd('eat_together', '一起吃饭', '日常', can=can_eat)
def eat_together(world: World, option: str):
    npc = world.npc_manager.get_npc_by_id(option)
    if not can_eat(world, npc):
        return []
    ctx = CommandContext(world)
    player = world.player
    activity = world.activity_manager.activities[npc.id]
    minutes = min(activity.duration, COMMAND_TIME_DATA['eat_together'])
    ctx.say(f'{player.name}和{npc.name}一起享用餐点。')
    say_chara_line(npc, ctx, 'eat_together')

    # 玩家只恢复陪同用餐时长对应的份额，舰娘由自身活动正常结算。
    elapsed = activity.total_duration - activity.duration
    stamina, energy = activity.resource_totals(player)
    stamina_delta = activity.progress_delta(stamina, elapsed, minutes, activity.total_duration)
    energy_delta = activity.progress_delta(energy, elapsed, minutes, activity.total_duration)
    before_stamina, before_energy = player.get_stamina(), player.get_energy()
    player.set_stamina(before_stamina + stamina_delta)
    player.set_energy(before_energy + energy_delta)
    # 显示原始计算恢复量（即使已满值也照常显示）
    ctx.say_block('stamina', f'{player.name} ' + c_recover(
        f'体力+{stamina_delta} 气力+{energy_delta}'))
    meal_end = world.time_manager.get_total_minutes() + minutes
    _finish(ctx, npc, minutes)
    # 用餐结束时清零饥饿，保留可能发生的后续强制休息时间。
    player.hungry = 0
    player.hunger_natural_change(world.time_manager.get_total_minutes() - meal_end)
    return ctx.result()


@register_cmd('read_together', '一起阅读', '日常', can=can_read)
def read_together(world: World, option: str):
    npc = world.npc_manager.get_npc_by_id(option)
    if not can_read(world, npc):
        return []
    ctx = CommandContext(world)
    activity = world.activity_manager.activities[npc.id]
    minutes = min(activity.duration, COMMAND_TIME_DATA['read_together'])
    ctx.say(f'{world.player.name}和{npc.name}一起安静地阅读。')
    say_chara_line(npc, ctx, 'read_together')

    # 按实际参与时长结算少量双项消耗，并照常展示具体数值
    stamina_cost, energy_cost = _read_cost(world, npc)
    ctx.consume(stamina=stamina_cost, energy=energy_cost)
    _finish(ctx, npc, minutes)
    return ctx.result()
