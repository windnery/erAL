"""通过正式接口检查强化实物、预览、出击、改造和存档，所有读写使用临时槽位。"""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

import pytest

from api import Api
from game_engine.gear_enhancement import PARTS, STEPS, enhancement_drops
from game_engine.models.sea_chart import ORDER
from game_engine.sea_contracts import fleet_totals
from world import World


GUN = 'equip_11040'
POWER = 'equip_1600'
AA = 'equip_16080'
TEAM = ['Z23', 'enterprise', 'yorktown', 'cleveland', 'portland', 'nevada']


@pytest.fixture
def port(tmp_path):
    world = World([])
    world.save_manager.sav_dir = tmp_path
    api = Api.__new__(Api)
    api._bind(world)
    setup = {'mode': 'veteran', 'ship_ids': [*TEAM, 'laffey', 'fusou']}
    assert api.call('setting_manager', 'apply_initial_settings', '整备测试', 2000, 2000, setup)['success']
    return api, world


def do(api, action, **payload):
    return api.call('research_manager', 'execute', action, payload)


def change(api, item, old=None, who='Z23', slot=0):
    return do(api, 'change_gear', id=who, slot=slot, item=item, expected=old)


def preview(api, item, who=None, slot=None):
    response = api.call('research_manager', 'upgrade_preview', who, slot, item)
    assert response['ok']
    return response['state']


def request(api, item, target, who=None, slot=None):
    state = preview(api, item, who, slot)
    return dict(id=who, slot=slot, item=item, target=target, revision=state['revision'])


def upgrade(api, item, target, who=None, slot=None):
    result = do(api, 'enhance_gear', **request(api, item, target, who, slot))
    assert result['ok'], result
    return result['state']


def sea(api, action, stage='1-1'):
    s = api.call('sea_manager', 'snapshot', stage, TEAM)
    res = api.call('sea_manager', 'execute', action, {
        'ids': TEAM, 'revision': s['revision'], 'stage_id': stage, 'cost': s.get('quote', {}).get('cost')})
    assert res['ok'], res['message']
    return res['state']


def test_remote_equipment_keeps_copies_separate_and_does_not_trigger_meeting(port):
    api, world = port
    roster = api.call('research_manager', 'gear_roster')
    assert {s['id'] for s in roster} == set(TEAM) | {'akashi', 'laffey', 'fusou'}
    assert all(s['capacity'] == 5 and s['equipped'] == 0 for s in roster)
    base = world.save_manager.serialize_world()['data']
    bag = world.item_manager
    bag.gain_items(GUN, 3)
    bag.gain_items('plate_17011', 13)
    assert change(api, GUN)['ok']
    state = upgrade(api, GUN, 3, 'Z23', 0)
    assert state['item'] == GUN + '+3' and state['level'] == 3
    assert state['steps'][1]['parts'] == {'plate_17012': 8}
    assert bag.items == {GUN: 2, 'plate_17011': 4}
    upgrade(api, GUN, 2)
    assert bag.items == {GUN: 1, GUN + '+2': 1}
    assert change(api, GUN + '+2', GUN + '+3')['ok']
    assert bag.items == {GUN: 1, GUN + '+3': 1}
    assert change(api, GUN + '+3', who='laffey')['ok']
    assert change(api, None, GUN + '+2')['ok']
    assert not change(api, GUN + '+2', who='enterprise')['ok']
    assert not change(api, GUN + '+3')['ok']
    assert world.player.money == 1500 - 180 - 80
    api.call('save_manager', 'save_game', 1)
    assert change(api, None, GUN + '+3', who='laffey')['ok']
    assert api.call('save_manager', 'load_game', 1) is None
    items = api.call('item_manager', 'get_state')
    assert set(items) == {GUN, GUN + '+2'} and items[GUN + '+2']['is_gear']
    assert items[GUN + '+2']['name'].endswith(' +2')
    assert world.research_manager.gear.loadouts['laffey'][0] == GUN + '+3'
    assert next(s for s in api.call('research_manager', 'gear_roster') if s['id'] == 'laffey')['equipped'] == 1
    after = world.save_manager.serialize_world()['data']
    assert after['shipgirls'] == base['shipgirls'] and after['time'] == base['time']


