"""同行、秘书舰、约会的临时离队用餐与真实步行归队。"""
import json

import pytest

from game_engine.activities.daily import Eat
from game_engine.managers import follower_meals


def _follow(world, kind, place=('office', 'desk'), npc_id='Z23'):
    world.menu_active = False
    world.time_manager.hour, world.time_manager.minute = 12, 0
    player, nm = world.player, world.npc_manager
    player.location = dict(zip(('region', 'node'), place))
    npc = nm.shipgirls[npc_id]
    nm.set_loc(npc.id, *place)
    npc.cflag['have_encountered'] = True
    if kind == 'secretary':
        nm.set_secretary_ship_proc(npc.id, player)
    elif kind == 'date':
        player.cflag['dating'] = True
        npc.cflag.update(dating=True, dating_day=1, dating_following=True)
    else:
        npc.cflag['following'] = True
    player.hungry, npc.hungry = 220, 299
    for person in (player, npc):
        person.set_stamina(600)
        person.set_energy(600)
    return npc


def _reload(world, npc):
    saved = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(saved) is None
    return world.npc_manager.shipgirls[npc.id]


def _travel(npc):
    return sum(s['time'] for s in npc.move_steps)


def _status(world, npc):
    return next(c['status_tags'] for c in world.juus_manager.get_contacts_list() if c['id'] == npc.id)


@pytest.mark.parametrize('kind', ['ordinary', 'secretary', 'date'])
@pytest.mark.parametrize('place', [('canteen', 'east_dining'), ('home', 'kitchen'),
                                   ('royal_dorm', 'common_kitchen'), ('seaside', 'restaurant')])
def test_follower_eats_here_and_player_can_join_remaining_minutes(world, monkeypatch, kind, place):
    monkeypatch.setattr(Eat, 'duration_minutes', 30)
    npc = _follow(world, kind, place)
    am, cm = world.activity_manager, world.command_manager
    world.advance_time_with_events(0)
    assert npc.is_following() and not npc.meal_trip
    world.advance_time_with_events(8)
    assert not npc.is_following() and npc.has_follow_assignment()
    assert npc.location == world.player.location and not npc.move_steps
    assert am.activities[npc.id].id == 'eat' and am.activities[npc.id].duration == 23
    assert npc.get_stamina() == 600 + npc.get_max_stamina() // 10 * 7 // 30
    assert '离队用餐' in _status(world, npc)
    npc = _reload(world, npc)
    assert '23分钟' in am.get_description(npc)
    assert [cmd['key'] for cmd in cm.get_act_com(npc.id) if cmd['name'] == '吃饭'] == ['eat_together']
    before = world.time_manager.get_total_minutes()
    result = cm.do_cmd('eat_together', npc.id)
    assert result and world.time_manager.get_total_minutes() - before == 23
    assert world.player.get_stamina() == 600 + world.player.get_max_stamina() // 10 * 23 // 30
    assert npc.get_stamina() == 600 + npc.get_max_stamina() // 10
    assert npc.is_following() and not npc.meal_trip and not npc.move_steps
    assert npc.hungry == 0 and world.player.hungry > 0
    assert am.activities[npc.id].id == 'free'
    assert not any('回到了' in line and npc.name in line for line in result)


@pytest.mark.parametrize('kind', ['ordinary', 'secretary', 'date'])
def test_home_meal_and_retarget_return_path_after_reload(world, monkeypatch, kind):
    monkeypatch.setattr(follower_meals, 'choices', lambda *a, **kw: ['home_eat'])
    monkeypatch.setattr(Eat, 'duration_minutes', 30)
    npc = _follow(world, kind)
    am = world.activity_manager
    lines = world.advance_time_with_events(1)
    assert any('暂时离队' in s and npc.name in s for s in lines)
    assert npc.meal_trip == 'meal' and not npc.is_following()
    destination = world.npc_manager.shipgirls_db[npc.id]['location']
    eta = _travel(npc)
    assert eta > 1
    world.advance_time_with_events(1)
    npc = _reload(world, npc)
    assert _travel(npc) == eta - 1 and npc.location != destination
    world.advance_time_with_events(eta - 1 + 7)
    assert npc.location == destination and am.activities[npc.id].id == 'home_eat'
    assert am.activities[npc.id].duration == 23
    world.advance_time_with_events(23)
    assert npc.hungry == 0 and npc.meal_trip == 'returning'
    assert npc.location == destination and '归队途中' in _status(world, npc)
    back = _travel(npc)
    world.advance_time_with_events(1)
    npc = _reload(world, npc)
    assert _travel(npc) == back - 1
    world.player.location = {'region': 'home', 'node': 'kitchen'}
    world.advance_time_with_events(0)
    assert npc.move_steps[-1]['node'] == 'kitchen'
    assert not npc.is_following()
    world.advance_time_with_events(_travel(npc) - 1)
    assert npc.location != world.player.location
    lines = world.advance_time_with_events(1)
    assert npc.location == world.player.location and npc.is_following()
    assert [s for s in lines if npc.name in s] == [f'{npc.name}回到了指挥官身边。']


