"""用真实接口覆盖采购、研发、安装、改造、存读档和越权操作。"""

from concurrent.futures import ThreadPoolExecutor

import pytest

from api import Api
from game_engine.managers.ResearchManager import RETROFITS, WORKSHOP
from game_engine.ship_gear import GEAR
from tools.build_ship_gear import build
from world import World


BASE = 'equip_11040'
EARLY = 'equip_11060'
FINAL = 'equip_11140'


@pytest.fixture
def api(tmp_path, monkeypatch):
    game = World()
    game.save_manager.sav_dir = tmp_path
    game.codex_manager.enable_persistence()
    game.player.money = 10000
    monkeypatch.setattr('api.report_crash', lambda *args, **kwargs: None)
    bridge = Api.__new__(Api)
    bridge._bind(game)
    return bridge


def snapshot(api, *args):
    return api.call('research_manager', 'snapshot', *args)


def execute(api, action, key, **args):
    return api.call('research_manager', 'execute', action, {'id': key, **args})


def change(api, slot, item, expected=None, ship='Z23'):
    return execute(api, 'change_gear', ship, slot=slot, item=item, expected=expected)['ok']


def buy(api, key, count=1):
    assert execute(api, 'buy', key, count=count)['ok']


def test_gear_generated_from_wiki_and_all_slots_covered(api):
    assert build() == GEAR
    research = api.managers['research_manager']
    assert set(GEAR['ships']) == set(api.managers['world'].npc_manager.shipgirls) | set(research.projects)
    assert {key for key, ship in GEAR['ships'].items() if 'retrofit' in ship} == set(RETROFITS)
    assert len(GEAR['ships']) == 149 and len(GEAR['items']) == 21
    assert set(GEAR['items']) == set(WORKSHOP['gear_prices']) | set(WORKSHOP['recipes'])
    assert len({item['type_id'] for item in GEAR['items'].values()}) == 16
    for ship in GEAR['ships'].values():
        for profile in ship.values():
            assert len(profile['slots']) == 5
            for slot in profile['slots']:
                assert any(item['type_id'] in slot and profile['type'] not in item['forbidden']
                           for item in GEAR['items'].values())


def test_tree_crafting_equipped_inputs_and_roundtrip(api):
    game = api.managers['world']
    bag = game.item_manager.items
    start = game.time_manager.get_total_minutes()
    game.player.money = 928
    missing = {BASE: 1, 'steel_basic': 12, 'explosive_basic': 9, 'rubber_natural': 9}
    assert not execute(api, 'buy_missing', EARLY, missing={**missing, BASE: True})['ok']
    assert not execute(api, 'buy_missing', EARLY, missing={BASE: 1})['ok']
    assert not execute(api, 'buy', EARLY, count=1)['ok'] and not bag
    assert execute(api, 'buy_missing', EARLY, missing=missing)['ok']
    assert not execute(api, 'buy_missing', EARLY, missing=missing)['ok']
    assert bag == missing and game.player.money == 738
    assert execute(api, 'craft', EARLY)['ok']
    assert change(api, 0, EARLY)
    assert snapshot(api, 'Z23')['bonus'] == {'炮击': 12}
    assert snapshot(api)['items'][EARLY]['equipped'] == ['Z23 · 1 号位']
    assert not bag
    materials = {'steel_fine': 18, 'explosive_b': 15, 'rubber_synthetic': 15}
    assert not execute(api, 'buy_missing', FINAL, missing=materials)['ok']
    for key, count in materials.items():
        buy(api, key, count)
    assert not execute(api, 'craft', FINAL)['ok']
    assert bag == materials and game.player.money == 400
    assert change(api, 0, None, EARLY) and not change(api, 0, None, EARLY)
    assert execute(api, 'craft', FINAL)['ok'] and bag == {FINAL: 1}
    assert change(api, 0, FINAL)
    assert not bag and game.player.money == 0 and game.time_manager.get_total_minutes() == start
    api.call('save_manager', 'save_game', 1)
    assert change(api, 0, None, FINAL) and bag == {FINAL: 1}
    for _ in range(2):
        assert api.call('save_manager', 'load_game', 1) is None
        state = snapshot(api, 'Z23')
        assert state['slots'][0]['item'] == FINAL and state['bonus'] == {'炮击': 25}
        assert not game.item_manager.items
    assert change(api, 0, None, FINAL) and game.item_manager.items == {FINAL: 1}