@pytest.mark.parametrize('item,limit,money,counts,special', [
    (POWER, 3, 180, [9], {}),
    (GUN, 7, 1200, [9, 33, 18], {}),
    ('equip_11140', 11, 3460, [9, 33, 96, 35], {'plate_17990': 1}),
    ('equip_11240', 13, 5760, [9, 33, 96, 120], {'plate_17990': 5}),
    ('equip_14460', 13, 15480, [27, 99, 288, 360], {'plate_17991': 5}),
])
def test_cost_limit_and_shortage_are_atomic(port, item, limit, money, counts, special):
    api, w = port
    bag = w.item_manager
    bag.gain_items(item)
    family = 0 if item == POWER else 1
    needed = {f'plate_170{family}{tier}': n for tier, n in enumerate(counts, 1)} | special
    last = next(reversed(needed))
    for key, n in needed.items():
        if n > int(key == last):
            bag.gain_items(key, n - int(key == last))
    w.player.set_money(money)
    view = preview(api, item)
    assert view['max_level'] == limit and len(view['steps']) == limit + 1
    assert view['steps'][-1]['parts'] == needed and view['steps'][-1]['money'] == money
    assert not view['steps'][-1]['affordable']
    before = dict(bag.items)
    for target in [0, -1, True, 1.5, limit + 1, [], None, limit]:
        assert not do(api, 'enhance_gear', **request(api, item, target), parts={}, money=0)['ok']
        assert before == bag.items and w.player.money == money
    bag.gain_items(last)
    w.player.set_money(money - 1)
    assert not do(api, 'enhance_gear', **request(api, item, limit))['ok']
    assert bag.items == {**needed, item: 1} and w.player.money == money - 1
    w.player.set_money(money)
    done = upgrade(api, item, limit)
    assert done['level'] == limit and len(done['steps']) == 1
    assert done['steps'][0]['stats'] == STEPS[item][-1]['stats']
    assert bag.items == {done['item']: 1} and w.player.money == 0
    assert not do(api, 'enhance_gear', **request(api, done['item'], limit + 1))['ok']


def test_stale_clicks_and_forged_levels_cannot_create_or_consume_items(port):
    api, w = port
    bag = w.item_manager
    bag.gain_items(GUN, 3)
    bag.gain_items('plate_17011', 20)
    assert change(api, GUN)['ok']
    installed = request(api, GUN, 1, 'Z23', 0)
    for bad in [{'id': []}, {'slot': False}, {'slot': -1}, {'slot': 1}, {'item': []},
                {'item': GUN + '+03'}, {'item': GUN + '+8'}, {'revision': True}]:
        assert not do(api, 'enhance_gear', **(installed | bad))['ok']
    assert change(api, None, GUN)['ok'] and change(api, GUN)['ok']
    assert not do(api, 'enhance_gear', **installed)['ok']
    args = request(api, GUN, 1)
    api.call('save_manager', 'save_game', 1)
    assert api.call('save_manager', 'load_game', 1) is None
    assert not do(api, 'enhance_gear', **args)['ok']
    args = request(api, GUN, 1)
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(lambda _: do(api, 'enhance_gear', **args)['ok'], range(2))) == [False, True]
    assert bag.items == {GUN: 1, GUN + '+1': 1, 'plate_17011': 19} and w.player.money == 1480
    saved = deepcopy(w.save_manager.serialize_world())
    saved['data']['research']['loadouts']['Z23'][0] = GUN + '+99'
    saved['data']['items'].update({GUN + '+09': 3, GUN + '+2': -1, 'plate_17013': True, 'plate_17999': 2})
    assert w.save_manager.deserialize_world(saved) is None
    assert not w.research_manager.gear.loadouts and GUN + '+99' not in bag.items
    assert set(api.call('item_manager', 'get_state')) == {GUN, GUN + '+1', 'plate_17011'}


