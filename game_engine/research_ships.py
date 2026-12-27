"""已开放阵营的科研舰资料。仅在领取或恢复存档时将舰娘加入当前世界。"""

import json
from copy import deepcopy
from functools import lru_cache

from data.data_loader import DATA_DIR, load_attr_defs, merge_character_attrs


_DORMS = {
    '皇家': 'royal_dorm', '铁血': 'ironblood_dorm', '白鹰': 'eagle_union_dorm',
    '东煌': 'dragon_empiry_dorm', '重樱': 'sakura_dorm', '北方联合': 'northern_parliament_dorm',
}

# 沿用现有各舰种常见的生活体力、气力上限。战斗属性单独结算。
_VITALS = {
    '驱逐': (1600, 1550), '轻巡': (1750, 1700), '重巡': (1850, 1750),
    '超巡': (2000, 1800), '战巡': (2000, 1800), '战列': (2100, 1800),
    '航战': (2100, 1800), '航母': (1950, 1850),
}


@lru_cache(maxsize=1)
def _projects():
    return json.loads((DATA_DIR / 'research_projects.json').read_text(encoding='utf-8'))


def research_projects():
    """按图鉴编号返回已具备入港条件的研发名单。"""
    return deepcopy(_projects())


def research_templates():
    """按项目 ID 返回可直接构造 ShipGirl 的独立配置。"""
    definitions = load_attr_defs()
    talents = definitions['talent']
    faction_ids = {v: k for k, v in talents['alignment']['value'].items()}
    type_ids = {v: k for k, v in talents['ship_type']['value'].items()}
    result = {}
    for project in _projects():
        key, faction, kind = project['id'], project['faction'], project['ship_type']
        stamina, energy = _VITALS[kind]
        result[key] = merge_character_attrs(definitions, {
            'id': key, 'name': project['name'], 'rarity': project['rarity'],
            'armor_type': project['armor_type'], 'color': '#B6D8EE',
            'location': {'region': _DORMS[faction], 'node': key + '_room'},
            'base': {'max_stamina': stamina, 'stamina': stamina,
                     'max_energy': energy, 'energy': energy},
            'talent': {'alignment': faction_ids[faction], 'ship_type': type_ids[kind],
                       'sex': '0', 'relationship': '0', 'no_kiss_exp': '1', 'virgin': '1'},
            'schedule': {'sleep': {'start': [23, 0], 'end': [7, 0]}, 'works': []},
        })
    return result


def install_research_room(world, ship_id, *, rebuild=True):
    """在本局对应阵营的宿舍走廊加一间独立住房，重复加载时不重复建房。"""
    manager = world.map_manager
    npc = world.npc_manager
    template = npc.shipgirls_db[ship_id]
    # 现任秘书舰的睡眠地点在指挥官家，扩建时仍须保留原宿舍。
    base = npc.original_home(ship_id)
    region = base['region']
    node = base['node']
    npc.home_owners[(region, node)] = ship_id
    rooms = manager.maps[region]
    if node in rooms:
        return
    rooms[node] = {'name': template['name'] + '的房间', 'actions': {},
                   'links': {'corridor': 1}, 'tags': ['can_sit']}
    rooms['corridor']['links'][node] = 1
    if rebuild:
        manager._build_all_pairs_shortest_path()