def test_real_cross_region_move_preserves_shared_part_of_return_route(world, monkeypatch):
    """从办公室改去码头时，归队者保留已走过的路程，在码头会合。"""
    monkeypatch.setattr(follower_meals, 'choices', lambda *a, **kw: ['home_eat'])
    monkeypatch.setattr(Eat, 'duration_minutes', 30)
    npc = _follow(world, 'secretary')
    world.advance_time_with_events(1)
    world.advance_time_with_events(_travel(npc) + 30)
    assert npc.meal_trip == 'returning'
    travel = world.map_manager.get_travel_time(
        npc.location['region'], npc.location['node'], 'harbor', 'pier')
    start = world.time_manager.get_total_minutes()
    for command, target in (('leave', 'harbor'), ('move', 'pier')):
        world.command_manager.do_cmd(command, target)
        if world.event_manager.pending_choice:
            world.event_manager.choose_option('continue_to_end')
        assert not npc.is_following() and npc.meal_trip == 'returning'
    assert world.player.location == {'region': 'harbor', 'node': 'pier'}
    remaining = travel - (world.time_manager.get_total_minutes() - start)
    assert 0 < remaining == _travel(npc)
    npc = _reload(world, npc)
    world.advance_time_with_events(remaining - 1)
    assert npc.location != world.player.location
    lines = world.advance_time_with_events(1)
    assert npc.is_following() and npc.location == world.player.location
    assert [s for s in lines if npc.name in s] == [f'{npc.name}回到了指挥官身边。']


@pytest.mark.parametrize('started', [False, True])
def test_reload_meal_without_valid_room_replans_before_settlement(world, started):
    """地图迁移造成用餐点和实际房间不符时，禁止原地进食或发放在途恢复。"""
    npc = _follow(world, 'ordinary', ('home', 'kitchen'))
    world.advance_time_with_events(1)
    saved = json.loads(json.dumps(world.save_manager.serialize_world()))
    data = saved['data']
    data['shipgirls'][npc.id]['location'] = {'region': 'office', 'node': 'desk'}
    if not started:
        data['activities'][npc.id].update(activity_id='free', will_id='eat', move_steps=[])
    assert world.save_manager.deserialize_world(saved) is None
    npc = world.npc_manager.shipgirls[npc.id]
    world.advance_time_with_events(0)
    assert npc.meal_trip == 'meal' and npc.move_steps
    assert world.activity_manager.activities[npc.id].id == 'free'
    assert npc.get_stamina() == 600 and npc.hungry == 300
    world.advance_time_with_events(_travel(npc))
    assert npc.location == world.npc_manager.shipgirls_db[npc.id]['location']
    assert world.activity_manager.activities[npc.id].id == 'home_eat'
    assert npc.get_stamina() == 600


def test_canteen_trip_keeps_pickup_floor_and_consumes_minutes_only_once(world, monkeypatch):
    monkeypatch.setattr(follower_meals, 'choices', lambda *a, **kw: ['queue_for_food'])
    monkeypatch.setattr(Eat, 'duration_minutes', 30)
    npc = _follow(world, 'ordinary')
    am = world.activity_manager
    world.advance_time_with_events(1)
    assert npc.move_steps[-1]['region'] == 'canteen'
    world.advance_time_with_events(_travel(npc) + 2)
    assert am.activities[npc.id].id == 'queue_for_food'
    assert am.activities[npc.id].duration == 3
    floor = world.map_manager.maps['canteen'][npc.location['node']]['floor']
    npc = _reload(world, npc)
    world.advance_time_with_events(3)
    assert am.pending_meal_floors[npc.id] == floor
    assert _travel(npc) > 0
    npc = _reload(world, npc)
    world.advance_time_with_events(_travel(npc) + 10)
    assert world.map_manager.maps['canteen'][npc.location['node']]['floor'] == floor
    assert am.activities[npc.id].duration == 20 and am.activities[npc.id].id == 'eat'
    world.advance_time_with_events(20 + 60)
    assert npc.location == world.player.location and npc.is_following()
    assert npc.hungry == 60


