"""从国服 BWIKI 的公开汇总表导出独立参考资料，不加载游戏、不执行站点脚本。"""

import argparse
import json
import re
import time
from collections import Counter
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from urllib.parse import quote, urljoin
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'build/wiki-roster-cache'
OUTPUT = ROOT / 'reference/azurlane'
WIKI = 'https://wiki.biligame.com/blhx/'
SOURCES = {
    'catalog.html': '舰船图鉴',
    'PN.js': 'MediaWiki:PN.js?action=raw',
    'ships.lua': '模块:舰娘数据?action=raw',
}

# 数值表用同一个名字指代不同舰船，或省略了图鉴标题的消歧后缀。只按核对过的编号修正。
PN_TITLES = {
    '295': ('新月', '新月JP'),
    '368': ('加贺', '加贺BB'),
    '546': ('约克', '约克DE'),
    '660': ('天城', '天城CV'),
    'Collab063': ('霞', '霞DOA'),
    'Collab074': ('三浦 梓', '三浦梓'),
    'Collab083': ('莲', '莲SSSS'),
    'Collab087': ('貉', '貉SSSS'),
    'Collab156': ('八舞耶俱矢·八舞夕弦', '八舞耶倶矢·八舞夕弦'),
    'Plan022': ('马可波罗', '马可·波罗'),
}

# 以下字段顺序见 PN.js 内部的计算器注释及 PNChange。原值保留千分制和小数。
ATTRS = ('耐久', '炮击', '雷击', '防空', '航空', '装填', '射程', '命中', '机动', '航速', '幸运', '反潜')
RARITY = {2: '普通', 3: '稀有', 4: '精锐', 5: '超稀有', 6: '海上传奇', 15: '最高方案', 16: '决战方案'}
ARMOR = {1: '轻甲', 2: '中甲', 3: '重甲'}
HULL_TYPE = {1: '驱逐', 2: '轻巡', 3: '重巡', 4: '战巡', 5: '战列', 6: '轻航', 7: '航母',
             8: '潜艇', 10: '航战', 12: '维修', 13: '重炮', 17: '潜母', 18: '超巡',
             19: '运输', 22: '风帆S', 23: '风帆V', 24: '风帆M'}
# 国服属性表与 Wiki 模块的五个编号不同。保留两边的编号，再校验姓名和舰种。
HULL_IDS = {'金色暗影': 11100041, '梦梦·贝莉雅·戴比路克': 11100031,
            '科隆·META': 9702101, '雷根斯堡·META': 9702111, '普林斯顿·META': 9706031}
HULL_NAMES = {'新月JP': '新月', '加贺BB': '加贺', '约克DE': '约克', '天城CV': '天城',
              '霞DOA': '霞', '三浦梓': '三浦 梓', '莲SSSS': '莲', '貉SSSS': '貉',
              '八舞耶倶矢·八舞夕弦': '八舞耶俱矢·八舞夕弦', '马可·波罗': '马可波罗'}


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + '\n',
                    encoding='utf-8', newline='\n')


def load_sources(cache, refresh):
    """仅在首次运行或显式刷新时联网，留下原始数据和可复核的时间信息。"""
    cache.mkdir(parents=True, exist_ok=True)
    bodies, metadata = {}, {}
    requested = False
    for filename, page in SOURCES.items():
        path = cache / filename
        info = cache / (filename + '.json')
        if refresh or not path.is_file() or not info.is_file():
            if requested:
                time.sleep(5)
            url = WIKI + quote(page, safe='/:?=')
            with urlopen(Request(url, headers={'User-Agent': 'erAL reference data collector/1.0'}),
                         timeout=45) as response:
                data = response.read()
                meta = {
                    'url': url,
                    'retrieved_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                    'last_modified': response.headers.get('Last-Modified'),
                }
            requested = True
            markers = {'catalog.html': 'jntj-1 divsort', 'PN.js': 'PNdata={', 'ships.lua': 'p.ship_data'}
            if markers[filename] not in data.decode('utf-8'):
                raise ValueError(f'{page} 未返回预期的资料，保留旧缓存')
            path.write_bytes(data)
            write_json(info, meta)
        bodies[filename] = path.read_text(encoding='utf-8')
        metadata[filename] = json.loads(info.read_text(encoding='utf-8'))
    return bodies, metadata


