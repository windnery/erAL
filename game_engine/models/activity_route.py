from __future__ import annotations

from random import choices
from typing import TYPE_CHECKING, Any, Callable

from config import map_config
from game_engine.models.activity import Activity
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
) -> list[dict[str, Any]] | None:
    """默认优先选择最近地点，需要分流时按本区域候选负荷加权选择。"""
    if is_activity_location(sg, activity_cls):
        return []

    src_region, src_node = sg.location["region"], sg.location["node"]
    candidates = dict.fromkeys(
        (region, node)
        for tag in activity_cls.loc_tags
        for region, nodes in getattr(map_config, tag, {}).items()
        for node in nodes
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
    if destination_load is not None:
        local_paths = [candidate for candidate in paths if not candidate[0]]
        if local_paths:
            weights = []
            for _, minutes, path in local_paths:
                target = path[-1]
                load = destination_load(target['region'], target['node'])
                # 人数越少权重越高，同时适度偏好距离较近的用餐区。
                weights.append(1 / ((1 + load) * (1 + minutes / 4)))
            return choices(local_paths, weights=weights)[0][2]
    return min(paths, key=lambda candidate: candidate[:2])[2]
