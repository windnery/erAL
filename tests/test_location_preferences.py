"""常去地点对自由移动、停留和实际路线的影响。"""
from types import SimpleNamespace

import pytest

from game_engine.models import location_preferences as pref


def test_actual_locations_and_fallback(world, monkeypatch):
    assert len(pref.LOCATION_PREFERENCES) >= 14
    for npc_id, regions in pref.LOCATION_PREFERENCES.items():
        assert npc_id in world.npc_manager.shipgirls
        for region, nodes in regions.items():
            for node, weight in nodes.items():
                assert node in world.map_manager.maps[region]
                assert 1 < weight <= 3
                assert pref.get_location_weight(npc_id, region, node) == weight
    assert pref.get_location_weight('unknown', 'park', 'lawn') == 1
    for value in (True, '2', -1, None, float('inf'), float('nan'), 4):
        monkeypatch.setitem(pref.LOCATION_PREFERENCES, 'Z23', {'park': {'lawn': value}})
        assert pref.get_location_weight('Z23', 'park', 'lawn') == 1


def test_only_allowed_candidates_receive_weights(world, monkeypatch):
    seen = []

    def pick(candidates, weights, k):
        seen.append(dict(zip(candidates, weights)))
        return [candidates[weights.index(max(weights))]]

    monkeypatch.setattr(pref, 'random', SimpleNamespace(choices=pick, choice=lambda seq: seq[0]))
    area = 'entertainment_center'
    assert pref.choose_node('long_island', area, []) is None
    assert pref.choose_node('long_island', area, ['lobby', 'tabletop']) == 'tabletop'
    assert seen[-1] == {'lobby': 1, 'tabletop': 1.5}
    assert pref.choose_region('long_island', ['park', area, 'gone'], world.map_manager.maps) == area
    assert seen[-1] == {'park': 1, area: 2.6}
    assert pref.choose_region('long_island', [], world.map_manager.maps) is None
    assert pref.stay_move_chance('Z23', 'park', 'garden', 30) == 30
    assert 0 < pref.stay_move_chance('Z23', 'library', 'reading_room', 30) < 30
    for n in (0, 1):
        assert pref.stay_move_chance('Z23', 'library', 'reading_room', n) == n


def test_free_visits_use_real_steps_and_yield_to_schedule(world, monkeypatch):
    nm = world.npc_manager
    npc = nm.shipgirls['cleveland']
    world.time_manager.hour, world.time_manager.minute = 12, 0
    npc.schedule['works'] = []
    npc.schedule['activities'] = []
    nm.set_loc(npc.id, 'park', 'lawn')
    monkeypatch.setattr('game_engine.managers.NpcManager.choose_node', lambda _, region, nodes: nodes[-1])
    path = nm._free_visit_path(npc, 'sports_area')
    assert path == world.map_manager.find_path('park', 'lawn', 'sports_area', 'basketball_court')
    assert any(step['node'] == 'entrance' for step in path)
    npc.move_steps = path
    world.advance_time_with_events(1)
    assert npc.move_steps and npc.location['node'] != 'basketball_court'
    npc.schedule['activities'] = [{
        'desc': '固定日程', 'location': {'region': 'park', 'node': 'lakefront'},
        'time': {'start': [12, 2], 'end': [13, 0]},
    }]
    world.advance_time_with_events(5)
    assert npc.location == {'region': 'park', 'node': 'lakefront'}
    assert not npc.move_steps


@pytest.mark.parametrize('missing', [True, False])
def test_missing_or_locked_favorite_stops_at_entrance(world, monkeypatch, missing):
    nm = world.npc_manager
    npc = nm.shipgirls['Z23']
    owner = nm.shipgirls['ayanami']
    home = nm.shipgirls_db[owner.id]['location']
    nm.set_loc(npc.id, 'park', 'lawn')
    nm.set_loc(owner.id, home['region'], home['node'])
    owner.cflag['sleeping'] = True
    region = home['region']
    node = 'gone' if missing else home['node']
    monkeypatch.setitem(pref.LOCATION_PREFERENCES, npc.id, {region: {node: 3}})
    monkeypatch.setattr('game_engine.managers.NpcManager.choose_node', lambda _, region, nodes: nodes[-1])
    path = nm._free_visit_path(npc, region)
    assert path[-1]['node'] == world.map_manager.regions[region]['entry_node']
    assert not any(step['node'] == node for step in path)