def parse_catalog(source):
    """只读取图鉴卡片的标题、别名和筛选项，改造与原版共用维基页面。"""
    base, retrofits = {}, {}
    for card in source.split('<div class="jntj-1 divsort"')[1:]:
        params = dict(re.findall(r'data-param(\d+)="([^"]*)"', card.partition('>')[0]))
        label = re.search(r'class="jntj-4"><a href="([^"]+)" title="([^"]+)">'
                          r'([^<]+)(?:<br\s*/?>([^<]+))?</a>', card)
        if not label:
            raise ValueError(f'未识别的图鉴卡片 {card[:120]}')
        href, title, name, alias = (unescape(s or '').strip() for s in label.groups())
        formation, _, ship_type = params['1'].split(',')
        tags = [s.strip() for s in params['4'].split(',') if s.strip()]
        target = retrofits if '改造' in tags else base
        if not title or title in target:
            raise ValueError(f'图鉴标题为空或重复 {title!r}')
        target[title] = {
            'name': name, 'aliases': [alias] if alias else [],
            'formation': formation, 'ship_type': ship_type, 'rarity': params['2'],
        }
        if target is base:
            target[title].update(
                faction='META' if 'META' in tags else params['3'],
                faction_filters=params['3'].split(','), tags=tags, wiki_url=urljoin(WIKI, href),
            )
    if not base or retrofits.keys() - base.keys():
        raise ValueError('图鉴未解析成功或有改造条目找不到原版')
    for title, entry in base.items():
        entry['retrofit'] = retrofits.get(title)
    return base


def parse_module(source):
    """模块中 μ 兵装的尾空格行是同编号的分类索引。仅保留主行。"""
    entries = {}
    pattern = re.compile(r'^(--)?[ \t]*\["([^"]+)"\]\s*=\s*\{\s*id = (\d+), '
                         r'nationality = (\d+), type = (\d+), rarity = (\d+)([^}]*)\}', re.M)
    for comment, title, ship_id, faction, ship_type, rarity, extra in pattern.findall(source):
        # 只接纳数值表仍收录、且模块明确标为 105 阵营的历史联动注释行。
        if comment and faction != '105':
            continue
        if title != title.strip():
            if faction != '91' or entries[title.strip()]['ship_id'] != int(ship_id):
                raise ValueError(f'模块出现未识别的同名行 {title!r}')
            continue
        if title in entries:
            raise ValueError(f'模块角色重复 {title!r}')
        entries[title] = {
            'ship_id': int(ship_id), 'nationality': int(faction), 'type': int(ship_type),
            'rarity': int(rarity), 'transform': 'transform = true' in extra, 'commented': bool(comment),
        }
    return entries


def parse_pn(source):
    """解析计算器中的纯数字数组。拒绝静默跳过异常行或重名覆盖。"""
    stage_pattern = re.compile(
        r'PN((?:Plan|Collab|META)?\d+?)(g?3m?|[012]):(\[[^\]]+\]),?\s*//(.+)_(\d)破'
    )
    ships = {}
    for line in source.split('PNdata={', 1)[1].split('};', 1)[0].splitlines():
        if not line.strip():
            continue
        match = stage_pattern.fullmatch(line.strip())
        if not match:
            raise ValueError(f'未识别的计算器行 {line[:100]}')
        number, stage, values, label, level = match.groups()
        label = label.strip()
        if stage.startswith('g'):
            label = re.sub(r'[.·]改$', '', label)
        expected, title = PN_TITLES.get(number, (label, label))
        if label not in (expected, title) or level not in stage:
            raise ValueError(f'编号或突破阶段与标签不符 {number} {stage} {label}')
        record = ships.setdefault(title, {'catalog_id': number, 'rows': {}})
        row = json.loads(values)
        if (number != record['catalog_id'] or stage in record['rows'] or len(row) != 56
                or not all(type(v) in (int, float) for v in row)):
            raise ValueError(f'计算器编号冲突、重复或缺值 {number} {stage} {title}')
        record['rows'][stage] = row
    return ships


def decode_row(row, is_meta):
    """将一行计算器输入拆成有名字的字段。META 的改造栏实际用于强化。"""
    return {
        'base': dict(zip(ATTRS, row[0:36:3])),
        'growth_per_1000': dict(zip(ATTRS, row[1:36:3])),
        'extra_growth_after_100_per_1000': dict(zip(ATTRS, row[2:36:3])),
        'enhancement': dict(zip(ATTRS[1:6], row[36:41])),
        'meta_bonus' if is_meta else 'retrofit_bonus': dict(zip((*ATTRS, '综合性能'), row[41:54])),
        'oil': {'初始': row[54], '最终': row[55]},
    }


