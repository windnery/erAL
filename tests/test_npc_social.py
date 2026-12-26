"""共同活动按真实分钟记录，阵营、个性、日程和存档恢复共同约束活动。"""
import json
from importlib import import_module

import pytest

from game_engine.activities.gathering import MEETINGS, MAX_GUESTS
from game_engine.models.npc_social import SISTERS, apply_personality
from game_engine.models.port_calendar import daily_weather, port_date
from tools.activity_report import Recorder


@pytest.fixture
def room(world, monkeypatch):
    world.time_manager.hour, world.time_manager.minute = 14, 0
    world.player.location = {'region': 'royal_dorm', 'node': 'common_hall'}
    world.player.set_energy(400)
    monkeypatch.setattr(world.activity_manager, 'roll_activity', lambda sid: None)
    monkeypatch.setattr(import_module('game_engine.managers.NpcManager'), 'randint', lambda lo, hi: hi)

    def place(sid):
        nm = world.npc_manager
        npc = nm.shipgirls[sid]
        npc.schedule['works'] = []
        npc.schedule['activities'] = []
        npc.cflag['have_encountered'] = True
        npc.set_energy(400)
        npc.set_stamina(900)
        nm.set_loc(sid, *world.player.location.values())
        return npc
    return place


def start(world, npc, key='gathering'):
    am = world.activity_manager
    am.add_activity(npc.id, key)
    assert am.pending_valid(npc.id)
    am.activate_activity(npc.id)
    assert am.activities[npc.id].id == key
    return am.activities[npc.id]


def scheduled_at(npc, minute):
    npc.schedule['activities'] = [{
        'desc': '固定日程', 'location': dict(npc.location),
        'time': {'start': [14, minute], 'end': [15, 0]},
    }]


def test_known_friends_are_symmetric_sorted_and_filtered_after_roundtrip(world, room):
    nm, sm = world.npc_manager, world.save_manager
    a, b, c, d = map(room, ('ping_hai', 'ning_hai', 'Z23', 'javelin'))
    assert len(SISTERS) == 5 and all(x in nm.shipgirls and y in nm.shipgirls for x, y in SISTERS)
    b.cflag['have_encountered'] = False
    assert nm.social.view(a)['friends'] == []
    b.cflag['have_encountered'] = True
    nm.social.record('tabletop', {a.id: 250, c.id: 240, d.id: 35})
    assert [(f['name'], f['level'], f['minutes']) for f in nm.social.view(a)['friends']] == [
        (c.name, '挚友', 240), (b.name, '好友', 0), (d.name, '熟悉', 35)]
    assert nm.social.affinity(c.id, a.id) == nm.social.affinity(a.id, c.id) == 240
    assert nm.social.affinity(c.id, d.id) == 35
    snapshot = json.loads(json.dumps(sm.serialize_world()))
    assert sm.deserialize_world(snapshot) is None
    assert nm.social.serialize() == snapshot['data']['npc_social']
    del snapshot['data']['npc_social']
    assert sm.deserialize_world(snapshot) is None
    assert not nm.social.shared and not nm.social.activity_minutes
    nm.social.restore({'pairs': [[c.id, d.id, -1], ['unknown', a.id, 2], [], [d.id, d.id, 4]],
                       'activities': {c.id: {'removed': 5, 'read': True, 'gathering': -5}}})
    assert not nm.social.shared and not nm.social.activity_minutes


def test_relationship_selects_chat_partner_and_stops_at_schedule(world, room):
    first, other, known = map(room, ('javelin', 'hood', 'laffey'))
    social = world.npc_manager.social
    social.record('tabletop', {first.id: 31, known.id: 31})
    group = start(world, first, 'canteen_chat')
    assert group.participants == [first.id, known.id]
    scheduled_at(known, 3)
    world.advance_time_with_events(5)
    assert social.affinity(first.id, known.id) == 34
    assert social.affinity(first.id, other.id) == 0
    assert social.activity_minutes[first.id]['canteen_chat'] == 3
    assert world.activity_manager.activities[first.id].id == 'free'


def test_real_talents_leave_explicit_preferences_and_ineligible_choices_intact(world, room):
    bright, student = room('javelin'), room('Z23')
    assert '开朗' in world.npc_manager.social.view(bright)['traits']
    weights = {'gathering': 1, 'tabletop': 0}
    apply_personality(bright, weights)
    assert weights == {'gathering': 1.2, 'tabletop': 0}
    weights = {'read': 1, 'nature_watch': 1}
    apply_personality(student, weights)
    assert weights == {'read': 1, 'nature_watch': 1.15}