@pytest.mark.parametrize('kind,end', [('secretary', 18), ('date', 21)])
def test_end_of_follow_period_cancels_return(world, monkeypatch, kind, end):
    monkeypatch.setattr(follower_meals, 'choices', lambda *a, **kw: ['home_eat'])
    monkeypatch.setattr(Eat, 'duration_minutes', 30)
    npc = _follow(world, kind)
    world.time_manager.hour, world.time_manager.minute = end - 1, 20
    world.advance_time_with_events(1)
    eta = _travel(npc)
    world.advance_time_with_events(eta + 30)
    assert npc.meal_trip == 'returning'
    # 消除临时同行结束后刚好又随机选中同一目的地的干扰。
    monkeypatch.setattr('game_engine.managers.NpcManager.randint', lambda *args: 100)
    world.advance_time_with_events(9 - eta)
    assert world.time_manager.hour == end
    assert not npc.meal_trip and not npc.is_following()
    assert npc.location != world.player.location
    assert not npc.move_steps or npc.move_steps[-1]['region'] != 'office'


@pytest.mark.parametrize('kind,end', [('secretary', 18), ('date', 21)])
@pytest.mark.parametrize('minutes_left', [18, 40])
def test_long_step_at_assignment_end_preserves_meal_and_cancels_only_return(
        world, monkeypatch, kind, end, minutes_left):
    """到期时正在吃饭或仍在返程，单次长指令与逐分钟推进必须一致。"""
    monkeypatch.setattr(follower_meals, 'choices', lambda *a, **kw: ['home_eat'])
    monkeypatch.setattr(Eat, 'duration_minutes', 30)
    npc = _follow(world, kind)
    world.time_manager.hour, world.time_manager.minute = end - 1, 60 - minutes_left
    saved = json.dumps(world.save_manager.serialize_world())

    def sample(steps):
        assert world.save_manager.deserialize_world(json.loads(saved)) is None
        messages = []
        for step in steps:
            messages.extend(world.advance_time_with_events(step))
        who = world.npc_manager.shipgirls[npc.id]
        assert not who.has_follow_assignment() and not who.meal_trip
        assert [s for s in messages if npc.name in s] == [f'{npc.name}暂时离队，回家吃饭。']
        active = world.activity_manager.activities[npc.id]
        return who.location.copy(), who.hungry, who.get_stamina(), who.get_energy(), active.id, active.duration

    single = sample([minutes_left])
    assert single == sample([1] * minutes_left)
    if minutes_left == 18:
        # 从办公桌回秘书舰卧室比回铁血宿舍多走一分钟。
        remaining = 20 if kind == 'secretary' else 19
        assert single[-2:] == ('home_eat', remaining)
        world.advance_time_with_events(remaining)
        who = world.npc_manager.shipgirls[npc.id]
        assert who.hungry == 0 and not who.meal_trip and not who.is_following()
        assert who.location == world.npc_manager.shipgirls_db[npc.id]['location']
    else:
        assert single[0] != world.player.location and single[1] == (2 if kind == 'secretary' else 3)


def test_secretary_also_on_a_date_returns_while_date_is_valid(world, monkeypatch):
    """秘书舰下班后，尚未结束的约会仍是有效的归队依据。"""
    monkeypatch.setattr(follower_meals, 'choices', lambda *a, **kw: ['home_eat'])
    monkeypatch.setattr(Eat, 'duration_minutes', 30)
    npc = _follow(world, 'date')
    world.npc_manager.set_secretary_ship_proc(npc.id, world.player)
    world.time_manager.hour, world.time_manager.minute = 17, 20
    world.advance_time_with_events(40)
    assert not npc.cflag['secretary_ship_following']
    assert npc.meal_trip == 'returning' and npc.cflag['dating_following']
    world.advance_time_with_events(_travel(npc))
    assert npc.is_following() and npc.location == world.player.location


