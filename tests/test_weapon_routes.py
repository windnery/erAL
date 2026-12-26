"""核对资料和实际研发、安装接口，测试时只使用内存里的港区。"""

from graphlib import TopologicalSorter

from game_engine.gear_boxes import BOX_SOURCES
from game_engine.managers.ResearchManager import WORKSHOP
from game_engine.ship_gear import GEAR
from tools.build_ship_gear import build_tables
from world import World


def test_weapon_recipe_graph_matches_sources_and_all_inputs_registered():
    assert build_tables() == (GEAR, WORKSHOP)
    recipes = WORKSHOP['recipes']
    assert len(recipes) == 297
    assert set(GEAR['items']) == BOX_SOURCES.keys() | recipes.keys()
    graph = TopologicalSorter()
    groups, starters, routes = set(), set(), set()
    for product, recipe in recipes.items():
        for option in [recipe, *recipe.get('alternatives', [])]:
            groups.add((option['faction'], option['category']))
            assert option['money'] > 0
            inputs = option['inputs']
            assert all(0 < n <= 99 for n in inputs.values())
            equipment = inputs.keys() & GEAR['items'].keys()
            assert len(equipment) <= 1
            for supply in inputs.keys() - equipment:
                assert WORKSHOP['supplies'][supply]['name']
            if not equipment:
                assert option['note'] and option['faction'] in ('撒丁帝国', '北方联合', '鸢尾教国')
                starters.add(product)
            else:
                base, = equipment
                assert inputs[base] == 1
                assert (base, product) not in routes
                routes.add((base, product))
                graph.add(product, base)
    assert (len(groups), len(routes), len(starters)) == (48, 290, 18)
    assert len(set(graph.static_order())) == 328
    assert all(base in BOX_SOURCES or base in recipes for base, _ in routes)
    assert not any(item['type_id'] == 13 for item in GEAR['items'].values())
    assert 'equip_7340' not in GEAR['items']
    assert ('equip_90800', 'equip_91140') in routes


def test_royal_rainbow_gun_craft_and_equip(tmp_path):
    game = World()
    game.save_manager.sav_dir = tmp_path
    game.player.set_money(20000)
    manager = game.research_manager
    bag = game.item_manager
    bag.gain_items('equip_23040')
    start = game.time_manager.get_total_minutes()
    predecessor = 'equip_23040'
    for key in ['equip_23200', 'equip_23100', 'equip_23120']:
        row = manager.snapshot()['recipes'][key]
        assert row['faction'] == '皇家' and row['category'] == '重巡主炮'
        assert row['inputs'][predecessor] == 1
        for item, count in row['inputs'].items():
            if item != predecessor:
                bag.gain_items(item, count)
        assert manager.execute('craft', {'id': key})['ok']
        assert bag.items == {key: 1}
        predecessor = key
    assert game.player.money == 20000 - 1500 * 2 - 4000
    assert start == game.time_manager.get_total_minutes()
    assert GEAR['items'][key]['rarity'] == '海上传奇'
    ship = next(k for k in game.npc_manager.shipgirls if GEAR['ships'][k]['full']['type'] == '重巡')
    result = manager.execute('change_gear', {'id': ship, 'slot': 0, 'expected': None, 'item': key})
    assert result['ok'] and result['state']['slots'][0]['item'] == key and not bag.items


def test_material_only_base_recipe_works_without_a_brand(tmp_path):
    game = World()
    game.save_manager.sav_dir = tmp_path
    manager = game.research_manager
    game.player.set_money(140)
    key = 'equip_90800'
    start = manager.snapshot()['recipes'][key]
    assert not manager.execute('buy_missing', {'id': key, 'missing': start['inputs']})['ok']
    assert not manager.execute('craft', {'id': key})['ok']
    assert not game.item_manager.items and game.player.money == 140
    for item, count in start['inputs'].items():
        game.item_manager.gain_items(item, count)
    assert manager.execute('craft', {'id': key})['ok']
    assert game.item_manager.items == {key: 1} and game.player.money == 90