def test_gathering_late_join_early_leave_and_real_effects(world, room):
    a = room('javelin')
    am, nm, tm = world.activity_manager, world.npc_manager, world.time_manager
    assert not am.gatherings.player_round()
    start(world, a)
    world.advance_time_with_events(7)
    b = room('hood')
    assert start(world, b).duration == 23
    scheduled_at(b, 13)
    state = world.get_state()
    assert any(row['name'] == '参加皇家午后茶会' for row in state['act_com'])
    assert '还剩23分钟' in next(info['participation'] for info in state['nearby_npcs'] if info['id'] == a.id)
    messages = world.command_manager.do_cmd('join_gathering')
    assert (tm.hour, tm.minute) == (14, 30)
    assert '胡德（6分钟）' in ''.join(messages)
    assert a.get_energy() == 460 and b.get_energy() == 412 and world.player.get_energy() == 446
    assert nm.social.affinity(a.id, b.id) == 6
    assert nm.social.activity_minutes[b.id]['gathering'] == 6
    assert nm.social.activity_minutes[a.id]['gathering'] == 30
    assert not am.gatherings.player_round()
    report = Recorder(world, {a.id}).report(1, 42, 10)
    assert report['activity_minutes']['gathering'] == 36
    assert report['focus'][a.id]['activity_minutes']['gathering'] == 30


def test_gathering_calendar_capacity_guests_and_scheduling(world, room):
    tm, am, nm = world.time_manager, world.activity_manager, world.npc_manager
    for region, (day, name) in MEETINGS.items():
        assert any(name in line for line in tm.get_calendar(day + 1)['schedule'])
        assert 'common_hall' in world.map_manager.maps[region]
    host, guest = room('javelin'), room('laffey')
    start(world, host)
    assert am.activity_weights(guest.id)['gathering'] == 0
    nm.social.record('tabletop', {host.id: 30, guest.id: 30})
    start(world, guest)
    for sid in ('hood', 'warspite', 'kent', 'leander'):
        start(world, room(sid))
    assert len(am.gatherings.participants('royal_dorm')) == MAX_GUESTS
    assert not am.gatherings.may_attend(room('unicorn'))
    for sg in am.gatherings.participants('royal_dorm'):
        scheduled_at(sg, 10)
    assert not world.command_manager.do_cmd('join_gathering')
    assert tm.minute == 0
    tm.hour = 16
    assert not am.gatherings.may_attend(host)


def test_walk_to_own_faction_and_resume_original_round(world, room):
    am, nm, sm = world.activity_manager, world.npc_manager, world.save_manager
    a = room('javelin')
    nm.set_loc(a.id, 'park', 'lawn')
    am.add_activity(a.id, 'gathering')
    assert am.pending_valid(a.id)
    world.advance_time_with_events(1)
    assert a.move_steps and a.location != world.player.location
    assert a.move_steps[-1]['region'] == 'royal_dorm' and a.move_steps[-1]['node'] == 'common_hall'
    while a.move_steps:
        world.advance_time_with_events(1)
    assert am.activities[a.id].id == 'gathering'
    assert 'gathering' not in nm.social.activity_minutes.get(a.id, {})
    world.advance_time_with_events(2)
    remaining = am.activities[a.id].duration
    snapshot = json.loads(json.dumps(sm.serialize_world()))
    assert sm.deserialize_world(snapshot) is None
    assert am.gatherings.player_round() == remaining > 0
    assert nm.social.activity_minutes[a.id]['gathering'] == 2
    snapshot['data']['activities'][a.id]['duration'] += 1
    assert sm.deserialize_world(snapshot) is None
    assert am.activities[a.id].id == 'free'


def test_bad_route_clears_candidate_without_moving_or_spending_activity_time(world, room):
    npc = room('javelin')
    world.activity_manager.add_activity(npc.id, 'gathering')
    npc.move_steps = [{'region': 'park', 'node': 'removed', 'time': 0}]
    world.advance_time_with_events(5)
    assert npc.location == world.player.location
    assert not npc.move_steps and world.activity_manager.will_activities[npc.id] == 'free'
    assert not world.npc_manager.social.activity_minutes


@pytest.mark.parametrize('key,region,node,season,weather', [
    ('beachcombing', 'seaside', 'beach', '夏', '晴'),
    ('snowman', 'park', 'lawn', '冬', '雪'),
])
def test_seasonal_actions_allow_solo_invitation_and_joining(world, room, key, region, node, season, weather):
    tm, cm, am = world.time_manager, world.command_manager, world.activity_manager
    world.player.location = {'region': region, 'node': node}
    npc = room('Z23')
    assert not cm.do_cmd(key)
    assert not cm.do_cmd(key + '_together', npc.id)
    assert not am.activity_weights(npc.id)[key]
    tm.day = next(day for day in range(1, 366) if port_date(day).season == season and daily_weather(day)[2] == weather)
    assert am.activity_weights(npc.id)[key] > 0 and cm.do_cmd(key)
    assert cm.do_cmd(key + '_together', npc.id)
    assert tm.minute == 40
    start(world, npc, key)
    world.advance_time_with_events(7)
    assert '还剩13分钟' in world.get_state(npc.id)['nearby_npcs'][0]['participation']
    assert cm.do_cmd(key + '_together', npc.id)
    assert (tm.hour, tm.minute) == (15, 0)
    assert world.npc_manager.social.activity_minutes[npc.id][key] == 40