@pytest.mark.parametrize('steps', [(1, 15), (16,), (1,) * 16])
def test_mid_meal_schedule_keeps_only_actual_minutes(world, monkeypatch, steps):
    monkeypatch.setattr(Eat, 'duration_minutes', 30)
    npc = _follow(world, 'ordinary', ('canteen', 'hall'))
    npc.schedule['activities'] = [{'time': {'start': [12, 8], 'end': [13, 0]},
                                   'location': {'region': 'office', 'node': 'desk'}}]
    for minutes in steps:
        world.advance_time_with_events(minutes)
        assert not any(c['key'] == 'eat_together' for c in world.command_manager.get_act_com(npc.id))
    assert npc.get_stamina() == 600 + npc.get_max_stamina() // 10 * 7 // 30
    assert npc.get_energy() == 600 + npc.get_max_energy() // 5 * 7 // 30
    assert npc.hungry == 299 + 16 - (300 + 30) * 7 // 30
    assert not npc.meal_trip and not npc.is_following()
    assert npc.location == {'region': 'office', 'node': 'desk'}


def test_date_finishes_claw_round_before_meal_and_cannot_play_while_away(world, monkeypatch):
    monkeypatch.setattr(follower_meals, 'choices', lambda *a, **kw: ['home_eat'])
    npc = _follow(world, 'date', ('entertainment_center', 'arcade'))
    world.player.set_money(100)
    cm = world.command_manager
    board = cm.get_claw_board(npc.id)
    prize = board['prizes'][0]
    result = cm.do_cmd('claw_together', {
        'round_id': board['round_id'], 'target_id': npc.id, 'x': prize['x'], 'y': prize['y'],
    })
    assert result and any('暂时离队' in line for line in result)
    assert npc.meal_trip == 'meal' and npc.location == world.player.location
    assert npc.is_dating() and not npc.is_following()
    assert cm.get_claw_board(npc.id) is None
    assert cm.get_claw_board() is not None


def test_shared_work_finishes_before_hungry_secretary_leaves(world):
    npc = _follow(world, 'secretary')
    world.work_manager.works = 600
    result = world.command_manager.do_cmd('work_together', npc.id)
    assert result and any('工作量' in s for s in result)
    assert npc.meal_trip and npc.location == world.player.location
    assert npc.move_steps and world.activity_manager.activities[npc.id].id == 'free'
    assert any('暂时离队' in s for s in result)


def test_laffey_legacy_shift_is_removed_but_night_sleep_still_works(world):
    sg = world.npc_manager.shipgirls['laffey']
    world.time_manager.hour, world.time_manager.minute = 13, 0
    sg.cflag['working'] = True
    sg = _reload(world, sg)
    assert not sg.is_working() and not sg.is_sleeping()
    assert sg.id not in world.activity_manager.scheduled
    world.time_manager.hour = 23
    world.advance_time_with_events(0)
    assert sg.is_sleeping() and world.activity_manager.scheduled[sg.id].kind == 'sleep'


def test_depart_travel_start_eating_and_interrupt_in_one_step(world, monkeypatch):
    """去程之后刚吃七分钟就要上班，只发七分钟效果。"""
    monkeypatch.setattr(follower_meals, 'choices', lambda *args, **kw: ['home_eat'])
    monkeypatch.setattr(Eat, 'duration_minutes', 30)
    sg = _follow(world, 'ordinary')
    world.advance_time_with_events(1)
    eta = _travel(sg)
    sg.schedule['works'] = [{
        'time': {'start': [12, 1 + eta + 7], 'end': [14, 0]},
        'location': {'region': 'shop_street', 'node': 'shop'},
    }]
    world.advance_time_with_events(eta + 15)
    assert sg.is_working() and not sg.meal_trip
    assert sg.get_stamina() == 600 + sg.get_max_stamina() // 10 * 7 // 30
    assert sg.get_energy() == 600 + sg.get_max_energy() // 5 * 7 // 30
    assert not sg.move_steps and not sg.has_follow_assignment()
    assert world.activity_manager.activities[sg.id].id == 'free'


