"""事件条件、节日进度、关系纪念和睡眠边界均通过实际游戏接口验证。"""
import json
import random
from importlib import import_module

import pytest

from game_engine.commands._context import CommandContext
from game_engine.events._base import BaseEvent, ChoiceOption, EVENT_REGISTRY
from game_engine.events._enums import EventTrigger
from game_engine.events.port import NatureTip
from game_engine.models.port_calendar import EXHIBITS, FESTIVALS, port_date
from game_engine.models.social_scene import privacy_hint, witnesses


def at(world, region, node, *ids):
    world.player.location = {'region': region, 'node': node}
    npcs = []
    for sid in ids:
        npc = world.npc_manager.shipgirls[sid]
        world.npc_manager.set_loc(sid, region, node)
        npc.schedule['works'] = []
        npc.schedule['activities'] = []
        npc.cflag['have_encountered'] = True
        npc.set_energy(500)
        npcs.append(npc)
    return npcs


@pytest.fixture
def quiet(world, monkeypatch):
    world.time_manager.hour = 10
    world.player.set_energy(400)
    monkeypatch.setattr(world.activity_manager, 'roll_activity', lambda sid: None)
    monkeypatch.setattr(import_module('game_engine.managers.NpcManager'), 'randint', lambda lo, hi: hi)
    return world


@pytest.mark.parametrize('date,name', FESTIVALS.items())
def test_festival_calendar_free_two_stages_and_next_year(quiet, date, name):
    world = quiet
    cm, tm, em, sm = world.command_manager, world.time_manager, world.event_manager, world.save_manager
    tm.day = next(d for d in range(1, 366) if (port_date(d).month, port_date(d).date) == date)
    exhibit, lantern = EXHIBITS[name]
    schedule = ''.join(tm.get_calendar(tm.day)['schedule'])
    assert exhibit in schedule and lantern in schedule
    money = world.player.money
    at(world, 'park', 'pavilion')
    tm.hour = 17
    assert not cm.do_cmd('festival')
    at(world, 'park', 'garden')
    tm.hour, tm.minute = 16, 51
    assert not cm.do_cmd('festival')
    tm.minute = 50
    assert 'festival' in {c['key'] for c in world.get_state()['act_com']}
    assert exhibit in ''.join(cm.do_cmd('festival'))
    assert (tm.hour, tm.minute) == (17, 0) and world.player.get_energy() == 410
    assert em.happened_today('festival_visit') and not cm.do_cmd('festival')
    saved = json.loads(json.dumps(sm.serialize_world()))
    assert sm.deserialize_world(saved) is None
    at(world, 'park', 'pavilion')
    tm.hour, tm.minute = 20, 46
    assert not cm.do_cmd('festival')
    tm.minute = 45
    assert lantern in ''.join(cm.do_cmd('festival'))
    assert em.happened_today('festival_lights') and world.player.money == money
    assert (tm.hour, tm.minute) == (21, 0) and world.player.get_energy() == 425
    tm.hour = 19
    assert not cm.do_cmd('festival')
    tm.day += 365
    assert not cm.do_cmd('festival')
    tm.hour = 10
    at(world, 'park', 'garden')
    assert cm.do_cmd('festival')
    tm.day += 1
    assert not cm.do_cmd('festival')


def test_event_conditions_overnight_and_chain_use_same_target_only(quiet, monkeypatch):
    world = quiet
    a, b = at(world, 'park', 'pavilion', 'javelin', 'Z23')
    em, tm = world.event_manager, world.time_manager

    class First(BaseEvent):
        event_id = 'test_first'
        priority = 100
        exclusive = False
        daily = True
        locations = (('park', 'pavilion'),)
        time_window = (22 * 60, 2 * 60)
        min_present = 2
        present_ids = ('javelin',)

        def can_trigger(self, world, ctx, **kwargs):
            return True

        def execute(self, world, ctx, **kwargs):
            return True

    class Second(First):
        event_id = 'test_second'
        priority = 20
        requires_today = ('test_first',)

    monkeypatch.setitem(EVENT_REGISTRY, EventTrigger.TURN_END, [Second, First])
    assert not em.matches(First(), a)
    tm.hour = 22
    assert em.matches(First(), a)
    b.cflag['unconscious'] = True
    assert not em.matches(First(), a)
    b.cflag['unconscious'] = False
    world.npc_manager.set_loc(a.id, 'park', 'lawn')
    assert not em.matches(First(), a)
    world.npc_manager.set_loc(a.id, 'park', 'pavilion')
    ctx = CommandContext(world)
    state = random.getstate()
    assert not em.matches(Second(), a)
    assert [e.event_id for e in em.trigger(EventTrigger.TURN_END, ctx, a)] == ['test_first', 'test_second']
    assert random.getstate() == state
    assert not em.matches(Second(), b) and not em.matches(First(), a)
    tm.day, tm.hour = 2, 1
    assert em.matches(First(), a) and not em.matches(Second(), a)
    tm.hour = 2
    assert not em.matches(First(), a)


