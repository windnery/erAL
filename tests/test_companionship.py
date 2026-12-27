"""六种活动只允许加入原进度。普通同行按成功受邀者分别计时。"""
from copy import deepcopy

import pytest

from game_engine.models.home_life import place
from world import World


@pytest.fixture
def port(tmp_path):
    w = World(['Z23', 'laffey', 'javelin'])
    w.save_manager.sav_dir = tmp_path
    w.time_manager.day, w.time_manager.hour = 2, 18
    w.player.location = {'region': 'canteen', 'node': 'private_room'}
    for npc in w.npc_manager.shipgirls.values():
        w.npc_manager.set_loc(npc.id, 'canteen', 'private_room')
        npc.hungry = 0
        npc.cflag['have_encountered'] = True
    return w


def joins(w, key='Z23'):
    return [row for row in w.get_state(key)['act_com'] if 'join' in row]


def begin(w, key):
    npc = w.npc_manager.shipgirls['Z23']
    if key in ('clean_room', 'home_eat'):
        home = w.npc_manager.shipgirls_db[npc.id]['location']
        w.player.location = home.copy()
        w.npc_manager.set_loc(npc.id, home['region'], home['node'])
    am = w.activity_manager
    if key in ('eat', 'home_eat'):
        npc.hungry = 300
    if key == 'eat':
        w.npc_manager.set_loc(npc.id, 'canteen', 'hall')
        w.player.location = npc.location.copy()
    am.add_activity(npc.id, key)
    am.activate_activity(npc.id)
    assert am.activities[npc.id].id == key
    return npc


@pytest.mark.parametrize('key,label', [
    ('think', '询问在想什么'), ('play', '一起玩'), ('drink', '陪同喝酒'),
    ('eat', '一起吃饭'), ('home_eat', '一起吃饭'), ('clean_room', '帮忙打扫'), ('relax', '一起放松'),
])
def test_join_only_current_activity_and_preserve_elapsed_time(port, key, label):
    w = port
    assert not joins(w)
    npc = begin(w, key)
    am, tm, cm = w.activity_manager, w.time_manager, w.command_manager
    activity = am.activities[npc.id]
    stale, = joins(w)
    with am.host('laffey'):
        tm.advance_simulation(3)
    before = tm.get_total_minutes()
    remaining = activity.duration
    assert not cm.do_cmd(stale['key'], stale['join'])
    assert not joins(w, 'laffey')
    command, = joins(w)
    assert command['join']['name'] == label
    assert command['join']['remaining'] == remaining
    assert cm.do_cmd(command['key'], command['join'])
    assert tm.get_total_minutes() == before + remaining
    assert activity.duration == 0 and not joins(w)
    assert not cm.do_cmd(command['key'], command['join'])
    assert tm.get_total_minutes() == before + remaining
    if key == 'clean_room':
        assert w.home_life.dirt(place(npc.location), tm.get_total_minutes()) == 0


def test_no_join_when_busy_and_no_spontaneous_new_drink(port):
    w = port
    npc = begin(w, 'play')
    cm = w.command_manager
    cmd, = joins(w)
    npc.cflag['sleeping'] = True
    assert not joins(w) and not cm.do_cmd(cmd['key'], cmd['join'])
    npc.cflag['sleeping'] = False
    npc.schedule['activities'] = [{'desc': '值班', 'location': npc.location.copy(),
                                  'time': {'start': [18, 5], 'end': [19, 0]}}]
    assert not joins(w) and not cm.do_cmd(cmd['key'], cmd['join'])
    npc.schedule['activities'] = []
    w.activity_manager.reset_activity(npc.id)
    assert not cm.do_cmd('drink_together', npc.id)
    assert not cm.do_cmd('play_together', npc.id)
    w.time_manager.hour = 15
    assert not w.activity_manager.activity_weights(npc.id)['drink']
    w.time_manager.hour = 18
    assert w.activity_manager.activity_weights(npc.id)['drink'] > 0
    npc.set_talent('wine_tolerance', '-2')
    assert not w.activity_manager.activity_weights(npc.id)['drink']


def test_drinking_reloads_and_charges_only_the_remaining_minutes(port):
    w = port
    npc = begin(w, 'drink')
    npc.set_talent('wine_tolerance', '2')
    w.player.set_talent('wine_tolerance', '-1')
    initial = npc.get_energy()
    w.time_manager.advance_simulation(10)
    w.save_manager.save_game(1)
    assert w.save_manager.load_game(1) is None
    npc = w.npc_manager.shipgirls['Z23']
    row, = joins(w)
    assert row['join']['remaining'] == 20
    before = w.player.get_energy()
    assert w.command_manager.do_cmd(row['key'], row['join'])
    assert npc.get_energy() == initial - 20
    assert w.player.get_energy() == before - 30


def test_tea_and_low_energy_when_accompanying_drink(port):
    w = port
    begin(w, 'drink')
    w.player.set_talent('wine_tolerance', '-2')
    w.player.set_energy(14)
    assert not joins(w)
    w.player.set_energy(1000)
    row, = joins(w)
    result = w.command_manager.do_cmd(row['key'], row['join'])
    assert any('以茶代酒' in line for line in result)
    assert w.player.get_energy() == 985


