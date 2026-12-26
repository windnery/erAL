"""提取国服 Wiki 的装备及特殊兵装汇总表。只保留事实字段，不执行网页脚本。"""

import argparse
import json
import re
import time
from collections import Counter
from html import unescape
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'build/wiki-equipment-cache'
WIKI = 'https://wiki.biligame.com/blhx/'
MODULE = '模块:装备数据'
TYPES = {1: '驱逐炮', 2: '轻巡炮', 3: '重巡炮', 4: '战列炮', 5: '水面鱼雷', 6: '近程防空炮',
         7: '战斗机', 8: '鱼雷机', 9: '轰炸机', 10: '设备', 11: '大口径重巡炮', 12: '水上机',
         13: '潜艇鱼雷', 14: '反潜设备', 15: '反潜机', 17: '直升机', 18: '货物', 20: '导弹',
         21: '远程防空炮', 101: '通用特殊兵装', 102: '专属特殊兵装'}
FACTIONS = {0: '其他', 1: '白鹰', 2: '皇家', 3: '重樱', 4: '铁血', 5: '东煌', 6: '撒丁帝国',
            7: '北方联合', 8: '鸢尾教国', 11: '郁金王国', 96: '飓风', 104: 'KizunaAI',
            105: 'hololive', 106: '维纳斯假期', 107: '偶像大师', 108: 'SSSS', 109: 'Atelier Ryza',
            110: '闪乱神乐', 111: 'To LOVE-Ru', 113: 'Atelier Yumia', 115: 'DateALiveV', 999: None}
COLORS = {1: '白色', 2: '白色', 3: '蓝色', 4: '紫色', 5: '金色', 6: '彩色'}
RARITY = {'白色': '普通', '蓝色': '稀有', '紫色': '精锐', '金色': '超稀有', '彩色': '海上传奇'}


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf8', newline='\n')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def load_sources(cache, refresh=False):
    cache.mkdir(parents=True, exist_ok=True)
    sources = {}
    fetched = False

    def fetch(page, name, marker):
        nonlocal fetched
        path = cache / name
        meta = cache / (name + '.json')
        if refresh or not path.exists() or not meta.exists():
            if fetched:
                time.sleep(6)
            url = WIKI + quote(page, safe=':/?=%&')
            request = Request(url, headers={'User-Agent': 'erAL reference data collector/1.0'})
            with urlopen(request, timeout=45) as response:
                data = response.read()
                info = {'url': url, 'retrieved_at': response.headers.get('Date'),
                        'last_modified': response.headers.get('Last-Modified')}
            if marker not in data.decode('utf8'):
                raise ValueError(f'{name} 未返回有效数据')
            path.write_bytes(data)
            dump(meta, info)
            fetched = True
        sources[name] = read(meta)
        return path.read_text(encoding='utf8')

    index = fetch('装备图鉴', 'equipment.html', 'queryDataGrid')
    if '类型,适用舰种,稀有度,所属阵营' not in index:
        raise ValueError('装备图鉴的字段发生变化')
    module = fetch(MODULE + '?action=raw', 'equip.lua', 'p.equip_data = {')
    augments = fetch('特殊兵装图鉴', 'augments.html', 'data-param3')
    rows, offset = {}, 0
    while True:
        query = '[[分类:装备||特殊兵装]]|?类型|?适用舰种|?稀有度|?所属阵营|?装备ID|?排序编号|limit=500|offset=' + str(offset)
        url = 'api.php?' + urlencode({'action': 'ask', 'format': 'json', 'query': query})
        data = json.loads(fetch(url, f'ask-{offset}.json', '"results"'))
        batch = data['query']['results']
        if rows.keys() & batch.keys() or len(batch) != data['query']['meta']['count']:
            raise ValueError('图鉴翻页出现重复或缺失记录')
        rows.update({title: row['printouts'] for title, row in batch.items()})
        if 'query-continue-offset' not in data:
            break
        offset = data['query-continue-offset']
        if offset != len(rows):
            raise ValueError('图鉴翻页位置不连续')
    return sources, module, augments, rows


def parse_module(source):
    """保留每个 T 级别独立编号。特殊兵装和普通装备的数字编号分属两个表。"""
    entries = source.split('p.equip_data = {', 1)[1].split('p.equip_type = {', 1)[0]
    pattern = re.compile(
        r'\{\s*id = (\d+),\s*name = "([^"]+)",(?:\s*displayname= "([^"]+)",)?'
        r'\s*type = (\d+),(?:\s*ship_type = \d+,)?\s*nationality = (\d+),'
        r'\s*sub_equips = \{(.*?)\n\t\}', re.S)
    sub = re.compile(r'\{\s*tech = (\d+), rarity = (\d+), id = (\d+)\s*\}')
    result = []
    for group, name, alias, kind, nation, variants in pattern.findall(entries):
        for level, rarity, code in sub.findall(variants):
            result.append((int(group), name, alias, int(kind), int(nation), int(level), int(rarity), int(code)))
    if not result or len(result) != entries.count('tech = '):
        raise ValueError('装备模块存在未识别的记录')
    return result


