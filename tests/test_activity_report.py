"""隔离模拟、实际抽取概率与定时读档检查。"""
import random

import pytest

from game_engine.managers.NpcManager import NpcManager
from tools.activity_report import Recorder, run_report


def test_report_replays_real_schedule_without_mutating_existing_world(world):
    before = random.getstate()
    roster = world.npc_manager.shipgirls
    result = run_report(step=15, npc=['明石', 'Z23'], seed=42)
    assert NpcManager.shipgirls is roster and before == random.getstate()
    assert result['characters'] == len(roster)
    assert not result['problems']
    assert sum(result['state_minutes'].values()) == result['minutes'] * len(roster)
    assert sum(result['region_minutes'].values()) == result['minutes'] * len(roster)
    assert result['focus']['akashi']['minutes']['working'] == 11 * 60
    draws = [e for e in result['events'] if 'draw' in e]
    assert draws
    for draw in draws:
        assert sum(draw['percent'].values()) == pytest.approx(100, abs=.005)
        assert draw['percent'][draw['draw']] > 0
        if draw['id'] == 'akashi':
            assert not '08:30' <= draw['time'].split()[-1] < '19:30'


def test_noon_save_check_leaves_simulated_trajectory_intact():
    inputs = {'step': 30, 'days': 2, 'seed': 71, 'npc': ['明石', 'Z23', '拉菲']}
    continuous = run_report(**inputs)
    repeated = run_report(**inputs, roundtrip=True)
    assert repeated['checkpoints'] == 2
    assert not repeated['problems']
    assert repeated == {**continuous, 'checkpoints': 2}


def test_verify_report_detects_bad_location_and_unexpected_save_change(world, monkeypatch):
    sg = world.npc_manager.shipgirls['Z23']
    manager = world.activity_manager
    world.time_manager.hour = 12
    manager.add_activity(sg.id, 'swim')
    manager.activate_activity(sg.id)
    recorder = Recorder(world, {sg.id})
    assert recorder.check(sg, manager.activities[sg.id]) == '地点与活动不符'
    world.npc_manager.set_loc(sg.id, 'sports_area', 'swimming_pool')
    assert recorder.check(sg, manager.activities[sg.id]) is None
    original = world.save_manager.deserialize_world

    def altered(snapshot):
        error = original(snapshot)
        manager.activities[sg.id].duration -= 1
        return error

    monkeypatch.setattr(world.save_manager, 'deserialize_world', altered)
    recorder.roundtrip()
    assert any('Z23' in msg and 'duration' in msg for msg in recorder.problems)


def test_report_does_not_simulate_an_unrecognized_character():
    with pytest.raises(ValueError, match='没有找到舰娘'):
        run_report(npc=['unknown'])


def test_secretary_meals_and_shopkeeper_meals_in_report():
    result = run_report(step=10, days=2, seed=42, npc=['明石'], secretary='Z23', roundtrip=True)
    assert not result['problems']
    assert set(result['work_meal_minutes']) == {'akashi', 'shiranui'}
    assert result['focus']['akashi']['minutes']['working'] == 2 * 660
    assert any(event.get('work_meal') for event in result['events'] if event['id'] == 'akashi')
    assert any(event.get('meal_trip') == 'meal' for event in result['events'] if event['id'] == 'Z23')
    assert result['focus']['Z23']['minutes']['following'] > 0
