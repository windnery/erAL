"""用正式 API 和临时槽位核验出击的付费、转波、战术重演及收益边界。"""
import json

import pytest

from api import Api
from config.sea_config import MATERIALS
from world import World


FLEET = ['Z23', 'enterprise']
STARTERS = ['Z23', 'akashi']


def bridge(tmp_path):
    world = World([])
    world.save_manager.sav_dir = tmp_path
    game = Api.__new__(Api)
    game._bind(world)
    return game


@pytest.fixture
def game(tmp_path):
    api = bridge(tmp_path)
    result = api.call('setting_manager', 'apply_initial_settings', '测试港', 2000, 2000,
                      {'mode': 'veteran', 'ship_ids': FLEET})
    assert result['success']
    return api


def snapshot(game, stage='1-1', ids=FLEET):
    return game.call('sea_manager', 'snapshot', stage, ids)


def send(game, action, *, ok=True, **payload):
    if 'revision' not in payload:
        payload['revision'] = game.managers['sea_manager'].revision
    reply = game.call('sea_manager', 'execute', action, payload)
    assert reply['ok'] is ok, (action, reply['message'])
    return reply['state']


def dispatch(game, stage='1-1', ids=FLEET, action='start', ok=True):
    quote = snapshot(game, stage, ids)
    return send(game, action, stage_id=stage, ids=ids, cost=quote['quote']['cost'],
                revision=quote['revision'], ok=ok)


def stock(game):
    bag = game.managers['item_manager'].items
    return tuple(bag.get(key, 0) for key in MATERIALS)


def difference(game, before):
    return tuple(n - old for n, old in zip(stock(game), before))


def loot(game):
    world = game.managers['world']
    return world.player.money, dict(world.research_manager.blueprints.pieces), world.port_manager.cubes


def test_paid_sortie_restores_across_waves_with_zero_oil_and_real_orders(game, tmp_path):
    world = game.managers['world']
    world.player.set_oil(22)
    world.item_manager.gain_items('equip_11040')
    assert game.call('research_manager', 'execute', 'change_gear', {
        'id': 'Z23', 'slot': 0, 'expected': None, 'item': 'equip_11040',
    })['ok']
    assert game.call('battle_manager', 'execute', 'learn', {
        'key': 'armor', 'revision': world.battle_manager.revision,
    })['ok']
    before = snapshot(game)
    balance = stock(game)
    state = dispatch(game)
    assert state['oil'] == 0 and state['now'] == before['now'] + before['minutes']['start']
    assert game.call('world', 'get_state')['sea_underway']
    first, second = state['battle']['targets']
    send(game, 'aim', key=first)
    send(game, 'aim', key=second)
    send(game, 'aim', key=None)
    state = send(game, 'cast', key='reload')
    assert state['battle']['active']['reload']['duration'] > 0
    game.call('save_manager', 'save_game', 1)
    # 在同一秒多次改选目标只保留最后一次意图，避免读档时多打一轮。
    saved = json.loads((tmp_path / 'slot_1.json').read_text(encoding='utf8'))['data']['sea']['sortie']
    assert saved['orders'] == [{'at': 0, 'aim': None, 'cast': 'reload'}]
    assert game.call('save_manager', 'load_game', 1) is None
    assert snapshot(game)['battle'] == state['battle']
    for _ in range(state['battle']['limit']):
        state = send(game, 'tick')
        if state['battle']['wave'] == 2:
            break
    assert state['battle']['is_boss'] and len(state['battle']['reports']) == 1
    assert state['battle']['damage_taken'] > 0
    send(game, 'aim', key=first, ok=False)
    send(game, 'aim', key=state['battle']['targets'][0])
    checkpoint = send(game, 'cast', key='heal')
    assert checkpoint['battle']['recovery'] and checkpoint['battle']['focus']
    unclaimed = loot(game)
    game.call('save_manager', 'save_game', 2)
    expected = send(game, 'simulate')
    assert expected['battle']['result'] == '胜利'
    assert difference(game, balance) == (0,) * 6
    claimed = loot(game)
    assert claimed[0] > unclaimed[0] and sum(claimed[1].values()) == 1

    # 换一个全新的世界读档，确保冷却、装备、编队及波次都来自存档。
    restored = bridge(tmp_path)
    assert restored.call('save_manager', 'load_game', 2) is None
    current = snapshot(restored)
    assert current['revision'] != checkpoint['revision']
    assert current['battle'] == checkpoint['battle']
    assert current['oil'] == 0 and current['now'] == checkpoint['now']
    assert stock(restored) == balance
    assert loot(restored) == unclaimed
    assert send(restored, 'simulate', revision=checkpoint['revision'], ok=False)['battle'] == current['battle']
    outcome = send(restored, 'simulate')
    assert outcome['battle'] == expected['battle']
    assert outcome['summary'] == expected['summary'] and loot(restored) == claimed
    assert outcome['now'] == current['now'] and outcome['oil'] == 50
    assert outcome['cubes'] == current['cubes'] + 1
    assert outcome['summary']['first_clear'] == {'money': 300, 'oil': 50, 'cubes': 1}
    assert difference(restored, balance) == (0,) * 6
    assert not restored.call('world', 'get_state')['sea_underway']
    for action in ('tick', 'simulate', 'cast'):
        send(restored, action, key='heal', ok=False)
    restored.call('save_manager', 'save_game', 3)
    assert restored.call('save_manager', 'load_game', 3) is None
    assert snapshot(restored)['battle'] is None
    assert snapshot(restored)['stage']['danger'] == 60
    assert snapshot(restored)['first_clear'] is None and snapshot(restored)['oil'] == 50
    assert difference(restored, balance) == (0,) * 6
    assert loot(restored) == claimed
    assert restored.managers['sea_manager'].chart.design_wins == {'1-1': 1}


