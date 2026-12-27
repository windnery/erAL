"""本机设置在存档之外保存，沿用原事件条件、优先级与冷却。"""
import json
from importlib import import_module
from types import SimpleNamespace

import pytest

from game_engine.commands._context import CommandContext
from game_engine.events._enums import EventTrigger
from game_engine.models.port_calendar import FESTIVALS, port_date
from game_engine.setting import SettingManager


@pytest.fixture
def settings(world, tmp_path):
    world.save_manager.sav_dir = tmp_path
    return SettingManager(world)


def test_settings_defaults_roundtrip_and_save_slots(settings, world, tmp_path):
    data = settings.get_system_settings()
    assert data['values'] == data['defaults']
    assert data['values']['images'] and not data['values']['sound']
    assert data['values']['event_history'] is False
    assert data['values']['nature_tip_chance'] == 25
    assert not (tmp_path / 'settings.json').exists()
    before = world.save_manager.serialize_world()
    updated = dict(data['values'], sound=True, images=False, event_history=True, volume=70, nature_tip_chance=42)
    assert settings.save_system_settings(updated)['success']
    assert world.save_manager.deserialize_world(before) is None
    assert world.event_manager.probability_overrides['nature_tip'] == 0.42
    assert SettingManager(world).get_system_settings()['values'] == updated
    assert settings.save_system_settings(data['defaults'])['success']
    assert world.event_manager.probability_overrides['nature_tip'] == 0.25


@pytest.mark.parametrize('change', [
    {'event_history': 1}, {'events': 0}, {'sound': 'true'}, {'volume': True}, {'volume': -1},
    {'nature_tip_chance': 101}, {'movement_encounter_chance': 0.5}, {'unknown': 1},
])
def test_reject_invalid_settings_without_partial_changes(settings, world, tmp_path, change):
    values = settings.get_system_settings()['values']
    assert settings.save_system_settings(values)['success']
    assert not settings.save_system_settings(dict(values, **change))['success']
    assert not settings.save_system_settings({})['success']
    assert json.loads((tmp_path / 'settings.json').read_text()) == values
    assert world.event_manager.probability_overrides['nature_tip'] == 0.25


def test_partial_corrupt_and_unwritable_settings(settings, world, tmp_path):
    path = tmp_path / 'settings.json'
    path.write_text('{"images":false,"nature_tip_chance":-1}')
    data = settings.get_system_settings()
    assert data['warning'] and data['values'] == dict(data['defaults'], images=False)
    path.write_text('[')
    data = settings.get_system_settings()
    assert data['warning'] and data['defaults'] == data['values']
    world.save_manager.sav_dir = path
    assert not settings.save_system_settings(dict(data['defaults'], events=False))['success']
    assert world.event_manager.probability_overrides['nature_tip'] == 0.25


def test_arrival_event_switches_conditions_and_cooldown(settings, world, monkeypatch):
    world.menu_active = False
    world.time_manager.hour = 10
    world.player.set_energy(400)
    npc = world.npc_manager.shipgirls['javelin']
    world.npc_manager.set_loc(npc.id, 'park', 'lawn')
    npc.schedule['works'] = []
    npc.schedule['activities'] = []
    npc.cflag['have_encountered'] = True
    npc.set_energy(500)
    monkeypatch.setattr(world.activity_manager, 'roll_activity', lambda sid: None)
    monkeypatch.setattr(import_module('game_engine.managers.NpcManager'), 'randint', lambda lo, hi: hi)
    values = settings.get_system_settings()['values']
    values['nature_tip_chance'] = 100

    def arrive(**changes):
        assert settings.save_system_settings(dict(values, **changes))['success']
        world.player.location = {'region': 'park', 'node': 'garden'}
        return '交流观察记录' in ''.join(world.command_manager.do_cmd('move', 'lawn'))

    assert not arrive(events=False)
    assert not arrive(nature_tip=False)
    assert not arrive(nature_tip_chance=0)
    assert not world.event_manager.happened_today('nature_tip')
    assert arrive()
    assert world.event_manager.happened_today('nature_tip')
    assert not arrive()


def test_percentage_boundary_and_date_fallback(settings, world, monkeypatch):
    npc = world.npc_manager.shipgirls['laffey']
    npc.set_talent('no_kiss_exp', 1)
    npc.set_talent('relationship', '2')
    npc.abl['intimacy_abl'] = 10
    npc.favor = 500
    npc.base['emotion'] = 500
    npc.cflag['kissed_date_end'] = False
    values = settings.get_system_settings()['values']
    values['date_end_kiss_chance'] = 40

    def finish(score):
        events = world.event_manager.trigger(
            EventTrigger.DATE_END, CommandContext(world), target=npc, score=score)
        return [event.event_id for event in events]

    assert settings.save_system_settings(dict(values, events=False))['success']
    assert finish(250) == ['date_end_normal']
    assert settings.save_system_settings(values)['success']
    assert finish(100) == ['date_end_normal']
    rolls = iter([0.40, 0.399])
    monkeypatch.setattr(import_module('game_engine.managers.EventManager'), 'random',
                        SimpleNamespace(random=lambda: next(rolls)))
    assert finish(250) == ['date_end_normal']
    assert npc.has_talent('no_kiss_exp')
    assert finish(250) == ['date_end_kiss']
    assert not npc.has_talent('no_kiss_exp')


def test_disabling_encounters_keeps_pending_choice_and_next_move_finishes(settings, world, monkeypatch):
    monkeypatch.setattr(import_module('game_engine.managers.NpcManager'), 'randint', lambda lo, hi: hi)
    monkeypatch.setattr(world.activity_manager, 'roll_activity', lambda sid: None)
    region = 'eagle_union_dorm'
    npc = world.npc_manager.shipgirls['bogue']
    npc.cflag.update(sleeping=False, following=False, unconscious=False)
    npc.schedule.update(works=[], activities=[])
    world.npc_manager.set_loc(npc.id, region, 'destroyer_a_corridor')
    world.player.location = {'region': region, 'node': 'laffey_room'}
    world.command_manager.do_cmd('move', 'oklahoma_room')
    assert world.event_manager.pending_choice.event_id == 'movement_encounter'
    values = settings.get_system_settings()['values']
    assert settings.save_system_settings(dict(values, movement_encounter=False))['success']
    world.event_manager.choose_option('stop')
    assert world.player.location['node'] == 'destroyer_a_corridor'
    world.player.location = {'region': region, 'node': 'laffey_room'}
    world.command_manager.do_cmd('move', 'oklahoma_room')
    assert world.player.location['node'] == 'oklahoma_room'
    assert world.event_manager.pending_choice is None
    assert world.movement_manager.session is None


def test_master_switch_preserves_player_initiated_festival(settings, world):
    values = settings.get_system_settings()['values']
    assert settings.save_system_settings(dict(values, events=False))['success']
    clock = world.time_manager
    clock.day = next(d for d in range(1, 366) if (port_date(d).month, port_date(d).date) in FESTIVALS)
    clock.hour, clock.minute = 10, 0
    world.player.location = {'region': 'park', 'node': 'garden'}
    world.command_manager.do_cmd('festival')
    assert world.event_manager.happened_today('festival_visit')
