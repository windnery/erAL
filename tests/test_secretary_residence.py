"""注册、换任、秘书舰住所和引导的临时存档验证。"""
import pytest

from game_engine.managers.PortManager import STARTERS


@pytest.mark.parametrize('faction,uid', STARTERS.items())
def test_starter_moves_in_and_sleeps(world, tmp_path, faction, uid):
    world.save_manager.sav_dir = tmp_path
    port = world.port_manager
    assert port.start_game({'mode':'new', 'faction':faction, 'secretary_id':uid, 'ship_ids':[]})['success']
    room = {'region':'home', 'node':'secretary_room'}
    nm = world.npc_manager
    assert set(nm.shipgirls) == {uid, 'akashi'}
    assert nm.secretary_ship.location == room and world.port_manager.tickets == 20
    assert uid in {s['id'] for s in world.research_manager.gear_roster()}
    assert world.skin_manager.get_ship_skin_paths(uid)['avatar']
    world.save_manager.save_game(1)
    assert world.save_manager.load_game(1) is None
    assert world.port_manager.initial_secretary == uid
    assert '到港指引' in ''.join(world.command_manager.do_cmd('open_your_eyes'))
    assert not world.port_manager.orientation_pending
    world.time_manager.hour = 23
    world.time_manager.advance_simulation(0)
    assert nm.secretary_ship.is_sleeping() and nm.secretary_ship.location == room
    world.port_manager._refresh_map()
    home = nm.original_home(uid)
    assert home['node'] in world.map_manager.maps[home['region']]
    nm.set_secretary_ship_proc('akashi', world.player)
    assert nm.shipgirls_db[uid]['location'] == home
    assert nm.shipgirls_db['akashi']['location'] == room
    world.save_manager.save_game(2)
    assert world.save_manager.load_game(2) is None
    assert nm.secretary_ship.id == 'akashi' and world.port_manager.initial_secretary == uid
    assert nm.shipgirls_db[uid]['location'] == home
    assert not world.port_manager.orientation_pending


def test_veteran_bonus_exempts_ssr_and_skip(world, tmp_path):
    world.save_manager.sav_dir = tmp_path
    port = world.port_manager
    assert not port.start_game({'mode':'new','faction':'白鹰','secretary_id':'Z23'})['success']
    assert not port.start_game({'mode':'veteran','secretary_id':'akashi'})['success']
    assert port.start_game({'mode':'veteran','secretary_id':'avrora',
                            'ship_ids':['enterprise','avrora'],'orientation':False})['success']
    assert set(world.npc_manager.shipgirls) == {'enterprise','avrora','akashi'}
    assert not world.command_manager.do_cmd('open_your_eyes')
    assert world.port_manager.tickets == 0