def test_early_leave_and_late_requests_never_charge_twice(game):
    state = snapshot(game)
    before = stock(game)
    initial = loot(game)
    cost = state['quote']['cost']
    payload = dict(ids=FLEET, cost=cost, revision=state['revision'], stage_id='1-1')
    active = send(game, 'start', **payload)
    assert send(game, 'start', **payload, ok=False) == active
    assert send(game, 'tick', revision=False, ok=False) == active
    assert send(game, 'cast', key=[], ok=False) == active
    assert send(game, 'sweep', ok=False, ids=FLEET, cost=cost, stage_id='1-1') == active
    assert not game.call('research_manager', 'execute', 'train', {'id': 'Z23', 'count': 1})['ok']
    assert not game.call('battle_manager', 'execute', 'start', {
        'revision': game.managers['battle_manager'].revision, 'drill': 'practice', 'ids': FLEET,
    })['ok']
    next_state = send(game, 'tick', revision=active['revision'])
    assert next_state['battle']['elapsed'] == 1
    assert send(game, 'tick', revision=active['revision'], ok=False) == next_state
    left = send(game, 'leave')
    assert left['battle'] is None and '撤退' in left['summary']['title']
    assert left['oil'] == state['oil'] - cost and left['now'] == state['now'] + state['minutes']['start']
    assert left['stage']['danger'] == 100 and stock(game) == before
    assert not game.call('world', 'get_state')['sea_underway']
    for action in ('tick', 'simulate', 'leave'):
        assert send(game, action, revision=next_state['revision'], ok=False)['battle'] is None
    second = dispatch(game)
    assert send(game, 'leave', revision=next_state['revision'], ok=False) == second
    assert second['oil'] == state['oil'] - 2 * cost and stock(game) == before
    assert loot(game) == initial and not game.managers['sea_manager'].chart.design_wins


