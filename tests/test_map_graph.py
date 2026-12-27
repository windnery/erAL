"""地图图模型测试：links 邻接完整性、Dijkstra 寻路、字符画地图视图"""
import json
from pathlib import Path

import pytest

from data.data_loader import load_maps
from data.time.time_data import LEAVE_TIME_DATA
from game_engine.managers.MapManager import MapManager, _INF
from game_engine.setting import SettingManager

MAPS_DIR = Path(__file__).parent.parent / 'data' / 'maps'


def test_all_nodes_have_valid_links():
    """所有区域节点都声明 links，且边指向同区域的真实节点"""
    maps = load_maps()
    for region, nodes in maps.items():
        for node_id, node in nodes.items():
            assert 'links' in node, f'{region}/{node_id} 缺少 links'
            for to, cost in node['links'].items():
                assert to in nodes, f'{region}/{node_id} -> {to} 不是本区域节点'
                assert isinstance(cost, int) and cost > 0, \
                    f'{region}/{node_id} -> {to} 通行时间非法'


def test_links_are_bidirectional():
    """无向连通图：每条边都有反向边"""
    maps = load_maps()
    for region, nodes in maps.items():
        for node_id, node in nodes.items():
            for to in node['links']:
                assert node_id in nodes[to]['links'], \
                    f'{region}: {to} -> {node_id} 缺少反向边'


def test_regions_are_connected():
    """每个区域的图从任意节点出发可达全部节点"""
    maps = load_maps()
    for region, nodes in maps.items():
        start = next(iter(nodes))
        visited = {start}
        queue = [start]
        while queue:
            cur = queue.pop()
            for to in nodes[cur]['links']:
                if to not in visited:
                    visited.add(to)
                    queue.append(to)
        assert visited == set(nodes), f'{region} 存在不可达节点: {set(nodes) - visited}'


def test_find_path_same_region():
    """同区域寻路：home 客厅到厨房直连 1 分钟"""
    mm = MapManager()
    steps = mm.find_path('home', 'living_room', 'home', 'kitchen')
    assert len(steps) == 1
    assert steps[0] == {"region": "home", "node": "kitchen", "time": 1}
    assert sum(s['time'] for s in steps) == 1


def test_find_path_same_region_through_intermediate():
    """同区域寻路可途经不同舰种宿舍分区及中央大厅。"""
    mm = MapManager()
    steps = mm.find_path('eagle_union_dorm', 'laffey_room', 'eagle_union_dorm', 'oklahoma_room')
    assert [s['node'] for s in steps] == ['destroyer_a_corridor', 'corridor', 'battleship_corridor', 'oklahoma_room']
    assert sum(s['time'] for s in steps) == 4


@pytest.mark.parametrize('region,room_count,division_count', [
    ('eagle_union_dorm', 49, 6), ('royal_dorm', 37, 5), ('sakura_dorm', 18, 3),
])
def test_large_dorms_have_divisions_and_keep_all_rooms(region, room_count, division_count):
    mm = MapManager()
    nodes = mm.maps[region]
    rooms = {key for key in nodes if key.endswith('_room')}
    divisions = {node for node in nodes['corridor']['links'] if node.endswith('_corridor')}
    assert len(rooms) == room_count
    assert len(divisions) == division_count
    assert sum(len(nodes[division]['links']) - 1 for division in divisions) == room_count
    for room in rooms:
        assert set(nodes[room]['links']) <= divisions
        assert len(nodes[room]['links']) == 1
        assert mm.get_travel_time(region, 'corridor', region, room) == 2
    assert 'can_sit' in nodes['lounge']['tags']
    assert {'lounge', 'common_kitchen', 'common_hall'} <= set(nodes['corridor']['links'])


def test_new_regions_and_public_facilities_are_accessible():
    mm = MapManager()
    assert {'sports_area', 'seaside'} <= set(mm.regions)
    assert set(mm.maps['sports_area']) == {
        'entrance', 'sports_field', 'gym', 'rest_area', 'changing_room', 'shower_room',
        'swimming_pool', 'basketball_court', 'tennis_court',
    }
    assert set(mm.maps['seaside']) == {'promenade', 'beach', 'viewpoint', 'fishing_spot', 'restaurant'}
    for region, node in (
        ('sports_area', 'shower_room'), ('seaside', 'viewpoint'), ('office', 'reception'),
        ('office', 'archives'), ('canteen', 'terrace'), ('shop_street', 'plaza'), ('library', 'stacks'),
    ):
        path = mm.find_path('home', 'living_room', region, node)
        assert (path[-1]['region'], path[-1]['node']) == (region, node)