def test_old_event_history_and_bad_options_keep_existing_choice(quiet):
    em = quiet.event_manager
    em.record_event('festival_visit')
    em.load_state({'history': ['old_once:Z23']})
    assert em.has_triggered('old_once', 'Z23') and not em.last_days
    em.load_state({'history': ['old_once:Z23', None], 'last_days': {'unknown': 1, 'old_once:Z23': 999}})
    assert not em.last_days
    em.set_pending_choice('movement_encounter', '是否停下', [ChoiceOption('stop', '停下')])
    assert not em.choose_option('invalid')
    assert em.pending_choice and em.pending_choice.event_id == 'movement_encounter'


def test_existing_dialogue_conditions_can_filter_event_without_loading_scenes(quiet):
    npc = quiet.npc_manager.shipgirls['javelin']
    npc.set_talent('relationship', '2')
    event = BaseEvent()
    event.target_when = {'relationship': {'min': 2}, 'outcome': 'success', 'flags': {'not': ['sleeping']}}
    assert not quiet.event_manager.matches(event)
    assert quiet.event_manager.matches(event, npc, outcome='success')
    assert not quiet.event_manager.matches(event, npc, outcome='fail')
    npc.cflag['sleeping'] = True
    assert not quiet.event_manager.matches(event, npc, outcome='success')
    event.target_when = {'unsupported': True}
    assert not quiet.event_manager.matches(event, npc)


def test_photos_are_once_per_actual_stage_even_after_reload(quiet):
    world = quiet
    cm, tm, sm = world.command_manager, world.time_manager, world.save_manager
    (npc,) = at(world, 'park', 'pavilion', 'javelin')
    assert not cm.do_cmd('commemorate', npc.id)
    npc.set_talent('relationship', '1')
    npc.schedule['activities'] = [{'desc': '固定安排', 'location': dict(npc.location),
                                   'time': {'start': [10, 2], 'end': [11, 0]}}]
    assert not cm.do_cmd('commemorate', npc.id)
    npc.schedule['activities'] = []
    assert '周围没有其他人' in ''.join(cm.do_cmd('commemorate', npc.id))
    assert tm.minute == 5 and npc.get_energy() == 495 and world.player.get_energy() == 395
    assert not cm.do_cmd('commemorate', npc.id)
    assert sm.deserialize_world(json.loads(json.dumps(sm.serialize_world()))) is None
    assert not cm.do_cmd('commemorate', npc.id)
    npc = world.npc_manager.shipgirls[npc.id]
    npc.set_talent('relationship', '3')
    at(world, 'park', 'pavilion', 'Z23')
    assert '避开了旁人' in ''.join(cm.do_cmd('commemorate', npc.id))
    assert tm.minute == 10 and world.event_manager.has_triggered('photo_love', npc.id)
    assert not world.event_manager.has_triggered('photo_fond', npc.id)
    assert not cm.do_cmd('commemorate', npc.id)


def test_arrival_event_includes_actual_reading_and_no_repetition(quiet):
    world = quiet
    (npc,) = at(world, 'library', 'reading_room', 'langley')
    am = world.activity_manager
    am.add_activity(npc.id, 'read')
    am.activate_activity(npc.id)
    at(world, 'library', 'study_room')
    messages = world.command_manager.do_cmd('move', 'reading_room')
    assert f'兰利正在阅览室读书，还剩{am.activities[npc.id].duration}分钟' in ''.join(messages)
    assert world.event_manager.happened_today('langley_reading')
    assert 'read_together' in {row['key'] for row in world.get_state(npc.id)['act_com']}
    at(world, 'library', 'study_room')
    assert '兰利正在阅览室读书' not in ''.join(world.command_manager.do_cmd('move', 'reading_room'))


