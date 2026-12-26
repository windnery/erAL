from __future__ import annotations

from typing import TYPE_CHECKING

from game_engine.commands._commands import register_cmd
from game_engine.models.shipgirl import ShipGirl

if TYPE_CHECKING:
    from world import World


def can(world: World, npc: ShipGirl):
    """只在超市柜台交易，办公室代班不营业。"""
    return (npc.id == 'shiranui' and npc.is_working()
            and npc.location == world.player.location == {'region': 'shop_street', 'node': 'shop'})


@register_cmd('shiranui_shop', '选购道具', '日常', can=can, frontend=True)
def shiranui_shop(world: World, option: str):
    """茗的超市道具柜台（纯前端指令，后端不执行逻辑）"""
    return []


def can_self_serve(world: World) -> bool:
    """未招募不知火时，公共商店依然供应基础道具。"""
    return (world.player.location == {'region': 'shop_street', 'node': 'shop'}
            and 'shiranui' not in world.npc_manager.shipgirls)


@register_cmd('self_service_shop', '自助购买', '日常', can=can_self_serve,
              needs_target=False, frontend=True)
def self_service_shop(world: World, option=None):
    return []