def test_second_map_expansion_regions_and_facilities():
    mm = MapManager()
    new_regions = {
        'park': {'garden', 'lawn', 'pavilion', 'lakefront'},
        'entertainment_center': {'lobby', 'arcade', 'cinema', 'tabletop', 'karaoke'},
        'harbor': {'plaza', 'pier', 'berths', 'commission_office'},
        'public_bath': {'lobby', 'changing_room', 'bath_pool', 'rest_area'},
        'medical_center': {'clinic', 'recovery_room'},
    }
    assert set(new_regions) <= set(mm.regions)
    destinations = [(region, node) for region, nodes in new_regions.items() for node in nodes]
    for region, nodes in new_regions.items():
        assert set(mm.maps[region]) == nodes
    destinations.extend(('shop_street', node) for node in ('gift_shop', 'flower_shop', 'clothing_shop'))
    destinations.extend(('sports_area', node) for node in ('swimming_pool', 'basketball_court', 'tennis_court'))
    destinations.extend(('seaside', node) for node in ('fishing_spot', 'restaurant'))
    for region in (region for region in mm.maps if region.endswith('_dorm')):
        for node in ('common_kitchen', 'common_hall'):
            assert mm.maps[region]['corridor']['links'][node] == 1
            assert mm.maps[region][node]['links'] == {'corridor': 1}
            destinations.append((region, node))
    for region, node in destinations:
        path = mm.find_path('home', 'living_room', region, node)
        assert (path[-1]['region'], path[-1]['node']) == (region, node)


def test_saved_paths_are_rebuilt_after_dorm_repartition(world):
    region = 'eagle_union_dorm'
    world.player.location = {'region': region, 'node': 'corridor'}
    npc = world.npc_manager.get_npc_by_id('laffey')
    npc.location = {'region': region, 'node': 'laffey_room'}
    payload = json.loads(json.dumps(world.save_manager.serialize_world()))
    payload['data']['movement'] = {
        'dst_region': region, 'dst_node': 'oklahoma_room', 'dst_name': '俄克拉荷马的房间',
        'remaining_steps': [{'region': region, 'node': 'oklahoma_room', 'time': 1}],
    }
    payload['data']['activities'][npc.id]['move_steps'] = [
        {'region': region, 'node': 'corridor', 'time': 1},
        {'region': region, 'node': 'oklahoma_room', 'time': 1},
    ]
    assert world.save_manager.deserialize_world(payload) is None
    session = world.movement_manager.session
    assert [step['node'] for step in session.remaining_steps] == ['battleship_corridor', 'oklahoma_room']
    restored_npc = world.npc_manager.get_npc_by_id(npc.id)
    assert [step['node'] for step in restored_npc.move_steps] == [
        'destroyer_a_corridor', 'corridor', 'battleship_corridor', 'oklahoma_room',
    ]


def test_canteen_three_floor_navigation_and_old_path_restoration():
    mm = MapManager()
    path = mm.find_path('canteen', 'food_window', 'canteen', 'terrace')
    assert [step['node'] for step in path] == ['hall', 'second_floor', 'third_floor', 'terrace']
    assert sum(step['time'] for step in path) == 5
    assert {option['key'] for option in mm.get_available_nodes('canteen', 'second_floor')} == {
        'hall', 'east_dining', 'west_dining', 'third_floor', 'food_window_2', 'return',
    }
    assert {option['key'] for option in mm.get_available_nodes('canteen', 'third_floor')} == {
        'second_floor', 'terrace', 'private_room', 'rest_area', 'food_window_3', 'return',
    }
    assert all('can_queue' in mm.maps['canteen'][window]['tags']
               for window in ('food_window', 'food_window_2', 'food_window_3'))
    old_location = {'region': 'canteen', 'node': 'food_window'}
    old_steps = [{'region': 'canteen', 'node': 'terrace', 'time': 1}]
    assert mm.restore_saved_path(old_location, old_steps) == path


def test_find_path_cross_region():
    """跨区域寻路：leave_time + 目标区域入口到目标节点"""
    mm = MapManager()
    steps = mm.find_path('home', 'living_room', 'ironblood_dorm', 'z1_room')
    # 客厅到玄关 1 分钟 + home -> ironblood_dorm 3 分钟 + corridor -> z1_room 1 分钟
    assert sum(s['time'] for s in steps) == 5
    assert [s['node'] for s in steps] == ['foyer', 'corridor', 'z1_room']


