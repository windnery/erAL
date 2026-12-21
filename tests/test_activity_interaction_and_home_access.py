"""活动情境指令、进行中恢复与住所门禁的回归验证。"""

import json
from game_engine.utils.text_color import c_resource_delta
import pytest

from game_engine.activities.daily import Eat, Read
from game_engine.managers import ACTIVITY_REGISTRY


def test_meal_progress_save_and_legacy_restore(world):
    nm, am = world.npc_manager, world.activity_manager
    npc = nm.shipgirls['Z23']
    npc.set_stamina(500)
    npc.set_energy(500)
    npc.hungry = 400
    npc.set_mood(0)
    nm.set_loc(npc.id, 'canteen', 'hall')
    world.player.location = dict(npc.location)
    am.add_activity(npc.id, 'eat')
    am.activate_activity(npc.id)
    am.tick_all(world.player, 7)
    snapshot = json.loads(json.dumps(world.save_manager.serialize_world()))
    total = am.activities[npc.id].total_duration
    assert world.save_manager.deserialize_world(snapshot) is None
    npc = nm.shipgirls['Z23']
    meal = am.activities[npc.id]
    assert meal.total_duration == total
    am.tick_all(world.player, meal.duration)
    assert npc.get_stamina() == 500 + npc.get_max_stamina() // 10
    assert npc.get_energy() == 500 + npc.get_max_energy() // 5
    assert npc.hungry == 0

    # 旧版尚未逐段恢复，剩余时间内应发放原本完整的效果。
    legacy = json.loads(json.dumps(snapshot))
    legacy['data']['activities']['Z23'].pop('total_duration')
    legacy['data']['shipgirls']['Z23']['base']['stamina'] = 500
    legacy['data']['shipgirls']['Z23']['base']['energy'] = 500
    assert world.save_manager.deserialize_world(legacy) is None
    npc = nm.shipgirls['Z23']
    am.tick_all(world.player, am.activities[npc.id].duration)
    assert npc.get_stamina() == 500 + npc.get_max_stamina() // 10
    assert npc.get_energy() == 500 + npc.get_max_energy() // 5


def test_situational_commands_follow_selected_activity(world):
    nm, am = world.npc_manager, world.activity_manager
    npc = nm.shipgirls['Z23']
    world.time_manager.hour = 12
    world.time_manager.minute = 0
    npc.schedule['works'] = []
    nm.set_loc(npc.id, 'canteen', 'hall')
    world.player.location = dict(npc.location)
    world.player.set_stamina(500)
    world.player.set_energy(500)
    npc.set_stamina(500)
    npc.set_energy(500)
    npc.hungry = 400
    meal = Eat('eat', 720)
    meal.duration = meal.total_duration = 20
    am.activities[npc.id] = meal
    keys = lambda: {cmd['key'] for cmd in world.command_manager.get_act_com(npc.id)}
    world.player.hungry = 179
    assert 'eat_together' not in keys()
    assert world.command_manager.do_cmd('eat_together', npc.id) == ''
    world.player.hungry = 180
    assert 'eat_together' in keys() and 'read_together' not in keys()
    result = world.command_manager.do_cmd('eat_together', npc.id)
    assert any('一起享用餐点' in line for line in result)
    assert am.activities[npc.id].id == 'free'
    assert npc.get_stamina() == 500 + npc.get_max_stamina() // 10
    assert world.player.get_stamina() == 500 + world.player.get_max_stamina() // 10
    assert world.player.hungry == 0
    assert 'eat' not in keys()
    assert 'eat_together' not in keys()

    nm.set_loc(npc.id, 'library', 'reading_room')
    world.player.location = dict(npc.location)
    am.activities[npc.id] = Read('read', world.time_manager.get_total_minutes())
    before_stamina, before_energy = world.player.get_stamina(), world.player.get_energy()
    world.player.set_energy(39)
    assert 'read_together' not in keys()
    assert world.command_manager.do_cmd('read_together', npc.id) == ''
    world.player.set_energy(before_energy)
    assert 'read_together' in keys() and 'eat_together' not in keys()
    messages = world.command_manager.do_cmd('read_together', npc.id)
    assert not any('体力[[c:#ff0000]]-' in line and world.player.name in line for line in messages)
    assert any(c_resource_delta('气力', -40) in line for line in messages)
    assert world.player.get_stamina() == before_stamina
    assert world.player.get_energy() == before_energy - 40
    assert am.activities[npc.id].id == 'free'
    assert world.player.hungry == 40
    world.player.location = {'region': 'library', 'node': 'study_room'}
    assert world.command_manager.do_cmd('read_together', npc.id) == ''


@pytest.mark.parametrize('activity_id', ['study', 'exercise'])
def test_removed_activity_does_not_resume_after_loading(world, activity_id):
    nm, am, cm = world.npc_manager, world.activity_manager, world.command_manager
    player, npc = world.player, nm.shipgirls['Z23']
    world.time_manager.hour = 12
    npc.schedule['works'] = []
    nm.set_loc(npc.id, 'library', 'reading_room')
    player.location = dict(npc.location)
    snapshot = json.loads(json.dumps(world.save_manager.serialize_world()))
    snapshot['data']['activities'][npc.id].update(
        activity_id=activity_id, duration=20, total_duration=45, will_id=activity_id,
        last_activity=activity_id, move_steps=[{'region': 'library', 'node': 'study_room', 'time': 1}],
    )
    assert world.save_manager.deserialize_world(snapshot) is None
    npc = nm.shipgirls[npc.id]
    assert activity_id not in ACTIVITY_REGISTRY
    assert am.activities[npc.id].id == 'free'
    assert am.will_activities[npc.id] == 'free'
    assert not npc.move_steps
    assert 'study_room' in world.map_manager.maps['library']
    assert f'{activity_id}_together' not in {cmd['key'] for cmd in cm.get_act_com(npc.id)}
    assert not cm.do_cmd(f'{activity_id}_together', npc.id)


