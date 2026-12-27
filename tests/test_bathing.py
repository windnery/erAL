"""洗浴地点、意愿、保护日程与存档。"""
import json

import pytest

from game_engine.activities.bathing import BATH_COOLDOWN, SportsShower
from game_engine.utils.text_color import c_resource_delta


def _place(world, region, node):
    world.time_manager.hour, world.time_manager.minute = 12, 0
    world.player.location = {'region': region, 'node': node}
    npc = world.npc_manager.shipgirls['Z23']
    world.npc_manager.set_loc(npc.id, region, node)
    npc.set_stamina(500)
    npc.set_energy(500)
    return npc


@pytest.mark.parametrize('region,node,name,minutes,price,stamina,energy', [
    ('public_bath', 'bath_pool', '泡澡', 25, 20, 140, 210),
    ('sports_area', 'shower_room', '冲澡', 10, 0, 45, 75),
    ('home', 'bathroom', '洗澡', 15, 0, 80, 120),
])
def test_bathe_at_each_facility(world, region, node, name, minutes, price, stamina, energy):
    _place(world, region, node)
    cm, player = world.command_manager, world.player
    player.set_money(price)
    player.set_stamina(500)
    player.set_energy(player.get_max_energy())
    entry = next(c for c in cm.get_act_com() if c['key'] == 'bathe')
    assert name in entry['name'] and '分钟' not in entry['name']
    if price:
        assert f'{price}资金' in entry['name']
    result = cm.do_cmd('bathe')
    assert world.time_manager.get_total_minutes() == 720 + minutes
    assert player.get_money() == 0 and player.get_stamina() == 500 + stamina
    assert player.get_energy() == player.get_max_energy()
    assert c_resource_delta('气力', energy) in ' '.join(result)
    assert any(block['kind'] == 'source' for block in result.blocks)
    assert cm.get_cmd_cooldown_remaining('bathe') == BATH_COOLDOWN
    player.location = {'region': 'sports_area', 'node': 'shower_room'}
    assert not cm.do_cmd('bathe')


def test_home_bath_requires_bathroom_and_real_move(world):
    _place(world, 'home', 'bedroom')
    cm = world.command_manager
    for node in ('bedroom', 'living_room', 'kitchen', 'toilet'):
        world.player.location['node'] = node
        assert not any(c['key'] == 'bathe' for c in cm.get_act_com())
        assert not cm.do_cmd('bathe')
    assert world.time_manager.get_total_minutes() == 720
    view = world.map_manager.get_map_view('home')
    assert view['tokens']['04'] == {'node': 'toilet', 'label': '厕所'}
    assert any('[04]' in line for line in view['lines'])
    world.player.location['node'] = 'living_room'
    cm.do_cmd('move', 'bathroom')
    assert world.player.location['node'] == 'bathroom'
    assert world.time_manager.get_total_minutes() == 721
    assert cm.do_cmd('bathe')
    assert world.time_manager.get_total_minutes() == 736


def test_invalid_bath_and_insufficient_money_do_not_consume_time(world):
    cm = world.command_manager
    _place(world, 'public_bath', 'changing_room')
    assert not cm.do_cmd('bathe')
    world.player.location['node'] = 'bath_pool'
    world.player.set_money(19)
    assert '资金不足' in ' '.join(cm.do_cmd('bathe'))
    assert world.time_manager.get_total_minutes() == 720
    assert world.player.get_money() == 19 and not cm.is_cmd_cooling_down('bathe')


def test_bathing_progress_roundtrip_and_no_join(world, monkeypatch):
    npc = _place(world, 'public_bath', 'bath_pool')
    am = world.activity_manager
    calls = []
    monkeypatch.setattr('game_engine.activities.bathing.apply_activity_completion_mood',
                        lambda who: calls.append(who.id))
    am.add_activity(npc.id, 'public_bath')
    am.activate_activity(npc.id)
    world.advance_time_with_events(7)
    assert npc.get_energy() == 500 + 210 * 7 // 25
    assert not calls
    data = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(data) is None
    npc = world.npc_manager.shipgirls[npc.id]
    assert '18分钟' in am.get_description(npc)
    assert not world.command_manager.do_cmd('bathe_together', npc.id)
    world.advance_time_with_events(18)
    assert (npc.get_stamina(), npc.get_energy()) == (640, 710)
    assert calls.count(npc.id) == 1
    assert npc.get_cmd_cooldown_remaining('bathe', 745) == BATH_COOLDOWN
    assert not am.pending_meals.get(npc.id)


