from __future__ import annotations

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
) -> list[dict[str, Any]] | None:
    """优先选择本区域最近的合适地点，其次选择跨区域最近地点。"""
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
    return min(paths, key=lambda candidate: candidate[:2])[2]