def encode_stats(record):
    """以零破为基准，其余阶段直接记录相对零破有变化的字段的绝对值。"""
    number, rows = record['catalog_id'], record['rows']
    expected = {'0'} if number in ('001', '002', '003') else {'0', '1', '2', '3'}
    if set(rows) - {'g3', 'g3m'} != expected or ('g3m' in rows and 'g3' not in rows):
        raise ValueError(f'突破阶段不完整 {number} {list(rows)}')
    is_meta = number.startswith('META')
    initial = decode_row(rows['0'], is_meta)
    overrides = {}
    for stage, row in rows.items():
        if stage == '0':
            continue
        overrides[stage] = {
            group: {k: v for k, v in values.items() if initial[group][k] != v}
            for group, values in decode_row(row, is_meta).items() if values != initial[group]
        }
    return {**initial, 'stage_overrides': overrides}


def historic_entry(title, module):
    """图鉴未列的历史联动仅以模块注释和数值表为据，缺失的别名不补写。"""
    ship_type = {1: '驱逐', 3: '重巡', 6: '轻航', 7: '航母', 8: '潜艇'}[module['type']]
    return {
        'name': title, 'aliases': [], 'faction': 'Hololive', 'faction_filters': [],
        'formation': None, 'ship_type': ship_type, 'rarity': RARITY[module['rarity']],
        'tags': ['联动'], 'wiki_url': WIKI + quote(title), 'retrofit': None,
    }


def make_records(sources, local_ids):
    catalog = parse_catalog(sources['catalog.html'])
    module = parse_module(sources['ships.lua'])
    panels = parse_pn(sources['PN.js'])
    active = {title for title, entry in module.items() if not entry['commented']}
    if active != catalog.keys() or panels.keys() != module.keys():
        raise ValueError(f'来源名单不一致，请先核对图鉴和模块 {active ^ catalog.keys()}、'
                         f'数值表和模块 {panels.keys() ^ module.keys()}')
    records = []
    for title, panel in panels.items():
        entry = module[title]
        origin = catalog[title] if title in catalog else historic_entry(title, entry)
        number = panel['catalog_id']
        if (origin['rarity'] != RARITY[entry['rarity']] or bool(origin['retrofit']) != entry['transform']
                or (entry['commented'] and not number.startswith('Collab'))):
            raise ValueError(f'模块和图鉴的角色资料不一致 {title}')
        stats = encode_stats(panel)
        if 'retrofit_bonus' in stats and any(stats['retrofit_bonus'].values()) != bool(origin['retrofit']):
            raise ValueError(f'图鉴与改造数值不一致 {title}')
        records.append({
            'wiki_title': title, 'catalog_id': number, 'ship_id': entry['ship_id'],
            'eral_id': local_ids.get(title), 'in_catalog': title in catalog,
            **origin, 'stats': stats, 'details': None,
        })
    for key in ('ship_id', 'catalog_id', 'wiki_title'):
        if len({r[key] for r in records}) != len(records):
            raise ValueError(f'{key} 重复')
    return records


def load_details(output, supplement, records):
    """保留上次逐人归档的补充信息，只更新输入文件明确提供的字段。"""
    details = {}
    by_title = {row['wiki_title']: row for row in records}
    for path in (output / 'ships').glob('*.json'):
        record = json.loads(path.read_text(encoding='utf-8'))
        now = by_title.get(record['wiki_title'])
        if not now or any(record[key] != now[key] for key in ('catalog_id', 'ship_id')):
            raise ValueError(f'旧档案与新资料编号不一致，请先核对 {path}')
        if record.get('details'):
            details[record['wiki_title']] = record['details']
    if supplement:
        for title, fields in json.loads(supplement.read_text(encoding='utf-8')).items():
            if fields:
                details.setdefault(title, {}).update(fields)
    return details


def add_build_times(records, table):
    """只按原版标题和页面链接关联，避免把改造卡片当成另一名可建造角色。"""
    if table['ambiguities'] or not table['records']:
        raise ValueError('建造表存在歧义或没有有效条目')
    ships = {s['wiki_title']: s for s in records if s['in_catalog']}
    seen = set()
    for row in table['records']:
        title = row['title']
        ship = ships.get(title)
        if not ship or title in seen or ship['wiki_url'] != row['page_url']:
            raise ValueError(f'建造资料重复或页面与图鉴不符 {title}')
        seen.add(title)
        fields = ('duration_hms', 'duration_seconds', 'availability', 'pools', 'collaboration',
                  'unlock_note', 'source_url')
        data = {key: row[key] for key in fields}
        data['source_revision'] = table['source']['oldid']
        ship['details'] = {**(ship['details'] or {}), 'construction': data}
    for ship in records:
        if ship['wiki_title'] not in seen and ship['details']:
            ship['details'].pop('construction', None)