def test_cannot_enter_sleeping_owners_room_even_with_players_access(world, monkeypatch):
    monkeypatch.setattr(Eat, 'duration_minutes', 30)
    npc = _follow(world, 'ordinary', ('canteen', 'hall'))
    nm = world.npc_manager
    owner = nm.shipgirls['javelin']
    owner.schedule['sleep'] = {'start': [12, 0], 'end': [15, 0]}
    owner.home_access_granted = True
    world.advance_time_with_events(1)
    world.player.location = dict(nm.shipgirls_db[owner.id]['location'])
    world.advance_time_with_events(70)
    assert npc.location != owner.location == world.player.location
    assert npc.meal_trip == 'returning' and not npc.is_following()
    npc = _reload(world, npc)
    assert npc.meal_trip == 'returning'
    world.player.location = {'region': 'office', 'node': 'desk'}
    world.advance_time_with_events(30)
    assert npc.is_following() and npc.location == world.player.location


def test_end_follow_while_eating_does_not_force_return(world):
    npc = _follow(world, 'ordinary', ('canteen', 'hall'))
    world.advance_time_with_events(1)
    assert world.command_manager.do_cmd('cancel_follow', npc.id)
    assert not npc.meal_trip and not npc.has_follow_assignment()
    world.player.location = {'region': 'office', 'node': 'desk'}
    world.advance_time_with_events(world.activity_manager.activities[npc.id].duration)
    assert npc.hungry == 0
    assert not npc.is_following() and npc.location['node'] == 'hall'


def test_follower_who_just_ate_prepared_meal_does_not_leave_again(world):
    npc = _follow(world, 'ordinary', ('home', 'kitchen'))
    world.item_manager.items = {'dish_rice_box_0': 2}
    cm = world.command_manager
    dish = next(c for c in cm.get_cmd_options('eat_together', npc.id) if c['key'] == 'dish_rice_box_0')
    assert cm.do_cmd('eat_together', dish['value'])
    assert not npc.meal_trip and npc.is_following() and npc.hungry == 0
    assert not npc.move_steps and not world.item_manager.items


@pytest.mark.parametrize('route', ['home_eat', 'queue_for_food'])
def test_one_long_step_matches_split_travel_meal_and_return(world, monkeypatch, route):
    """同一条路线不能因中途读档或分段而改变活动时长和恢复量。"""
    monkeypatch.setattr(follower_meals, 'choices', lambda *a, **kw: [route])
    monkeypatch.setattr('game_engine.models.activity_route.choices', lambda paths, weights: [paths[0]])
    monkeypatch.setattr(Eat, 'duration_minutes', 30)
    sg = _follow(world, 'ordinary')
    saved = json.dumps(world.save_manager.serialize_world())

    def sample(steps):
        assert world.save_manager.deserialize_world(json.loads(saved)) is None
        for minutes in steps:
            world.advance_time_with_events(minutes)
        npc = world.npc_manager.shipgirls[sg.id]
        active = world.activity_manager.activities[sg.id]
        return (npc.hungry, npc.get_stamina(), npc.get_energy(), npc.meal_trip, npc.is_following(),
                npc.location.copy(), npc.move_steps.copy(), active.id, active.duration)

    assert sample([23]) == sample([1, 3, 7, 5, 7])
    assert sample([75]) == sample([15, 10, 12, 9, 29])


def test_preexisting_role_and_sleep_override_idle_trip(world, monkeypatch):
    """夜间日程取消归队，不能因为原同行身份提前闯入玩家住所。"""
    monkeypatch.setattr(follower_meals, 'choices', lambda *a, **kw: ['home_eat'])
    monkeypatch.setattr(Eat, 'duration_minutes', 30)
    npc = _follow(world, 'ordinary')
    world.advance_time_with_events(1)
    world.advance_time_with_events(_travel(npc) + 30)
    assert npc.meal_trip == 'returning'
    world.player.location = {'region': 'home', 'node': 'bedroom'}
    world.time_manager.hour, world.time_manager.minute = 22, 59
    world.advance_time_with_events(1)
    assert npc.is_sleeping() and not npc.has_follow_assignment()
    assert not npc.meal_trip and not npc.move_steps
    assert npc.location == world.npc_manager.shipgirls_db[npc.id]['location']
    assert not world.npc_manager.can_access_player_home(npc)