def test_find_path_unknown_node_raises():
    """契约收紧：find_path 不再返回 None，不存在的节点直接 KeyError（fail-fast）。
    图的全连通性由 test_floyd_table_complete_and_symmetric 保证"""
    mm = MapManager()
    with pytest.raises(KeyError):
        mm.find_path('home', 'living_room', 'home', 'nonexistent')


def test_headquarters_and_faction_facilities_are_reachable(world):
    """总部新设施与六区办公室通过原有交通网络到达。"""
    mm = world.map_manager
    for region, entry in [('research_base', 'lab'), ('military_academy', 'classroom')]:
        assert mm.regions[region]['entry_node'] == entry
        assert set(LEAVE_TIME_DATA[region]) == set(mm.regions) - {region}
        assert all(LEAVE_TIME_DATA[other][region] == minutes for other, minutes in LEAVE_TIME_DATA[region].items())
        assert mm.get_travel_time('office', 'desk', region, entry) == 1
        for node in mm.maps[region]:
            steps = mm.find_path('home', 'kitchen', region, node)
            assert steps[-1]['node'] == node
            assert sum(s['time'] for s in steps) == world.get_map_view(region)['nodes'][node]['time'] + 1
    for option in world.command_manager.get_cmd_options('leave'):
        for node, minutes in option.get('shortcut_times', {}).items():
            assert world.get_map_view(option['key'])['nodes'][node]['time'] == minutes
        if option['key'].endswith('_dorm'):
            assert option['has_dorm']
            assert 'faction_office' in option['shortcut_times']
            region = option['key']
            assert world.get_map_view(region)['has_dorm']
            assert mm.maps[region]['faction_office']['links'] == {'corridor': 1}
            assert mm.find_path(region, 'corridor', region, 'faction_office') == [
                {'region': region, 'node': 'faction_office', 'time': 1},
            ]


def test_precise_destination_walks_real_route_and_rechecks_access(world, tmp_path):
    world.save_manager.sav_dir = tmp_path
    assert SettingManager(world).apply_initial_settings('测试', 2100, 2200, {
        'mode': 'new', 'faction': '铁血', 'ship_ids': ['Z23'],
    })['success']
    player, cmd, clock = world.player, world.command_manager, world.time_manager
    # 跨区到门店及同区移动均使用实际通行时间。只读预览不移动、不扣时。
    for region, node in [('shop_street', 'shop'), ('shop_street', 'street'),
                         ('research_base', 'weapon_lab'), ('military_academy', 'training_hall'),
                         ('ironblood_dorm', 'faction_office')]:
        now = clock.get_total_minutes()
        expected = world.get_map_view(region)['nodes'][node]['time']
        assert now == clock.get_total_minutes() and expected > 0
        target = {'region': region, 'node': node}
        cmd.do_cmd('leave', target)
        if world.movement_manager.session:
            world.event_manager.choose_option('continue_to_end')
        assert player.location == target
        assert clock.get_total_minutes() - now == expected
    now = clock.get_total_minutes()
    for invalid in [dict(region='eagle_union_dorm', node='faction_office'),
                    dict(region='shop_street', node='missing'), dict(region=[], node='shop'), {}]:
        assert not cmd.do_cmd('leave', invalid)
    employee = world.npc_manager.get_npc_by_id('akashi')
    world.npc_manager.set_loc('akashi', 'shop_street', 'akashi_quarters')
    employee.cflag['sleeping'] = True
    assert world.get_map_view('shop_street')['nodes']['akashi_quarters']['locked']
    target = {'region': 'shop_street', 'node': 'akashi_quarters'}
    assert '锁' in cmd.do_cmd('leave', target)[0]
    assert clock.get_total_minutes() == now
    assert player.location == {'region': 'ironblood_dorm', 'node': 'faction_office'}


