"""用真实接口覆盖采购、研发、安装、改造、存读档和越权操作。"""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest

from api import Api
from game_engine.gear_boxes import BOXES, BOX_SOURCES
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


def unbox(api, key):
    """按原有测试需要固定抽中一件，但仍走真实箱池、购买、开箱和结算。"""
    grade = GEAR['items'][key]['rarity']
    box_id, box = next((k, b) for k, b in BOXES.items() if key in b['pools'].get(grade, []))
    buy(api, box_id)
    roll = 0 if box['rarity'] == grade else 99
    with patch('game_engine.gear_boxes.randrange', return_value=roll), \
            patch('game_engine.gear_boxes.choice', side_effect=lambda pool: pool[pool.index(key)]):
        result = execute(api, 'open_box', box_id, count=1)
    assert result['ok'] and result['drops'] == {key: 1}


def test_gear_generated_from_wiki_and_all_slots_covered(api):
    assert build() == GEAR
    research = api.managers['research_manager']
    assert set(GEAR['ships']) == set(api.managers['world'].npc_manager.shipgirls) | set(research.projects)
    assert {key for key, ship in GEAR['ships'].items() if 'retrofit' in ship} == set(RETROFITS)
    assert len(GEAR['ships']) == 150 and len(GEAR['items']) > 21
    assert set(GEAR['items']) == set(BOX_SOURCES) | set(WORKSHOP['recipes'])
    assert len({item['type_id'] for item in GEAR['items'].values()}) >= 16
    for ship in GEAR['ships'].values():
        for profile in ship.values():
            assert len(profile['slots']) == 5
            for slot in profile['slots']:
                assert any(item['type_id'] in slot and profile['type'] not in item['forbidden']
                           for item in GEAR['items'].values())


def test_box_shop_catalog_matches_usable_items(api):
    state = snapshot(api)
    boxes = {key: row for key, row in state['items'].items() if row.get('is_tech_box')}
    brands = {'克洛希德': '白鹰', '威斯克': '皇家', '藏王重工': '重樱', '伯鲁克': '铁血'}
    assert len(boxes) == 16
    assert {(box['brand'], box['tier']) for box in boxes.values()} == {
        (b, t) for b in brands for t in range(1, 5)}
    assert not set(api.managers['item_manager'].get_shop_items()) & (boxes.keys() | GEAR['items'].keys())
    profiles = [p for ship in GEAR['ships'].values() for p in ship.values()]
    for box in boxes.values():
        assert box['box_faction'] == brands[box['brand']]
        assert box['price'] == {1: 80, 2: 400, 3: 2000, 4: 5000}[box['tier']]
        assert box['pools'].keys() == box['rates'].keys()
        for grade, pool in box['pools'].items():
            assert pool and len(pool) == len(set(pool))
            for key in pool:
                item = state['items'][key]
                assert item['rarity'] == grade
                assert item['box_faction'] in ('通用', box['box_faction'])
                assert box['name'] in item['boxes']
    for key, item in GEAR['items'].items():
        assert 'price' not in state['items'][key]
        assert state['items'][key]['researchable'] == (key in state['recipes'])
        assert any(p['type'] not in item['forbidden'] and any(item['type_id'] in slot for slot in p['slots'])
                   for p in profiles)
    assert not BOX_SOURCES.keys() & {EARLY, FINAL, 'equip_16460'}
    assert snapshot(api, 'Z23')['items'][BASE]['boxes'] == state['items'][BASE]['boxes']


def test_research_stock_survives_load_without_reopening_material_purchases(api):
    game = api.managers['world']
    parts = {'part_' + key for key, row in RETROFITS.items() if row.get('special_item')}
    supplies = set(WORKSHOP['supplies'])
    assert len(supplies) == 7 and 'gold_bulin' in supplies
    stock = {key: 2 for key in supplies | parts}
    for key, count in stock.items():
        game.item_manager.gain_items(key, count)
    api.call('save_manager', 'save_game', 1)
    game.item_manager.items.clear()
    assert api.call('save_manager', 'load_game', 1) is None
    items = snapshot(api)['items']
    bag = api.call('item_manager', 'get_state')
    assert {key for key, row in items.items() if 'price' in row} == BOXES.keys()
    game.player.location = {'region': 'shop_street', 'node': 'shop'}
    game.time_manager.hour, game.time_manager.minute = 8, 30
    game.npc_manager.update_positions(0, game.map_manager, game.player)
    shop = api.call('item_manager', 'get_shop_items')
    assert {key for key in shop if key.startswith('part_')} == parts
    assert not supplies.intersection(shop)
    # 即使超市正在营业，科研区也不再接收旧界面的材料购买请求。
    for key in stock:
        assert items[key]['owned'] == bag[key]['num'] == stock[key]
        assert items[key]['name'] == bag[key]['name']
        assert bag[key]['price'] == (200 if key in parts else 0)
        assert not execute(api, 'buy', key, count=1)['ok']
        if key in parts:
            assert not execute(api, 'buy_missing', key, missing={key: 1})['ok']
        else:
            assert not api.call('item_manager', 'buy_items', key, 1)[0]
        assert game.item_manager.items == stock and game.player.money == 10000


