"""通过正常指令菜单与执行入口核对桌游多选、失效邀请和旧局进度。"""
import json

import pytest


@pytest.fixture
def guests(world, monkeypatch):
    world.time_manager.hour, world.time_manager.minute = 12, 0
    world.player.location = {'region': 'entertainment_center', 'node': 'tabletop'}
    world.player.set_energy(1000)
    nm, am = world.npc_manager, world.activity_manager
    monkeypatch.setattr(am, 'roll_activity', lambda sid: None)
    monkeypatch.setattr('game_engine.managers.NpcManager.randint', lambda a, b: b)
    ids = ['Z23', 'javelin', 'laffey', 'ayanami', 'enterprise', 'hood', 'cleveland', 'atlanta']
    for sid in ids:
        sg = nm.shipgirls[sid]
        sg.schedule['works'] = []
        sg.schedule['activities'] = []
        sg.move_steps.clear()
        am.reset_activity(sid)
        am.reset_will_activity(sid)
        nm.set_loc(sid, 'entertainment_center', 'tabletop')
        sg.set_energy(1000)
    return ids


def test_invite_seven_including_follower(world, guests):
    cm, nm = world.command_manager, world.npc_manager
    nm.shipgirls[guests[3]].cflag['following'] = True
    start = world.time_manager.get_total_minutes()
    row, = cm.get_cmd_options('tabletop', guests[0])
    assert row['max_players'] == 8 and row['seated'] == []
    assert {g['id'] for g in row['guests']} >= set(guests)
    assert row['value']['target_id'] == guests[0] and row['value']['minutes'] == 30
    assert world.time_manager.get_total_minutes() == start
    result = cm.do_cmd('tabletop', {**row['value'], 'guest_ids': guests[1:7]})
    assert world.time_manager.get_total_minutes() == start + 30
    assert all(nm.shipgirls[sid].name in result[0] for sid in guests[:7])
    assert all(nm.shipgirls[sid].get_energy() == 970 for sid in guests[:7])
    assert nm.shipgirls[guests[7]].get_energy() == 1000
    assert world.player.get_energy() == 970


def test_invalid_guest_lists_rejected_before_anyone_seated(world, guests):
    cm, am = world.command_manager, world.activity_manager
    first, second = guests[:2]
    start = world.time_manager.get_total_minutes()
    assert not cm.get_cmd_options('tabletop', 'missing')
    assert not cm.get_cmd_options('tabletop', None)
    for invalid in (None, second, [[second]], [first], [second, second], [second, 'missing'], guests[1:]):
        assert not cm.do_cmd('tabletop', {'target_id': first, 'guest_ids': invalid})
    assert all(am.activities[sid].id == 'free' for sid in guests)
    assert world.time_manager.get_total_minutes() == start
    assert world.player.get_energy() == 1000


def test_invite_rechecks_all_guests_before_starting(world, guests):
    cm, nm, am = world.command_manager, world.npc_manager, world.activity_manager
    first, ready, busy, leaving, away, low, moving, hosted = guests
    row, = cm.get_cmd_options('tabletop', first)
    start = world.time_manager.get_total_minutes()
    am.add_activity(busy, 'arcade')
    nm.shipgirls[leaving].schedule['activities'] = [{
        'desc': '固定日程', 'location': dict(world.player.location),
        'time': {'start': [12, 29], 'end': [13, 0]},
    }]
    nm.set_loc(away, 'entertainment_center', 'lobby')
    nm.shipgirls[low].set_energy(30)
    nm.shipgirls[moving].move_steps.append({'region': 'entertainment_center', 'node': 'lobby', 'time': 1})
    with am.host(hosted):
        current, = cm.get_cmd_options('tabletop', first)
        eligible = {g['id'] for g in current['guests']}
        assert eligible.intersection(guests) == {first, ready}
        for sid in guests[2:]:
            assert not cm.do_cmd('tabletop', {**row['value'], 'guest_ids': [ready, sid]})
    assert am.activities[first].id == am.activities[ready].id == 'free'
    assert world.time_manager.get_total_minutes() == start
    assert nm.shipgirls[first].get_energy() == nm.shipgirls[ready].get_energy() == 1000


def test_invite_on_restored_table_only_charges_remaining_time(world, guests):
    am, cm = world.activity_manager, world.command_manager
    first, second, late = guests[:3]
    original, = cm.get_cmd_options('tabletop', first)
    for sid in (first, second):
        am.add_activity(sid, 'tabletop')
    assert am.activate_activity(first)
    # 打开新局名单后目标已入座，不能把新局悄悄改成中途加入。
    assert not cm.do_cmd('tabletop', original['value'])
    stale, = cm.get_cmd_options('tabletop', first)
    world.advance_time_with_events(7)
    saved = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(saved) is None
    am, cm, nm = world.activity_manager, world.command_manager, world.npc_manager
    group = am.activities[first]
    start = world.time_manager.get_total_minutes()
    assert not cm.do_cmd('tabletop', stale['value'])
    nm.shipgirls[late].set_energy(24)
    row, = cm.get_cmd_options('tabletop', first)
    assert row['value']['minutes'] == 23
    assert set(row['seated']) == {nm.shipgirls[sid].name for sid in (first, second)}
    available = {g['id'] for g in row['guests']}
    assert late in available and not available.intersection((first, second))
    for invalid in ([second], guests[2:]):
        assert not cm.do_cmd('tabletop', {**row['value'], 'guest_ids': invalid})
    assert group.duration == 23 and group.member_minutes == {first: 7, second: 7}
    assert cm.do_cmd('tabletop', {**row['value'], 'guest_ids': [late]})
    assert world.time_manager.get_total_minutes() == start + 23
    assert group.finished and group.member_minutes == {first: 30, second: 30, late: 23}
    assert group.shared_minutes == {first: 23, second: 23, late: 23}
    assert nm.shipgirls[late].get_energy() == 1 and world.player.get_energy() == 977
