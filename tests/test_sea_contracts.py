"""核验护航试算、当前舰装与危险度对两种收入的影响。"""

from copy import deepcopy

import pytest

from game_engine.sea_battle import STAGES
from game_engine.sea_contracts import escort_contracts, fleet_totals, trade_income


def test_first_contract_for_new_port_and_previews_do_not_change_world(world, tmp_path):
    world.save_manager.sav_dir = tmp_path
    assert world.port_manager.start_game({'mode': 'new', 'faction': '铁血', 'ship_ids': ['Z23']})['success']
    ids = ['Z23', 'akashi']
    assert world.battle_manager.sortie_quote(ids)['cost'] == 20
    before = deepcopy(world.save_manager.serialize_world()['data'])
    totals = fleet_totals(world, ids)
    assert totals == {'level': 2, 'firepower': 75, 'aviation': 0}
    short, medium, long = escort_contracts(1, 100, 100, totals)
    assert short['ok'] and short['gap'] == 0 and short['required'] == 2
    assert not medium['ok'] and medium['gap'] == 85
    assert not long['ok'] and long['gap'] == 240
    assert trade_income(1, 100, 100) == 20
    for bad in ([], ['Z23', 'Z23'], ['Z23', 'drill_后排'], ['Z23', 'enterprise'], [None], 'Z23'):
        assert not any(row['ok'] for row in escort_contracts(1, 0, 100, fleet_totals(world, bad)))
    assert world.save_manager.serialize_world()['data'] == before


def test_gun_counts_once_and_retrofit_uses_current_panel(world, tmp_path):
    world.save_manager.sav_dir = tmp_path
    world.player.set_money(10000)
    world.port_manager.cubes = 6
    lab = world.research_manager
    team = ['Z23', 'fusou']
    assert fleet_totals(world, team) == {'level': 2, 'firepower': 239, 'aviation': 0}
    world.item_manager.gain_items('equip_11040')
    assert lab.execute('change_gear', {
        'id': 'Z23', 'slot': 0, 'item': 'equip_11040', 'expected': None,
    })['ok']
    assert fleet_totals(world, team)['firepower'] == 251
    world.item_manager.gain_items('gold_bulin', 3)
    for step in (1, 2, 3):
        assert lab.execute('retrofit', {'id': 'fusou', 'step': step})['ok']
    assert fleet_totals(world, team) == {'level': 2, 'firepower': 269, 'aviation': 117}
    for key in team:
        assert lab.gear.battle_panel(key) == lab.snapshot(key)['attributes']


def test_battle_panel_matches_all_port_ships_without_listing_inventory(world, monkeypatch):
    gear = world.research_manager.gear
    expected = {key: gear.snapshot(key)['attributes'] for key in world.npc_manager.shipgirls}

    def unexpected(*args):
        pytest.fail('读取战斗属性不应遍历候选舰装或背包持有者')

    monkeypatch.setattr(gear, 'holders', unexpected)
    monkeypatch.setattr(gear, 'snapshot', unexpected)
    assert {key: gear.battle_panel(key) for key in expected} == expected
    for key in ('drill_前排', 'missing', None, [], True):
        assert gear.battle_panel(key) == []
    assert fleet_totals(world, ['Z23', 'enterprise']) == {'level': 2, 'firepower': 55, 'aviation': 207}


def test_training_opens_long_contract_without_special_ships(world, tmp_path):
    world.save_manager.sav_dir = tmp_path
    ids = ['laffey', 'saratoga', 'yorktown']
    assert world.port_manager.start_game({'mode': 'new', 'faction': '白鹰', 'ship_ids': ids})['success']
    assert world.battle_manager.sortie_quote(ids)['ok']
    before = escort_contracts(3, 50, 100, fleet_totals(world, ids))[2]
    assert not before['ok'] and before['current'] == 374 and before['gap'] == 16
    for key in ids[1:]:
        assert world.research_manager.execute('train', {'id': key, 'count': 10})['ok']
    totals = fleet_totals(world, ids)
    assert totals == {'level': 23, 'firepower': 47, 'aviation': 392.95}
    short, medium, long = escort_contracts(3, 50, 100, totals)
    assert not short['ok'] and not medium['ok'] and long['ok']
    assert long['money'] == 382 and long['diamonds'] == 1


