from __future__ import annotations

from typing import TYPE_CHECKING

from game_engine.commands._commands import register_cmd
from game_engine.models.shipgirl import ShipGirl

if TYPE_CHECKING:
    from world import World


def can(world: World, npc: ShipGirl):
    """执行判定：不知火正在工作"""
    if npc.id == 'shiranui' and npc.is_working():
        return True
    return False


@register_cmd('shiranui_shop', '不知火商店', '日常', can=can, frontend=True)
def shiranui_shop(world: World, option: str):
    """不知火商店（纯前端指令，后端不执行逻辑）"""
    return []


def can_self_serve(world: World) -> bool:
    """未招募不知火时，公共商店依然供应基础道具。"""
    return (world.player.location == {'region': 'shop_street', 'node': 'shop'}
            and 'shiranui' not in world.npc_manager.shipgirls)


@register_cmd('self_service_shop', '自助购买', '日常', can=can_self_serve,
              needs_target=False, frontend=True)
def self_service_shop(world: World, option=None):
    return []
