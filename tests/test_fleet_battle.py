"""演习使用独立战斗副本，覆盖编队、同步齐射、指挥成长与旧存档。"""
from copy import deepcopy

import pytest

from api import Api
from config.battle_config import MAX_RANK, POSITION, SKILLS, STARTER, TIME_LIMIT, XP_STEP
from game_engine.ship_gear import GEAR
from world import World


@pytest.fixture
def game(world, tmp_path):
    world.save_manager.sav_dir = tmp_path
    bridge = Api.__new__(Api)
    bridge._bind(world)
    return bridge


def state(game):
    return game.call('battle_manager', 'snapshot')


def send(game, op, ok=True, **kwargs):
    manager = game.managers['battle_manager']
    data = {'revision': manager.revision, **kwargs}
    answer = game.call('battle_manager', 'execute', op, data)
    assert answer['ok'] is ok, answer['message']
    return answer['state']


def start(game, ids=None, drill='practice'):
    return send(game, 'start', ids=state(game)['recommended'] if ids is None else ids, drill=drill)['battle']


def test_fleet_boundaries_reject_invalid_commands(game):
    assert all(profile['type'] in POSITION for ship in GEAR['ships'].values() for profile in ship.values())
    roster = state(game)['roster']
    dd = [s['id'] for s in roster if s['type'] == '驱逐']
    bb = [s['id'] for s in roster if s['type'] == '战列']
    for ids in [dd[:6], bb[:6], dd[:4]+bb[:2], dd[:2]+bb[:4], dd[:1]*2+bb[:1],
                [], [dd[0]], ['fake', bb[0]], [None], [{}], 'Z23']:
        assert not send(game, 'start', False, ids=ids, drill='practice')['battle']
    send(game, 'start', False, ids=dd[:1]+bb[:1], drill='invalid')
    b = start(game, bb[:3]+dd[:3])
    assert [ship['row'] for ship in b['allies']] == ['前排']*3 + ['后排']*3
    assert len(b['enemies']) == 6
    assert send(game, 'learn', False, key='sight')['points'] == 1
    send(game, 'start', False, ids=dd[:1]+bb[:1], drill='elite')
    send(game, 'tick', False, revision=False)
    send(game, 'tick', False, revision=0)
    assert state(game)['battle']['elapsed'] == 0


def test_empty_roster_can_try_loan_ships_without_recruiting():
    world = World([])
    m = world.battle_manager
    choice = m.snapshot()['recommended']
    assert len(choice) == 2 and not world.npc_manager.shipgirls
    assert not m.charge_sortie_oil(choice, m.revision)['ok']
    assert world.player.oil == 6000
    result = m.execute('start', {'revision': m.revision, 'ids': choice, 'drill': 'peer'})
    assert result['ok'] and len(result['state']['battle']['allies']) == 2
    assert not world.npc_manager.shipgirls


def test_sortie_requires_enough_oil_and_never_spends_other_currencies(game):
    world = game.managers['world']
    manager, player = world.battle_manager, world.player
    team = ['Z23', 'enterprise']
    player.set_money(1500)
    player.set_diamonds(100)
    quote = manager.sortie_quote(team)
    assert quote['ok'] and quote['cost'] == 9 + 13 and player.oil == 6000
    player.set_oil(21)
    denied = manager.charge_sortie_oil(team, quote['revision'])
    assert not denied['ok'] and '石油不足' in denied['message'] and '还差 1' in denied['message']
    assert player.oil == 21 and manager.revision == quote['revision']
    player.set_oil(22)
    charged = manager.charge_sortie_oil(team, quote['revision'])
    assert charged['ok'] and charged['cost'] == 22 and charged['oil'] == player.oil == 0
    assert not manager.charge_sortie_oil(team, manager.revision)['ok']
    assert (player.money, player.diamonds, player.oil) == (1500, 100, 0)
    assert world.port_manager.get_state()['oil'] == world.get_state()['player']['oil'] == 0


def test_sortie_rejects_invalid_fleets_and_repeated_confirmation(game):
    world = game.managers['world']
    manager = world.battle_manager
    team = ['Z23', 'enterprise']
    revision = manager.revision
    for ids in ([], ['Z23'], ['unknown', 'enterprise'], team + ['Z23'], ['drill_前排', 'enterprise']):
        assert not manager.charge_sortie_oil(ids, revision)['ok']
    assert world.player.oil == 6000
    assert manager.charge_sortie_oil(team, revision)['ok']
    assert not manager.charge_sortie_oil(team, revision)['ok']
    assert world.player.oil == 5978
    start(game, team)
    assert not manager.charge_sortie_oil(team, manager.revision)['ok']
    assert world.player.oil == 5978


def test_sortie_missing_cost_blocks_whole_fleet(game, monkeypatch):
    from game_engine.character_sheet import _templates

    world = game.managers['world']
    manager = world.battle_manager
    monkeypatch.delitem(_templates()['enterprise']['full'], 'oil')
    denied = manager.charge_sortie_oil(['Z23', 'enterprise'], manager.revision)
    assert not denied['ok'] and '油耗资料' in denied['message']
    assert world.player.oil == 6000


def test_zero_oil_allows_drills_and_never_charges_for_drill_actions(game):
    world = game.managers['world']
    world.player.set_oil(0)
    team = ['Z23', 'enterprise']
    send(game, 'formation', ids=team, drill='peer')
    start(game, team)
    send(game, 'tick')
    send(game, 'leave')
    assert world.player.oil == 0