def add_hulls(records, table):
    """按原生舰编号补充国服属性。找不到的保留空缺，绝不按舰种推测装甲。"""
    for ship in records:
        title = ship['wiki_title']
        key = HULL_IDS.get(title, ship['ship_id'])
        row = table.get(str(key))
        if not row:
            if (ship.get('details') or {}).get('hull', {}).get('source') == 'ship_data_statistics.json':
                raise ValueError(f'新版国服表缺少原有舰娘 {key} {title}，未覆盖资料')
            continue
        if (row['name'].strip() not in (HULL_NAMES.get(title, title), *ship['aliases'])
                or HULL_TYPE[row['type']] != ship['ship_type']):
            raise ValueError(f'国服属性与图鉴不符 {key} {title}')
        hull = {'armor': ARMOR[row['armor_type']], 'english_name': row['english_name'].strip(),
                'stars': row['star'], 'source_id': key, 'source': 'ship_data_statistics.json'}
        ship['details'] = {**(ship['details'] or {}), 'hull': hull}


def export(records, metadata, output, local_ids):
    ships, filenames = [], set()
    for record in records:
        title = record['wiki_title']
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', title).rstrip(' .')
        if not name or re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM\d|LPT\d)(\..*)?', name):
            name = f"_{record['catalog_id']}_{name}"
        if name.casefold() in filenames:
            raise ValueError(f'文件名冲突 {title}')
        filenames.add(name.casefold())
        summary = {key: value for key, value in record.items() if key not in ('stats', 'details')}
        ships.append({**summary, 'file': f'ships/{name}.json'})
    stale = {path.name for path in (output / 'ships').glob('*.json') if path.stem.casefold() not in filenames}
    if stale:
        raise ValueError(f'输出目录存在未收录或更名的旧档案，请先核对 {sorted(stale)}')
    counts = {
        'ships': len(ships), 'in_catalog': sum(s['in_catalog'] for s in ships),
        'retrofits': sum(bool(s['retrofit']) for s in ships),
        'stat_rows': sum(1 + len(s['stats']['stage_overrides']) for s in records),
        'eral_matched': sum(s['eral_id'] is not None for s in ships),
        'with_details': sum(bool(s['details']) for s in records),
        'with_construction': sum('construction' in (s['details'] or {}) for s in records),
        'with_armor': sum(bool((s['details'] or {}).get('hull', {}).get('armor')) for s in records),
        'by_faction': dict(sorted(Counter(s['faction'] for s in ships).items())),
    }
    index = {
        'sources': metadata, 'counts': counts,
        'outside_catalog': [s['wiki_title'] for s in ships if not s['in_catalog']],
        'unmatched_eral': sorted(set(local_ids.values()) - {s['eral_id'] for s in ships}),
        'ships': ships,
    }
    (output / 'ships').mkdir(parents=True, exist_ok=True)
    for summary, record in zip(ships, records):
        write_json(output / summary['file'], record)
    write_json(output / 'index.json', index)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true', help='重新请求三份公开汇总表')
    parser.add_argument('--cache', type=Path, default=CACHE, help='汇总表缓存目录')
    parser.add_argument('--output', type=Path, default=OUTPUT, help='资料输出目录')
    parser.add_argument('--details', type=Path, help='按完整维基标题索引的可选补充资料 JSON')
    parser.add_argument('--build-times', type=Path, help='由 wiki_build_times.py 输出的建造表 JSON')
    parser.add_argument('--hulls', type=Path, help='国服 ship_data_statistics.json，用于补充装甲和星级')
    args = parser.parse_args()
    sources, metadata = load_sources(args.cache, args.refresh)
    local_ids = {}
    for path in (ROOT / 'data/characters').glob('*.json'):
        if not path.name.startswith('_'):
            role = json.loads(path.read_text(encoding='utf-8'))
            if role['name'] in local_ids:
                raise ValueError(f"项目存在重名角色 {role['name']}")
            local_ids[role['name']] = role['id']
    records = make_records(sources, local_ids)
    details = load_details(args.output, args.details, records)
    if details.keys() - {r['wiki_title'] for r in records}:
        raise ValueError('补充资料包含不在当前名单的角色')
    for ship in records:
        more = details.get(ship['wiki_title'])
        if more and more.get('catalog_id', ship['catalog_id']) != ship['catalog_id']:
            raise ValueError(f"补充资料编号冲突 {ship['wiki_title']}")
        ship['details'] = more
    if args.build_times:
        add_build_times(records, json.loads(args.build_times.read_text(encoding='utf-8')))
    if args.hulls:
        add_hulls(records, json.loads(args.hulls.read_text(encoding='utf-8')))
    counts = export(records, metadata, args.output, local_ids)
    print(json.dumps(counts, ensure_ascii=False))


if __name__ == '__main__':
    main()