def test_commander_home_accepts_only_secretary_and_followers(world):
    nm = world.npc_manager
    visitor = nm.shipgirls['Z23']
    secretary = nm.shipgirls['javelin']
    nm.set_secretary_ship_proc(secretary.id, world.player)
    secretary.cflag['secretary_ship_following'] = False
    for node in world.map_manager.maps['home']:
        assert nm.locked_home_owner(visitor, 'home', node) is world.player
        assert nm.locked_home_owner(secretary, 'home', node) is None
        assert nm.locked_home_owner(world.player, 'home', node) is None
    visitor.cflag['following'] = True
    assert nm.locked_home_owner(visitor, 'home', 'bedroom') is None
    visitor.cflag['following'] = False
    visitor.cflag['dating_following'] = True
    assert nm.locked_home_owner(visitor, 'home', 'kitchen') is None


def test_uninvited_npc_cannot_enter_and_departure_preserves_time(world):
    nm, am = world.npc_manager, world.activity_manager
    npc = nm.shipgirls['Z23']
    npc.schedule['works'] = []
    world.time_manager.hour = 12
    nm.set_loc(npc.id, 'shop_street', 'street')
    npc.move_steps = world.map_manager.find_path('shop_street', 'street', 'home', 'living_room')
    nm.update_positions(sum(step['time'] for step in npc.move_steps), world.map_manager, world.player)
    assert npc.location['region'] != 'home'
    assert not npc.move_steps

    # 旧存档中已在家中或者取消同行的舰娘，需要沿原地图路径离开。
    nm.set_loc(npc.id, 'home', 'bedroom')
    npc.cflag['following'] = False
    am.add_activity(npc.id, 'nap')
    nm.update_positions(0, world.map_manager, world.player)
    assert npc.location['node'] == 'bedroom'
    assert npc.move_steps[-1]['region'] != 'home'
    assert am.will_activities[npc.id] == 'free'
    nm.update_positions(1, world.map_manager, world.player)
    assert npc.location == {'region': 'home', 'node': 'living_room'}
    snapshot = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(snapshot) is None
    npc = nm.shipgirls[npc.id]
    nm.update_positions(sum(step['time'] for step in npc.move_steps), world.map_manager, world.player)
    assert npc.location == nm.shipgirls_db[npc.id]['location']


def test_home_access_unlocks_once_and_survives_save(world):
    nm = world.npc_manager
    owner = nm.shipgirls['Z23']
    visitor = nm.shipgirls['laffey']
    home = nm.shipgirls_db[owner.id]['location']
    region, node = home['region'], home['node']
    nm.set_loc(owner.id, region, node)
    nm.set_loc(visitor.id, region, 'corridor')
    owner.cflag['sleeping'] = True
    owner.cflag['have_encountered'] = True
    world.player.location = {'region': region, 'node': 'corridor'}
    assert nm.locked_home_owner(world.player, region, node) is owner
    assert nm.locked_home_owner(visitor, region, node) is owner
    assert nm.locked_home_owner(owner, region, node) is None
    assert any('锁门' in option['name'] for option in world.command_manager.get_cmd_options('move')
               if option['key'] == node)
    assert '房门已经锁上' in world.movement_manager.start_move(region, node)[0]
    assert world.player.location['node'] == 'corridor'
    assert not world.juus_manager.navigate_to_contact(owner.id)['success']

    owner.set_talent('lover', '1')
    assert nm.locked_home_owner(world.player, region, node) is owner
    message = f'作为{owner.name}的恋人，现在可以自由进入她的家了！'
    assert message in world.settle_day(sleep=True)
    assert owner.home_access_granted
    assert message not in world.settle_day(sleep=True)
    payload = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(payload) is None
    owner, visitor = nm.shipgirls['Z23'], nm.shipgirls['laffey']
    nm.set_loc(owner.id, region, node)
    nm.set_loc(visitor.id, region, 'corridor')
    owner.cflag['sleeping'] = True
    world.player.location = {'region': region, 'node': 'corridor'}
    assert nm.locked_home_owner(world.player, region, node) is None
    assert nm.locked_home_owner(visitor, region, node) is owner
    assert world.movement_manager.start_move(region, node)
    assert world.player.location == home


def test_npc_cannot_enter_sleeping_home_even_after_player_unlock(world, monkeypatch):
    nm = world.npc_manager
    owner, visitor = nm.shipgirls['Z23'], nm.shipgirls['laffey']
    # 将访客排在房主前面，验证同轮尚未执行的睡眠日程也会阻止进入。
    monkeypatch.setattr(nm, 'shipgirls', {visitor.id: visitor, owner.id: owner})
    home = nm.shipgirls_db[owner.id]['location']
    region, node = home['region'], home['node']
    owner.schedule['sleep'] = {'start': [22, 0], 'end': [7, 0]}
    visitor.schedule['sleep'] = {'start': [2, 0], 'end': [9, 0]}
    visitor.schedule['works'] = []
    world.time_manager.hour = 23
    world.player.location = dict(home)
    owner.home_access_granted = True
    nm.set_loc(owner.id, region, 'corridor')
    nm.set_loc(visitor.id, region, 'corridor')
    visitor.move_steps = [{'region': region, 'node': node, 'time': 1}]
    nm.update_positions(1, world.map_manager, world.player)
    assert owner.location == home and owner.is_sleeping()
    assert visitor.location != home
    assert not visitor.move_steps

    visitor.cflag['following'] = True
    nm.update_positions(0, world.map_manager, world.player)
    assert visitor.location != home