def test_nature_tip_needs_actual_witness_and_chance_roll_only_on_arrival(quiet, monkeypatch):
    world = quiet
    (npc,) = at(world, 'park', 'lawn', 'javelin')
    npc.cflag['unconscious'] = True
    assert not world.event_manager.matches(NatureTip())
    npc.cflag['unconscious'] = False
    monkeypatch.setattr(NatureTip, 'probability', 0)
    at(world, 'park', 'garden')
    assert '交流观察记录' not in ''.join(world.command_manager.do_cmd('move', 'lawn'))
    monkeypatch.setattr(NatureTip, 'probability', 1)
    at(world, 'park', 'garden')
    assert '交流观察记录' in ''.join(world.command_manager.do_cmd('move', 'lawn'))
    assert world.event_manager.happened_today('nature_tip')


@pytest.mark.parametrize('activity', ['nap', 'home_bath', 'public_bath', 'sports_shower'])
def test_private_activities_exclude_talk_romance_encounters_and_observation(quiet, activity):
    world = quiet
    nm, am, cm = world.npc_manager, world.activity_manager, world.command_manager
    region, node = {
        'nap': ('sports_area', 'rest_area'),
        'home_bath': tuple(nm.shipgirls_db['javelin']['location'].values()),
        'public_bath': ('public_bath', 'bath_pool'),
        'sports_shower': ('sports_area', 'shower_room'),
    }[activity]
    npc, watcher = at(world, region, node, 'javelin', 'laffey')
    npc.set_talent('relationship', '3')
    assert '有旁人' in privacy_hint(world, watcher)
    am.add_activity(npc.id, activity)
    am.activate_activity(npc.id)
    assert am.activities[npc.id].id == activity
    assert not witnesses(world, watcher)
    assert not world.movement_manager._is_available_for_encounter(npc)
    commands = {c['key'] for c in cm.get_act_com(npc.id) if c['needs_target']}
    assert commands == {'show_chara_info'}
    before = world.time_manager.get_total_minutes()
    for key in ('talk', 'rub_the_head', 'poke_the_cheek', 'hug', 'invite_follow', 'commemorate'):
        assert not cm.do_cmd(key, npc.id)
    assert world.time_manager.get_total_minutes() == before


def test_sleeping_owner_does_not_greet_or_enter_contacts_until_awake(quiet):
    world = quiet
    nm, tm = world.npc_manager, world.time_manager
    home = nm.shipgirls_db['Z23']['location']
    (owner,) = at(world, home['region'], home['node'], 'Z23')
    owner.schedule['sleep'] = {'start': [22, 0], 'end': [7, 0]}
    owner.home_access_granted = True
    owner.cflag['have_encountered'] = False
    owner.set_talent('relationship', '3')
    tm.hour = 23
    messages = world.advance_time_with_events(0, player_move=True)
    assert owner.is_sleeping() and not owner.cflag['have_encountered']
    assert '遇到' not in ''.join(messages)
    assert not world.command_manager.do_cmd('rub_the_head', owner.id)
    tm.day, tm.hour = 2, 7
    messages = world.advance_time_with_events(0, player_move=True)
    assert not owner.is_sleeping() and owner.cflag['have_encountered']
    assert f'第一次遇到{owner.name}' in ''.join(messages)
    assert '私人住所' in privacy_hint(world, owner)


@pytest.mark.parametrize('arriving', [False, True])
def test_bystander_reaction_uses_original_room_before_people_move(quiet, arriving):
    world = quiet
    target, observer = at(world, 'park', 'pavilion', 'javelin', 'laffey')
    target.set_talent('relationship', '3')
    if arriving:
        world.npc_manager.set_loc(observer.id, 'park', 'lawn')
    destination = 'pavilion' if arriving else 'lawn'
    observer.move_steps = world.map_manager.find_path('park', observer.location['node'], 'park', destination)
    messages = world.command_manager.do_cmd('hug', target.id)
    assert observer.location['node'] == destination
    assert ('有旁人在场' in ''.join(messages)) is not arriving
    assert world.npc_manager.with_mob('park', 'pavilion') is arriving
