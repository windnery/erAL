"""离线对照普通关图纸、Wiki 摘录、现有装备库和通关成品。"""

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SEA = ROOT / 'reference' / 'azurlane' / 'sea'
DATA = ROOT / 'data'
GEAR = json.loads((DATA / 'research' / 'ship_gear.json').read_text(encoding='utf-8'))['items']
POOLS = json.loads((DATA / 'sea' / 'blueprints.json').read_text(encoding='utf-8'))
DOC = (SEA / 'blueprints.md').read_text(encoding='utf-8')
RECORDS = [json.loads(line) for line in (SEA / 'blueprints.jsonl').read_text(encoding='utf-8').splitlines()]

# 章节页使用旧称或机种代号，按同栏装备链接及 T 级核对。
ALIASES = {
    '37mm手拉机枪T3': '37mm机枪T3',
    '赫尔代瓦轰炸机T3': 'SB2C地狱俯冲者T3',
    '泽克战斗机T2': '零战五二型T2',
    '赫尔卡特战斗机T3': 'F6F地狱猫T3',
    '赫尔卡特战斗机T2': 'F6F地狱猫T2',
    '吉鲁鱼雷机T3': '天山T3',
}


def test_blueprint_evidence_uses_the_normal_chapter_revisions():
    sources = [json.loads(line) for line in (SEA / 'sources.jsonl').read_text(encoding='utf-8').splitlines()]
    stages = [row for row in sources if row['topic'] == 'stage']
    assert len(stages) == len(RECORDS) == 24
    for row, stage in zip(RECORDS, stages):
        assert row['topic'] == 'blueprint' and row['continuity'] == '国服主线普通'
        for field in ('id', 'url', 'title', 'edition', 'section', 'retrieved_at', 'realm', 'kind', 'status'):
            assert row[field] == stage[field]
        sample = row['evidence']
        text = sample['text']
        assert sample['start'] == 0 and sample['end'] == len(text)
        assert hashlib.sha256(text.encode('utf-8')).hexdigest() == sample['sha256']
        first, *rest = text.splitlines()
        names = row['facts']['blueprints']
        if names:
            assert first.split('、') == names
        else:
            assert '装备部件' in first and '设计图' not in first
        assert rest == [f"{r['name']}+{r['enhancement']}" for r in row['facts']['clear_equipment']]


def test_ordinary_blueprints_keep_model_and_tech_in_each_stage():
    assert list(POOLS) == [r['id'] for r in RECORDS]
    assert [key for key, ids in POOLS.items() if not ids] == ['1-1', '1-2', '1-3']
    assert sum(map(len, POOLS.values())) == 106
    assert len({key for ids in POOLS.values() for key in ids}) == 100
    for row in RECORDS:
        key = row['id']
        ids = POOLS[key]
        assert ids == row['eral']['equip_ids']
        assert len(ids) == len(set(ids))
        if ids:
            assert len(ids) == (6 if key == '2-4' else 5)
        names = row['facts']['blueprints']
        assert [GEAR[i]['name'] for i in ids] == [ALIASES.get(n, n) for n in names]
    assert 'equip_46140' in POOLS['2-2'] and 'equip_46240' not in POOLS['2-2']
    assert {'equip_17320', 'equip_17340'} <= set(POOLS['5-2'])


def test_special_clear_rewards_are_not_added_to_the_same_stages_pool():
    clears = {}
    missing = []
    for row in RECORDS:
        key = row['id']
        rewards = row['facts']['clear_equipment']
        ids = row['eral']['clear_equipment_ids']
        assert len(ids) == len(rewards) <= 1
        for item, equip_id in zip(rewards, ids):
            assert item['enhancement'] == 6
            assert equip_id not in POOLS[key]
            clears[key] = equip_id
            if equip_id is None:
                missing.append((key, item['name']))
            else:
                assert GEAR[equip_id]['name'] == item['name']
    assert len(clears) == 12 and missing == [('6-1', '潜艇用G7e声导鱼雷T2')]
    assert clears['1-2'] == 'equip_2240' and clears['1-2'] in POOLS['6-3']
    assert clears['1-4'] == 'equip_11140' and 'equip_41040' in POOLS['1-4']


def test_readable_tables_match_the_offline_records():
    expected, aliases, clears = [], [], []
    for row in RECORDS:
        key, url = row['id'], row['url']
        names, ids = row['facts']['blueprints'], row['eral']['equip_ids']
        numbers = '、'.join(i.removeprefix('equip_') for i in ids)
        expected.append([f'[{key}]({url}#{key}掉落信息)', '、'.join(names) or '未列图纸', numbers or '—'])
        for name, equip_id in zip(names, ids):
            if name in ALIASES:
                aliases.append([key, name, ALIASES[name], f'`{equip_id}`'])
        for item, equip_id in zip(row['facts']['clear_equipment'], row['eral']['clear_equipment_ids']):
            heading = row['section'].replace(' ', '_')
            clears.append([f'[{key}]({url}#{heading})', item['name'], f"+{item['enhancement']}",
                           f'`{equip_id}`' if equip_id else '装备库未收录'])
    table = [[cell.strip() for cell in line.strip('|').split('|')] for line in DOC.splitlines()
             if line.startswith('| [') or (line.startswith('| ') and line[2].isdigit())]
    assert table == expected + aliases + clears
