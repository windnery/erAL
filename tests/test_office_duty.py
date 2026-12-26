"""阵营办公室的实际班次、轮替、日历与读档。"""

from copy import deepcopy

import pytest

from game_engine.managers.PortManager import DORMS
from game_engine.models.schedule import current_schedule


@pytest.fixture
def game(world, tmp_path):
    world.save_manager.sav_dir = tmp_path
    return world


def _open(game, faction, *ships, mode='new'):
    assert game.port_manager.start_game({'mode': mode, 'faction': faction, 'ship_ids': list(ships)})['success']


def _office(faction):
    return {'region': DORMS[faction], 'node': 'faction_office'}


def _shifts(ship):
    return [row for row in ship.schedule.get('works', []) if row.get('office_duty')]


def _advance(game, hour, minute=0):
    game.time_manager.hour, game.time_manager.minute = hour, minute
    game.time_manager.advance_simulation(0)


def test_faction_duty_has_one_owner_per_office_and_legacy_loading(game):
    expected = deepcopy(game.port_manager.office_roster)
    assert expected.keys() == set(DORMS.values())
    assert expected[DORMS['白鹰']] == {'name': '企业', 'acting': False, 'hours': '09:00–12:00 / 14:00–17:00'}
    assert all(v['acting'] for k, v in expected.items() if k != DORMS['白鹰'])
    owners = {}
    for ship in game.npc_manager.shipgirls.values():
        rows = _shifts(ship)
        if rows:
            assert len(rows) == 2
            faction = game.port_manager.faction_of(ship.id)
            assert faction not in owners
            owners[faction] = ship.id
            assert all(row['location'] == _office(faction) for row in rows)
    assert owners.keys() == DORMS.keys()
    assert not {'akashi', 'shiranui'} & set(owners.values())
    saved = deepcopy(game.save_manager.serialize_world())
    saved['data'].pop('port')
    assert game.save_manager.deserialize_world(saved) is None
    assert game.port_manager.office_roster == expected
    _advance(game, 9)
    for faction, uid in owners.items():
        sg = game.npc_manager.shipgirls[uid]
        assert sg.is_working() and sg.location == _office(faction)


def test_acting_is_replaced_by_enterprise_and_keeps_own_faction(game):
    _open(game, '白鹰', 'laffey')
    assert game.get_state()['office_duty'] is None
    assert game.get_map_view(DORMS['白鹰'])['office_duty'] is None
    assert DORMS['重樱'] not in game.port_manager.office_roster
    game.player.location = _office('白鹰')
    _advance(game, 8, 59)
    sg = game.npc_manager.shipgirls['laffey']
    assert not sg.is_working()
    game.time_manager.advance_simulation(1)
    assert sg.is_working() and sg.location == game.player.location
    assert game.get_state()['office_duty'] == game.get_map_view()['office_duty'] == {
        'name': '拉菲', 'acting': True, 'hours': '09:00–12:00 / 14:00–17:00'}
    assert any('09:00–12:00' in s and '拉菲值班' in s for s in game.time_manager.get_calendar(1)['schedule'])
    game.save_manager.save_game(1)
    assert game.port_manager.recruit('enterprise')
    assert not sg.is_working() and not _shifts(sg)
    assert game.get_state()['office_duty']['name'] == '企业'
    assert not game.get_map_view()['office_duty']['acting']
    _advance(game, 10)
    flagship = game.npc_manager.shipgirls['enterprise']
    assert flagship.is_working() and flagship.location == _office('白鹰')
    game.player.money = 6000
    assert game.port_manager.build('白鹰', 'lounge')['success']
    assert len(_shifts(flagship)) == 2
    _advance(game, 12)
    assert not flagship.is_working()
    _advance(game, 14)
    assert flagship.is_working()
    _advance(game, 17)
    assert not flagship.is_working()
    assert game.save_manager.load_game(1) is None
    assert game.get_state()['office_duty']['name'] == '拉菲'
    assert 'enterprise' not in game.npc_manager.shipgirls
    assert game.npc_manager.shipgirls['laffey'].is_working()
    assert len(_shifts(game.npc_manager.shipgirls['laffey'])) == 2


def test_unstaffed_port_and_shop_hours(game):
    _open(game, '皇家', mode='veteran')
    game.player.location = _office('皇家')
    assert game.get_state()['office_duty'] is None
    assert game.port_manager.build('皇家', 'hall')['success']
    game.player.location = _office('重樱')
    owner = game.npc_manager.shipgirls['akashi']
    assert game.get_state()['office_duty'] == {'name': '明石', 'acting': True, 'hours': '20:00–21:00'}
    _advance(game, 11)
    assert owner.is_working() and owner.location == {'region': 'shop_street', 'node': 'shop'}
    _advance(game, 20)
    assert owner.is_working() and owner.location == _office('重樱')
    assert 'akashi_shop' not in {c['key'] for c in game.command_manager.get_act_com(owner.id)}
    assert not game.item_manager.buy_items('supply_sakura')[0]
    assert not game.item_manager.buy_items('rice')[0]
    assert game.port_manager.recruit('ayanami')
    assert not _shifts(owner) and len(owner.schedule['works']) == 1
    assert game.get_state()['office_duty']['name'] == '绫波'
    _advance(game, 11)
    assert owner.is_working() and owner.location == {'region': 'shop_street', 'node': 'shop'}
    assert game.npc_manager.shipgirls['ayanami'].location == _office('重樱')


def test_schedule_respects_exceptions_and_fixed_activities(game):
    _open(game, '铁血', 'Z23')
    ship = game.npc_manager.shipgirls['Z23']
    home = game.npc_manager.shipgirls_db['Z23']['location']
    for flag in ('secretary_ship', 'dating', 'resting'):
        ship.cflag[flag] = True
        assert current_schedule(ship, home, 9, 0) is None
        ship.cflag[flag] = False
    ship.schedule['activities'] = [{'time': {'start': [9, 30], 'end': [10, 0]}, 'location': home}]
    ship.schedule['sleep'] = {'start': [16, 30], 'end': [7, 0]}
    game.port_manager.refresh_offices()
    assert not _shifts(ship)
    assert current_schedule(ship, home, 9, 45).kind == 'activity'
    assert current_schedule(ship, home, 16, 45).kind == 'sleep'
    assert DORMS['铁血'] not in game.port_manager.office_roster