def test_foreguard_targeting_auto_attacks_and_real_gear(game):
    w = game.managers['world']
    w.item_manager.gain_items('equip_11040')
    original = start(game, ['Z23', 'enterprise'])['allies'][0]
    send(game, 'leave')
    assert w.research_manager.execute('change_gear', {
        'id': 'Z23', 'slot': 0, 'expected': None, 'item': 'equip_11040'})['ok']
    b = start(game, ['Z23', 'enterprise'])
    front, rear = b['enemies']
    assert b['allies'][0]['power'] > original['power']
    assert b['targets'] == [front['id']]
    send(game, 'aim', False, key=rear['id'])
    send(game, 'aim', key=front['id'])
    for _ in range(50):
        b = send(game, 'tick')['battle']
        assert b['enemies'][1]['hit'] == 0
        if b['enemies'][0]['hp'] == 0:
            break
    assert b['targets'] == [rear['id']] and b['focus'] is None
    assert send(game, 'aim', key=rear['id'])['battle']['focus'] == rear['id']


def test_cooldown_reload_and_heal_no_revival(game):
    start(game)
    b = game.managers['battle_manager'].battle
    send(game, 'cast', False, key='heal')
    send(game, 'cast', False, key='barrage')
    send(game, 'cast', False, key=['reload'])
    send(game, 'cast', key='reload')
    first = send(game, 'tick')['battle']['allies'][0]
    assert first['meter'] == pytest.approx(first['rate'] * 1.6)
    b.allies[0]['hp'] = 0
    b.allies[1]['hp'] -= 1
    b.allies[2]['hp'] = 1
    before = b.allies[2]['max_hp']
    res = send(game, 'cast', key='heal')['battle']
    assert res['allies'][0]['hp'] == 0
    assert res['allies'][1]['hp'] == res['allies'][1]['max_hp']
    assert res['recovery'] == 1 + round(before * .2)
    assert res['active']['heal']['remaining'] == 22
    send(game, 'cast', False, key='reload')
    for _ in range(5):
        send(game, 'tick')
    assert b.factor('reload') == 1
    send(game, 'cast', False, key='heal')
    for _ in range(10):
        send(game, 'tick')
    assert send(game, 'cast', key='reload')['battle']['active']['reload']['duration'] == 6
    assert send(game, 'leave')['xp'] == 0


def test_simultaneous_knockout_and_timeout(game):
    for timeout in (False, True):
        start(game)
        b = game.managers['battle_manager'].battle
        if timeout:
            b.elapsed = TIME_LIMIT - 1
        else:
            for team in (b.allies, b.enemies):
                for ship in team:
                    ship['hp'] = 0
                team[-1].update(hp=1, meter=100)
        assert send(game, 'tick')['battle']['result'] == '平局'
        send(game, 'leave')


def test_victory_commander_learning_save_and_legacy_load(game):
    w = game.managers['world']
    old = deepcopy(w.save_manager.serialize_world())
    del old['data']['battle']
    send(game, 'learn', False, key='screen')
    send(game, 'learn', key='sight')
    send(game, 'learn', False, key='sight')
    send(game, 'learn', False, key='armor')
    start(game)
    for _ in range(TIME_LIMIT):
        s = send(game, 'tick')
        if s['battle']['result']:
            break
    assert s['battle']['result'] == '胜利' and s['rank'] == 2 and s['bonus'] == 2
    assert s['points'] == 1
    before = w.battle_manager.xp
    send(game, 'tick', False)
    assert w.battle_manager.xp == before
    send(game, 'leave')
    send(game, 'learn', key='screen')
    data = w.save_manager.serialize_world()['data']
    del data['battle']
    assert data == old['data']
    w.save_manager.save_game(1)
    assert send(game, 'reset')['points'] == 2
    assert w.save_manager.load_game(1) is None
    assert set(state(game)['learned']) == set(STARTER) | {'sight', 'screen'}
    profile = game.call('battle_manager', 'commander')
    assert profile['passive_names'] == ['射击校准'] and '烟幕掩护' in profile['active_names']
    assert state(game)['rank'] == 2
    assert w.save_manager.deserialize_world(old) is None
    assert state(game)['rank'] == 1 and set(state(game)['learned']) == set(STARTER)


def test_formation_and_optional_save_fields_are_sanitized(game):
    m = game.managers['battle_manager']
    m.load({'xp': True, 'drill': {}, 'formation': [None], 'learned': ['screen', 'unknown', 1]})
    assert m.rank == 1 and m.points == 1 and not m.formation and m.drill == 'practice'
    m.load({'xp': 99999, 'learned': list(SKILLS)})
    assert m.rank == MAX_RANK and m.xp == XP_STEP * (MAX_RANK - 1)
    assert len(m.learned) == len(SKILLS) and not m.points
    team = ['Z23', 'hood']
    send(game, 'formation', ids=team, drill='elite')
    saved = m.save()
    m.load(None)
    m.load(saved)
    assert state(game)['formation'] == team and state(game)['drill'] == 'elite'
    b = start(game, team, 'elite')
    assert all(s['level'] == 16 for s in b['enemies'])
    assert b['allies'][0]['max_hp'] == round(851 * 1.08)
    send(game, 'cast', key='screen')
    send(game, 'cast', False, key='barrage')
    send(game, 'tick')
    send(game, 'cast', key='supply')
    assert m.battle.allies[0]['meter'] == pytest.approx(50 + 19.3 * 1.08)
