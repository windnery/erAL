"""开局、图鉴、建造、建筑和存档共用同一份本局名单，测试全程使用临时存档。"""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from importlib import import_module

import pytest

from api import Api
from game_engine.events.port import LangleyReading
from game_engine.managers.NpcManager import NpcManager
from game_engine.setting import SettingManager
from world import World


@pytest.fixture
def world(tmp_path):
    game = World()
    game.save_manager.sav_dir = tmp_path
    return game


def start(world, *ids, faction='铁血', mode='new'):
    return SettingManager(world).apply_initial_settings(
        '测试指挥官', 2150, 2200, {'mode': mode, 'faction': faction, 'ship_ids': list(ids)}
    )


def test_registration_validation_and_boundaries(world):
    original = world.player
    assert not start(world, 'Z23', 'Z23')['success']
    assert not start(world, 'laffey')['success']
    assert not start(world, 'research_001', mode='veteran')['success']
    assert not start(world, 'unknown')['success']
    assert not start(world, 'enterprise', 'hood', mode='veteran')['success']
    assert not start(world, faction='不存在')['success']
    choices = [s['id'] for s in world.port_manager.starting_ships()
               if s['faction'] == '白鹰' and s['rarity'] != 'SSR']
    assert not start(world, *choices[:7], faction='白鹰')['success']
    assert not start(world, *choices[:19], mode='veteran')['success']
    assert world.player is original and len(world.npc_manager.shipgirls) == 114
    assert start(world, *choices[:6], faction='白鹰')['success']
    assert len(world.npc_manager.shipgirls) == 6
    assert world.player.money == 1500 and world.port_manager.cubes == 2
    assert world.port_manager.tickets == 0
    assert world.player.get_stamina() == 2150 and world.player.get_energy() == 2200
    assert start(world, *choices[:18], mode='veteran')['success']
    assert len(world.npc_manager.shipgirls) == 18
    assert all(world.port_manager.is_open(f) for f in world.port_manager.buildings)
    assert world.port_manager.tickets == 0
    assert all('common_hall' not in rooms for rooms in world.map_manager.maps.values())
    assert not any('半小时一场' in s for s in world.time_manager.get_calendar(1)['schedule'])


def test_zero_roster_supply_and_ticket_remainder(world):
    assert start(world, faction='北方联合')['success']
    port = world.port_manager
    assert not world.npc_manager.shipgirls and not world.activity_manager.activities
    assert world.command_manager.get_cmd_options('set_secretary_ship') == []
    assert not port.claim_supply()['success']
    assert not LangleyReading().can_trigger(world, None)
    world.player.location = {'region': 'shop_street', 'node': 'shop'}
    assert 'self_service_shop' in {c['key'] for c in world.get_state()['act_com']}
    catalog = world.item_manager.get_shop_items()
    assert any(i.get('kitchen_supply') for i in catalog.values())
    assert not any(i.get('research_only') for i in catalog.values())
    world.advance_time_with_events(60)
    world.settle_day(sleep=True)
    assert world.time_manager.day == 2 and port.claim_supply()['success']
    assert not port.claim_supply()['success'] and port.cubes == 4
    world.save_manager.save_game(1)
    assert port.construct('ticket')['ship_id'] == 'avrora'
    assert port.tickets == 19 and port.cubes == 4
    assert not port.construct('ticket')['success']
    assert not port.construct('light')['success']
    assert port.tickets == 19 and world.codex_manager.points == 1
    assert set(world.activity_manager.activities) == set(world.npc_manager.shipgirls) == {'avrora'}
    assert world.save_manager.load_game(1) is None
    assert not world.npc_manager.shipgirls and port.tickets == 20 and not port.claim_supply()['success']
    assert port.construct('ticket')['success'] and world.codex_manager.points == 1


def test_queued_ship_shared_pools_and_cross_slot(world):
    legacy = deepcopy(world.save_manager.serialize_world())
    legacy['data'].pop('port')
    legacy['data'].pop('research')
    assert start(world, 'Z23')['success']
    port = world.port_manager
    assert not port.construct('ticket')['success']
    assert not port.construct('bad')['success']
    assert len(world.command_manager.get_cmd_options('set_secretary_ship')) == 1
    pools = {p['id']: p for p in port.get_state()['pools']}
    assert pools['heavy']['count'] == pools['special']['count'] == 1
    assert pools['heavy']['odds']['SSR'] == 100
    order = port.construct('heavy')['order_id']
    assert world.player.money == port.cubes == 0
    assert not port.construct('special')['success']
    assert not port.construct('light')['success']
    assert not port.claim(order)['success']
    world.time_manager.advance_time(119)
    world.save_manager.save_game(2)
    assert world.save_manager.deserialize_world(legacy) is None
    assert len(world.npc_manager.shipgirls) == 114 and not port.orders
    assert 'royal_dorm' in world.map_manager.regions
    assert world.save_manager.load_game(2) is None
    assert set(world.npc_manager.shipgirls) == {'Z23'}
    assert set(world.activity_manager.activities) == {'Z23'}
    assert 'royal_dorm' not in world.map_manager.regions
    assert port.get_state()['orders'][0]['remaining'] == 1
    world.time_manager.advance_time(1)
    assert port.claim(order)['ship_id'] == 'prinz_eugen'
    assert not port.claim(order)['success']
    assert world.npc_manager.get_npc_by_id('prinz_eugen').combat_level == 1
    assert set(world.npc_manager.shipgirls) == set(world.activity_manager.will_activities)
    assert world.save_manager.deserialize_world(legacy) is None
    assert len(world.activity_manager.activities) == len(world.npc_manager.shipgirls) == 114


