"""长指令的内部调度、实际分钟及一次性玩家结算。"""
import json

import pytest

from game_engine.activities.daily import Eat
from game_engine.activities.leisure import Workout
from game_engine.models.activity_progress import summarize_progress
from game_engine.models.schedule import current_schedule, first_schedule_offset
from game_engine.utils.text_color import c_resource_delta
from tools.activity_report import run_report


def _day(world, region='office', node='desk'):
    world.menu_active = False
    world.time_manager.hour, world.time_manager.minute = 12, 0
    world.player.location = {'region': region, 'node': node}
    npc = world.npc_manager.shipgirls['Z23']
    world.npc_manager.set_loc(npc.id, region, node)
    npc.cflag['have_encountered'] = True
    npc.set_stamina(1000)
    npc.set_energy(1000)
    return npc


def test_sleep_only_schedule_matches_minute_lookup_near_boundaries(world):
    sg = world.npc_manager.shipgirls['Z23']
    home = world.npc_manager.shipgirls_db[sg.id]['location']
    for begin, finish in (([23, 0], [7, 0]), ([12, 30], [13, 0]), ([0, 0], [0, 0])):
        sg.schedule = {'sleep': {'start': begin, 'end': finish}}
        for hour, minute in (begin, finish, [0, 0]):
            for delta in (-59, -5, -1, 0, 1):
                start = 1440 + hour * 60 + minute + delta
                for minutes in (0, 1, 5, 60):
                    expected = next((i for i in range(minutes + 1)
                                     if current_schedule(sg, home, *divmod((start + i) % 1440, 60))), None)
                    assert first_schedule_offset(sg, home, start, minutes) == expected
    sg.schedule = {}
    assert first_schedule_offset(sg, home, 0, 1440) is None


def test_one_hour_of_work_includes_normal_queue_and_meal_with_one_player_settlement(world, monkeypatch):
    """普通舰娘在一条工作指令内完成排队、同层就坐和整餐。"""
    npc = _day(world)
    am, tm = world.activity_manager, world.time_manager
    world.work_manager.works = 900
    world.player.set_stamina(1000)
    world.player.set_energy(1000)
    world.player.hungry = 20
    npc.hungry = 300
    world.npc_manager.set_loc(npc.id, 'canteen', 'food_window_2')
    monkeypatch.setattr(Eat, 'duration_minutes', 30)
    monkeypatch.setattr(am, 'roll_activity', lambda sg_id: None)
    monkeypatch.setattr('game_engine.managers.NpcManager.randint', lambda *a: 100)
    am.add_activity(npc.id, 'queue_for_food')
    samples = []

    def record(minutes):
        loc = npc.location
        samples.append((minutes, am.activities[npc.id].id, world.map_manager.maps[loc['region']][loc['node']]['floor']))

    tm.step_observer = record
    result = world.command_manager.do_cmd('work')
    assert tm.get_total_minutes() == 13 * 60
    assert sum(step for step, _, _ in samples) == 60
    assert all(0 < step <= tm.NPC_STEP_MINUTES for step, _, _ in samples)
    assert all(floor == 2 for _, _, floor in samples)
    assert sum(step for step, key, _ in samples if key == 'queue_for_food') == 5
    assert sum(step for step, key, _ in samples if key == 'eat') == 30
    assert am.meal_history[npc.id] == 1 and am.activities[npc.id].id == 'free'
    assert 0 <= npc.hungry < 30
    assert npc.get_stamina() == 1000 + npc.get_max_stamina() // 10
    assert npc.get_energy() == 1000 + npc.get_max_energy() // 5
    assert world.player.get_stamina() == 850 and world.player.get_energy() == 800
    assert world.player.hungry == 80
    assert [b['lines'] for b in result.blocks if b['kind'] == 'time'] == [['度过了60分钟']]
    assert len([s for s in result if '工作量' in s]) == 1


def test_report_matches_smaller_commands_and_restores_daily(world):
    """相同随机种子下，60 分钟与等长的小段有相同的全港区活动分布和移动轨迹。"""
    cfg = {'seed': 42, 'npc': ['Z23', '明石', '拉菲'], 'roundtrip': True}
    long = run_report(step=60, **cfg)
    short = run_report(step=5, **cfg)
    assert long == {**short, 'step': 60}
    assert long['checkpoints'] == 1 and not long['problems']
    assert long['max_interval'] == 5


