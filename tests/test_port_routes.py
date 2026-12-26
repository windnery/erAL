"""天气、路线预览与日记共用实际到达时间。"""
import json

import pytest


def park(world, hour=10, minute=0):
    tm = world.time_manager
    tm.day, tm.hour, tm.minute = 2, hour, minute
    world.player.location.update(region='park', node='lawn')
    return tm, world.command_manager


@pytest.mark.parametrize("umbrella,minutes", [(False, 4), (True, 3)])
def test_rain_route_preview_matches_arrival(world, umbrella, minutes):
    tm, cm = park(world)
    if umbrella:
        world.item_manager.gain_items('umbrella', 1)
    assert tm.weather == '雨'
    before = tm.get_total_minutes()
    assert world.get_map_view()['nodes']['lakefront']['time'] == minutes
    assert not tm.journal.days
    cm.do_cmd('move', 'lakefront')
    assert world.player.location['node'] == 'lakefront'
    assert tm.get_total_minutes() - before == minutes
    assert f'10:0{minutes}' in tm.get_calendar()['journal'][0]


def test_rain_clears_during_walk_and_legacy_save(world, z23):
    tm, cm = park(world, 11, 59)
    world.npc_manager.set_loc(z23.id, 'park', 'lawn')
    key = 'stroll_together'
    assert key in {cmd['key'] for cmd in cm.get_act_com(z23.id)}
    options = cm.get_cmd_options(key, z23.id)
    chosen = next(o for o in options if o['key'] == 'lawn/garden/pavilion')
    assert '5分钟' in chosen['name']
    assert not tm.journal.days
    assert not cm.do_cmd(key, dict(chosen['value'], minutes=0))
    assert cm.do_cmd(key, chosen['value'])
    assert z23.location == world.player.location == {'region': 'park', 'node': 'pavilion'}
    assert (tm.hour, tm.minute) == (12, 4)
    rows = tm.get_calendar(2)['journal']
    assert 'Z23' in rows[0] and '5 分钟' in rows[0]
    assert [s[:5] for s in rows] == ['11:59', '12:02', '12:04']
    assert '花园' in rows[1] and '凉亭' in rows[2]
    assert not tm.get_calendar(1)['journal'] and tm.get_calendar()['dates'][1]['has_records']
    saved = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert not world.save_manager.deserialize_world(saved)
    tm.journal.visit(world)
    assert tm.get_calendar()['journal'] == rows
    del saved['data']['time']['journal']
    assert not world.save_manager.deserialize_world(saved)
    assert not tm.journal.days and not tm.journal.firsts


def test_stroll_rejects_illegal_or_stale_selection(world, z23):
    tm, cm = park(world)
    world.npc_manager.set_loc(z23.id, 'park', 'lawn')
    chosen = cm.get_cmd_options('stroll_together', z23.id)[0]['value']
    z23.cflag['sleeping'] = True
    assert not cm.do_cmd('stroll_together', chosen)
    assert not cm.do_cmd('stroll', chosen)
    chosen = cm.get_cmd_options('stroll')[0]['value']
    assert not cm.do_cmd('stroll', dict(chosen, path=['lawn', 'office']))
    tm.minute += 1
    assert not cm.do_cmd('stroll', chosen)
    assert not tm.journal.days
    assert cm.do_cmd('stroll', cm.get_cmd_options('stroll')[0]['value'])
    assert all('Z23' not in row for row in tm.get_calendar()['journal'])


def test_weather_does_not_change_indoor_travel_and_leave_preview(world):
    tm, cm = park(world)
    opt = next(o for o in cm.get_cmd_options('leave') if o['key'] == 'home')
    assert opt['origin'] == 'park'
    assert opt['time'] == world.get_map_view('home')['nodes'][world.map_manager.regions['home']['entry_node']]['time']
    maps = world.map_manager
    first, second = list(maps.maps['home'])[:2]
    rainy = maps.get_travel_time('home', first, 'home', second)
    tm.day = 1
    assert maps.get_travel_time('home', first, 'home', second) == rainy
    assert next(o for o in cm.get_cmd_options('leave') if o['key'] == 'home')['time'] < opt['time']


def test_stale_map_and_unrelated_bystander(world, z23):
    tm, cm = park(world)
    world.npc_manager.set_loc(z23.id, 'park', 'lawn')
    for invalid in ('removed_node', 'bedroom', {}, None):
        assert not cm.do_cmd('move', invalid)
    assert not tm.journal.days
    assert world.player.location['node'] == 'lawn'
    assert not tm.journal.before_command(world, 'work', {'target_id': z23.id, 'guest_ids': [z23.id]})[2]