def test_open_district_and_rooms(world):
    assert start(world, faction='东煌')['success']
    port = world.port_manager
    mm = world.map_manager
    assert 'royal_dorm' not in mm.maps
    assert 'ning_hai_room' not in mm.maps['dragon_empiry_dorm']
    assert 'common_hall' in mm.maps['dragon_empiry_dorm']
    assert not port.build('皇家', 'dorm')['success']
    assert not port.build('皇家', 'port')['success']
    assert not port.build('东煌', 'lounge')['success']
    world.player.set_money(3000)
    assert port.build('皇家', 'port')['success']
    assert not port.build('皇家', 'port')['success']
    assert world.player.money == 1000 and not port.is_open('皇家')
    assert all(s['faction'] == '东煌' for s in port.get_state()['pools'][-1]['candidates'])
    assert port.build('皇家', 'dorm')['success'] and port.is_open('皇家')
    assert world.player.money == 0 and world.codex_manager.points == 1
    assert 'common_hall' not in mm.maps['royal_dorm']
    assert not port.build('皇家', 'hall', 'diamonds')['success']
    world.player.set_diamonds(12)
    assert port.build('皇家', 'hall', 'diamonds')['success']
    assert world.player.diamonds == 0 and world.player.money == 0
    assert mm.find_path('home', 'living_room', 'royal_dorm', 'common_hall')
    assert any('皇家午后茶会' in s for s in world.time_manager.get_calendar(1)['schedule'])
    assert any(s['faction'] == '皇家' for s in port.get_state()['pools'][-1]['candidates'])


def test_invalid_queue_rejected_before_replacing_world(world):
    assert start(world, 'Z23')['success']
    original = deepcopy(world.save_manager.serialize_world())
    current_ship = world.npc_manager.shipgirls['Z23']
    current_map = world.map_manager.maps
    for uid, pool in [('Z23', 'light'), ('laffey', 'light'), ('prinz_eugen', 'light')]:
        invalid = deepcopy(original)
        data = invalid['data']
        data['time']['day'] = 7
        data['player']['money'] = 0
        data['port'].update(cubes=0, next_order=2, orders=[
            {'id': 'order_1', 'ship_id': uid, 'pool': pool, 'finish': 9999}
        ])
        assert '建造队列损坏' in world.save_manager.deserialize_world(invalid)
        assert world.save_manager.serialize_world()['data'] == original['data']
        assert world.npc_manager.shipgirls['Z23'] is current_ship
        assert world.map_manager.maps is current_map
    assert world.port_manager.construct('heavy')['success']


def test_legacy_missing_items_and_skins_restore_defaults(world):
    legacy = deepcopy(world.save_manager.serialize_world())
    legacy['version'] = 1
    for field in ('port', 'research', 'items', 'skins'):
        del legacy['data'][field]
    default_skins = world.skin_manager.unlocked_skins.copy()
    assert start(world, 'Z23')['success']
    world.item_manager.gain_items('gold_bulin', 99)
    world.research_manager.retrofits['Z23'] = 3
    world.research_manager.sync_ship('Z23')
    assert 'Z23_retrofit' in world.skin_manager.unlocked_skins
    assert world.save_manager.deserialize_world(legacy) is None
    assert world.skin_manager.unlocked_skins == default_skins
    assert world.skin_manager.ships_wear_skin['Z23'] == 'Z23_default'
    assert not world.item_manager.items
    assert not world.npc_manager.shipgirls['Z23'].retrofitted
    assert len(world.npc_manager.shipgirls) == 114


