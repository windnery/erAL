"""按真实装备编号检查设计图合成费用。日常回归只读本地数据，不依赖网络。"""

import json
from collections import Counter

import pytest

from tools.build_blueprint_costs import RESEARCH, TARGET, build


def test_costs_only_cover_catalogued_equipment_with_designs():
    gear = json.loads((RESEARCH / 'ship_gear.json').read_text(encoding='utf-8'))['items']
    costs = json.loads(TARGET.read_text(encoding='utf-8'))
    assert costs.keys() <= gear.keys()
    totals = Counter()
    for product, row in costs.items():
        assert set(row) == {'count', 'money'}
        assert all(type(n) is int and n > 0 for n in row.values())
        totals[gear[product]['rarity'], row['count'], row['money']] += 1
    assert totals == {
        ('稀有', 5, 60): 58, ('精锐', 10, 120): 95,
        ('超稀有', 15, 200): 37, ('超稀有', 15, 500): 2, ('超稀有', 25, 500): 38,
        ('海上传奇', 50, 1500): 8,
    }
    # 三联装406mm主炮Mk7T0 可以研发，源表中没有这件装备的独立合成记录。
    assert 'equip_14460' in gear and 'equip_14460' not in costs


def test_designs_keep_the_exact_model_and_special_prices():
    costs = json.loads(TARGET.read_text(encoding='utf-8'))
    # 同名五联装533mm鱼雷的 T1、T2、T3 拥有三个成品编号。
    assert costs['equip_5200'] == {'count': 5, 'money': 60}
    assert costs['equip_5220'] == {'count': 10, 'money': 120}
    assert costs['equip_5240'] == {'count': 15, 'money': 200}
    # 同属 T0 的金色装备，连需要的张数相同时也可能收费不同。
    assert costs['equip_90600'] == {'count': 15, 'money': 200}
    assert costs['equip_46400'] == costs['equip_36360'] == {'count': 15, 'money': 500}
    assert costs['equip_15240'] == {'count': 25, 'money': 500}
    assert costs['equip_45240'] == {'count': 50, 'money': 1500}


def test_every_stage_design_has_a_price_but_catalogue_does_not_unlock_drops():
    stages = json.loads((RESEARCH.parent / 'sea/blueprints.json').read_text(encoding='utf-8'))
    costs = json.loads(TARGET.read_text(encoding='utf-8'))
    drops = {product for pool in stages.values() for product in pool}
    assert drops < costs.keys()
    assert Counter((costs[key]['count'], costs[key]['money']) for key in drops) == {
        (5, 60): 31, (10, 120): 61, (15, 200): 8,
    }


def _table(*rows):
    """用给定数值构建最小的索引和记录，避免测试依赖完整上游表。"""
    index = ', '.join(str(row[0]) for row in rows)
    text = [f'pg.compose_data_template.all = {{{index}}}']
    for key, product, count, money in rows:
        text.extend([f'pg.base.compose_data_template[{key}] = {{', f'id = {key},',
                     f'equip_id = {product},', f'material_id = {key},',
                     f'material_num = {count},', f'gold_num = {money}', '}'])
    return '\n'.join(text)


def test_build_joins_by_product_and_ignores_unavailable_models():
    source = _table((1, 5200, 5, 60), (11028, 540, 11, 1000))
    assert build(source, {'equip_5200', 'equip_1'}) == {'equip_5200': {'count': 5, 'money': 60}}


@pytest.mark.parametrize('source', [
    _table((1, 5200, 0, 60)),
    _table((1, 5200, 5, -60)),
    _table((1, 5200, 5, 60), (2, 5200, 5, 60)),
    _table((1, 5200, 5, 60), (1, 1640, 5, 60)),
    _table((1, 5200, 5, 60)).replace('{1}', '{1, 2}'),
    _table((1, 5200, 5, 60)).replace('material_id = 1', 'material_id = 2'),
])
def test_build_rejects_incomplete_or_conflicting_sources(source):
    with pytest.raises(ValueError):
        build(source, {'equip_5200', 'equip_1640'})
