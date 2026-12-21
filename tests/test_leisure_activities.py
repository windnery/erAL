"""锻炼与看海的活动、指令、数值结算及存档回归验证。"""
import json

from game_engine.activities.leisure import SeaWatch, Workout


def _setup(world, region, node):
    npc = world.npc_manager.shipgirls['Z23']
    world.time_manager.hour = 12
    world.time_manager.minute = 0
    npc.schedule['works'] = []
    npc.schedule['activities'] = []
    world.npc_manager.set_loc(npc.id, region, node)
    world.player.location = dict(npc.location)
    for chara in (world.player, npc):
        chara.set_stamina(1000)
        chara.set_energy(1000)
    return npc


def _maxima(chara):
    return chara.get_max_stamina(), chara.get_max_energy()


def _assert_growth(chara, before, together=False):
    stamina, energy = _maxima(chara)
    assert stamina - before[0] in (range(2, 7) if together else range(1, 4))
    assert energy - before[1] in (range(4, 11) if together else range(2, 6))


def test_solo_workout_command(world):
    _setup(world, 'sports_area', 'gym')
    player, cm = world.player, world.command_manager
    player.location = {'region': 'sports_area', 'node': 'entrance'}
    assert 'workout' not in {c['key'] for c in cm.get_act_com()}
    player.location['node'] = 'gym'
    player.set_energy(350)
    assert not cm.do_cmd('workout')
    player.set_energy(1000)
    assert 'workout' in {c['key'] for c in cm.get_act_com()}
    before, start = _maxima(player), world.time_manager.get_total_minutes()
    palam_before = dict(player.palam)
    result = cm.do_cmd('workout')
    assert any('最大体力+' in line for line in result)
    assert any('最大气力+' in line for line in result)
    assert player.get_stamina() == 750 and player.get_energy() == 650
    _assert_growth(player, before)
    assert player.palam != palam_before
    assert world.time_manager.get_total_minutes() - start == 30


def test_join_workout_costs_and_growth(world):
    npc = _setup(world, 'sports_area', 'sports_field')
    player, am, cm = world.player, world.activity_manager, world.command_manager
    activity = Workout('workout', 720)
    am.activities[npc.id] = activity
    am.tick_all(player, 10)
    before = [_maxima(c) for c in (player, npc)]
    palam_before = dict(npc.palam)
    npc_resources = npc.get_stamina(), npc.get_energy()
    assert '跑步' in activity.get_description(npc)
    assert 'workout_together' in {c['key'] for c in cm.get_act_com(npc.id)}
    start = world.time_manager.get_total_minutes()
    result = cm.do_cmd('workout_together', npc.id)
    assert '一起开始' in '\n'.join(result)
    assert len([line for line in result if '最大体力+' in line]) == 2
    assert len([line for line in result if '最大气力+' in line]) == 2
    assert player.get_stamina() == 750 and player.get_energy() == 650
    assert npc.get_stamina() == npc_resources[0] - 250
    assert npc.get_energy() == npc_resources[1] - 350
    for chara, maxima in zip((player, npc), before):
        _assert_growth(chara, maxima, together=True)
    assert world.time_manager.get_total_minutes() - start == 30
    assert am.activities[npc.id].id == 'free'
    assert npc.id not in am.hosted_guests
    assert npc.palam != palam_before


def test_joint_workout_cannot_overlap_schedule(world):
    npc = _setup(world, 'sports_area', 'gym')
    world.activity_manager.activities[npc.id] = Workout('workout', 720)
    npc.schedule['activities'] = [{
        'desc': '固定日程', 'location': dict(npc.location),
        'time': {'start': [12, 15], 'end': [13, 0]},
    }]
    assert 'workout_together' not in {
        c['key'] for c in world.command_manager.get_act_com(npc.id)
    }
    assert not world.command_manager.do_cmd('workout_together', npc.id)


def test_autonomous_workout_save_and_interrupt(world):
    npc = _setup(world, 'sports_area', 'gym')
    am, player = world.activity_manager, world.player
    am.activities[npc.id] = Workout('workout', 720)
    before = _maxima(npc)
    am.tick_all(player, 10)
    assert _maxima(npc) == before
    snapshot = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(snapshot) is None
    npc = world.npc_manager.shipgirls[npc.id]
    messages = am.tick_all(world.player, 20)
    _assert_growth(npc, before)
    assert npc.get_stamina() == 750 and npc.get_energy() == 650
    assert any('最大体力+' in line for line in messages)
    after = _maxima(npc)
    am.activities[npc.id] = Workout('workout', 720)
    am.tick_all(world.player, 10)
    am.reset_activity(npc.id)
    am.tick_all(world.player, 20)
    assert _maxima(npc) == after


def test_sea_watch_commands_restore_energy(world):
    npc = _setup(world, 'seaside', 'beach')
    am, cm, player = world.activity_manager, world.command_manager, world.player
    activity = SeaWatch('sea_watch', 720)
    am.activities[npc.id] = activity
    am.tick_all(player, 10)
    npc_energy = npc.get_energy()
    start = world.time_manager.get_total_minutes()
    assert 'sea_watch_together' in {c['key'] for c in cm.get_act_com(npc.id)}
    result = cm.do_cmd('sea_watch_together', npc.id)
    expected = SeaWatch.progress_delta(player.get_max_energy() // 20, 10, 20, 30)
    assert player.get_energy() == 1000 + expected
    assert npc.get_energy() == npc_energy + SeaWatch.progress_delta(npc.get_max_energy() // 20, 10, 20, 30)
    assert player.get_stamina() == npc.get_stamina() == 1000
    assert world.time_manager.get_total_minutes() - start == 20
    assert any(f'气力+{expected}' in line for line in result)
    player.set_energy(player.get_max_energy())
    assert 'sea_watch' in {c['key'] for c in cm.get_act_com()}
    result = cm.do_cmd('sea_watch')
    assert player.get_energy() == player.get_max_energy()
    assert any(f'气力+{player.get_max_energy() // 20}' in line for line in result)


def test_workout_cancels_if_remaining_cost_unaffordable(world):
    npc = _setup(world, 'sports_area', 'gym')
    am = world.activity_manager
    am.activities[npc.id] = Workout('workout', 720)
    before = _maxima(npc)
    am.tick_all(world.player, 10)
    npc.set_energy(100)
    messages = am.tick_all(world.player, 20)
    assert am.activities[npc.id].id == 'free'
    assert _maxima(npc) == before
    assert any('不足停止了锻炼' in line for line in messages)
