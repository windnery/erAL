"""只在临时存档验证茗的开发柜台及不同开局。"""
import pytest

from api import Api


@pytest.mark.parametrize('mode', ['new', 'veteran'])
def test_terminal_apps(world, tmp_path, mode):
    world.save_manager.sav_dir = tmp_path
    api = Api.__new__(Api)
    api._bind(world)
    assert api.call('setting_manager', 'apply_initial_settings', '测试', 2050, 2050,
                    {'mode': mode, 'faction': '铁血', 'ship_ids': ['Z23']})['success']

    def request(key):
        return api.call('port_manager', 'terminal_workshop', key)

    assert world.get_state()['terminal_apps'] == []
    assert not request('sea')['success']
    world.player.location = {'region': 'shop_street', 'node': 'shop'}
    assert not request('sea')['success']
    world.time_manager.hour = 11
    world.time_manager.advance_simulation(0)
    assert not request('unknown')['success']
    assert request('sea')['success']
    assert not request('sea')['success']
    world.save_manager.save_game(1)
    assert request('research')['success']
    assert world.save_manager.load_game(1) is None
    assert world.get_state()['terminal_apps'] == ['sea']
    port = world.port_manager
    world.command_manager.do_cmd('set_secretary_ship', {'shipgirl_id': 'akashi'})
    world.time_manager.advance_simulation(0)
    assert not request('research')['success']
    assert '秘书舰' in request('research')['message']
    data = port.save()
    data.pop('terminal_apps')
    assert len(port.prepare_load(data, world.npc_manager.shipgirls)[0]['terminal_apps']) == 6