def test_dorm_types_and_open_offices_follow_the_current_save(world, tmp_path):
    world.save_manager.sav_dir = tmp_path
    assert SettingManager(world).apply_initial_settings('测试', 2100, 2200, {
        'mode': 'new', 'faction': '皇家', 'ship_ids': ['javelin'],
    })['success']
    port = world.port_manager
    assert port.recruit('research_001')
    world.player.set_money(3500)
    assert port.build('重樱', 'port')['success']
    view = world.get_map_view('sakura_dorm')
    assert not view['has_dorm']
    assert set(view['nodes']) == {'corridor', 'faction_office'}
    assert not next(o for o in world.command_manager.get_cmd_options('leave') if o['key'] == 'sakura_dorm')['has_dorm']
    world.save_manager.save_game(1)
    assert port.build('重樱', 'dorm')['success']
    assert world.get_map_view('sakura_dorm')['has_dorm']
    assert world.save_manager.load_game(1) is None
    assert not world.get_map_view('sakura_dorm')['has_dorm']
    rooms = world.get_map_view('royal_dorm')['nodes']
    assert rooms['javelin_room']['ship_type'] == '驱逐'
    assert rooms['research_001_room']['ship_type'] == '轻巡'
    assert 'ship_type' not in rooms['faction_office']
    assert 'hood_room' not in rooms


def test_map_view_with_art():
    """有字符画的区域返回 lines/tokens，记号带节点标签，出口记号标记 exit"""
    mm = MapManager()
    view = mm.get_map_view('home')
    assert view['has_art'] is True
    assert len(view['lines']) > 0
    assert view['tokens']['01'] == {'node': 'living_room', 'label': '客厅'}
    assert view['tokens']['02'] == {'node': 'bedroom', 'label': '指挥官卧室'}
    assert view['tokens']['离开'] == {'exit': True, 'label': '离开'}
    assert view['region_name'] == '指挥官的家'


def test_map_view_without_art():
    """无字符画的区域 has_art=False，lines 为空"""
    mm = MapManager()
    view = mm.get_map_view('eagle_union_dorm')
    assert view['has_art'] is False
    assert view['lines'] == []


def test_visual_map_view_exposes_destinations_and_travel_times(world):
    world.player.location = {'region': 'canteen', 'node': 'hall'}
    view = world.get_map_view()
    assert view['current_region'] == 'canteen'
    assert view['current_node'] == 'hall'
    assert view['current_location_name'] == '一楼大厅'
    assert set(view['nodes']) == set(world.map_manager.maps['canteen'])
    assert view['nodes']['hall']['time'] == 0
    assert view['nodes']['food_window_2']['time'] == 3
    assert view['nodes']['food_window_3']['floor'] == 3
    assert view['nodes']['second_floor']['link_order'] == list(world.map_manager.maps['canteen']['second_floor']['links'])


def test_leave_previews_are_read_only_and_include_real_route_time(world):
    world.player.location = {'region': 'canteen', 'node': 'food_window_3'}
    now = world.time_manager.get_total_minutes()
    options = world.command_manager.get_cmd_options('leave')
    assert {o['key'] for o in options} == (set(world.map_manager.regions) - {'canteen'}) | {'return'}
    for option in options:
        if option['key'] == 'return':
            continue
        region = option['key']
        view = world.get_map_view(region)
        entry = world.map_manager.regions[region]['entry_node']
        assert view['entry_node'] == entry
        assert 'current_node' not in view
        route = world.map_manager.find_path('canteen', 'food_window_3', region, entry)
        assert view['nodes'][entry]['time'] == sum(step['time'] for step in route)
    for key in ('return', 'canteen', 'missing', None, {}):
        assert not world.command_manager.do_cmd('leave', key)
    assert world.time_manager.get_total_minutes() == now
    assert world.player.location == {'region': 'canteen', 'node': 'food_window_3'}
    assert world.movement_manager.session is None


def test_visual_map_does_not_disclose_other_rooms_npcs(world):
    region = 'eagle_union_dorm'
    world.player.location = {'region': region, 'node': 'corridor'}
    laffey = world.npc_manager.get_npc_by_id('laffey')
    world.npc_manager.set_loc(laffey.id, region, 'laffey_room')
    laffey.cflag['sleeping'] = True
    view = world.get_map_view()
    assert view['nodes']['laffey_room']['locked'] is True
    assert laffey.id not in {npc['id'] for npc in view['nearby_npcs']}
    laffey.home_access_granted = True
    assert world.get_map_view()['nodes']['laffey_room']['locked'] is False
    world.npc_manager.set_loc(laffey.id, region, 'corridor')
    assert laffey.id in {npc['id'] for npc in world.get_map_view()['nearby_npcs']}


def test_load_maps_strips_meta_keys():
    """load_maps 剥离 lines/tokens 元数据，节点遍历不会混入伪节点"""
    maps = load_maps()
    for region, nodes in maps.items():
        assert 'lines' not in nodes
        assert 'tokens' not in nodes
        for node_id, node in nodes.items():
            assert 'name' in node, f'{region}/{node_id} 不是有效节点'


