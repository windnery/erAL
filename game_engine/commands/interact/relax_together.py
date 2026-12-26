from __future__ import annotations

import bisect
from typing import TYPE_CHECKING

from game_engine.commands._common import (
    favor_trust_proc,
    new_source,
    say_chara_line,
    source_proc,
)
from game_engine.data_pipeline.common_src_modify import command_source
from game_engine.data_pipeline.mood.mood_calc import apply_activity_completion_mood
from game_engine.utils.text_color import c_resource_delta

from ...models.shipgirl import ShipGirl

if TYPE_CHECKING:
    from world import World

from .._commands import register_cmd
from .._context import CommandContext
from .activity_together import _joinable


def _energy_cost(minutes: int) -> int:
    """共同放松的额外互动气力消耗，每30分钟10点，向上取整。"""
    return (10 * minutes + 29) // 30


def can(world: World, npc: ShipGirl):
    """双方能够参与原放松活动的全部剩余时间。"""
    if not _joinable(world, npc, "relax"):
        return False
    cost = _energy_cost(world.activity_manager.activities[npc.id].duration)
    return world.player.get_energy() >= cost and npc.get_energy() >= cost


@register_cmd("relax_together", "一起放松", "日常", can=can)
def relax_together(world: World, option: str):
    """一起放松
    world: 游戏世界对象
    option: 指令对象"""
    npc = world.npc_manager.get_npc_by_id(option)
    if not can(world, npc):
        return []
    ctx = CommandContext(world)
    source: dict[str, int] = new_source(
        {
            "happiness_source": 100,  # 欢乐
            "passivity_source": 50,  # 被动
        }
    )
    ctx.say(f"{world.player.name}和{npc.name}一起悠闲自在地度过一段时间…")

    say_chara_line(npc, ctx, "relax_together")

    # abl: 亲密、好感度系数、时间系数修正
    favor_lst = [100, 500, 1000, 5000, 10000, 30000]
    score = bisect.bisect_right(favor_lst, npc.favor)
    # 保留原活动对象引用，时间推进后据此判断是否真正完成放松。
    activity = world.activity_manager.activities[npc.id]
    minutes = activity.duration
    time_ratio = minutes / 10
    source["happiness_source"] = int((
        source["happiness_source"] + (npc.abl["intimacy_abl"] + score) * 10
    ) * time_ratio)
    source["passivity_source"] = int((
        source["passivity_source"] + (npc.abl["obedience_abl"] + score) * 5
    ) * time_ratio)

    # 玩家只获得自己参与时长的恢复，舰娘原活动继续正常结算。
    stamina_recovery, energy_recovery = activity.resource_delta(world.player, 0, minutes)
    ctx.recover(stamina=stamina_recovery, energy=energy_recovery)

    # 通用source修正
    source = command_source(source, npc, world.player, minutes, social=True,
                            baseline={'happiness_source': 10 * minutes, 'passivity_source': 5 * minutes})

    ctx.say_source(source, npc.name)

    # source转换过程统一处理
    # 共同放松本身不触发 source 心情概率，统一改由下方活动完成判定处理。
    source_proc(source, world.player, npc, ctx, apply_mood=False)

    # 体力和气力消耗
    energy_cost = _energy_cost(minutes)
    ctx.consume(energy=energy_cost, chara=world.player)
    ctx.consume(energy=energy_cost, chara=npc)
    ctx.say_block(
        "stamina",
        f"{world.player.name} {c_resource_delta('体力', stamina_recovery)} "
        f"{c_resource_delta('气力', energy_recovery)}",
    )

    # 处理好感和信赖
    favor_trust_proc(source, npc, ctx)

    # 推进时间
    ctx.advance_time(minutes)
    # 仅当原放松活动确实在本次共同放松中完成时结算一次心情，避免每段都刷心情。
    if activity.id == 'relax' and activity.duration == 0:
        apply_activity_completion_mood(npc)

    return ctx.result()
