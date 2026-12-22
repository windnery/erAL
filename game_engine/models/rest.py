"""休息地点设施分级与恢复比例。

集中定义小睡恢复的设施档位，避免各活动各自硬编码地点判断。
"""

from __future__ import annotations

from typing import Literal

RestTier = Literal["bed", "sofa", "bench"]

# 玩家小睡（完整 30 分钟）体力与气力恢复比例（百分点）。
PLAYER_NAP_PERCENT: dict[RestTier, tuple[int, int]] = {
    "bed": (25, 25),
    "sofa": (20, 20),
    "bench": (15, 15),
}

# 舰娘小憩（整轮）体力与气力恢复比例（百分点）。
NPC_NAP_PERCENT: dict[RestTier, tuple[int, int]] = {
    "bed": (10, 15),
    "sofa": (8, 12),
    "bench": (6, 9),
}


def classify_rest_location(region: str, node: str) -> RestTier | None:
    """按实际位置判断休息设施档位，未明确分类时返回空值。

    床：指挥官卧室。
    沙发：指挥官客厅、各宿舍 lounge、公共浴场休息室。
    长椅：运动区与食堂休息室。
    """
    if region == "home" and node == "bedroom":
        return "bed"
    if region == "home" and node == "living_room":
        return "sofa"
    if node == "lounge":
        return "sofa"
    if region == "public_bath" and node == "rest_area":
        return "sofa"
    if region in ("sports_area", "canteen") and node == "rest_area":
        return "bench"
    return None


def is_sofa_rest_location(region: str, node: str) -> bool:
    """判断位置是否为明确的沙发地点。"""
    return classify_rest_location(region, node) == "sofa"


def npc_nap_tier(region: str, node: str) -> RestTier:
    """舰娘小憩的设施档位：未分类位置按床计算。"""
    return classify_rest_location(region, node) or "bed"


def player_nap_tier(region: str, node: str) -> RestTier:
    """玩家小睡的设施档位：未明确分类的可小睡位置按长椅计算。"""
    return classify_rest_location(region, node) or "bench"


def player_nap_totals(
    max_stamina: int, max_energy: int, tier: RestTier
) -> tuple[int, int]:
    """按档位计算玩家完整小睡的体力、气力恢复量。"""
    stamina_percent, energy_percent = PLAYER_NAP_PERCENT[tier]
    return (
        max_stamina * stamina_percent // 100,
        max_energy * energy_percent // 100,
    )


def npc_nap_totals(
    max_stamina: int, max_energy: int, tier: RestTier
) -> tuple[int, int]:
    """按档位计算舰娘整轮小憩的体力、气力恢复量。"""
    stamina_percent, energy_percent = NPC_NAP_PERCENT[tier]
    return (
        max_stamina * stamina_percent // 100,
        max_energy * energy_percent // 100,
    )
