from __future__ import annotations

from random import choices
from typing import TYPE_CHECKING, Any, Callable

from config import map_config
from game_engine.models.activity import Activity
from game_engine.models.location_preferences import get_location_weight
from game_engine.models.shipgirl import ShipGirl

if TYPE_CHECKING:
    from game_engine.managers.MapManager import MapManager


def is_activity_location(sg: ShipGirl, activity_cls: type[Activity]) -> bool:
    """判断当前位置是否符合任一活动地点标签。"""
    return not activity_cls.loc_tags or any(
        sg.location["node"] in getattr(map_config, tag, {}).get(sg.location["region"], [])
        for tag in activity_cls.loc_tags
    )


def plan_activity_route(
    sg: ShipGirl, activity_cls: type[Activity], map_manager: MapManager,
    can_enter: Callable[[str, str], bool] | None = None,
    destination_load: Callable[[str, str], int] | None = None,
    destination_floor: tuple[str, int] | None = None,
) -> list[dict[str, Any]] | None:
    """默认优先选择最近地点，需要分流时在该目标区域内按负荷加权选择。

    destination_floor 指定时，候选目的地须位于指定区域的指定楼层。
    """
    src_region, src_node = sg.location["region"], sg.location["node"]

    def matches_floor(region: str, node: str) -> bool:
        return destination_floor is None or (
            region == destination_floor[0]
            and map_manager.maps.get(region, {}).get(node, {}).get('floor') == destination_floor[1]
        )

    if is_activity_location(sg, activity_cls) and matches_floor(src_region, src_node):
        return []
    candidates = dict.fromkeys(
        (region, node)
        for tag in activity_cls.loc_tags
        for region, nodes in getattr(map_config, tag, {}).items()
        for node in nodes
        if matches_floor(region, node)
    )
    paths = []
    for region, node in candidates:
        if can_enter is not None and not can_enter(region, node):
            continue
        try:
            path = map_manager.find_path(src_region, src_node, region, node)
        except KeyError:
            continue
        if path and (path[-1]["region"], path[-1]["node"]) == (region, node):
            if can_enter is not None and any(not can_enter(step['region'], step['node']) for step in path):
                continue
            paths.append((region != src_region, sum(step["time"] for step in path), path))
    if not paths:
        return None
    # 默认路径：保持原有规则，优先同区域、其次按总耗时取最近候选。
    default_path = min(paths, key=lambda candidate: candidate[:2])
    if destination_load is not None:
        # 仅在默认路径的目标区域内按负荷加权选择；跨区前往该区域的路径同样参与。
        target_region = default_path[2][-1]['region']
        region_paths = [
            candidate for candidate in paths
            if candidate[2][-1]['region'] == target_region
        ]
        if len(region_paths) > 1:
            weights = []
            for _, minutes, path in region_paths:
                target = path[-1]
                load = destination_load(target['region'], target['node'])
                # 只在同区合规路径之间考虑偏好，保持门禁、取餐楼层与可达性约束。
                preference = get_location_weight(sg.id, target['region'], target['node'])
                weights.append(preference / ((1 + load) * (1 + minutes / 4)))
            return choices(region_paths, weights=weights)[0][2]
        # 候选仅一条时直接返回默认路径，不掷随机。
    return default_path[2]
