"""在真实舰娘和舰装面板上检查连续出击，不借用玩家的存档。"""
from copy import deepcopy

import pytest

from config.battle_config import ROWS, ROW_SIZE, SKILLS
from game_engine.fleet_battle import FleetBattle
from game_engine.sea_battle import STAGES, SeaBattle
from world import World


PAIR = ['Z23', 'enterprise']
EAGLE = ['laffey', 'cleveland', 'portland', 'enterprise', 'arizona', 'nevada']


def assert_reports(battle):
    data = battle.snapshot()
    rows = data['reports']
    assert [row['wave'] for row in rows] == list(range(1, data['wave'] + 1))
    assert rows[-1]['result'] == data['result']
    assert sum(row['seconds'] for row in rows) == data['elapsed'] <= data['limit']
    assert sum(row['damage'] for row in rows) == sum(s['damage'] for s in data['allies'])
    assert sum(row['damage_taken'] for row in rows) == data['damage_taken']
    assert sum(row['recovery'] for row in rows) == data['recovery']
    assert data['damage_taken'] - data['recovery'] == sum(s['max_hp'] - s['hp'] for s in data['allies'])
    assert rows[-1]['remaining'] == sum(s['hp'] > 0 for s in data['allies'])


def test_normal_route_and_flagship_data():
    assert list(STAGES) == [f'{c}-{n}' for c in range(1, 7) for n in range(1, 5)]
    for key, expected in {
        '1-1': ('近海演习', 1, '大黄蜂', 2, 2),
        '1-4': ('来自东方的舰队', 8, '赤城、加贺', 10, 4),
        '2-1': ('支援图拉岛', 11, '青叶', 12, 3),
        '3-4': ('最后的反击', 32, '飞龙、陆奥', 33, 4),
        '4-4': ('复仇之战', 44, '翔鹤', 45, 5),
        '5-4': ('撤离战区', 56, '瑞鹤', 57, 5),
        '6-4': ('所罗门的噩梦', 68, '夕立', 69, 6),
    }.items():
        assert tuple(STAGES[key][k] for k in ('name', 'level', 'boss', 'boss_level', 'waves')) == expected


def test_all_stages_playable_with_trained_fleet_and_unique_targets(world):
    ids = ['Z23', 'javelin', 'cleveland', 'enterprise', 'hood', 'queen_elizabeth']
    world.research_manager.load({'combat_level': dict.fromkeys(ids, 70)})
    for key, stage in STAGES.items():
        battle = SeaBattle(world, key, ids)
        seen = set()
        for wave in range(1, stage['waves'] + 1):
            data = battle.snapshot()
            assert data['stage_id'] == key and data['wave'] == wave
            assert not data['result'] and data['is_boss'] == (wave == stage['waves'])
            assert data['wave_name'] and data['targets'] and not data['focus']
            assert len(data['reports']) == wave - 1
            bosses = []
            for ship in data['enemies']:
                assert ship['id'] not in seen
                seen.add(ship['id'])
                assert ship['hp'] == ship['max_hp'] > 0 and ship['power'] > 0
                assert ship['level'] == stage['boss_level' if ship['is_boss'] else 'level']
                if ship['is_boss']:
                    bosses.append(ship['name'])
            assert bosses == (stage['boss'].split('、') if data['is_boss'] else [])
            for row in ROWS:
                assert sum(s['row'] == row for s in data['enemies']) <= ROW_SIZE
            while not battle.result and battle.wave == wave:
                battle.tick()
        assert battle.result == '胜利', key
        assert_reports(battle)


def test_starting_fleet_and_automatic_progression_do_not_mutate_world(world, tmp_path):
    world.save_manager.sav_dir = tmp_path
    old = deepcopy(world.save_manager.serialize_world()['data'])
    for ids, stage, expected in [
        (['beagle', 'akashi'], '1-1', '胜利'), (PAIR, '1-3', '胜利'), (PAIR, '6-4', '战败'),
    ]:
        quick, manual = (SeaBattle(world, stage, ids) for _ in range(2))
        assert quick.simulate() == expected
        while not manual.result:
            manual.tick()
        assert quick.snapshot() == manual.snapshot()
        assert_reports(quick)
        # 收到延迟请求时战报不得新增行、继续回血或切到下一波。
        assert quick.simulate() == expected
        quick.tick()
        assert quick.cast('heal') and quick.aim(None)
        assert quick.snapshot() == manual.snapshot()
    assert world.save_manager.serialize_world()['data'] == old


def test_wave_keeps_armor_damage_reload_and_cooldown(world):
    manager = world.battle_manager
    assert manager.execute('learn', {'key': 'armor', 'revision': manager.revision})['ok']
    battle = SeaBattle(world, '1-1', PAIR[::-1])
    assert [s['id'] for s in battle.allies] == PAIR
    assert not battle.aim(battle.enemies[0]['id']) and not battle.aim(None)
    assert battle.cast('heal') and battle.cast(['reload'])
    while not battle.damage_taken:
        battle.tick()
    started = battle.elapsed
    assert not battle.cast('reload') and battle.cast('heal')
    while battle.wave == 1 and not battle.result:
        before = battle.allies[0]['meter']
        battle.tick()
    current = battle.snapshot()
    assert current['is_boss'] and current['wave'] == 2
    assert battle.aim('sea_1_0')
    front = current['allies'][0]
    assert front['max_hp'] == round(851 * 1.08)
    assert front['hp'] == front['max_hp'] - current['damage_taken'] < front['max_hp']
    assert front['meter'] == pytest.approx((before + front['rate'] * 1.6) % 100)
    for field, value in [('remaining', 'cooldown'), ('duration', 'duration')]:
        assert current['active']['reload'][field] == SKILLS['reload'][value] - (battle.elapsed - started) > 0
    assert not battle.cast('heal') and battle.recovery > 0
    current['reports'][0]['damage'] = -1
    current['allies'][0]['hp'] = 0
    assert battle.simulate() == '胜利'
    assert_reports(battle)


