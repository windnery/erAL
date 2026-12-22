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
    destination_region: str | None = None,
) -> list[dict[str, Any]] | None:
    """默认优先选择最近地点，需要分流时在该目标区域内按负荷加权选择。

    destination_floor 指定时，候选目的地须位于指定区域的指定楼层。
    """
    src_region, src_node = sg.location["region"], sg.location["node"]

    def matches_floor(region: str, node: str) -> bool:
        if destination_region is not None and region != destination_region:
            return False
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
    # Floyd 表已记录最短耗时。先按本区、耗时、地图配置顺序排列，
    # 只有真正可能入选的地点才重建步进路径、逐步检查门禁。
    ranked = []
    for order, (region, node) in enumerate(candidates):
        try:
            minutes = map_manager.get_travel_time(src_region, src_node, region, node)
        except KeyError:
            continue
        ranked.append((region != src_region, minutes, order, region, node))

    target_region = None
    paths = {}
    for cross_region, minutes, order, region, node in sorted(ranked):
        if target_region is not None and region != target_region:
            continue
        if can_enter is not None and not can_enter(region, node):
            continue
        path = map_manager.find_path(src_region, src_node, region, node)
        if not path or (path[-1]['region'], path[-1]['node']) != (region, node):
            continue
        if can_enter is not None and any(not can_enter(s['region'], s['node']) for s in path[:-1]):
            continue
        if destination_load is None:
            return path
        target_region = region
        paths[order] = (cross_region, minutes, path)

    if not paths:
        return None
    if len(paths) == 1:
        return next(iter(paths.values()))[2]
    # 加权抽取必须恢复地图配置顺序，同一份随机数仍对应同一地点。
    region_paths = [paths[i] for i in sorted(paths)]
    weights = []
    for _, minutes, path in region_paths:
        target = path[-1]
        load = destination_load(target['region'], target['node'])
        preference = get_location_weight(sg.id, target['region'], target['node'])
        weights.append(preference / ((1 + load) * (1 + minutes / 4)))
    return choices(region_paths, weights=weights)[0][2]
