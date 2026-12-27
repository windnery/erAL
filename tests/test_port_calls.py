"""全港呼叫指令和啾信共用同一条赴约路线。只在见面时才登记初遇。"""

from copy import deepcopy

import pytest

from api import Api
from game_engine.activities.daily import Read
from game_engine.setting import SettingManager


@pytest.fixture
def port(world, tmp_path):
    world.save_manager.sav_dir = tmp_path
    setup = {'mode': 'new', 'faction': '铁血', 'ship_ids': ['Z23']}
    assert SettingManager(world).apply_initial_settings('测试', 2000, 2000, setup)['success']
    world.menu_active = False
    world.player.location = {'region': 'shop_street', 'node': 'street'}
    return world


def _row(world, uid='Z23'):
    return next(s for s in world.juus_manager.get_call_roster()['ships'] if s['id'] == uid)


def _send(world, action, uid='Z23', **params):
    return world.command_manager.do_cmd('call_ship', {
        'id': uid, 'action': action, 'destination': dict(world.player.location), **params,
    })


def test_call_roster_only_in_port_and_private_contacts_unchanged(port):
    api = Api.__new__(Api)
    api._bind(port)
    commands = {c['key']: c for c in api.call('world', 'get_state')['ex_com']}
    assert commands['call_ship']['name'] == '呼叫舰娘'
    assert commands['fleet_gear']['name'] == '舰装管理' and commands['fleet_gear']['frontend']
    roster = api.call('juus_manager', 'get_call_roster')
    assert {s['id'] for s in roster['ships']} == {'Z23', 'akashi'}
    assert _row(port)['call_available'] and _row(port)['call_eta'] > 0
    assert not _row(port, 'akashi')['call_available']
    assert 'location' not in _row(port) and 'location_node' not in _row(port)
    assert not api.call('juus_manager', 'call_contact', 'Z23')['success']
    assert not api.call('juus_manager', 'get_contacts_list')
    for invalid_id in ('laffey', 'drill_1', None, ['Z23']):
        assert not _send(port, 'call', invalid_id)['success']
    assert not _send(port, 'call', 'akashi')['success']
    assert not _send(port, 'call', destination={'region': 'home', 'node': 'living_room'})['success']
    assert not port.juus_manager.contact_calls.calls
    assert api.call('command_manager', 'do_cmd', 'call_ship', {
        'id': 'Z23', 'action': 'call', 'destination': roster['destination'],
    })['success']
    assert not api.call('juus_manager', 'get_contacts_list')
    assert not api.call('juus_manager', 'get_contact_detail', 'Z23')
    assert not api.call('juus_manager', 'call_contact', 'Z23')['success']
    assert not _send(port, 'call')['success']
    assert port.time_manager.minute == 0


def test_first_meeting_survives_save_and_waits_only_for_remaining_journey(port):
    tm = port.time_manager
    started = tm.get_total_minutes()
    eta = _row(port)['call_eta']
    assert _send(port, 'call')['minutes'] == eta > 2
    assert tm.get_total_minutes() == started
    npc = port.npc_manager.shipgirls['Z23']
    assert npc.move_steps and npc.location != port.player.location
    port.advance_time_with_events(2)
    assert _row(port)['call_eta'] == eta - 2
    port.save_manager.save_game(1)
    assert _send(port, 'cancel')['success']
    assert not npc.move_steps
    assert port.save_manager.load_game(1) is None
    npc = port.npc_manager.shipgirls['Z23']
    assert _row(port)['call_eta'] == eta - 2
    assert not npc.cflag['have_encountered']
    steps = deepcopy(npc.move_steps)
    for minutes in (eta, -1, 0, True, None, '7', 999):
        assert not _send(port, 'wait', minutes=minutes)['success']
        assert tm.get_total_minutes() == started + 2 and npc.move_steps == steps
    result = _send(port, 'wait', minutes=eta - 2)
    assert tm.get_total_minutes() == started + eta and npc.location == port.player.location
    assert result.count('第一次遇到Z23。') == 1 and 'Z23已到达约定地点。' in result
    assert [b['lines'] for b in result.blocks if b['kind'] == 'time'] == [[f'度过了{eta - 2}分钟']]
    assert port.juus_manager.get_contact_detail(npc.id)['call_status'] == 'arrived'
    assert _row(port)['call_remaining'] == 10
    assert not _send(port, 'wait', minutes=eta - 2)['success']
    assert tm.get_total_minutes() == started + eta
    port.advance_time_with_events(4)
    assert _row(port)['call_remaining'] == 6
    assert port.juus_manager.cancel_call(npc.id)['success']
    assert _row(port)['call_reason'] == '已在当前地点'
    assert not _send(port, 'call')['success']


