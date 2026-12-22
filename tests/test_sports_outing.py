# -*- coding: utf-8 -*-
"""运动区外出活动测试：游泳、练习投篮和练习发球。"""
import json

import pytest

from game_engine.activities.outing import OUTINGS


def _reset_resources(world, npc):
    for chara in (world.player, npc):
        chara.set_stamina(500)
        chara.set_energy(500)


def _prepare(world, hour, minute, region, node):
    npc = world.npc_manager.shipgirls['Z23']
    world.time_manager.hour = hour
    world.time_manager.minute = minute
    npc.schedule['works'] = []
    npc.schedule['activities'] = []
    world.npc_manager.set_loc(npc.id, region, node)
    world.player.location = dict(npc.location)
    _reset_resources(world, npc)
    return npc


def _activate(world, npc, key):
    world.activity_manager.will_activities[npc.id] = key
    world.activity_manager.activate_activity(npc.id)


def _trunc_div(n, d):
    return -((-n) // d) if n < 0 else n // d


_CASES = [
    ('swim', 'sports_area', 'swimming_pool', 25, -140, -175),
    ('basketball', 'sports_area', 'basketball_court', 15, -65, -85),
    ('tennis', 'sports_area', 'tennis_court', 20, -95, -125),
]

_sports = pytest.mark.parametrize(
    'key,region,node,duration,stam,energy', _CASES
)


def test_sports_outing_config():
    """三项活动的时长、资源、来源、时段、权重和目标区域符合约定。"""
    expected = {
        'swim': (25, (-140, -175), {'happiness_source': 80, 'achievement_source': 70}),
        'basketball': (15, (-65, -85), {'happiness_source': 45, 'achievement_source': 55}),
        'tennis': (20, (-95, -125), {'happiness_source': 60, 'achievement_source': 65}),
    }
    for key, (duration, resources, source) in expected.items():
        cls = OUTINGS[key]
        assert cls.duration_minutes == duration
        assert cls.resources == resources
        assert cls.source == source
        assert cls.active_hours == (6, 22)
        assert cls.weight == 0.45
        assert cls.target_regions == ('sports_area',)


@_sports
def test_sports_outing_solo_wrong_location(
    world, key, region, node, duration, stam, energy
):
    """错误地点不可执行，且不消耗时间。"""
    _prepare(world, 12, 0, 'library', 'reading_room')
    before = world.time_manager.get_total_minutes()
    assert not world.command_manager.do_cmd(key)
    assert world.time_manager.get_total_minutes() == before


@_sports
def test_sports_outing_solo(
    world, key, region, node, duration, stam, energy
):
    """在正确地点单独执行时按完整时长和资源结算。"""
    _prepare(world, 12, 0, region, node)
    before = world.time_manager.get_total_minutes()
    assert world.command_manager.do_cmd(key)
    assert world.time_manager.get_total_minutes() - before == duration
    assert world.player.get_stamina() == 500 + stam
    assert world.player.get_energy() == 500 + energy


@pytest.mark.parametrize('hour', [5, 22])
def test_sports_outing_out_of_hours(world, hour):
    """6 点前和 22 点起不可执行。"""
    _prepare(world, hour, 0, 'sports_area', 'swimming_pool')
    before = world.time_manager.get_total_minutes()
    assert not world.command_manager.do_cmd('swim')
    assert world.time_manager.get_total_minutes() == before


def test_sports_outing_boundary_hour_allowed(world):
    """6 点可以开始，21 点开始的活动仍可执行。"""
    _prepare(world, 6, 0, 'sports_area', 'swimming_pool')
    assert world.command_manager.do_cmd('swim')
    _prepare(world, 21, 0, 'sports_area', 'swimming_pool')
    assert world.command_manager.do_cmd('swim')


@_sports
@pytest.mark.parametrize('resource', ['stamina', 'energy'])
def test_sports_outing_insufficient_resources(
    world, key, region, node, duration, stam, energy, resource
):
    """任一资源不足时不可执行。"""
    _prepare(world, 12, 0, region, node)
    if resource == 'stamina':
        world.player.set_stamina(-stam - 1)
    else:
        world.player.set_energy(-energy - 1)
    before = world.time_manager.get_total_minutes()
    assert not world.command_manager.do_cmd(key)
    assert world.time_manager.get_total_minutes() == before


@_sports
def test_sports_outing_join_after_seven(
    world, monkeypatch, key, region, node, duration, stam, energy
):
    """舰娘先活动 7 分钟后加入，剩余时间、资源和心情结算准确。"""
    calls = []
    monkeypatch.setattr(
        'game_engine.activities.outing.apply_activity_completion_mood',
        lambda sg: calls.append(getattr(sg, 'id', None)),
    )
    npc = _prepare(world, 12, 0, region, node)
    _activate(world, npc, key)
    world.advance_time_with_events(7)
    assert npc.get_stamina() == 500 + _trunc_div(stam * 7, duration)
    assert npc.get_energy() == 500 + _trunc_div(energy * 7, duration)
    calls.clear()
    remaining = duration - 7
    before = world.time_manager.get_total_minutes()
    assert world.command_manager.do_cmd(key + '_together', npc.id)
    assert world.time_manager.get_total_minutes() - before == remaining
    assert world.player.get_stamina() == 500 + _trunc_div(
        stam * remaining, duration
    )
    assert world.player.get_energy() == 500 + _trunc_div(
        energy * remaining, duration
    )
    assert npc.get_stamina() == 500 + stam
    assert npc.get_energy() == 500 + energy
    assert world.activity_manager.activities[npc.id].id == 'free'
    assert calls.count(npc.id) == 1


@_sports
def test_sports_outing_join_immediately(
    world, monkeypatch, key, region, node, duration, stam, energy
):
    """刚开始的舰娘立即加入时按完整时长结算，心情只结算一次。"""
    calls = []
    monkeypatch.setattr(
        'game_engine.activities.outing.apply_activity_completion_mood',
        lambda sg: calls.append(getattr(sg, 'id', None)),
    )
    npc = _prepare(world, 12, 0, region, node)
    _activate(world, npc, key)
    assert npc.get_stamina() == 500
    assert npc.get_energy() == 500
    before = world.time_manager.get_total_minutes()
    assert world.command_manager.do_cmd(key + '_together', npc.id)
    assert world.time_manager.get_total_minutes() - before == duration
    assert world.player.get_stamina() == 500 + stam
    assert world.player.get_energy() == 500 + energy
    assert npc.get_stamina() == 500 + stam
    assert npc.get_energy() == 500 + energy
    assert world.activity_manager.activities[npc.id].id == 'free'
    assert calls.count(npc.id) == 1


@_sports
def test_sports_outing_join_after_save(
    world, key, region, node, duration, stam, energy
):
    """存读档后加入仍按剩余时间结算。"""
    _prepare(world, 12, 0, region, node)
    npc = world.npc_manager.shipgirls['Z23']
    _activate(world, npc, key)
    world.advance_time_with_events(7)
    snapshot = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(snapshot) is None
    npc = world.npc_manager.shipgirls['Z23']
    assert world.player.location == npc.location == {'region': region, 'node': node}
    assert npc.get_stamina() == 500 + _trunc_div(stam * 7, duration)
    assert npc.get_energy() == 500 + _trunc_div(energy * 7, duration)
    remaining = duration - 7
    before = world.time_manager.get_total_minutes()
    assert world.command_manager.do_cmd(key + '_together', npc.id)
    assert world.time_manager.get_total_minutes() - before == remaining
    assert world.player.get_stamina() == 500 + _trunc_div(
        stam * remaining, duration
    )
    assert world.player.get_energy() == 500 + _trunc_div(
        energy * remaining, duration
    )
    assert npc.get_stamina() == 500 + stam
    assert npc.get_energy() == 500 + energy


@_sports
def test_sports_outing_visibility(
    world, key, region, node, duration, stam, energy
):
    """对应真实场地可见，其他两项运动指令不可见。"""
    _prepare(world, 12, 0, region, node)
    visible_keys = {
        cmd['key'] for cmd in world.command_manager.get_act_com()
    }
    assert key in visible_keys
    for other_key, _, _, _, _, _ in _CASES:
        if other_key != key:
            assert other_key not in visible_keys
    targeted = world.command_manager.get_act_com('Z23')
    entries = [c for c in targeted if c['key'] in (key, key + '_together')]
    assert [(c['key'], c['name']) for c in entries] == [
        (key + '_together', OUTINGS[key].activity_name)
    ]
    assert world.command_manager.do_cmd(entries[0]['key'], 'Z23')
    assert world.player.get_stamina() == 500 + stam
    assert world.npc_manager.shipgirls['Z23'].get_energy() == 500 + energy
