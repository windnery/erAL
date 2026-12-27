"""离线核对海域来源摘录、可读表格和游戏实际使用的配置，不在测试时请求 Wiki。"""

import hashlib
import json
from datetime import date
from pathlib import Path

from config.sea_contracts import ESCORTS
from config.sea_config import FLEET_MONEY, FLAGSHIP_MONEY
from game_engine.gear_boxes import BOXES
from game_engine.models.sea_chart import SeaChart, victory_money_range
from game_engine.models.shop_stock import OFFER_COUNT, OFFER_END_HOURS, OFFER_RATES, OFFER_WEIGHTS
from game_engine.sea_battle import STAGES, normal_fleet_sizes


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / 'reference' / 'azurlane' / 'sea'
README = (REFERENCE / 'README.md').read_text(encoding='utf-8')
RECORDS = [json.loads(line) for line in (REFERENCE / 'sources.jsonl').read_text(encoding='utf-8').splitlines()]


def test_wiki_reference_records_are_traceable():
    assert len({row['id'] for row in RECORDS}) == len(RECORDS) == 30
    for row in RECORDS:
        assert row['realm'] == 'reference' and row['status'] == 'confirmed'
        assert row['url'].startswith('https://wiki.biligame.com/blhx/') and row['url'] in README
        assert row['title'] and row['section'] and row['edition'] > 0
        assert date.fromisoformat(row['retrieved_at']).isoformat() in README
        sample = row['evidence']
        assert 0 <= sample['start'] < sample['end'] <= len(sample['text'])
        assert hashlib.sha256(sample['text'].encode('utf-8')).hexdigest() == sample['sha256']


def test_normal_stage_table_matches_source_and_runtime():
    stages = [row for row in RECORDS if row['topic'] == 'stage']
    assert len(stages) == 24 and [row['id'] for row in stages] == list(STAGES)
    table = [[cell.strip() for cell in line.strip('|').split('|')] for line in README.splitlines()
             if line.startswith('| [') and line[3].isdigit()]
    expected = []
    for row in stages:
        key, facts = row['id'], row['facts']
        current = STAGES[key]
        assert row['continuity'] == '国服主线普通'
        assert row['title'] == f"第{current['chapter']}章：{current['chapter_name']}"
        assert current['name'] == facts['name'] and current['level'] == facts['level']
        assert current['boss'].split('、') == facts['bosses'] and current['boss_level'] == facts['boss_level']
        assert current['waves'] == row['eral']['waves'] == facts['battles_before_boss'] + 1
        name, level, *bosses, boss_level, count = row['evidence']['text'].splitlines()
        assert name == facts['name'] and bosses == facts['bosses']
        assert int(level.removeprefix('Lv')) == facts['level']
        assert int(boss_level.removeprefix('Lv')) == facts['boss_level']
        assert count == f"{facts['battles_before_boss']}次战斗"
        heading = row['section'].replace(' ', '_')
        expected.append([f"[{key}]({row['url']}#{heading})", facts['name'], str(facts['level']),
                         str(facts['battles_before_boss']), '、'.join(facts['bosses']), str(facts['boss_level'])])
    assert table == expected


def test_level_commission_and_shop_references_keep_local_rules_separate():
    other = {row['topic']: row for row in RECORDS if row['topic'] != 'stage'}
    level = json.loads((ROOT / 'data' / 'sea' / 'stages.json').read_text(encoding='utf-8'))['level_damage']
    formula = other['formula']
    assert level['source'] == formula['url']
    assert level['percent_per_level'] == formula['facts']['percent_per_level']
    assert level['max_gap'] * level['percent_per_level'] == formula['facts']['max_percent']
    for field in ('max_gap', 'from_chapter'):
        assert level[field] == formula['eral'][field]
    contracts = other['commission']['eral']
    assert contracts['minutes'] == [c['minutes'] for c in ESCORTS.values()]
    assert contracts['guaranteed_diamonds'] == [c['diamonds'] for c in ESCORTS.values()]
    shop = other['shop']
    assert shop['facts']['refresh_hours'] == sorted(hour % 24 for hour in OFFER_END_HOURS)
    assert shop['facts']['max_discount_percent'] == 100 - 10 * min(OFFER_RATES)
    assert shop['eral']['items_per_period'] == OFFER_COUNT
    assert tuple(shop['eral']['rates']) == OFFER_RATES
    assert tuple(shop['eral']['weights']) == OFFER_WEIGHTS


def test_all_stages_use_wiki_clear_awards_and_per_fleet_means():
    sources = {row['topic']: row for row in RECORDS}
    waves = sources['battle_money']
    sizes = waves['eral']['fleet_size']
    ranges = {**{k: FLEET_MONEY[n] for k, n in sizes.items()}, 'flagship': FLAGSHIP_MONEY}
    for group, limits in ranges.items():
        assert list(limits) == waves['eral']['ranges'][group]
        assert sum(limits) / 2 == waves['facts'][group]

    clear = sources['first_clear']
    chart = SeaChart({}, 0)
    totals = {'money': 0, 'oil': 0, 'cubes': 0}
    expected = 0
    for key, stage in STAGES.items():
        assert stage['chapter'] in clear['facts']['chapters']
        last = int(key.split('-')[1]) == clear['eral']['final_stage']
        award = chart.first_clear(key)
        assert award == clear['facts']['final' if last else 'normal']
        for k in totals:
            totals[k] += award[k]
        assert len(normal_fleet_sizes(key)) + 1 == stage['waves']
        preview = victory_money_range(key)
        expected += (preview['min'] + preview['max']) / 2
        chart.danger[key] = 100
        for _ in range(4):
            _, _, cash = chart.victory(key, 1)
            assert preview['min'] <= cash <= preview['max']
            assert chart.first_clear(key) is None
    assert expected == 2827
    assert totals == {'money': 11400, 'oil': 1800, 'cubes': 30}

    prices = sources['box_price']['facts']['prices']
    assert len(BOXES) == 16
    assert all(box['price'] == prices[box['tier'] - 1] for box in BOXES.values())