def test_self_service_retrofit_parts_follow_open_factions(api):
    game = api.managers['world']
    setup = {'mode': 'new', 'faction': '白鹰', 'ship_ids': []}
    assert api.call('setting_manager', 'apply_initial_settings', '测试指挥官', 2150, 2200, setup)['success']
    game.player.location = {'region': 'shop_street', 'node': 'shop'}
    assert 'self_service_shop' in {c['key'] for c in game.get_state()['act_com']}
    shop = api.call('item_manager', 'get_shop_items')
    assert {key for key in shop if key.startswith('part_')} == {'part_san_diego', 'part_eldridge'}
    for key in ('part_yuudachi', 'part_warspite', 'part_fusou', *WORKSHOP['supplies']):
        assert not api.call('item_manager', 'buy_items', key, 1)[0]
    assert not game.item_manager.items and game.player.money == 1500
    assert api.call('item_manager', 'buy_items', 'part_san_diego', 2)[0]
    assert game.item_manager.items == {'part_san_diego': 2} and game.player.money == 1100


@pytest.mark.parametrize(('tier', 'price', 'rates'), [
    (1, 80, {'普通': 100}),
    (2, 400, {'稀有': 40, '普通': 60}),
    (3, 2000, {'精锐': 25, '稀有': 75}),
    (4, 5000, {'超稀有': 15, '精锐': 85}),
])
def test_open_boxes_all_percentiles_and_roundtrip(api, tier, price, rates):
    game = api.managers['world']
    key = f'box_uss_t{tier}'
    setup = {'mode': 'new', 'faction': '北方联合', 'ship_ids': []}
    assert api.call('setting_manager', 'apply_initial_settings', '测试指挥官', 2150, 2200, setup)['success']
    assert not game.port_manager.is_open('白鹰')
    game.player.money = price * 99 - 1
    now = game.time_manager.get_total_minutes()
    result = execute(api, 'buy', key, count=99, price=price // 10)
    assert not result['ok'] and '资金不足' in result['message']
    assert result['state']['money'] == price * 99 - 1 and not game.item_manager.items
    game.player.money = price * 100
    buy(api, key, 99)
    assert game.player.money == price and game.item_manager.items == {key: 99}
    buy(api, key)
    assert game.player.money == 0 and game.item_manager.items == {key: 100}
    assert game.item_manager.get_state()[key]['is_tech_box']
    assert not api.call('item_manager', 'buy_items', key, 1)[0]
    assert not api.call('item_manager', 'use_items', key, 1)[0]
    api.call('save_manager', 'save_game', 1)
    game.item_manager.items.clear()
    assert api.call('save_manager', 'load_game', 1) is None
    box = snapshot(api)['items'][key]
    assert box['rates'] == rates and box['owned'] == 100 and box['price'] == price
    assert api.call('item_manager', 'get_state')[key]['price'] == price
    # 穷举所有百分位，兼顾单开、批量、重复装备叠放及不足时整批拒绝。
    with patch('game_engine.gear_boxes.randrange', side_effect=range(100)), \
            patch('game_engine.gear_boxes.choice', side_effect=lambda pool: pool[0]):
        first = execute(api, 'open_box', key, count=1)
        assert first['ok'] and first['state']['items'][key]['owned'] == 99
        rest = execute(api, 'open_box', key, count=99)
        assert rest['ok'] and sum(rest['drops'].values()) == 99
    assert not execute(api, 'open_box', key, count=1)['ok']
    assert game.item_manager.items == {box['pools'][grade][0]: n for grade, n in rates.items()}
    assert game.player.money == 0 and game.time_manager.get_total_minutes() == now


def test_old_box_stock_keeps_quantity_and_uses_current_price(api):
    save = api.managers['save_manager']
    key = 'box_hms_t4'
    # 旧档只记录箱子的编号和数量，不补扣差价。旧价购买请求不能绕过当前柜台报价。
    old = save.serialize_world()
    old['data']['items'] = {key: 2, 'box_ijn_t2': 1}
    old['data']['player']['money'] = 500
    assert save.deserialize_world(old) is None
    state = snapshot(api)
    assert state['money'] == 500 and state['items'][key]['owned'] == 2
    assert state['items'][key]['price'] == 5000 and state['items']['box_ijn_t2']['price'] == 400
    assert not execute(api, 'buy', key, count=1, price=500)['ok']
    opened = execute(api, 'open_box', key, count=2)
    assert opened['ok'] and sum(opened['drops'].values()) == 2
    assert opened['state']['money'] == 500 and opened['state']['items'][key]['owned'] == 0
    bought = execute(api, 'buy', 'box_ijn_t2', count=1, price=40)
    assert bought['ok'] and bought['state']['money'] == 100
    assert bought['state']['items']['box_ijn_t2']['owned'] == 2


def test_box_invalid_requests_and_concurrent_open(api):
    game = api.managers['world']
    key = 'box_kms_t4'
    game.player.money = 9999
    assert not execute(api, 'buy', key, count=2)['ok']
    buy(api, key)
    for action in ['buy', 'open_box']:
        for count in [0, -1, 100, '1', 1.0, True, None]:
            assert not execute(api, action, key, count=count)['ok']
        for invalid in ['box_kms_t5', BASE, []]:
            assert not execute(api, action, invalid, count=1)['ok']
    assert not execute(api, 'open_box', key, count=2)['ok']
    assert game.player.money == 4999 and game.item_manager.items == {key: 1}
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: execute(api, 'open_box', key, count=1), range(2)))
    assert sum(r['ok'] for r in results) == 1
    drop = next(r['drops'] for r in results if r['ok'])
    assert sum(drop.values()) == 1 and game.item_manager.items == drop
    assert next(iter(drop)) in set().union(*BOXES[key]['pools'].values())


