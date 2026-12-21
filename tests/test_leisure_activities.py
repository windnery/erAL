"""锻炼与看海的活动、指令、数值结算及存档回归验证。"""
import json

from game_engine.utils.text_color import c_resource_delta
import pytest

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
    assert any('最大体力[[c:#50c878]]+' in line for line in result)
    assert any('最大气力[[c:#50c878]]+' in line for line in result)
    assert player.get_stamina() == 750 and player.get_energy() == 650
    _assert_growth(player, before)
    assert player.palam != palam_before
    assert world.time_manager.get_total_minutes() - start == 30


@pytest.mark.parametrize('elapsed', [0, 10, 29])
def test_join_workout_costs_and_growth(world, elapsed):
    npc = _setup(world, 'sports_area', 'sports_field')
    player, am, cm = world.player, world.activity_manager, world.command_manager
    activity = Workout('workout', 720)
    am.activities[npc.id] = activity
    am.tick_all(player, elapsed)
    before = [_maxima(c) for c in (player, npc)]
    palam_before = dict(npc.palam)
    remaining = 30 - elapsed
    assert '跑步' in activity.get_description(npc)
    assert 'workout_together' in {c['key'] for c in cm.get_act_com(npc.id)}
    start = world.time_manager.get_total_minutes()
    result = cm.do_cmd('workout_together', npc.id)
    assert result
    assert player.get_stamina() == 1000 - (250 * remaining + 29) // 30
    assert player.get_energy() == 1000 - (350 * remaining + 29) // 30
    assert npc.get_stamina() == 750 and npc.get_energy() == 650
    for chara, maxima in zip((player, npc), before):
        stamina, energy = _maxima(chara)
        assert 2 * remaining // 30 <= stamina - maxima[0] <= 6 * remaining // 30
        assert 4 * remaining // 30 <= energy - maxima[1] <= 10 * remaining // 30
    assert world.time_manager.get_total_minutes() - start == remaining
    assert am.activities[npc.id].id == 'free'
    assert npc.id not in am.hosted_guests
    assert npc.palam != palam_before
    after = _maxima(npc)
    am.tick_all(player, 30)
    assert _maxima(npc) == after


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
    activity = Workout('workout', 720)
    activity.growth_stamina = 3
    activity.growth_energy = 5
    am.activities[npc.id] = activity
    before = _maxima(npc)
    am.tick_all(player, 10)
    partial = _maxima(npc)
    assert partial == (before[0] + 1, before[1] + 1)
    snapshot = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(snapshot) is None
    npc = world.npc_manager.shipgirls[npc.id]
    assert _maxima(npc) == partial
    restored = am.activities[npc.id]
    assert restored.growth_state() == {"stamina": 3, "energy": 5, "elapsed": 10}
    am.tick_all(world.player, 20)
    assert _maxima(npc) == (before[0] + 3, before[1] + 5)
    assert npc.get_stamina() == 750 and npc.get_energy() == 650
    am.activities[npc.id] = Workout('workout', 720)
    am.tick_all(world.player, 10)
    after = _maxima(npc)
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
    expected = SeaWatch.progress_delta(player.get_max_energy() // 20, 0, 20, 30)
    assert player.get_energy() == 1000 + expected
    assert npc.get_energy() == npc_energy + SeaWatch.progress_delta(npc.get_max_energy() // 20, 10, 20, 30)
    assert player.get_stamina() == npc.get_stamina() == 1000
    assert world.time_manager.get_total_minutes() - start == 20
    assert any(c_resource_delta('气力', expected) in line for line in result)
    player.set_energy(player.get_max_energy())
    assert 'sea_watch' in {c['key'] for c in cm.get_act_com()}
    result = cm.do_cmd('sea_watch')
    assert player.get_energy() == player.get_max_energy()
    assert any(c_resource_delta('气力', player.get_max_energy() // 20) in line for line in result)


def test_workout_cancels_if_remaining_cost_unaffordable(world):
    npc = _setup(world, 'sports_area', 'gym')
    am = world.activity_manager
    am.activities[npc.id] = Workout('workout', 720)
    am.tick_all(world.player, 10)
    before = _maxima(npc)
    npc.set_energy(100)
    messages = am.tick_all(world.player, 20)
    assert am.activities[npc.id].id == 'free'
    assert _maxima(npc) == before
    assert any('不足停止了锻炼' in line for line in messages)


@pytest.mark.parametrize('command,region,node,activity_id', [
    ('workout_together', 'sports_area', 'gym', 'workout'),
    ('sea_watch_together', 'seaside', 'beach', 'sea_watch'),
    ('eat_together', 'canteen', 'hall', 'eat'),
    ('read_together', 'library', 'reading_room', 'read'),
    ('relax_together', 'library', 'reading_room', 'relax'),
])
@pytest.mark.parametrize('roll,expected', [(0.1, 1), (0.5, 0), (0.95, -1)])
def test_shared_activity_mood_once(world, monkeypatch, command, region, node, activity_id, roll, expected):
    from game_engine.data_pipeline.mood import mood_calc
    from game_engine.managers import ACTIVITY_REGISTRY
    from game_engine.models.shipgirl import ShipGirl
    from game_engine.commands import _common

    npc = _setup(world, region, node)
    npc.set_mood(0)
    world.player.hungry = 300
    activity = ACTIVITY_REGISTRY[activity_id](activity_id, 720)
    if activity_id != 'workout':
        activity.duration = 15
    world.activity_manager.activities[npc.id] = activity
    monkeypatch.setattr(mood_calc, 'random', lambda: roll)
    monkeypatch.setattr(ShipGirl, 'mood_natural_change', lambda self, minutes: None)
    calls = []
    monkeypatch.setattr(_common, 'mood_proc', lambda source, target: calls.append(target.id))
    assert world.command_manager.do_cmd(command, npc.id)
    assert npc.id not in calls
    assert npc.get_mood() == expected


def test_partial_workout_accepts_only_required_resources(world):
    npc = _setup(world, 'sports_area', 'gym')
    player, am, cm = world.player, world.activity_manager, world.command_manager
    activity = Workout('workout', 720)
    am.activities[npc.id] = activity
    am.tick_all(player, 20)
    player.set_stamina(184)
    player.set_energy(118)
    npc.set_stamina(184)
    npc.set_energy(118)
    keys = {c['key'] for c in cm.get_act_com(npc.id)}
    assert 'workout' not in keys and 'workout_together' in keys
    assert cm.do_cmd('workout_together', npc.id)
    assert player.get_stamina() == npc.get_stamina() == 100
    assert player.get_energy() == npc.get_energy() == 1


def test_legacy_workout_growth_is_recovered_once(world):
    npc = _setup(world, 'sports_area', 'gym')
    am, player = world.activity_manager, world.player
    activity = Workout('workout', 720)
    am.activities[npc.id] = activity
    before = _maxima(npc)
    am.tick_all(player, 10)
    snapshot = json.loads(json.dumps(world.save_manager.serialize_world()))
    snapshot['data']['activities'][npc.id].pop('workout_growth')
    # 旧版锻炼还未结算任何最大值成长。
    snapshot['data']['shipgirls'][npc.id]['base']['max_stamina'] = before[0]
    snapshot['data']['shipgirls'][npc.id]['base']['max_energy'] = before[1]
    assert world.save_manager.deserialize_world(snapshot) is None
    npc = world.npc_manager.shipgirls[npc.id]
    restored = am.activities[npc.id]
    rolled = (restored.growth_stamina, restored.growth_energy)
    am.tick_all(world.player, 20)
    assert _maxima(npc) == (before[0] + rolled[0], before[1] + rolled[1])
    am.tick_all(world.player, 30)
    assert _maxima(npc) == (before[0] + rolled[0], before[1] + rolled[1])


def test_relaxation_only_rolls_mood_once_at_completion(world, monkeypatch):
    from game_engine.activities.relax import Relax
    from game_engine.data_pipeline.mood import mood_calc
    from game_engine.models.shipgirl import ShipGirl

    npc = _setup(world, 'library', 'reading_room')
    npc.set_mood(0)
    activity = Relax('relax', 720)
    activity.duration = activity.total_duration = 60
    world.activity_manager.activities[npc.id] = activity
    monkeypatch.setattr(mood_calc, 'random', lambda: 0.1)
    monkeypatch.setattr(ShipGirl, 'mood_natural_change', lambda self, minutes: None)
    world.advance_time_with_events(7)
    assert npc.get_mood() == 0
    assert world.command_manager.do_cmd('relax_together', npc.id)
    assert npc.get_mood() == 1
    assert world.activity_manager.activities[npc.id].id == 'free'