def qualify(w, key):
    npc = w.npc_manager.shipgirls[key]
    npc.set_talent('relationship', '1')
    npc.abl['intimacy_abl'] = 4
    npc.favor, npc.trust = 48000, 900
    return npc


def test_follow_requires_all_gates_and_rechecks_location(port):
    w = port
    a, b = [qualify(w, key) for key in ('Z23', 'laffey')]
    cm = w.command_manager
    a.set_talent('relationship', '0')
    assert not cm.get_cmd_options('invite_follow', a.id)
    a.set_talent('relationship', '1')
    a.abl['intimacy_abl'] = 3
    assert not cm.get_cmd_options('invite_follow', a.id)
    a.abl['intimacy_abl'] = 4
    assert cm.get_cmd_options('invite_follow', a.id)
    w.npc_manager.set_loc(b.id, 'canteen', 'hall')
    assert not cm.do_cmd('invite_follow', {'target_id': a.id, 'guest_ids': [b.id]})
    assert not a.has_follow_assignment() and not b.has_follow_assignment()


def test_group_follow_gate_and_individual_acceptance(port):
    cm = port.command_manager
    assert not cm.get_cmd_options('invite_follow', 'Z23')
    a, b, c = [qualify(port, key) for key in ('Z23', 'laffey', 'javelin')]
    c.favor = 299
    b.favor, b.trust = 300, 0
    row, = cm.get_cmd_options('invite_follow', a.id)
    assert {n['id'] for n in row['guests']} == {a.id, b.id}
    assert row['minutes'] == 60
    for ids in ([a.id], [b.id, b.id], [c.id], ['missing'], [None], 'laffey'):
        assert not cm.do_cmd('invite_follow', {'target_id': a.id, 'guest_ids': ids})
        assert not a.is_following()
    b.cflag['sleeping'] = True
    payload = {'target_id': a.id, 'guest_ids': [b.id]}
    assert not cm.do_cmd('invite_follow', payload) and not a.is_following()
    b.cflag['sleeping'] = False
    result = cm.do_cmd('invite_follow', payload)
    assert a.is_following() and not b.is_following()
    assert any(b.name + '拒绝' in line for line in result)
    assert not cm.do_cmd('invite_follow', payload)


def test_follow_separate_timers_save_and_cancel(port):
    w = port
    cm, tm = w.command_manager, w.time_manager
    a, b, c = [qualify(w, key) for key in ('Z23', 'laffey', 'javelin')]
    assert cm.do_cmd('invite_follow', {'target_id': a.id, 'guest_ids': [b.id]})
    assert a.is_following() and b.is_following()
    assert cm.do_cmd('cancel_follow', b.id)
    assert not b.follow_until and not b.is_following()
    with w.activity_manager.host(c.id):
        tm.advance_simulation(13)
    w.npc_manager.set_loc(c.id, 'canteen', 'private_room')
    assert cm.do_cmd('invite_follow', c.id)
    w.save_manager.save_game(1)
    assert w.save_manager.load_game(1) is None
    a, c = [w.npc_manager.shipgirls[key] for key in (a.id, c.id)]
    nearby = {n['id']: n for n in w.get_state()['nearby_npcs']}
    assert [nearby[key]['follow_remaining'] for key in (a.id, c.id)] == [47, 60]
    tm.advance_simulation(46)
    assert a.is_following() and c.is_following()
    tm.advance_simulation(1)
    assert not a.is_following() and c.is_following()
    tm.advance_simulation(13)
    assert not c.is_following()


def test_legacy_untimed_follow_and_separate_date_deadline(port):
    w = port
    npc = qualify(w, 'Z23')
    assert w.command_manager.do_cmd('invite_follow', npc.id)
    saved = deepcopy(w.save_manager.serialize_world())
    del saved['data']['shipgirls'][npc.id]['follow_until']
    assert w.save_manager.deserialize_world(saved) is None
    npc = w.npc_manager.shipgirls[npc.id]
    assert npc.is_following() and npc.follow_until is None
    assert w.command_manager.do_cmd('cancel_follow', npc.id)
    assert w.command_manager.do_cmd('invite_follow', npc.id)
    npc.cflag.update(dating=True, dating_day=2, dating_following=True)
    w.time_manager.advance_simulation(60)
    assert not npc.cflag['following'] and npc.is_following() and npc.cflag['dating_following']


def test_expiry_during_meal_keeps_food_but_stops_return(port):
    w = port
    npc = qualify(w, 'Z23')
    assert w.command_manager.do_cmd('invite_follow', npc.id)
    w.player.location = {'region': 'canteen', 'node': 'hall'}
    w.time_manager.advance_simulation(55)
    npc.hungry = 300
    w.time_manager.advance_simulation(2)
    assert npc.meal_trip == 'meal'
    meal = w.activity_manager.activities[npc.id]
    assert meal.id == 'eat'
    before = meal.duration
    w.time_manager.advance_simulation(5)
    assert not npc.has_follow_assignment() and not npc.meal_trip
    assert meal.duration == before - 5
