"""角色自主选择常去地点的静态偏好配置与纯函数。"""

import json
import math
import random

from data.data_loader import DATA_DIR

with open(DATA_DIR / "location_preferences.json", "r", encoding="utf-8") as _f:
    LOCATION_PREFERENCES = json.load(_f)


def get_location_weight(sg_id: str, region: str, node: str) -> float:
    """返回 1 至 3 的地点权重，缺失或非法的值按普通地点处理。"""
    regions = LOCATION_PREFERENCES.get(sg_id)
    if not isinstance(regions, dict):
        return 1.0
    nodes = regions.get(region)
    if not isinstance(nodes, dict):
        return 1.0
    value = nodes.get(node)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 1.0
    return float(value) if 1.0 <= value <= 3.0 else 1.0


def preferred_region_weight(sg_id: str, region: str, nodes) -> float:
    """候选节点中的最大偏好权重；无有效候选时返回 1.0。"""
    regions = LOCATION_PREFERENCES.get(sg_id)
    preferred = regions.get(region) if isinstance(regions, dict) else None
    if not isinstance(preferred, dict):
        return 1.0
    return max((get_location_weight(sg_id, region, n) for n in preferred if n in nodes), default=1.0)


def choose_node(sg_id: str, region: str, nodes):
    """仅从传入节点列表中按权重随机选择；空列表返回 None。"""
    candidates = list(nodes) if nodes else []
    if not candidates:
        return None
    weights = [get_location_weight(sg_id, region, node) for node in candidates]
    if len(set(weights)) == 1:
        return random.choice(candidates)
    return random.choices(candidates, weights=weights, k=1)[0]


def choose_region(sg_id: str, regions, maps):
    """仅从传入区域列表（且在 maps 中非空）中按区域偏好随机选择；无合法项返回 None。"""
    candidates = [r for r in regions if maps.get(r)]
    if not candidates:
        return None
    weights = [
        preferred_region_weight(sg_id, region, maps[region].keys()) for region in candidates
    ]
    if len(set(weights)) == 1:
        return random.choice(candidates)
    return random.choices(candidates, weights=weights, k=1)[0]


def stay_move_chance(sg_id: str, region: str, node: str, base: int) -> int:
    """偏好地点时将移动概率除以权重平方根；0 保持 0，正数至少保留 1。"""
    if base <= 0:
        return 0
    weight = get_location_weight(sg_id, region, node)
    if weight <= 1.0:
        return base
    return max(1, int(base / math.sqrt(weight)))