def test_all_gun_fleet_can_take_late_diamond_contract_without_air_power(world, tmp_path):
    world.save_manager.sav_dir = tmp_path
    ids = ['cleveland', 'portland', 'pensacola', 'fusou', 'queen_elizabeth', 'nelson']
    assert world.port_manager.start_game({'mode': 'veteran', 'ship_ids': ids})['success']
    assert world.battle_manager.sortie_quote(ids)['cost'] == 70
    before = escort_contracts(6, 0, 100, fleet_totals(world, ids))[2]
    assert not before['ok'] and before['gap'] == 49
    for key in ids[3:]:
        assert world.research_manager.execute('train', {'id': key, 'count': 25})['ok']
    totals = fleet_totals(world, ids)
    assert totals == {'level': 81, 'firepower': 920.6, 'aviation': 0}
    long = escort_contracts(6, 0, 100, totals)[2]
    assert long['ok'] and long['money'] == 500 and long['diamonds'] == 1


@pytest.mark.parametrize('tier', range(1, 7))
def test_each_contract_checks_one_stat_and_has_stable_rewards(tier):
    rows = escort_contracts(tier, 100, 100, {})
    assert [row['id'] for row in rows] == ['short', 'medium', 'long']
    assert [row['minutes'] for row in rows] == [60, 120, 240]
    assert [row['diamonds'] for row in rows] == [0, 0, 1]
    assert {row['stat'] for row in rows} == {'level', 'firepower', 'aviation'}
    for i, row in enumerate(rows):
        needed, key = row['required'], row['stat']
        delta = 1 if key == 'level' else 0.001
        low = escort_contracts(tier, 100, 100, {key: needed - delta})[i]
        exact = escort_contracts(tier, 100, 100, {key: needed})[i]
        assert not low['ok'] and low['gap'] == delta
        assert exact['ok'] and exact['gap'] == 0
    for danger in range(99, -1, -1):
        now = escort_contracts(tier, danger, 100, {})
        assert all(new['money'] >= old['money'] for new, old in zip(now, rows))
        assert all(new['diamonds'] == old['diamonds'] for new, old in zip(now, rows))
        assert trade_income(tier, danger, 100) >= trade_income(tier, danger + 1, 100)
        rows = now
    assert [row['money'] for row in rows] == [
        (65 + (tier - 1) * 5) * 5 // 4,
        (145 + (tier - 1) * 10) * 5 // 4,
        (300 + (tier - 1) * 20) * 5 // 4,
    ]


@pytest.mark.parametrize(('tier', 'danger', 'maximum', 'opened'), [
    (1, 0, 100, False), (1, None, 100, True), (1, -1, 100, True), (1, 101, 100, True),
    (1, False, 100, True), (1, 0, 0, True), (0, 0, 100, True), (True, 0, 100, True),
    (7, 0, 100, True),
])
def test_closed_or_damaged_areas_never_earn(tier, danger, maximum, opened):
    assert trade_income(tier, danger, maximum, opened=opened) == 0
    assert escort_contracts(tier, danger, maximum, {'level': 750}, opened=opened) == []


def test_all_areas_monthly_budget_and_reward_ceiling():
    for chapters, expected in [(1, [144, 192, 240]), (3, [516, 688, 864]), (6, [1288, 1720, 2160])]:
        tiers = [stage['chapter'] for stage in STAGES.values() if stage['chapter'] <= chapters]
        assert [sum(trade_income(i, danger, 100) for i in tiers)
                for danger in (60, 30, 0)] == expected
    assert max(row['money'] for tier in range(1, 7) for row in escort_contracts(tier, 0, 100, {})) == 500