def test_alternate_recipe_cannot_buy_missing_and_uses_selected_inputs(api):
    game = api.managers['world']
    key, primary = next((k, r) for k, r in WORKSHOP['recipes'].items() if r.get('alternatives'))
    variant = primary['alternatives'][0]
    inputs = variant['inputs']
    gear = {k: n for k, n in inputs.items() if k in GEAR['items']}
    missing = {k: n for k, n in inputs.items() if k not in gear}
    assert gear and missing and any(k not in gear for k in primary['inputs'] if k in GEAR['items'])
    game.player.money = variant['money']
    for item, count in gear.items():
        game.item_manager.gain_items(item, count)
    invalid = [0, -1, len(primary['alternatives']) + 1, '1', 1.0, True, None]
    for option in [1, *invalid]:
        assert not execute(api, 'buy_missing', key, missing=missing, variant=option)['ok']
    assert not execute(api, 'craft', key, variant=1)['ok']
    assert game.item_manager.items == gear and game.player.money == variant['money']
    for item, count in missing.items():
        game.item_manager.gain_items(item, count)
    for option in invalid:
        assert not execute(api, 'craft', key, variant=option)['ok']
    assert game.item_manager.items == inputs and game.player.money == variant['money']
    assert execute(api, 'craft', key, variant=1)['ok']
    assert game.item_manager.items == {key: 1} and game.player.money == 0


def test_tree_crafting_equipped_inputs_and_roundtrip(api):
    game = api.managers['world']
    bag = game.item_manager.items
    start = game.time_manager.get_total_minutes()
    game.player.money = 850
    missing = {'steel_basic': 12, 'explosive_basic': 9, 'rubber_natural': 9}
    assert not execute(api, 'buy_missing', EARLY, missing={**missing, BASE: 1})['ok']
    assert not execute(api, 'buy_missing', EARLY, missing=missing)['ok']
    assert not execute(api, 'buy', BASE, count=1)['ok']
    assert not execute(api, 'buy', EARLY, count=1)['ok'] and not bag
    assert game.player.money == 850
    unbox(api, BASE)
    assert bag == {BASE: 1} and game.player.money == 450
    for request in (missing, {**missing, BASE: True}, {BASE: 1}):
        assert not execute(api, 'buy_missing', EARLY, missing=request)['ok']
    assert bag == {BASE: 1} and game.player.money == 450
    for key, count in missing.items():
        game.item_manager.gain_items(key, count)
    assert not execute(api, 'buy_missing', EARLY, missing=missing)['ok']
    assert bag == {BASE: 1, **missing} and game.player.money == 450
    assert execute(api, 'craft', EARLY)['ok']
    assert change(api, 0, EARLY)
    assert snapshot(api, 'Z23')['bonus'] == {'炮击': 12}
    assert snapshot(api)['items'][EARLY]['equipped'] == ['Z23 · 1 号位']
    assert not bag
    materials = {'steel_fine': 18, 'explosive_b': 15, 'rubber_synthetic': 15}
    assert not execute(api, 'buy_missing', FINAL, missing=materials)['ok']
    for key, count in materials.items():
        game.item_manager.gain_items(key, count)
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
    unbox(api, BASE)
    unbox(api, 'equip_12000')
    unbox(api, 'equip_3220')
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
    unbox(api, 'equip_1700')
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda key: change(api, 3, 'equip_1700', ship=key), ('Z23', 'enterprise')))
    assert sum(results) == 1
    assert not api.managers['item_manager'].items
    assert len(snapshot(api)['items']['equip_1700']['equipped']) == 1


def test_retrofit_returns_only_newly_incompatible_gear(api):
    game = api.managers['world']
    game.port_manager.cubes = 6
    game.item_manager.gain_items('gold_bulin', 3)
    unbox(api, 'equip_3220')
    unbox(api, BASE)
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
    unbox(api, 'equip_39200')
    assert change(api, 1, 'equip_39200', ship='fusou')


def test_old_save_and_malformed_slots(api):
    save = api.managers['save_manager']
    api.managers['item_manager'].gain_items(BASE)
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
