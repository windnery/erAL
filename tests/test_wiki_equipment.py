"""离线复核装备覆盖范围、强化边界与逐舰适配结果，无需抓取缓存。"""

import json
from collections import Counter
from pathlib import Path

import pytest

from tools import export_wiki_equipment as exporter
from tools.wiki_equipment_browser import build_page


BASE = Path(__file__).resolve().parents[1] / 'reference/azurlane'
EQUIPMENT = BASE / 'equipment'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


@pytest.fixture(scope='module')
def records():
    rows = read(EQUIPMENT / 'index.json')['items']
    return {r['key']: read(EQUIPMENT / r['file']) for r in rows}


def test_catalog_scope_and_ids(records):
    index = read(EQUIPMENT / 'index.json')
    assert len(records) == len(index['items']) == index['counts']['total'] == 1214
    assert {p.name for p in (EQUIPMENT / 'items').glob('*.json')} == {k + '.json' for k in records}
    assert Counter(r['kind'] for r in records.values()) == {'equipment': 941, 'augment': 273}
    assert sum(r['in_catalog'] for r in records.values()) == 1179
    assert sum(bool(r['exclusive_ship']) for r in records.values()) == 249
    assert len(index['compatibility']) == 19
    assert len({r['wiki_title'] for r in records.values()}) == 1214
    assert len({r['id'] for r in records.values()}) == 1214 - 61
    for item in index['items']:
        row = records[item['key']]
        assert item['key'] == f"{row['kind']}_{row['id']}"
        assert all(row[key] == value for key, value in item.items() if key != 'file')
        assert row['stats']['base'] or row['weapon']
        assert row['wiki_url'].startswith('https://wiki.biligame.com/blhx/')
        assert not any(text in str(row) for text in ('射角', '角度', 'axis_angle', '射界', '散布角'))


def test_weapon_types_and_ratios(records):
    gun = records['equipment_11140']
    assert gun['stats'] == {'base': {'炮击': 25}, 'max': {'炮击': 25}, 'max_level': 11}
    assert gun['weapon']['base']['伤害'] == '4 × 3'
    assert gun['weapon']['max']['伤害'] == '15 × 3'
    assert gun['weapon']['armor_modifiers'] == [120, 60, 60]
    assert records['equipment_34340']['weapon']['armor_modifiers'] == [45, 140, 135]
    assert records['equipment_26640']['wiki_id'] == '21500'
    assert records['equipment_26640']['category'] == '近程防空炮'
    assert records['equipment_21500']['category'] == '驱逐炮'
    assert records['equipment_18140']['weapon']['base']['挂载 2 单发伤害'] == 108
    assert records['equipment_18140']['weapon']['max']['挂载 2 单发伤害'] == 300
    assert records['equipment_18140']['weapon']['armor_modifiers'] is None
    direct = [s for s in records.values() if s['type_id'] in {1, 2, 3, 4, 5, 11, 13, 14, 20}]
    assert len(direct) == 413
    assert all(len(s['weapon']['armor_modifiers']) == 3 for s in direct)


def test_hull_variants_and_exclusives(records):
    slots = read(BASE / 'ship_slots.json')['ships']
    assert len(slots) == 915
    assert records['equipment_7340']['eligible_ships'] == ['絮库夫']
    missile = records['equipment_96000']
    assert set(missile['eligible_ships']) == {'鞍山', '抚顺', '长春', '太原'}
    assert missile['eligible_ships'] == missile['retrofit_only_ships']
    assert 'Z23' in records['equipment_12140']['eligible_ships']
    assert '拉菲' not in records['equipment_12140']['eligible_ships']
    assert records['augment_13720']['eligible_ships'] == ['金色暗影']
    assert records['augment_1010100']['stats']['max_level'] == 10
    assert records['augment_9000']['stats']['max_level'] == 0
    for item in records.values():
        allowed = set(item['eligible_ships'])
        assert allowed and allowed <= slots.keys()
        assert set(item['retrofit_only_ships']) <= allowed
        assert set(item['ship_types']).isdisjoint(item['forbidden_ship_types'])
        if item['exclusive_ship']:
            assert allowed == {item['exclusive_ship']}


def test_template_chain_ends_before_next_tier():
    rows = {1: '\tnext = 2,\n\tlevel = 1,',
            2: '\tbase = 1,\n\tlevel = 2,\n\tprev = 1,\n\tnext = 3,',
            3: '\tlevel = 1,\n\tnext = 0,'}
    assert exporter.maximum(rows, 1) == (2, 1)
    assert exporter.maximum(rows, 3) == (3, 0)
    assert exporter.numbers('\tdamage_type = {\n\t\t1.20,\n\t\t0.6,\n\t\t0.6\n\t},', 'damage_type') == [1.2, .6, .6]


def test_offline_equipment_page(tmp_path):
    page = tmp_path / '装备资料.html'
    assert build_page(EQUIPMENT, page) == 1214
    html = page.read_text(encoding='utf-8')
    assert '装备资料' in html and '上游-1' in html and '絮库夫' in html
    assert '<!--EQUIPMENT_DATA-->' not in html