def test_api_rebind_and_profile_persistence(monkeypatch, tmp_path):
    monkeypatch.setattr(import_module('game_engine.managers.SaveManager'), 'get_app_root', lambda: tmp_path)
    api = Api()
    world = api.managers['world']
    prior = world.port_manager
    codex = world.codex_manager
    assert not codex.unlock_slot()['success']
    assert api.call('setting_manager', 'apply_initial_settings', '甲', 2200, 2250,
                    {'mode': 'new', 'ship_ids': ['Z23'], 'faction': '铁血'})['success']
    assert api.managers['port_manager'] is world.port_manager and world.port_manager is not prior
    assert api.managers['save_manager'] is world.save_manager
    assert api.managers['codex_manager'] is codex
    assert api.call('world', 'get_state')['player']['name'] == '甲'
    assert api.call('port_manager', 'get_state')['owned_count'] == 1
    assert not codex.encounter('laffey') and codex.points == 0
    sg = world.npc_manager.shipgirls['Z23']
    sg.cflag['have_encountered'] = True
    world.player.location = dict(sg.location)
    world.time_manager.advance_time_with_events(0)
    assert codex.points == 1
    assert not codex.encounter('Z23')
    assert start(world, mode='legacy')['success']
    for uid in list(world.npc_manager.shipgirls)[:61]:
        codex.encounter(uid)
    total = codex.points
    assert codex.unlock_slot()['success'] and codex.ssr_limit == 2
    assert codex.unlock_slot()['success'] and codex.ssr_limit == 3
    assert not codex.unlock_slot()['success']
    assert codex.points == total - 60
    fresh = Api()
    assert fresh.call('codex_manager', 'get_state')['points'] == total - 60
    assert fresh.call('port_manager', 'get_setup')['ssr_limit'] == 3
    assert start(fresh.managers['world'], 'hood', 'enterprise', mode='veteran')['success']
    assert not (tmp_path / 'sav/profile_codex.tmp').exists()


def test_api_concurrent_ticket_and_private_directory(monkeypatch, tmp_path):
    monkeypatch.setattr(import_module('game_engine.managers.SaveManager'), 'get_app_root', lambda: tmp_path)
    api = Api()
    assert api.call('setting_manager', 'apply_initial_settings', '甲', 2200, 2250,
                    {'mode': 'new', 'ship_ids': [], 'faction': '北方联合'})['success']
    with ThreadPoolExecutor(max_workers=2) as executor:
        pending = [executor.submit(api.call, 'port_manager', 'construct', 'ticket') for _ in range(2)]
        assert sum(task.result()['success'] for task in pending) == 1
    assert api.call('port_manager', 'get_state')['tickets'] == 19
    assert api.call('codex_manager', 'get_state')['points'] == 1
    manager = api.managers['save_manager']
    initial = manager.sav_dir
    manager.sav_dir = tmp_path / 'private'
    assert api.call('codex_manager', 'get_state')['points'] == 0
    assert not (manager.sav_dir / 'profile_codex.json').exists()
    manager.sav_dir = initial
    assert api.call('codex_manager', 'get_state')['points'] == 1


def test_research_recruit_does_not_mutate_other_worlds(world):
    assert start(world, 'javelin', faction='皇家')['success']
    assert world.port_manager.recruit('research_001')
    assert not world.port_manager.recruit('research_001')
    assert 'research_001' not in NpcManager.shipgirls_db
    assert 'research_001' not in {s['id'] for s in world.port_manager.starting_ships()}
    assert sum(f['count'] for f in world.port_manager.get_setup()['factions']) == 114
    regions = world.port_manager.get_state()['factions']
    assert sum(f['count'] for f in regions) == 149
    assert next(f for f in regions if f['name'] == '皇家')['owned'] == 2
    assert 'research_001_room' in world.map_manager.maps['royal_dorm']
    world.save_manager.save_game(1)
    second = World()
    assert 'research_001_room' not in second.map_manager.maps['royal_dorm']
    assert world.npc_manager.get_npc_by_id('research_001').name == '海王星'
    assert start(world, 'Z23')['success']
    assert world.save_manager.load_game(1) is None
    assert set(world.npc_manager.shipgirls) == {'research_001', 'javelin'}
    assert set(world.activity_manager.activities) == set(world.npc_manager.shipgirls)
    assert 'research_001_room' in world.map_manager.maps['royal_dorm']
    world.advance_time_with_events(10)


def test_gear_slots_catalog():
    from pathlib import Path
    import json

    path = Path(__file__).resolve().parents[1] / 'reference/azurlane'
    roster = json.loads((path / 'index.json').read_text(encoding='utf-8'))['ships']
    catalog = json.loads((path / 'ship_slots.json').read_text(encoding='utf-8'))
    slots = catalog['ships']
    assert set(slots) == {s['wiki_title'] for s in roster}
    assert len(catalog['by_ship_type']) == 19
    assert slots['Z23']['variants']['initial']['slots'][0] == [1, 2]
    assert slots['扶桑']['variants']['retrofit']['type'] == '航战'
    assert slots['鞍山']['variants']['retrofit_main']['type'] == '导驱主力'
    assert len([r for r in slots.values() if 'retrofit' in r['variants']]) == 110
    for kinds in catalog['by_ship_type'].values():
        assert not set(kinds['common']) & set(kinds['partial'])
    for row in slots.values():
        for stage in row['variants'].values():
            assert len(stage['slots']) == 5
            assert all(str(key) in catalog['equipment_types'] for slot in stage['slots'] for key in slot)
