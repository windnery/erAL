"""离线核对参考档案、原生角色和导出工具。测试不请求 Wiki，也不读玩家存档。"""

import json
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

import pytest

from data.data_loader import load_shipgirls
from tools import export_wiki_ships as export
from tools.wiki_build_times import parse_build_times
from tools.wiki_roster_browser import build_page

ROOT = Path(__file__).resolve().parents[1] / 'reference/azurlane'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


@pytest.fixture(scope='module')
def roster():
    return {s['wiki_title']: read(ROOT / s['file']) for s in read(ROOT / 'index.json')['ships']}


def test_reference_index_and_individual_files(roster):
    index = read(ROOT / 'index.json')
    rows = index['ships']
    assert len(roster) == len(rows) == index['counts']['ships'] == 915
    assert {s['file'] for s in rows} == {p.relative_to(ROOT).as_posix() for p in (ROOT / 'ships').glob('*.json')}
    for key in ('catalog_id', 'ship_id', 'file'):
        assert len({s[key] for s in rows}) == len(rows)
    assert Counter(s['faction'] for s in rows) == index['counts']['by_faction']
    assert {s['wiki_title'] for s in rows if not s['in_catalog']} == set(index['outside_catalog'])
    assert sum(s['in_catalog'] for s in rows) == 908
    assert sum(bool(s['retrofit']) for s in rows) == 110
    assert sum(s['rarity'] == '最高方案' for s in rows) == 32
    assert sum(s['rarity'] == '决战方案' for s in rows) == 15
    for entry in rows:
        ship = roster[entry['wiki_title']]
        assert all(ship[key] == value for key, value in entry.items() if key != 'file')
        assert unquote(ship['wiki_url']).replace('_', ' ') == export.WIKI + ship['wiki_title']


def test_local_characters_are_distinct_from_reference(roster):
    local = load_shipgirls()
    playable = [s for s in roster.values() if s['eral_id']]
    assert len(playable) == len(local) == 114
    assert {s['eral_id'] for s in playable} == local.keys()
    assert sum(bool(s['retrofit']) for s in playable) == 60
    assert roster['新月']['catalog_id'] == '089' and roster['新月JP']['catalog_id'] == '295'
    assert roster['新月']['faction'] == '皇家' and roster['新月JP']['eral_id'] is None
    for ship in playable:
        role = local[ship['eral_id']]
        assert role['name'] == ship['wiki_title']
        assert role['rarity'] == {'普通': 'N', '稀有': 'R', '精锐': 'SR', '超稀有': 'SSR'}[ship['rarity']]
        assert ship['details']['hull']['armor'] == {
            'light': '轻甲', 'medium': '中甲', 'heavy': '重甲'
        }[role['armor_type']]


def test_panels_and_retrofits(roster):
    stages = Counter()
    for ship in roster.values():
        stats = ship['stats']
        assert set(stats['base']) == set(stats['growth_per_1000']) == set(export.ATTRS)
        assert ('meta_bonus' in stats) == (ship['faction'] == 'META')
        stages.update(stats['stage_overrides'].keys())
        for changes in stats['stage_overrides'].values():
            for key, fields in changes.items():
                assert fields.keys() <= stats[key].keys()
    assert stages == {'1': 912, '2': 912, '3': 912, 'g3': 36, 'g3m': 4}
    z23 = roster['Z23']
    assert z23['stats']['base']['耐久'] == 345
    assert z23['stats']['stage_overrides']['3']['base']['耐久'] == 851
    assert z23['retrofit']['rarity'] == '超稀有' and z23['rarity'] == '精锐'
    assert roster['山城']['ship_type'] == '战列' and roster['山城']['retrofit']['ship_type'] == '航战'
    assert roster['金色暗影']['details']['hull']['armor'] == '重甲'
    assert roster['梦梦·贝莉雅·戴比路克']['details']['hull']['armor'] == '轻甲'