def test_gear_retrofit_and_commander_are_taken_from_the_real_fleet(world):
    lab = world.research_manager
    before = SeaBattle(world, '1-1', ['Z23', 'fusou'])
    world.item_manager.gain_items('equip_11040')
    assert lab.execute('change_gear', {
        'id': 'Z23', 'slot': 0, 'expected': None, 'item': 'equip_11040',
    })['ok']
    lab.load({**lab.save(), 'retrofits': {'fusou': 3}})
    world.battle_manager.load({'xp': 27, 'learned': list(SKILLS)})
    battle = SeaBattle(world, '1-1', ['Z23', 'fusou'])
    assert before.allies[0]['power'] < battle.allies[0]['power']
    assert before.allies[1]['type'] == '战列' and battle.allies[1]['type'] == '航战'
    assert battle.rank == 10 and not battle.cast('barrage')
    assert before.rank == 1 and before.cast('barrage')


def test_low_cost_pair_can_finish_by_training_and_active_orders(world):
    world.research_manager.load({'combat_level': dict.fromkeys(PAIR, 125)})
    world.battle_manager.load({'xp': 27, 'learned': list(SKILLS)})
    battle = SeaBattle(world, '6-4', PAIR)
    while not battle.result:
        if any(0 < s['hp'] <= .8 * s['max_hp'] for s in battle.allies):
            battle.cast('heal')
        for key in ('reload', 'barrage', 'screen', 'supply'):
            if not battle.cast(key):
                break
        battle.tick()
    assert battle.result == '胜利' and battle.recovery > 0
    assert_reports(battle)


def test_level_advantage_uses_each_ships_level_and_preserves_first_chapter(world):
    # 同队等级不同，出手者分别落在低于、持平、高于敌人和压制上限以外。
    levels = [1, 29, 30, 38, 54, 125]
    world.research_manager.load({'combat_level': dict(zip(EAGLE, levels))})
    for stage, factors in [('1-1', [1] * 6), ('3-3', [.5, 1, 1.02, 1.18, 1.5, 1.5])]:
        battle = SeaBattle(world, stage, EAGLE)
        enemy = battle.enemies[0]
        assert bool(STAGES[stage]['level_hint']) == (stage == '3-3')
        for ally, factor in zip(battle.allies, factors):
            assert battle.damage(ally, enemy, True) == FleetBattle.damage(
                battle, ally, enemy, True, level_factor=factor)
            assert battle.damage(enemy, ally, False) == FleetBattle.damage(
                battle, enemy, ally, False, level_factor=2 - factor)


def test_training_equipment_and_commands_extend_progress_without_a_level_gate(world):
    lab = world.research_manager
    # 白鹰六舰仅有一名 SSR，新手可以直接选择。无舰装自动推进时，初始编队在第三章遇阻。
    assert all(SeaBattle(world, key, EAGLE).simulate() == '胜利' for key in tuple(STAGES)[:9])
    assert SeaBattle(world, '3-2', EAGLE).simulate() == '战败'
    world.item_manager.gain_items('equip_1440')
    assert lab.execute('change_gear', {
        'id': 'enterprise', 'slot': 3, 'expected': None, 'item': 'equip_1440',
    })['ok']
    assert SeaBattle(world, '3-2', EAGLE).simulate() == '胜利'
    assert lab.execute('change_gear', {
        'id': 'enterprise', 'slot': 3, 'expected': 'equip_1440', 'item': None,
    })['ok']
    lab.load({'combat_level': dict.fromkeys(EAGLE, 26)})
    assert all(SeaBattle(world, key, EAGLE).simulate() == '胜利' for key in tuple(STAGES)[:16])
    assert SeaBattle(world, '5-1', EAGLE).simulate() == '战败'
    battle = SeaBattle(world, '5-1', EAGLE)
    while not battle.result:
        if any(0 < s['hp'] <= .8 * s['max_hp'] for s in battle.allies):
            battle.cast('heal')
        battle.cast('reload')
        battle.tick()
    assert battle.result == '胜利'
    lab.load({'combat_level': dict.fromkeys(EAGLE, 65)})
    assert all(SeaBattle(world, key, EAGLE).simulate() == '胜利' for key in STAGES)


def test_no_loan_ship_or_duplicate_outside_drills():
    empty = World([])
    with pytest.raises(ValueError):
        SeaBattle(empty, '1-1', empty.battle_manager.snapshot()['recommended'])
    with pytest.raises(ValueError):
        SeaBattle(World(PAIR), '1-1', PAIR + ['Z23'])


@pytest.mark.parametrize('condition, result', [
    ('超时', '战败'), ('同时全灭', '战败'), ('压线击破护卫', '战败'), ('压线击破旗舰', '胜利'),
])
def test_wave_boundary_conditions(world, condition, result):
    battle = SeaBattle(world, '1-1', PAIR)
    if condition == '压线击破旗舰':
        while not battle.is_boss:
            battle.tick()
    if condition != '同时全灭':
        battle.elapsed = battle.limit - 1
    if condition != '超时':
        for ship in battle.enemies:
            ship['hp'] = 1
        for ship in battle.allies:
            ship['meter'] = 100
        if condition == '同时全灭':
            battle.allies[0]['hp'] = 0
            battle.allies[1]['hp'] = 1
            battle.enemies[0]['hp'] = 0
            battle.enemies[1]['meter'] = 100
    battle.tick()
    assert battle.result == result
    assert battle.reports[-1]['result'] == result
    assert len(battle.reports) == (2 if result == '胜利' else 1)
