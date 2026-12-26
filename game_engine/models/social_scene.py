"""普通互动、初遇和事件共用的在场与独处判定。"""
from contextlib import contextmanager
from contextvars import ContextVar


PRIVATE_ACTIVITIES = frozenset({'nap', 'public_bath', 'home_bath', 'sports_shower'})
_current_observers = ContextVar('current_observers', default=None)


def conscious(npc):
    return not npc.is_sleeping() and not npc.cflag.get('unconscious')


def may_interact(world, npc):
    """休养仍允许原有的照料规则。睡眠、失去意识和独处活动不触发主动互动。"""
    activity = world.activity_manager.activities.get(npc.id)
    return conscious(npc) and (activity is None or activity.id not in PRIVATE_ACTIVITIES)


def present(world):
    """只统计当前房间内能感知互动的人，不把下一站或同一区域的角色算在内。"""
    location = world.player.location
    return [npc for npc in world.npc_manager.get_npcs_at(location['region'], location['node'])
            if may_interact(world, npc)]


def witnesses(world, target):
    return [npc for npc in present(world) if npc.id != target.id]


def privacy_hint(world, target):
    if not may_interact(world, target):
        return ''
    if witnesses(world, target):
        return '有旁人在场。'
    room = target.location
    if room['region'] == 'home' or (room['region'], room['node']) in world.npc_manager.home_owners:
        return '私人住所，当前无人旁观。'
    return '公共场所，当前无人旁观。'


@contextmanager
def interaction_scene(world, target):
    """记录动作发生时的旁人。部分互动在推进时间后才结算，不能误用后来抵达的人的位置。"""
    if target is None or target.location != world.player.location:
        yield
        return
    room = (target.location['region'], target.location['node'])
    token = _current_observers.set((room, bool(witnesses(world, target))))
    try:
        yield
    finally:
        _current_observers.reset(token)


def observers_at_start(region, node):
    snapshot = _current_observers.get()
    if snapshot and snapshot[0] == (region, node):
        return snapshot[1]
    return None