def test_build_times_and_hull_sources(roster):
    counts = read(ROOT / 'index.json')['counts']
    tables = {}
    hulls = {}
    for title, ship in roster.items():
        details = ship['details'] or {}
        if 'construction' in details:
            row = tables[title] = details['construction']
            h, m, s = map(int, row['duration_hms'].split(':'))
            assert row['duration_seconds'] == 3600 * h + 60 * m + s
            assert row['source_url'].endswith('#' + title)
            assert ship['in_catalog']
        if 'hull' in details:
            hull = hulls[title] = details['hull']
            assert hull['armor'] in export.ARMOR.values()
            if 'source_id' in hull:
                assert hull['source_id'] == export.HULL_IDS.get(title, ship['ship_id'])
            else:
                assert hull['source_url'].startswith(export.WIKI)
    assert len(hulls) == counts['with_armor'] == len(roster)
    assert all(hull['english_name'] and hull['stars'] > 0 for hull in hulls.values())
    assert len(tables) == counts['with_construction'] == 486
    assert Counter(i['availability'] for i in tables.values()) == {'常驻': 314, '限定': 172}
    assert sum(bool(i['duration_seconds'] % 60) for i in tables.values()) == 61
    assert tables['女灶神']['pools'] == ['特型']
    assert tables['明石']['unlock_note']
    assert tables['企业']['duration_seconds'] == 15600


def test_build_table_rejects_incomplete_links(roster):
    sample = """<script>{"wgRevisionId":427897}</script>
    <table class="buildingtable"><tr><th>时间</th><th>舰娘</th></tr>
    <tr><th>00:33:00</th><td><div class="btable"><div><span id="Z23"></span>
    <a href="/blhx/Z23" title="Z23"></a><a href="/blhx/Z23" title="Z23">Z23</a>
    <div>常</div><div>轻</div></div></div></td></tr></table>
    <a href="https://wiki.biligame.com/blhx/index.php?title=建造时间&amp;oldid=427897"></a>"""
    table = parse_build_times(sample.encode(), 427897)
    ship = {**roster['Z23'], 'details': None}
    export.add_build_times([ship], table)
    assert ship['details']['construction']['duration_seconds'] == 1980
    with pytest.raises(ValueError):
        parse_build_times(sample.replace('id="Z23"', 'id="Z1"').encode())
    with pytest.raises(ValueError):
        export.add_build_times([ship], {**table, 'records': table['records'] * 2})


def test_refresh_prevents_stale_records(roster, tmp_path):
    folder = tmp_path / 'ships'
    folder.mkdir()
    ship = roster['Z23']
    export.write_json(folder / 'Z23.json', ship)
    assert export.load_details(tmp_path, None, [ship])['Z23'] == ship['details']
    with pytest.raises(ValueError):
        export.load_details(tmp_path, None, [{**ship, 'ship_id': 0}])
    with pytest.raises(ValueError):
        export.add_hulls([ship], {})


def test_offline_browser(tmp_path, roster):
    page = tmp_path / '资料.html'
    assert build_page(ROOT, page) == 915
    data = page.read_text(encoding='utf-8').split('id="data">', 1)[1].split('</script>', 1)[0]
    ships = json.loads(data)['ships']
    projects = read(ROOT.parents[1] / 'data/research_projects.json')
    research = {s['wiki_title']: s['research_id'] for s in ships if s.get('research_id')}
    assert research == {p['name']: p['id'] for p in projects}
    assert len(research) == 35
    assert sum(bool(s['eral_id']) for s in ships) == 114
    assert sum(bool(s['eral_id'] or s.get('research_id')) for s in ships) == 149
    assert all(s['eral_id'] == roster[s['wiki_title']]['eral_id'] for s in ships)
    assert '路易九世' not in research
    entries = {s['wiki_title']: s['file'] for s in read(ROOT / 'index.json')['ships']}
    for ship in ships:
        if ship['file'].startswith('file:'):
            assert ship['file'] == (ROOT / entries[ship['wiki_title']]).as_uri()
        else:
            assert (page.parent / unquote(ship['file'])).is_file()
    assert '妮米' in next(s for s in ships if s['wiki_title'] == 'Z23')['aliases']