def plain(part):
    return re.sub(r'\s+', ' ', unescape(re.sub('<[^>]*>', ' ', part))).strip()


def parse_augments(source):
    """从兵装图鉴提取属性与首个专属舰娘链接，跳过技能描述中的其他角色链接。"""
    rows = {}
    for row in re.findall(r'<tr[^>]+data-param0[^>]*>.*?</tr>', source, re.S):
        cells = re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)
        name = plain(cells[0])
        if len(cells) != 6 or name in rows:
            raise ValueError(f'特殊兵装行异常 {name}')
        stats = {}
        for cell in cells[1:4]:
            value = plain(cell)
            if value == '-':
                continue
            match = re.fullmatch(r'(\S+) (?:初始：(\d+) 强满：(\d+) 改装：(\d+)|(\d+))', value)
            if not match:
                raise ValueError(f'{name} 无法识别的属性 {value}')
            attr, base, maximum, bonus, fixed = match.groups()
            stats[attr] = {'base': int(base or fixed), 'max': int(maximum or fixed),
                           'bonus': int(bonus) if bonus else None}
        owner = re.search(r'<a [^>]*title="([^"]*)"', cells[5].split('<br', 1)[0])
        hulls = re.search(r'data-param1="([^"]+)"', row)[1]
        rows[name] = (stats, unescape(owner[1]) if owner else None, set(re.split(r', ?', hulls)))
    return rows


def make_records(module, augments, catalog):
    augments = parse_augments(augments)
    result, seen, covered = [], set(), set()
    for group, name, alias, kind, nation, tier, rarity, code in parse_module(module):
        special = kind >= 100
        item_type = 'augment' if special else 'equipment'
        title = (alias or name).replace('μ兵装三期', 'Μ兵装三期') + 'T' + str(tier)
        if (item_type, code) in seen or title in covered:
            raise ValueError(f'编号或标题重复 {title} {code}')
        seen.add((item_type, code))
        covered.add(title)
        row = catalog.get(title)
        color = COLORS[rarity + int(special)]
        ship_types, owner, stats = [], None, {}
        faction, category = FACTIONS[nation], TYPES[kind]
        if row:
            if row['稀有度'] != [color]:
                raise ValueError(f'稀有度异常 {title}')
            if row['所属阵营']:
                faction = row['所属阵营'][0]
            if row['类型'] == ['絮库夫炮']:
                category = '絮库夫炮'
            # 同名的防空炮和驱逐炮会让图鉴查询按组名返回错误编号。
            if int(row['装备ID'][0]) != code and (title, code) != ('双联装134mm高炮T0', 26640):
                raise ValueError(f'图鉴与模块的编号冲突 {title}')
            for text in row['适用舰种']:
                for token in re.split(r'[,，、\s]+', text):
                    if token and token != '{{{副武器适用}}}' and token not in ship_types:
                        ship_types.append(token)
        if special:
            stats, owner, hulls = augments.pop(title)
            if hulls != set(ship_types) or bool(owner) != (kind == 102):
                raise ValueError(f'兵装适用条件不一致 {title}')
        record = {
            'kind': item_type, 'id': code, 'group_id': group, 'name': name, 'tech': tier,
            'aliases': [alias] if alias else [], 'category': category, 'type_id': kind,
            'rarity': RARITY[color], 'color': color, 'rarity_id': rarity, 'faction': faction,
            'nationality': nation, 'wiki_title': title, 'wiki_url': WIKI + quote(title if row else MODULE),
            'in_catalog': row is not None, 'ship_types': ship_types, 'exclusive_ship': owner,
            'wiki_id': row['装备ID'][0] if row else None,
        }
        if special:
            record['augment_stats'] = stats
        result.append(record)
    if augments or catalog.keys() - covered:
        raise ValueError(f'未关联的图鉴条目 {set(augments) | (catalog.keys() - covered)}')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=CACHE)
    parser.add_argument('--refresh', action='store_true', help='更新所有汇总表缓存')
    parser.add_argument('--output', type=Path, default=CACHE / 'catalog.json')
    args = parser.parse_args()
    sources, module, special, catalog = load_sources(args.cache, args.refresh)
    records = make_records(module, special, catalog)
    counts = {'total': len(records), 'in_catalog': len(catalog), **Counter(s['kind'] for s in records),
              'exclusive': sum(bool(s['exclusive_ship']) for s in records)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    dump(args.output, {'sources': sources, 'counts': counts, 'records': records})
    print(counts)


if __name__ == '__main__':
    main()