def test_call_rechecks_training_activities_schedule_and_access(port):
    sg = port.npc_manager.shipgirls['Z23']
    original = port.player.location
    port.player.location = {'region': 'home', 'node': 'living_room'}
    assert '权限' in _row(port)['call_reason'] and not _send(port, 'call')['success']
    port.player.location = original
    port.train_mode = True
    assert not _send(port, 'call')['success']
    port.train_mode = False
    activity = Read('read', port.time_manager.get_total_minutes())
    am = port.activity_manager
    am.activities[sg.id] = activity
    assert not _send(port, 'call')['success'] and am.activities[sg.id] is activity
    am.reset_activity(sg.id)
    am.will_activities[sg.id] = 'read'
    assert not _send(port, 'call')['success'] and am.will_activities[sg.id] == 'read'
    am.reset_will_activity(sg.id)
    eta = _send(port, 'call')['minutes']
    original_steps = deepcopy(sg.move_steps)
    sg.schedule['works'] = [{'desc': '值班', 'location': dict(original),
                             'time': {'start': [7, eta + 1], 'end': [8, 0]}}]
    assert not _send(port, 'wait', minutes=eta)['success']
    assert port.time_manager.minute == 0 and original_steps == sg.move_steps
    assert _send(port, 'cancel')['success']
    assert not _send(port, 'call')['success']
    assert '固定日程' in _row(port)['call_reason']
    sg.schedule['works'] = []
    assert _send(port, 'call')['success']
    port.player.location = {'region': 'shop_street', 'node': 'gift_shop'}
    assert not _send(port, 'wait', minutes=eta, destination=original)['success']
    assert not _send(port, 'wait', minutes=eta)['success']
    port.advance_time_with_events(0)
    assert not sg.move_steps and not port.juus_manager.contact_calls.is_reserved(sg.id)
    assert port.time_manager.minute == 0


def test_call_from_juus_can_be_cancelled_or_awaited_without_double_fatigue(port):
    npc = port.npc_manager.shipgirls['Z23']
    npc.cflag['have_encountered'] = True
    port.time_manager.hour = 22
    port.player.wake_time = {'hour': 7, 'minute': 0}
    assert port.juus_manager.call_contact(npc.id)['success']
    assert _row(port)['call_status'] == 'travel'
    assert _send(port, 'cancel')['success'] and not npc.move_steps
    assert not _send(port, 'wait', minutes=9)['success']
    eta = port.juus_manager.call_contact(npc.id)['minutes']
    assert _row(port)['fatigue'] == eta
    stamina, energy = port.player.get_stamina(), port.player.get_energy()
    result = _send(port, 'wait', minutes=eta)
    assert port.player.get_stamina() == stamina - eta and port.player.get_energy() == energy - eta
    assert port.time_manager.minute == eta
    assert '第一次遇到Z23。' not in result
    assert sum(b['kind'] == 'stamina' for b in result.blocks) == 1


@pytest.mark.parametrize('stamina,minutes', [(5, 5), (6, 9), (11, 12)])
def test_forced_rest_releases_call_immediately_even_on_arrival(port, stamina, minutes):
    """在途中、抵达同一段和到达后耗尽体力，都须在回家时清除约定。"""
    port.time_manager.hour = 22
    npc = port.npc_manager.shipgirls['Z23']
    npc.set_stamina(stamina)
    eta = _send(port, 'call')['minutes']
    assert eta == 9
    if minutes < eta:
        notices = port.advance_time_with_events(minutes)
    else:
        notices = list(_send(port, 'wait', minutes=eta))
        if minutes > eta:
            assert _row(port)['call_status'] == 'arrived'
            notices.extend(port.advance_time_with_events(minutes - eta))
    assert npc.is_resting() and npc.location == port.npc_manager.shipgirls_db[npc.id]['location']
    assert not npc.move_steps and not port.juus_manager.contact_calls.is_reserved(npc.id)
    assert notices.count('Z23的赴约已取消（体力耗尽）。') == 1
    snapshot = _row(port)
    assert snapshot['call_status'] == 'idle' and not snapshot['call_available']
    assert snapshot['call_reason'] == '正在休养'
    assert snapshot['call_eta'] == snapshot['call_remaining'] == 0
    assert not _send(port, 'wait', minutes=eta)['success']
    assert port.time_manager.minute == minutes
    assert npc.cflag['have_encountered'] is (minutes > eta)
    port.save_manager.save_game(1)
    assert port.save_manager.load_game(1) is None
    assert _row(port) == snapshot


def test_wait_exhausts_player_reports_total_time_and_existing_work_settlement(port):
    port.time_manager.hour = 22
    port.player.wake_time = {'hour': 7, 'minute': 0}
    port.player.set_stamina(3)
    port.work_manager.works, port.work_manager.works_done = 200, 50
    started = port.time_manager.get_total_minutes()
    balance = port.player.money
    eta = _send(port, 'call')['minutes']
    assert _row(port)['fatigue'] == eta == 9
    result = _send(port, 'wait', minutes=eta)
    assert port.time_manager.get_total_minutes() - started == 609 and port.menu_active
    assert not port.juus_manager.contact_calls.is_reserved('Z23')
    assert port.player.money == balance + 50 - 200
    assert result.count('今日完成了50工作量，获得50金钱奖励') == 1
    assert result.count('由于未完成的工作，被罚了200金钱') == 1
    assert [b['lines'] for b in result.blocks if b['kind'] == 'time'] == [[
        '度过了609分钟', '其中等候 9 分钟，体力耗尽后另休息 600 分钟。',
        f'当日工作已结算，当前资金 {port.player.money}。',
    ]]
