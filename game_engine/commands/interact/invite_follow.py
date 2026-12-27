from __future__ import annotations

from typing import TYPE_CHECKING

from config.time_config import FOLLOW_MINUTES
from game_engine.commands._common import get_attitude, add_attitude_mes, say_chara_line
from game_engine.models.social_scene import may_interact
from ...models.shipgirl import ShipGirl

if TYPE_CHECKING:
    from world import World

from .._commands import register_cmd
from .._context import CommandContext


def can(world: World, npc: ShipGirl):
    """执行判定"""
    if (npc.location != world.player.location or not may_interact(world, npc)
            or npc.is_resting() or npc.id in world.activity_manager.scheduled):
        return False
    # 工作中
    if npc.is_working():
        return False
    # 同行中
    if npc.has_follow_assignment():
        return False
    # 关系未达到友好
    if npc.get_talent_value("relationship") < 1:
        return False
    # 亲密度不足4
    if npc.abl["intimacy_abl"] < 4:
        return False
    # 好感度低于300
    if npc.favor < 300:
        return False

    return True


def follow_options(world, target_id):
    """同室且满足原有关系门槛的舰娘可一同受邀，每人单独判定。"""
    loc = world.player.location
    guests = [{'id': npc.id, 'name': npc.name}
              for npc in world.npc_manager.get_npcs_at(loc['region'], loc['node']) if can(world, npc)]
    if not any(row['id'] == target_id for row in guests):
        return []
    return [{'guests': guests, 'player_name': world.player.name, 'minutes': FOLLOW_MINUTES}]


def able(world: World, npc: ShipGirl) -> tuple[bool, str]:
    """执行成功判定
    返回 (是否成功, 明细字符串)，明细用于向玩家展示各影响因子的加减分"""
    success_score = 180
    mes, score = get_attitude(world.player, npc, 30)

    # 会话
    temp = {0: -10, 1: 0, 2: 10, 3: 20, 4: 30, 5: 40}.get(
        world.player.abl["talk_abl"], 50
    )
    score += temp
    mes = add_attitude_mes(mes, f"会话({temp})")
    # 恋人
    if npc.has_talent("lover"):
        score += 60
        mes = add_attitude_mes(mes, f"恋人(60)")

    if score >= success_score:
        mes += f"={score}≥{success_score} 成功！"
        ok = True
    else:
        mes += f"={score}<{success_score} 失败！"
        ok = False
    return ok, mes


@register_cmd("invite_follow", "邀请同行", "日常", can=can)
def invite_follow(world: World, option: str | dict):
    """提交时先复核整份名单，避免重复邀请或有人离场后只执行一半。"""
    if isinstance(option, dict):
        guests = option.get('guest_ids')
        if not isinstance(guests, list):
            return []
        ids = [option.get('target_id'), *guests]
    else:
        ids = [option]
    roster = world.npc_manager.shipgirls
    if (any(not isinstance(key, str) or key not in roster or not can(world, roster[key]) for key in ids)
            or len(set(ids)) != len(ids)):
        return []
    ctx = CommandContext(world)
    until = world.time_manager.get_total_minutes() + FOLLOW_MINUTES
    for key in ids:
        npc = roster[key]
        ok, detail = able(world, npc)
        ctx.say(f'邀请{npc.name}同行。', detail)
        say_chara_line(npc, ctx, 'invite_follow', outcome="success" if ok else "fail")
        if not ok:
            ctx.say(f"{npc.name}拒绝了邀请。")
            continue
        npc.cflag["following"] = True
        npc.follow_until = until
        ctx.say(f"{npc.name}同意同行 {FOLLOW_MINUTES} 分钟，预计到 {until // 60 % 24:02d}:{until % 60:02d}。")

    return ctx.result()