def test_effective_stats_and_combat_match_drill_and_real_sea_save(port):
    api, w = port
    for item, n in [(GUN, 1), (AA, 1), (POWER, 1), ('plate_17011', 9), ('plate_17031', 9), ('plate_17001', 1)]:
        w.item_manager.gain_items(item, n)
    for i, item in [(0, GUN), (2, AA), (3, POWER)]:
        assert change(api, item, slot=i)['ok']
    base = fleet_totals(w, TEAM)
    lookup = lambda battle: next(s for s in battle['allies'] if s['id'] == 'Z23')
    def drill(action):
        res = api.call('battle_manager', 'execute', action, {'revision': w.battle_manager.revision,
                                                             'ids': TEAM, 'drill': 'practice'})
        assert res['ok']
        return res['state']['battle']
    baseline = lookup(drill('start'))
    blocked = do(api, 'enhance_gear', **request(api, GUN, 1, 'Z23', 0))
    assert not blocked['ok'] and '当前战斗' in blocked['message']
    assert not change(api, None, GUN)['ok']
    drill('leave')
    upgrade(api, GUN, 3, 'Z23', 0)
    upgrade(api, AA, 3, 'Z23', 2)
    assert fleet_totals(w, TEAM) == base
    improved = lookup(drill('start'))
    drill('leave')
    assert abs(improved['power'] - baseline['power'] * 1.03) <= 1
    assert improved['aa'] == baseline['aa'] + 18
    upgrade(api, POWER, 1, 'Z23', 3)
    assert fleet_totals(w, TEAM)['firepower'] == base['firepower'] + 1
    state = api.call('research_manager', 'snapshot', 'Z23')
    assert '齐射威力 +3%' in state['effects'] and '作战防空 +18' in state['effects']
    other = w.research_manager.gear.battle_panel('laffey')
    assert all(not row['gear'] for row in other)
    ready = lookup(drill('start'))
    drill('leave')
    w.item_manager.gain_items('plate_17012', 8)
    pending = request(api, GUN + '+3', 4, 'Z23', 0)
    real = lookup(sea(api, 'start')['battle'])
    assert all(real[k] == ready[k] for k in ['power', 'aa', 'rate', 'accuracy'])
    blocked = do(api, 'enhance_gear', **pending)
    assert not blocked['ok'] and '正在出击' in blocked['message']
    assert w.item_manager.items['plate_17012'] == 8
    ongoing = sea(api, 'tick')['battle']
    api.call('save_manager', 'save_game', 2)
    assert api.call('save_manager', 'load_game', 2) is None
    assert api.call('sea_manager', 'snapshot')['battle'] == ongoing


def test_research_preserves_upgrades_and_retrofit_returns_exact_grade(port):
    api, w = port
    bag = w.item_manager
    w.player.set_money(10000)
    w.port_manager.cubes = 10
    for key, n in [(GUN, 1), ('plate_17011', 1), ('gold_bulin', 3),
                   ('steel_basic', 12), ('explosive_basic', 9), ('rubber_natural', 9)]:
        bag.gain_items(key, n)
    upgrade(api, GUN, 1)
    inventory = dict(bag.items)
    assert not do(api, 'craft', id='equip_11060')['ok'] and bag.items == inventory
    assert change(api, GUN + '+1', who='fusou', slot=1)['ok']
    for step in (1, 2):
        r = do(api, 'retrofit', id='fusou', step=step)
        assert r['ok']
    assert next(row for row in r['state']['members'] if row['id'] == 'fusou')['returns'] == ['76mm火炮T3 +1']
    assert do(api, 'retrofit', id='fusou', step=3)['ok']
    assert bag.items[GUN + '+1'] == 1 and GUN not in bag.items
    assert not change(api, GUN + '+1', who='fusou', slot=1)['ok']


def test_farming_coverage_daily_plates_sweep_retreat_and_midnight(port):
    api, w = port
    assert set().union(*(enhancement_drops(k, True) for k in ORDER)) == set(PARTS)
    assert not (set(PARTS) & w.item_manager.get_shop_items().keys())
    assert not api.call('research_manager', 'execute', 'buy', {'id': 'plate_17011', 'count': 1})['ok']
    assert not api.call('sea_manager', 'snapshot', '6-4')['upgrade_parts']
    w.sea_manager.load({'danger': {k: 0 for k in ORDER[:-1]}})
    w.research_manager.load({'combat_level': {k: 85 for k in TEAM}})
    stage = '6-4'
    ready = api.call('sea_manager', 'snapshot', stage)
    assert '特装型' in ready['upgrade_parts']['daily']
    sea(api, 'start', stage)
    sea(api, 'leave', stage)
    assert not w.item_manager.items
    w.time_manager.hour, w.time_manager.minute = 23, 50
    day = w.time_manager.day
    sea(api, 'start', stage)
    assert w.time_manager.day == day + 1
    assert sea(api, 'simulate', stage)['battle']['result'] == '胜利'
    first = sea(api, 'leave', stage)
    assert first['summary']['upgrade_parts']['plate_17991'] == 1
    assert first['upgrade_parts']['daily']
    for _ in range(2):
        assert sea(api, 'sweep', stage)['battle']['result'] == '胜利'
        done = sea(api, 'leave', stage)
        assert not done['upgrade_parts']['daily']
    assert 'plate_17990' not in done['summary']['upgrade_parts']
    assert w.item_manager.items['plate_17013'] == 24
    assert all(w.item_manager.items[f'plate_170{i}4'] == 20 for i in range(5))
    assert w.item_manager.items['plate_17990'] == w.item_manager.items['plate_17991'] == 2
    api.call('save_manager', 'save_game', 3)
    assert api.call('save_manager', 'load_game', 3) is None
    assert not api.call('sea_manager', 'snapshot', stage)['upgrade_parts']['daily']