def test_sweep_matches_full_manual_replay_and_requires_a_previous_victory(game):
    before = snapshot(game)
    dispatch(game, action='sweep', ok=False)
    assert snapshot(game) == before
    dispatch(game)
    assert send(game, 'simulate')['battle']['result'] == '胜利'
    cleared = send(game, 'leave')
    assert cleared['stage']['danger'] == 60
    game.call('save_manager', 'save_game', 1)
    balance = stock(game)
    manual = dispatch(game)
    for _ in range(manual['battle']['limit']):
        manual = send(game, 'tick')
        if manual['battle']['result']:
            break
    assert manual['battle']['result'] == '胜利'
    assert difference(game, balance) == (0,) * 6
    expected = loot(game)
    assert expected[0] > cleared['money'] and sum(expected[1].values()) == 2
    assert send(game, 'leave')['stage']['danger'] == 30
    assert game.call('save_manager', 'load_game', 1) is None
    assert stock(game) == balance
    swept = dispatch(game, action='sweep')
    assert swept['battle'] == manual['battle']
    assert swept['oil'] == manual['oil'] == cleared['oil'] - cleared['quote']['cost']
    assert swept['now'] == manual['now'] == cleared['now'] + cleared['minutes']['start']
    assert swept['summary'] == manual['summary'] and loot(game) == expected
    assert difference(game, balance) == (0,) * 6
    assert send(game, 'leave')['stage']['danger'] == 30


def test_weaker_fleet_can_lose_a_sweep_without_lowering_danger_or_gaining_loot(game):
    dispatch(game)
    send(game, 'simulate')
    send(game, 'leave')
    for action, danger in [('start', 100), ('sweep', 60)]:
        before = snapshot(game, '1-2', STARTERS)
        materials = stock(game)
        initial = loot(game)
        wins = dict(game.managers['sea_manager'].chart.design_wins)
        state = dispatch(game, '1-2', STARTERS, action)
        if action == 'start':
            state = send(game, 'simulate')
        assert state['battle']['result'] == '战败'
        assert state['battle']['is_boss'] and state['battle']['reports'][-1]['remaining'] == 0
        assert state['oil'] == before['oil'] - 20 and state['now'] == before['now'] + 30
        assert send(game, 'leave')['stage']['danger'] == danger
        assert stock(game) == materials
        assert loot(game) == initial and game.managers['sea_manager'].chart.design_wins == wins
        if action == 'start':
            dispatch(game, '1-2', FLEET)
            assert send(game, 'simulate')['battle']['result'] == '胜利'
            assert send(game, 'leave')['stage']['danger'] == 60


def test_damaged_sortie_record_cannot_replay_an_award_or_consume_more_oil(game, tmp_path):
    balance = stock(game)
    initial = loot(game)
    paid = dispatch(game)
    send(game, 'tick')
    game.call('save_manager', 'save_game', 1)
    original = (tmp_path / 'slot_1.json').read_text(encoding='utf8')
    for change in [
        {'cost': 1}, {'ids': ['drill_前排', 'enterprise']}, {'stage_id': '1-2'},
        {'elapsed': True}, {'elapsed': paid['battle']['limit']}, {'elapsed': 119},
        {'orders': [{'at': 0, 'cast': []}]}, {'orders': [{'at': 0, 'aim': 'sea_2_0'}]},
        {'orders': [{'at': 1, 'aim': None}, {'at': 0, 'aim': None}]},
    ]:
        data = json.loads(original)
        data['data']['sea']['sortie'].update(change)
        (tmp_path / 'slot_2.json').write_text(json.dumps(data), encoding='utf8')
        assert game.call('save_manager', 'load_game', 2) is None, change
        restored = snapshot(game)
        assert not restored['battle'] and '无法恢复' in restored['summary']['title'], change
        assert restored['oil'] == paid['oil'] and restored['now'] == paid['now']
        assert restored['stage']['danger'] == 100 and stock(game) == balance
        assert loot(game) == initial and not game.managers['sea_manager'].chart.design_wins
