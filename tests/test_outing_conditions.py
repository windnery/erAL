"""天气和季节影响真实指令、自由活动、自然观察，不能改动已经开始的活动。"""
import random
from types import SimpleNamespace

import pytest

from game_engine.activities import nature as nature_activity
from game_engine.models.nature import NATURE, available_species, roll_sightings
from game_engine.models.port_calendar import daily_weather, port_date


def _park(world, day, hour, node='lawn', minute=0):
    clock = world.time_manager
    clock.day, clock.hour, clock.minute = day, hour, minute
    npc = world.npc_manager.shipgirls['Z23']
    npc.schedule['works'] = []
    npc.schedule['activities'] = []
    world.npc_manager.set_loc(npc.id, 'park', node)
    world.player.location = dict(npc.location)
    for chara in (npc, world.player):
        chara.set_stamina(1000)
        chara.set_energy(1000)
    return npc


@pytest.mark.parametrize('day,hour,key,allowed,hint', [
    (1, 10, 'sky_watch', True, ''),
    (2, 10, 'sky_watch', False, '看云需要晴天或多云'),
    (2, 13, 'sky_watch', True, ''),
    (2, 13, 'sunbathe', False, '晒太阳需要晴天'),
    (3, 20, 'stargaze', False, '观星需要晴天'),
    (276, 10, 'sunbathe', False, '晒太阳需要晴天'),
])
def test_outdoor_permissions_and_local_notice(world, day, hour, key, allowed, hint):
    npc = _park(world, day, hour)
    am, cm = world.activity_manager, world.command_manager
    assert (am.activity_weights(npc.id)[key] > 0) == allowed
    for selected in (None, npc.id):
        state = world.get_state(selected)
        action = key + '_together' if selected else key
        assert (action in {cmd['key'] for cmd in state['act_com']}) == allowed
        if not allowed:
            assert hint in state['outing_notice']
            before = world.time_manager.get_total_minutes()
            assert not cm.do_cmd(action, selected)
            assert world.time_manager.get_total_minutes() == before
    if not allowed:
        am.add_activity(npc.id, key)
        assert not am.pending_valid(npc.id)
        assert not am.activate_activity(npc.id)
        assert am.activities[npc.id].id == am.will_activities[npc.id] == 'free'
    world.player.location = {'region': 'library', 'node': 'reading_room'}
    assert not world.get_state()['outing_notice']


def test_thunderstorm_does_not_cancel_in_progress_activity(world):
    day = next(d for d in range(1, 366) if daily_weather(d)[1:3] == ('晴', '雷雨'))
    npc = _park(world, day, 11, minute=55)
    am = world.activity_manager
    am.add_activity(npc.id, 'sunbathe')
    assert am.pending_valid(npc.id)
    am.activate_activity(npc.id)
    activity = am.activities[npc.id]
    world.advance_time_with_events(5)
    assert world.time_manager.weather == '雷雨'
    assert am.activities[npc.id] is activity and activity.duration == 15
    assert not world.command_manager.do_cmd('sunbathe_together', npc.id)
    assert not world.command_manager.do_cmd('sunbathe')
    world.advance_time_with_events(15)
    assert activity.duration == 0 and am.activities[npc.id].id == 'free'


def test_relative_weights_preserve_needs_and_cooldowns(world):
    npc = _park(world, 1, 10)
    am = world.activity_manager
    npc.hungry = 270

    def weights(day):
        world.time_manager.day = day
        return am.activity_weights(npc.id)

    base, rain, summer, autumn, winter = (weights(day) for day in (1, 2, 94, 185, 277))
    assert 0 < rain['fishing'] < base['fishing']
    assert rain['cinema'] > base['cinema'] > 0
    assert summer['swim'] > base['swim'] > winter['swim'] > 0
    assert autumn['nature_watch'] > base['nature_watch'] > winter['nature_watch']
    assert winter['read'] > base['read'] > 0
    for key in ('queue_for_food', 'home_eat', 'eat', 'free', 'nap'):
        assert all(row[key] == base[key] for row in (rain, summer, autumn, winter))
    am.library_visits[npc.id] = world.time_manager.get_total_minutes()
    assert am.activity_weights(npc.id)['read'] == 0
    npc.set_energy(1)
    assert am.activity_weights(npc.id)['swim'] == 0


def test_winter_nature_collection_and_solo_discoveries(world, monkeypatch):
    npc = _park(world, 276, 21, 'lakefront')
    cm = world.command_manager
    assert not cm.do_cmd('nature_watch') and not cm.do_cmd('nature_watch_together', npc.id)
    assert '冬季' in world.get_state()['outing_notice']
    assert world.activity_manager.activity_weights(npc.id)['nature_watch'] == 0
    hints = {item['id']: item['hint'] for item in world.get_collections()['nature']}
    assert '春夏（非当季）' in hints['firefly'] and '全年' in hints['sparrow']
    _park(world, 276, 11, 'garden')
    assert available_species('garden', 11, '冬') == ['sparrow']
    monkeypatch.setattr(nature_activity, 'random', SimpleNamespace(Random=random.Random, getrandbits=lambda bits: 42))
    assert cm.do_cmd('nature_watch')
    entries = world.get_collections()['nature']
    assert [item['id'] for item in entries if item['count']] == ['sparrow']
    world.time_manager.day = 366
    hints = {item['id']: item['hint'] for item in world.get_collections()['nature']}
    assert '非当季' not in hints['firefly']
    assert all(set(info.get('seasons', [])) <= set('春夏秋冬') for info in NATURE.values())


def test_nature_observation_crosses_season_and_survives_save(world):
    # 夏末湖畔深夜只有萤火虫，进入秋季后不能继续发现。
    npc = _park(world, 184, 23, 'lakefront', 55)
    npc.schedule['sleep'] = {'start': [1, 0], 'end': [7, 0]}
    clock, am = world.time_manager, world.activity_manager
    start = clock.get_total_minutes()
    assert port_date(184).season == '夏' and port_date(185).season == '秋'
    sightings = [item for seed in range(40) for item in roll_sightings('lakefront', start, 15, seed)]
    assert sightings and all(sid == 'firefly' and offset < 5 for offset, sid in sightings)
    am.add_activity(npc.id, 'nature_watch')
    am.activate_activity(npc.id)
    world.advance_time_with_events(5)
    assert clock.season == '秋'
    activity = am.activities[npc.id]
    assert activity.id == 'nature_watch' and activity.duration == 10
    assert not activity.sightings_between(npc, 5, 10)
    snapshot = world.save_manager.serialize_world()
    assert world.save_manager.deserialize_world(snapshot) is None
    npc = world.npc_manager.shipgirls[npc.id]
    activity = am.activities[npc.id]
    assert activity.duration == 10 and not activity.sightings_between(npc, 5, 10)
