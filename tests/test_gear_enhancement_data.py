"""使用仓库中的逐件图鉴和部件费用表复核强化数据，无需联网或本机参数缓存。"""

from collections import Counter

import pytest

from tools.build_gear_enhancement import RESEARCH, TARGET, part_cost
from tools.export_wiki_equipment import TARGET as CATALOG, read


GEAR = read(RESEARCH / 'ship_gear.json')['items']
STEPS = read(TARGET)


def test_all_gear_chains_end_at_their_own_catalogue_limit():
    assert set(STEPS) == set(GEAR)
    assert len(STEPS) == 594 and sum(map(len, STEPS.values())) == 5038
    caps = Counter()
    for key, steps in STEPS.items():
        record = read(CATALOG / 'items' / f"equipment_{key.removeprefix('equip_')}.json")
        gear = GEAR[key]
        stats, weapon = record['stats'], record['weapon'] or {}
        assert gear['stats'] == stats['base'] and gear['weapon'] == weapon.get('base', {}), key
        assert len(steps) == stats['max_level'], key
        assert steps[-1]['stats'] == stats['max'], key
        assert steps[-1]['weapon'] == weapon.get('max', {}), key
        caps[gear['rarity'], len(steps)] += 1
        previous = gear['stats']
        for row in steps:
            assert set(row) == {'money', 'parts', 'stats', 'weapon'}, key
            assert previous.keys() <= row['stats'].keys() <= stats['max'].keys(), key
            assert all(previous.get(k, 0) <= n <= stats['max'][k] for k, n in row['stats'].items()), key
            previous = row['stats']
            assert row['weapon'].keys() == gear['weapon'].keys(), key
    # 同稀有度、不同型别的上限不同。唯一一件止于 +10 的金装是五联装磁性鱼雷 T2。
    assert caps == {('普通', 3): 129, ('稀有', 6): 87, ('稀有', 7): 73,
                    ('精锐', 10): 26, ('精锐', 11): 133, ('超稀有', 10): 1,
                    ('超稀有', 13): 129, ('海上传奇', 13): 16}
    assert len(STEPS['equip_45220']) == 10


def test_every_step_charges_its_own_parts_and_money():
    # 对照 BWIKI《装备强化》材料需求表。直升机与反潜设备用通用部件，反潜机用舰载机部件。
    families = {0: (10, 14, 17), 1: (1, 2, 3, 4, 11), 2: (5,), 3: (6, 21), 4: (7, 8, 9, 12, 15)}
    family = {kind: index for index, kinds in families.items() for kind in kinds}
    quantities = (1, 3, 5, 8, 11, 14, 18, 22, 26, 30, 35, 40, 45)
    for key, steps in STEPS.items():
        grade = GEAR[key]['rarity']
        group = family[GEAR[key]['type_id']]
        for level, row in enumerate(steps, 1):
            tier = 1 if level <= 3 else 2 if level <= 6 else 3 if level <= 10 else 4
            count = quantities[level - 1] * (3 if grade == '海上传奇' else 1)
            parts = {f'170{group}{tier}': count}
            money = count * 20
            if level >= 11 and grade == '超稀有':
                money = (800, 1000, 1200)[level - 11]
            if level == 11 and grade == '精锐':
                parts['17990'] = 1
            if level == 13:
                parts['17991' if grade == '海上传奇' else '17990'] = 5
            assert row['parts'] == parts and row['money'] == money, (key, level)
            assert type(row['money']) is int and all(type(n) is int for n in row['parts'].values())


def test_intermediate_results_keep_base_fields_and_rounding():
    # 逐级读取，避免在基值与终值间线性猜值，也不能把属性相同的等级合并掉。
    gun = STEPS['equip_11140']
    assert gun[0] == {'money': 20, 'parts': {'17011': 1}, 'stats': {'炮击': 25},
                      'weapon': {'弹种': '高爆弹', '伤害': '4 × 3', '伤害补正': '125%'}}
    assert gun[1]['weapon']['伤害'] == '7 × 3'
    assert gun[5]['weapon']['伤害'] == '11 × 3'
    assert STEPS['equip_18140'][5]['weapon']['挂载 2 单发伤害'] == 216
    assert STEPS['equip_1000'][0]['stats'] == {'耐久': 103}
    assert STEPS['equip_1000'][3]['stats'] == {'耐久': 144}
    # 电动扬弹机 T1 在 +1 时才获得炮击，初始属性中没有这个字段。
    assert GEAR['equip_1600']['stats'] == {'装填': 2}
    assert STEPS['equip_1600'][0]['stats'] == {'装填': 2, '炮击': 1}
    assert STEPS['equip_26560'][6]['weapon']['伤害'] == '123 / 轮'
    assert sum(step['money'] for step in STEPS['equip_14460']) == 15480


def test_exporter_reads_both_materials_without_including_refunds():
    row = '\ttrans_use_item = {\n\t\t{17014, 35},\n\t\t{17990, 1}\n\t},\n\trestore_item = {\n\t\t{17011, 9}\n\t}'
    assert part_cost(row) == {'17014': 35, '17990': 1}
    for broken in ('', row.replace('17990', '17014'), row.replace('35', '0'), row.replace('35', '-1')):
        with pytest.raises(ValueError):
            part_cost(broken)
