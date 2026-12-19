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
    return _can_join(world, npc, 'eat')


def can_read(world: World, npc: ShipGirl) -> bool:
    return _can_join(world, npc, 'read')


def _finish(ctx: CommandContext, npc: ShipGirl, minutes: int):
    """共享活动使用按时间修正的日常互动结算。"""
    source = new_source({'happiness_source': 80 * minutes // 10,
                         'passivity_source': 30 * minutes // 10})
    source = common_src_modify(source, npc)
    ctx.say_source(source, npc.name)
    source_proc(source, ctx.world.player, npc, ctx)
    favor_trust_proc(source, npc, ctx)
    ctx.advance_time(minutes)
    return ctx.result()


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
    before_stamina, before_energy = player.get_stamina(), player.get_energy()
    player.set_stamina(before_stamina + activity.progress_delta(stamina, elapsed, minutes, activity.total_duration))
    player.set_energy(before_energy + activity.progress_delta(energy, elapsed, minutes, activity.total_duration))
    ctx.say_block('stamina', f'{player.name} ' + c_recover(
        f'体力+{player.get_stamina() - before_stamina} 气力+{player.get_energy() - before_energy}'))
    return _finish(ctx, npc, minutes)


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
    return _finish(ctx, npc, minutes)