def test_no_bypass_stale_requests_or_wrong_type(api):
    game = api.managers['world']
    assert snapshot(api, 'research_001') is None
    for method, args in [('gain_items', (FINAL,)), ('take_items', ({BASE: 1},))]:
        with pytest.raises(ValueError, match='not available'):
            api.call('item_manager', method, *args)
    assert not api.call('item_manager', 'buy_items', FINAL, 1)[0]
    assert not change(api, 0, BASE)
    buy(api, BASE)
    buy(api, 'equip_12000')
    buy(api, 'equip_3220')
    before = dict(game.item_manager.items)
    assert not change(api, 0, BASE, ship='research_001')
    assert not change(api, 0, BASE, ship='enterprise')
    assert not change(api, 0, 'equip_12000', ship='javelin')
    assert not change(api, 3, 'equip_3220')
    assert not change(api, 1, BASE)
    assert not change(api, 0, ['equip_12000'])
    assert not change(api, 0, 'equip_999999')
    for slot in [-1, 5, False, '0', 0.0, None]:
        assert not change(api, slot, BASE)
    assert not execute(api, 'change_gear', 'Z23', slot=0, item=BASE)['ok']
    assert game.item_manager.items == before
    assert change(api, 0, BASE)
    assert not change(api, 0, 'equip_12000')
    assert change(api, 0, 'equip_12000', BASE)
    assert change(api, 3, 'equip_3220', ship='enterprise')
    assert game.item_manager.items == {BASE: 1}
    assert not change(api, 0, None, BASE)
    assert snapshot(api, 'Z23')['slots'][0]['item'] == 'equip_12000'


def test_single_copy_shared_by_two_ships(api):
    buy(api, 'equip_1700')
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda key: change(api, 3, 'equip_1700', ship=key), ('Z23', 'enterprise')))
    assert sum(results) == 1
    assert not api.managers['item_manager'].items
    assert len(snapshot(api)['items']['equip_1700']['equipped']) == 1


def test_retrofit_returns_only_newly_incompatible_gear(api):
    game = api.managers['world']
    game.port_manager.cubes = 6
    buy(api, 'part_fusou', 3)
    buy(api, 'gold_bulin', 3)
    buy(api, 'equip_3220')
    buy(api, BASE)
    assert change(api, 1, BASE, ship='fusou')
    assert change(api, 3, 'equip_3220', ship='fusou')
    for step in (1, 2):
        result = execute(api, 'retrofit', 'fusou', step=step)
        assert result['ok'] and BASE not in game.item_manager.items
    row = next(row for row in result['state']['members'] if row['id'] == 'fusou')
    assert row['returns'] == ['76mm火炮T3']
    result = execute(api, 'retrofit', 'fusou', step=3)
    assert result['ok'] and '76mm火炮T3' in result['message']
    assert not execute(api, 'retrofit', 'fusou', step=3)['ok']
    api.call('save_manager', 'save_game', 1)
    assert api.call('save_manager', 'load_game', 1) is None
    state = snapshot(api, 'fusou')
    assert state['type'] == '航战' and state['slots'][1]['item'] is None
    assert state['slots'][3]['item'] == 'equip_3220' and game.item_manager.items == {BASE: 1}
    assert not change(api, 1, BASE, ship='fusou')
    assert 'equip_18000' not in state['slots'][1]['choices']
    buy(api, 'equip_39200')
    assert change(api, 1, 'equip_39200', ship='fusou')


def test_old_save_and_malformed_slots(api):
    save = api.managers['save_manager']
    buy(api, BASE)
    old = save.serialize_world()
    del old['data']['research']['loadouts']
    assert change(api, 0, BASE)
    assert save.deserialize_world(old) is None
    assert snapshot(api, 'Z23')['slots'][0]['item'] is None
    old['data']['research']['loadouts'] = {
        'Z23': [[], BASE, None, None, None], 'enterprise': [BASE],
        'unknown': [BASE, None, None, None, None],
    }
    assert save.deserialize_world(old) is None
    assert api.managers['item_manager'].items == {BASE: 1}
    assert save.serialize_world()['data']['research']['loadouts'] == {}
