import json

import pytest

import game_engine.managers.activity_manager as activity_mod
from game_engine.managers import ACTIVITY_REGISTRY
from game_engine.models.activity_preferences import ACTIVITY_PREFERENCES, get_base_weight
from game_engine.models.activity_route import is_activity_location
from game_engine.models.location_preferences import get_location_weight


def test_preference_config_uses_actual_character_and_activity_ids(world):
    assert {'laffey', 'javelin', 'Z23', 'akashi', 'queen_elizabeth'} <= ACTIVITY_PREFERENCES.keys()
    for npc_id, preferences in ACTIVITY_PREFERENCES.items():
        assert npc_id in world.npc_manager.shipgirls_db
        assert preferences.keys() <= ACTIVITY_REGISTRY.keys()
        assert not preferences.keys() & {'eat', 'home_eat', 'queue_for_food', 'free'}
    assert get_base_weight('enterprise', 'read', 1.0) == 1.0


def test_personal_base_weights_and_existing_dynamic_modifiers(world):
    npcs = world.npc_manager.shipgirls
    for npc in npcs.values():
        npc.set_stamina(npc.get_max_stamina())
        npc.set_energy(npc.get_max_energy())
        npc.set_mood(0)
        npc.location = {'region': 'shop_street', 'node': 'street'}

    def weight(npc_id, activity_id, hour=10):
        return ACTIVITY_REGISTRY[activity_id].get_weight(npcs[npc_id], hour)

    assert weight('laffey', 'nap') == 4.5
    assert weight('laffey', 'relax') == 2.0
    assert weight('enterprise', 'nap') == 1.0
    assert weight('enterprise', 'relax') == 0.0
    npcs['laffey'].set_energy(npcs['laffey'].get_max_energy() // 3)
    assert weight('laffey', 'nap', 13) == 6.5
    assert weight('javelin', 'canteen_chat') == pytest.approx(1.8)
    assert weight('javelin', 'snack', 15) == pytest.approx(3.7)
    assert weight('Z23', 'read') == 2.5
    assert weight('atlanta', 'read') == 1.6
    assert weight('hood', 'sea_watch') == pytest.approx(1.2 * 0.25)
    assert get_base_weight('Z23', 'workout', 1.0) == 1.4
    assert get_base_weight('long_island', 'tabletop', 0.8) == 1.3
    assert weight('akashi', 'nap') == pytest.approx(1.3)
    assert weight('queen_elizabeth', 'refreshment_black_tea') == pytest.approx(0.6)
    assert weight('queen_elizabeth', 'refreshment_black_tea', 15) == pytest.approx(1.3)
    npcs['queen_elizabeth'].location = {'region': 'royal_dorm', 'node': 'corridor'}
    assert weight('queen_elizabeth', 'refreshment_black_tea') == pytest.approx(0.6 * 0.35)


def test_preference_respects_activity_eligibility_and_cooldowns(world, monkeypatch):
    am = world.activity_manager
    nm = world.npc_manager
    captured = {}

    def choose(population, weights):
        captured.update(zip(population, weights))
        return ['free']

    monkeypatch.setattr(activity_mod, 'choices', choose)
    z23 = nm.shipgirls['Z23']
    z23.hungry = 350
    nm.set_loc('Z23', 'library', 'reading_room')
    world.time_manager.hour = 12
    am.roll_activity('Z23')
    assert captured['read'] == 2.5
    assert captured['queue_for_food'] + captured['home_eat'] == pytest.approx(am.meal_weight(z23))
    am.library_visits['Z23'] = world.time_manager.get_total_minutes()
    am.roll_activity('Z23')
    assert captured['read'] == 0
    assert captured['queue_for_food'] == pytest.approx(2 * captured['home_eat'])
    queen = nm.shipgirls['queen_elizabeth']
    queen.set_cmd_cooldown('refreshment_visit', world.time_manager.get_total_minutes() + 60)
    am.roll_activity(queen.id)
    assert captured['refreshment_black_tea'] == 0
    javelin = nm.shipgirls['javelin']
    javelin.hungry = 0
    am.roll_activity(javelin.id)
    assert captured['snack'] == 0


def test_akashi_real_work_and_sleep_schedules_precede_preferences(world, monkeypatch):
    nm, am, tm = world.npc_manager, world.activity_manager, world.time_manager
    akashi = nm.shipgirls['akashi']
    nm.shipgirls = {'akashi': akashi}
    nm.secretary_ship = None
    captured = []
    original_roll = am.roll_activity

    def record_roll(npc_id):
        captured.append(npc_id)
        original_roll(npc_id)

    monkeypatch.setattr(am, 'roll_activity', record_roll)
    tm.hour, tm.minute = 8, 30
    am.add_activity('akashi', 'nap')
    am.activate_activity('akashi')
    nm.update_positions(0, world.map_manager, world.player)
    assert akashi.is_working()
    assert am.scheduled['akashi'].kind == 'work'
    assert akashi.location == {'region': 'shop_street', 'node': 'shop'}
    assert am.activities['akashi'].id == 'free'
    tm.hour, tm.minute = 19, 29
    nm.update_positions(0, world.map_manager, world.player)
    assert akashi.is_working() and captured == []
    tm.hour, tm.minute = 19, 30
    nm.update_positions(0, world.map_manager, world.player)
    assert not akashi.is_working() and 'akashi' not in am.scheduled
    assert get_base_weight('akashi', 'nap', 1.0) == 1.3
    captured.clear()
    tm.hour, tm.minute = 23, 0
    nm.update_positions(0, world.map_manager, world.player)
    assert akashi.is_sleeping() and am.scheduled['akashi'].kind == 'sleep'
    assert captured == []


def test_static_activity_preferences_survive_save_roundtrip(world):
    saved = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert 'activity_preferences' not in json.dumps(saved)
    assert world.save_manager.deserialize_world(saved) is None
    z23 = world.npc_manager.shipgirls['Z23']
    assert ACTIVITY_REGISTRY['read'].get_weight(z23, 10) == 2.5


@pytest.mark.parametrize('npc_id,activity,region,node', [
    ('london', 'read', 'library', 'reading_room'),
    ('norfolk', 'read', 'library', 'reading_room'),
    ('norfolk', 'nap', 'royal_dorm', 'lounge'),
    ('illustrious', 'refreshment_black_tea', 'shop_street', 'cafe'),
    ('illustrious', 'refreshment_cake', 'shop_street', 'dessert_shop'),
    ('souryuu', 'tabletop', 'entertainment_center', 'tabletop'),
    ('warspite', 'workout', 'sports_area', 'sports_field'),
    ('enterprise', 'workout', 'sports_area', 'gym'),
    ('yorktown', 'sea_watch', 'seaside', 'viewpoint'),
    ('akagi', 'public_bath', 'public_bath', 'bath_pool'),
    ('eldridge', 'public_bath', 'public_bath', 'bath_pool'),
    ('achilles', 'canteen_chat', 'park', 'pavilion'),
])
def test_preferred_activity_reachable_from_home(world, monkeypatch, npc_id, activity, region, node):
    """从真实住所沿允许通行的路线能到达，地点标签匹配，偏好在对应活动中实际生效。"""
    manager = world.npc_manager
    npc = manager.shipgirls[npc_id]
    home = manager.shipgirls_db[npc_id]['location']
    path = world.map_manager.find_path(home['region'], home['node'], region, node)
    assert path and (path[-1]['region'], path[-1]['node']) == (region, node)
    assert not any(manager.locked_home_owner(npc, step['region'], step['node'], True) for step in path)
    assert get_location_weight(npc_id, region, node) > 1
    manager.set_loc(npc_id, region, node)
    npc.hungry = 100
    cls = ACTIVITY_REGISTRY[activity]
    assert is_activity_location(npc, cls)
    weight = cls.get_weight(npc, 15)
    monkeypatch.delitem(ACTIVITY_PREFERENCES[npc_id], activity)
    assert weight > cls.get_weight(npc, 15)


def test_bath_and_chat_preferences_respect_existing_conditions(world):
    """爱泡澡仍有冷却，喜欢聊天也得有同室伙伴。"""
    world.time_manager.hour = 19
    manager = world.activity_manager
    akagi = world.npc_manager.shipgirls['akagi']
    assert manager.activity_weights(akagi.id)['public_bath'] > 0
    akagi.set_cmd_cooldown('bathe', world.time_manager.get_total_minutes() + 10)
    assert manager.activity_weights(akagi.id)['public_bath'] == 0
    world.npc_manager.set_loc('achilles', 'park', 'pavilion')
    assert manager.activity_weights('achilles')['canteen_chat'] == 0
    world.npc_manager.set_loc('ajax', 'park', 'pavilion')
    assert manager.activity_weights('achilles')['canteen_chat'] > 0