def test_art_files_are_consistent():
    """字符画记号（方括号约定 [xxx]）都指向本区域真实节点"""
    maps = load_maps()
    for json_file in MAPS_DIR.glob('*.json'):
        if json_file.name.startswith('_'):
            continue
        data = json.loads(json_file.read_text('utf-8'))
        tokens = data.get('tokens', {})
        if not tokens:
            continue
        art = ''.join(data.get('lines', []))
        for token, meta in tokens.items():
            assert f'[{token}]' in art, \
                f'{json_file.stem}: 记号 [{token}] 未出现在字符画中'
            if meta.get('node'):
                assert meta['node'] in maps[json_file.stem], \
                    f'{json_file.stem}: 记号 {token} 指向不存在的节点 {meta["node"]}'


# ==================== Floyd 全局最短路表 ====================

def _all_node_pairs(mm: MapManager):
    """产出 (src_reg, src_node, dst_reg, dst_node) 全节点对"""
    pairs = []
    for s_reg, s_nodes in mm.maps.items():
        for s_node in s_nodes:
            for d_reg, d_nodes in mm.maps.items():
                for d_node in d_nodes:
                    pairs.append((s_reg, s_node, d_reg, d_node))
    return pairs


def test_floyd_table_complete_and_symmetric():
    """Floyd 表全连通（任意节点对可达），且时耗对称（无向图）"""
    mm = MapManager()
    for s_reg, s_node, d_reg, d_node in _all_node_pairs(mm):
        u = mm._node_index[(s_reg, s_node)]
        v = mm._node_index[(d_reg, d_node)]
        assert mm._dist[u][v] != _INF, \
            f'不可达: {s_reg}/{s_node} -> {d_reg}/{d_node}'
        # 无向：dist 对称
        assert mm._dist[u][v] == mm._dist[v][u], \
            f'不对称: {s_reg}/{s_node} <-> {d_reg}/{d_node}'


def test_floyd_path_reconstruction_matches_dist():
    """由 nxt 重建的路径总耗时 == dist[u][v]，且路径片段都为真实节点"""
    mm = MapManager()
    for s_reg, s_node, d_reg, d_node in _all_node_pairs(mm):
        u = mm._node_index[(s_reg, s_node)]
        v = mm._node_index[(d_reg, d_node)]
        expected = mm._dist[u][v]
        steps = mm.find_path(s_reg, s_node, d_reg, d_node)
        assert sum(s['time'] for s in steps) == expected
        if (s_reg, s_node) != (d_reg, d_node):
            assert len(steps) > 0
            assert steps[-1]['node'] == d_node, '路径终点应为目标节点'
            assert steps[-1]['region'] == d_reg, '路径终点区域应为目标区域'
        else:
            assert len(steps) == 0


def test_find_path_cross_region_includes_entry():
    """跨区寻路（查表）时耗正确，路径含目标区入口节点跳点"""
    mm = MapManager()
    # home/living_room -> ironblood_dorm/z1_room：home 内 1 + leave 3 + corridor->z1 1 = 5
    steps = mm.find_path('home', 'living_room', 'ironblood_dorm', 'z1_room')
    assert sum(s['time'] for s in steps) == 5
    # 目标区入口 corridor（ironblood_dorm）应在路径中
    assert steps[0]['node'] == 'foyer' and steps[1]['node'] == 'corridor'
    assert steps[-1]['node'] == 'z1_room'


def test_find_path_cross_region_accounts_for_src_walk():
    """跨区时源区域内部走到入口节点的耗时计入总耗时"""
    mm = MapManager()
    # home/bedroom -> bedroom->living->foyer(2) + leave home->ironblood(3) + corridor->z1(1) = 6
    steps = mm.find_path('home', 'bedroom', 'ironblood_dorm', 'z1_room')
    assert sum(s['time'] for s in steps) == 6
    assert [s['node'] for s in steps] == ['living_room', 'foyer', 'corridor', 'z1_room']


def test_floyd_build_time_reasonable():
    """建表耗时应在合理范围（规模 129 节点，亚秒级）"""
    import time
    start = time.perf_counter()
    MapManager()
    elapsed = time.perf_counter() - start
    assert elapsed < 1.0, f'Floyd 建表耗时异常: {elapsed:.3f}s'