def test_actual_partial_meal_at_maximum_displays_total_once(world, monkeypatch):
    npc = _day(world, 'canteen', 'hall')
    am = world.activity_manager
    monkeypatch.setattr(Eat, 'duration_minutes', 30)
    world.player.hungry, npc.hungry = 220, 300
    npc.set_stamina(npc.get_max_stamina())
    npc.set_energy(npc.get_max_energy())
    am.add_activity(npc.id, 'eat')
    am.activate_activity(npc.id)
    world.advance_time_with_events(7)
    assert am.activities[npc.id].duration == 23
    result = world.command_manager.do_cmd('eat_together', npc.id)
    changes = [s for s in result if s.startswith(npc.name + ' 正在吃饭')]
    assert len(changes) == 1
    for name, total in [('体力', npc.get_max_stamina() // 10), ('气力', npc.get_max_energy() // 5)]:
        assert c_resource_delta(name, total - total * 7 // 30) in changes[0]
    assert [s for s in result if '度过了' in s] == ['度过了23分钟']
    assert len([s for s in result if npc.name in s and '结束了吃饭' in s]) == 1
    assert npc.hungry == 0
    json.dumps(result.to_payload())


def test_workout_costs_growth_and_different_rounds_stay_distinct(world):
    npc = _day(world, 'sports_area', 'gym')
    activity = Workout('workout', world.time_manager.get_total_minutes())
    activity.growth_stamina, activity.growth_energy = 3, 5
    world.activity_manager.activities[npc.id] = activity
    lines = world.advance_time_with_events(30)
    training = [s for s in lines if s.startswith(npc.name + ' 正在锻炼')]
    assert len(training) == 1
    for key, amount in [('体力', -250), ('气力', -350), ('最大体力', 3), ('最大气力', 5)]:
        assert c_resource_delta(key, amount) in training[0]
    assert npc.get_stamina() == 750 and npc.get_energy() == 650
    another = Workout('workout', world.time_manager.get_total_minutes())
    seq = [activity.progress_line(npc, {'气力': -3}).extend({}, '第一段'),
           activity.progress_line(npc, {'气力': -2}).extend({}, '第二段'),
           '本轮结束', another.progress_line(npc, {'气力': -4})]
    merged = summarize_progress(seq)
    assert len(merged) == 3 and merged[1] == '本轮结束'
    assert c_resource_delta('气力', -5) in merged[0] and '第一段 第二段' in merged[0]
    assert c_resource_delta('气力', -4) in merged[2]


@pytest.mark.parametrize('minutes', [1, 7, 13, 30, 60])
def test_odd_length_and_caffeine_keep_original_player_cost(world, minutes):
    npc = _day(world)
    tm = world.time_manager
    tm.hour, tm.minute = 22, 0
    npc.cflag['following'] = True
    for person in (world.player, npc):
        person.set_stamina(1000)
        person.set_energy(1000)
        person.cflag['caffeine'] = True
    steps = []
    tm.step_observer = steps.append
    world.advance_time_with_events(minutes)
    assert tm.get_total_minutes() == 22 * 60 + minutes
    assert sum(steps) == minutes and max(steps) <= tm.NPC_STEP_MINUTES
    assert world.player.get_stamina() == world.player.get_energy() == 1000 - minutes // 2
    if minutes < 60:
        assert npc.get_stamina() == npc.get_energy() == 1000 - minutes // 2


def test_rest_can_end_and_rejoin_free_scheduling_in_same_command(world, monkeypatch):
    npc = _day(world)
    world._start_rest(npc)
    npc.set_stamina(npc.get_max_stamina() - 1)
    npc.set_energy(npc.get_max_energy() - 1)
    decisions = []
    monkeypatch.setattr('game_engine.managers.NpcManager.randint', lambda *a: 100)
    monkeypatch.setattr(world.activity_manager, 'roll_activity',
                        lambda sg_id: decisions.append(sg_id))
    world.advance_time_with_events(15)
    assert not npc.is_resting() and npc.id in decisions
