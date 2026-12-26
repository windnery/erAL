"""把固定版本的国服数据与本地舰娘图鉴逐人核对，导出装备栏位。仅解析数字，不执行脚本。"""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'reference/azurlane'
CACHE = ROOT / 'build/wiki-slot-cache/slots_lua.json'
REV = '3723e0fd72b670d21844351f9adfebbcf05af524'
REPO = 'AzurLaneTools/AzurLaneLuaScripts'
FILE = 'CN/sharecfgdata/ship_data_template.lua'
TYPES = {
    1: '驱逐', 2: '轻巡', 3: '重巡', 4: '战巡', 5: '战列', 6: '轻航', 7: '航母', 8: '潜艇',
    10: '航战', 12: '维修', 13: '重炮', 17: '潜母', 18: '超巡', 19: '运输',
    20: '导驱先锋', 21: '导驱主力', 22: '风帆S', 23: '风帆V', 24: '风帆M',
}
EQUIPMENT = {
    1: '驱逐炮', 2: '轻巡炮', 3: '重巡炮', 4: '战列炮', 5: '水面鱼雷', 6: '防空炮',
    7: '战斗机', 8: '鱼雷机', 9: '轰炸机', 10: '设备', 11: '超巡炮', 12: '水上机',
    13: '潜艇鱼雷', 14: '反潜装备', 15: '反潜机', 17: '直升机', 18: '货物',
    20: '导弹', 21: '定时引信防空炮',
}


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def parse(text):
    """只保留舰娘和形态编号、舰种与五个装备栏允许的类型。"""
    result = []
    for part in text.split('_G.pg.base.ship_data_template[')[1:]:
        key = int(part.split(']', 1)[0])
        group = int(re.search(r'\n\tgroup_type = (\d+)', part)[1])
        kind = int(re.search(r'\n\ttype = (\d+)', part)[1])
        slots = []
        for i in range(1, 6):
            values = re.search(rf'equip_{i} = \{{([^}}]*)\}}', part)
            slots.append([int(s) for s in values[1].split(',') if s.strip()] if values else [])
        result.append([key, group, kind, *slots])
    if not result:
        raise ValueError('没有可用的装备栏数据')
    return result


def stage(row):
    key, _, kind, *slots = row
    if len(slots) != 5 or any(not slot or set(slot) - EQUIPMENT.keys() for slot in slots):
        raise ValueError(f'缺少或无法识别的装备栏 {key}')
    return {'id': key, 'type': TYPES[kind], 'type_id': kind, 'slots': slots}


def collect(rows):
    groups = defaultdict(dict)
    for row in rows:
        # 900xxx 是剧情或临时版本，不能覆盖同名正式角色。
        if row[0] // 1000 == 900:
            continue
        if row[0] in groups[row[1]]:
            raise ValueError(f'重复形态 {row[0]}')
        groups[row[1]][row[0]] = row
    ships, members = {}, defaultdict(list)
    for entry in read(BASE / 'index.json')['ships']:
        title = entry['wiki_title']
        hull = read(BASE / entry['file'])['details']['hull']
        key = hull.get('source_id', entry['ship_id'])
        group = groups[key // 10]
        base = stage(group[key])
        if base['type'] != entry['ship_type']:
            raise ValueError(f'初始舰种不一致 {title}')
        variants = {'initial': base}
        if len(group) > 1:
            for n, name in enumerate(('first', 'second', 'full'), 1):
                current = stage(group[key + n])
                if name == 'full' or current['slots'] != variants.get('second', variants.get('first', base))['slots']:
                    variants[name] = current
        elif key not in (100001, 100011, 100021):
            raise ValueError(f'缺少突破配置 {title}')
        full = variants.get('full', base)
        other = [stage(v) for i, v in group.items() if i // 10 != key // 10]
        if other and not entry['retrofit']:
            raise ValueError(f'未知改造配置 {title}')
        if entry['retrofit']:
            if not other:
                variants['retrofit'] = {**full, 'shared_with': 'full'}
            for form in other:
                name = 'retrofit_main' if form['type_id'] == 21 else 'retrofit'
                if name in variants:
                    raise ValueError(f'改造配置重复 {title}')
                variants[name] = form
            if (variants['retrofit']['type_id'] != 20 and
                    variants['retrofit']['type'] != entry['retrofit']['ship_type']):
                raise ValueError(f'改造舰种不一致 {title}')
        ships[title] = {'catalog_id': entry['catalog_id'], 'ship_id': entry['ship_id'], 'variants': variants}
        # 相同角色的同型同槽只统计一次。改造改变了槽位时按两种形态分别计数。
        seen = set()
        for form in [full, variants.get('retrofit'), variants.get('retrofit_main')]:
            if not form:
                continue
            signature = (form['type_id'], tuple(map(tuple, form['slots'])))
            if signature in seen:
                continue
            seen.add(signature)
            members[form['type']].append((title, {x for slot in form['slots'] for x in slot}))
    summary = {}
    for kind, available in members.items():
        types = [k for _, k in available]
        shared = set.intersection(*types)
        partial = set.union(*types) - shared
        summary[kind] = {
            'count': len(available), 'common': sorted(shared), 'partial': sorted(partial),
            'examples': {i: [title for title, options in available if i in options][:5] for i in sorted(partial)},
        }
    return {
        'sources': {'slot_rules': 'https://wiki.biligame.com/blhx/装备栏位与装备禁用舰种详解',
                    'hulls': 'https://wiki.biligame.com/blhx/舰船',
                    'templates': f'https://github.com/{REPO}/blob/{REV}/{FILE}'},
        'scope': '按满破和改造后的五个普通装备栏统计，同一人同舰种同槽位只计一次。'
                 '一破、二破仅在允许类型变化时单列。还要核对装备禁用舰种。特殊兵装另计。',
        'equipment_types': EQUIPMENT, 'ship_types': TYPES, 'by_ship_type': summary, 'ships': ships,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true', help='重新下载固定版本的公开属性表')
    parser.add_argument('--output', type=Path, default=BASE / 'ship_slots.json')
    args = parser.parse_args()
    if args.refresh or not CACHE.exists():
        url = f'https://raw.githubusercontent.com/{REPO}/{REV}/{FILE}'
        with urlopen(Request(url, headers={'User-Agent': 'erAL-reference/1.0'}), timeout=45) as response:
            rows = parse(response.read().decode('utf-8'))
    else:
        rows = read(CACHE)
    data = collect(rows)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(rows, separators=(',', ':')), encoding='utf-8')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # 每个角色单独占一行，便于复查和追踪后续资料的变化。
    ships = data.pop('ships')
    header = json.dumps(data, ensure_ascii=False, indent=2).rstrip()[:-2]
    lines = [f'    {json.dumps(key, ensure_ascii=False)}: {json.dumps(value, ensure_ascii=False)}'
             for key, value in ships.items()]
    output = header + ',\n  "ships": {\n' + ',\n'.join(lines) + '\n  }\n}\n'
    args.output.write_text(output, encoding='utf-8', newline='\n')
    print(f"已核对 {len(ships)} 名舰娘、{len(data['by_ship_type'])} 种舰种或战斗形态")


if __name__ == '__main__':
    main()