def test_bath_before_fixed_schedule_only_restores_actual_minutes(world, monkeypatch):
    npc = _place(world, 'public_bath', 'bath_pool')
    am = world.activity_manager
    npc.schedule['activities'] = [{
        'desc': '值班', 'time': {'start': [12, 7], 'end': [13, 0]},
        'location': {'region': 'office', 'node': 'desk'},
    }]
    monkeypatch.setattr('game_engine.activities.bathing.apply_activity_completion_mood',
                        lambda who: pytest.fail('提前打断不能结算完成心情') if who is npc else None)
    am.add_activity(npc.id, 'public_bath')
    am.activate_activity(npc.id)
    world.advance_time_with_events(25)
    assert npc.location['node'] == 'desk'
    assert npc.get_stamina() == 500 + 140 * 7 // 25
    assert npc.get_energy() == 500 + 210 * 7 // 25
    assert not npc.is_cmd_cooling_down('bathe', 745)


@pytest.mark.parametrize('action,node', [('workout', 'gym'), ('swim', 'swimming_pool'),
                                          ('basketball', 'basketball_court'), ('tennis', 'tennis_court')])
def test_sports_increase_shower_weight_and_allow_actual_route(world, action, node):
    npc = _place(world, 'sports_area', node)
    am = world.activity_manager
    base = SportsShower.visit_weight(npc, 12, 720)
    assert world.command_manager.do_cmd(action, npc.id)
    now = world.time_manager.get_total_minutes()
    assert SportsShower.visit_weight(npc, 12, now) > base
    am.add_activity(npc.id, 'sports_shower')
    path = world.map_manager.find_path('sports_area', node, 'sports_area', 'shower_room')
    world.advance_time_with_events(sum(step['time'] for step in path))
    assert npc.location['node'] == 'shower_room'
    assert am.activities[npc.id].duration == 10
    before = npc.get_energy()
    world.advance_time_with_events(10)
    assert npc.get_energy() == before + 75
    assert SportsShower.visit_weight(npc, 13, world.time_manager.get_total_minutes()) == 0


@pytest.mark.parametrize('action', ['home_bath', 'nap'])
def test_npc_private_recovery_routes_only_to_own_home(world, action):
    npc = _place(world, 'royal_dorm', 'javelin_room')
    home = world.npc_manager.shipgirls_db[npc.id]['location']
    world.activity_manager.add_activity(npc.id, action)
    # 按实际路程检查抵达。若直接过 30 分钟，15 分钟的洗澡可能已结束。
    travel = world.map_manager.get_travel_time(
        npc.location['region'], npc.location['node'], home['region'], home['node'])
    world.advance_time_with_events(travel)
    assert npc.location == home
    active = world.activity_manager.activities[npc.id]
    assert active.id == action and active.duration == active.total_duration
    world.advance_time_with_events(active.duration)
    assert world.activity_manager.activities[npc.id].id == 'free'
    assert npc.get_stamina() > 500 and npc.get_energy() > 500


def test_sports_and_bath_yield_to_hunger(world):
    """较饿时降低运动和洗浴的权重，保留自主选择以及实际用餐路线。"""
    sg = _place(world, 'sports_area', 'swimming_pool')
    world.time_manager.hour = 18
    manager = world.activity_manager
    sg.hungry = 239
    regular = manager.activity_weights(sg.id)
    sg.hungry = 240
    hungry = manager.activity_weights(sg.id)
    for key in ('swim', 'basketball', 'tennis', 'sports_shower', 'home_bath', 'public_bath'):
        assert regular[key] > 0
        assert hungry[key] == pytest.approx(regular[key] * 0.15)
    assert hungry['queue_for_food'] > regular['queue_for_food']
    assert hungry['queue_for_food'] == pytest.approx(hungry['home_eat'] * 2)
    assert manager.activities[sg.id].id == manager.will_activities[sg.id] == 'free'
