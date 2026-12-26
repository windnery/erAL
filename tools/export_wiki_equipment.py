"""合并装备图鉴、国服公开参数表与逐舰装备栏，输出独立、可离线查阅的参考资料。"""

import argparse
import json
import re
from collections import Counter
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / 'reference/azurlane'
TARGET = REFERENCE / 'equipment'
SOURCE = ROOT / 'build/equipment-source'
REVISION = '3723e0fd72b670d21844351f9adfebbcf05af524'
REPO = 'AzurLaneTools/AzurLaneLuaScripts'
TABLES = ('equip_data_statistics', 'equip_data_template', 'spweapon_data_statistics',
          'weapon_property', 'bullet_template', 'aircraft_template')
ATTRS = {'cannon': '炮击', 'air': '航空', 'antiaircraft': '防空', 'torpedo': '雷击',
         'durability': '耐久', 'hit': '命中', 'dodge': '机动', 'antisub': '反潜',
         'speed': '航速', 'reload': '装填', 'luck': '幸运', 'raid_distance': '狩猎范围', 'oxy_max': '氧气'}
AMMO = {1: '穿甲弹', 2: '高爆弹', 3: '通常弹', 4: '声导鱼雷', 6: '三式弹', 7: '半穿甲弹',
        8: '深水炸弹', 11: '导弹'}
AIR = {7, 8, 9, 12, 15}

# 以下九件在固定版武器参数表缺失，逐页核对各自 Wiki 修订版，顺序为轻、中、重甲。
WIKI_ARMOR = {
    5680: (408419, [130, 100, 80]), 11280: (413441, [120, 60, 60]),
    22300: (413557, [155, 105, 65]), 22320: (413556, [155, 105, 65]),
    24420: (408417, [140, 110, 90]), 31320: (405417, [120, 60, 60]),
    34340: (429174, [45, 140, 135]), 35280: (428802, [80, 100, 130]),
    91400: (408093, [100, 55, 25]),
}


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n',
                    encoding='utf-8', newline='\n')


def load_table(folder, name):
    """只读数字、短字段和编号集合，不加载或执行外部脚本。"""
    file = folder / (name + '.lua')
    if not file.is_file():
        url = f'https://raw.githubusercontent.com/{REPO}/{REVISION}/CN/sharecfgdata/{file.name}'
        request = Request(url, headers={'User-Agent': 'erAL-reference/1.0'})
        with urlopen(request, timeout=90) as response:
            raw = response.read()
        if not raw.startswith(f'_G.pg.base.{name}['.encode()):
            raise ValueError(f'无效参数表 {name}')
        folder.mkdir(parents=True, exist_ok=True)
        file.write_bytes(raw)
    text = file.read_text(encoding='utf-8')
    pattern = rf'^_G\.pg\.base\.{name}\[(\d+)\] = \{{\n(.*?)^\}}'
    table = {int(k): v for k, v in re.findall(pattern, text, re.S | re.M)}
    if not table or len(table) != text.count(f'_G.pg.base.{name}['):
        raise ValueError(f'{name} 条目有缺失或编号冲突')
    return table


def number(text):
    return float(text) if '.' in text else int(text)


def field(row, name):
    found = re.search(rf'^\t{name} = (.*?),?$', row, re.M)
    if found:
        value = found[1].strip('"')
        return number(value) if re.fullmatch(r'-?\d+(?:\.\d+)?', value) else value
    return None


def numbers(row, name):
    result = re.search(rf'^\t{name} = \{{(.*?)\}}', row, re.M | re.S)
    return [number(v) for v in re.findall(r'-?\d+(?:\.\d+)?', result[1])] if result else []


def inherited(table, code):
    """强化表仅记录覆盖字段。先查本级，再查它明确引用的基础级。"""
    chain, seen = [], set()
    while code and code in table:
        if code in seen:
            raise ValueError(f'循环引用 {code}')
        seen.add(code)
        row = table[code]
        chain.append(row)
        code = field(row, 'base')
    return '\n'.join(chain)


def maximum(table, code):
    """通用兵装 T1 的下一个档次 T2 是另一条记录，不算作 T1 的强化。"""
    level = 0
    current = code
    while True:
        nxt = field(table[current], 'next')
        if not nxt or field(table[nxt], 'base') != code:
            return current, level
        if field(table[nxt], 'level') != level + 2 or field(table[nxt], 'prev') != current:
            raise ValueError(f'强化编号不连续 {code} → {nxt}')
        current, level = nxt, level + 1


def attributes(row):
    values = {}
    for i in range(1, 4):
        key = field(row, 'attribute_' + str(i))
        if key:
            values[ATTRS[key]] = field(row, 'value_' + str(i))
    return values


def projectile_ratios(weapon, bullets):
    rates = set()
    for idx in numbers(weapon, 'bullet_ID'):
        row = inherited(bullets, idx)
        ratios = numbers(row, 'damage_type')
        if len(ratios) == 3:
            rates.add(tuple(round(x * 100, 4) for x in ratios))
    return rates


def weapon_view(row, equipment, tables):
    """读取直接武器或飞机的挂载，不把武器内部装填参数当作秒数。"""
    kind = equipment['type_id']
    weapons, bullets = tables['weapon_property'], tables['bullet_template']
    weapon_ids = numbers(row, 'weapon_id')
    data, ratios = {}, set()
    if not weapon_ids:
        return data, ratios
    ammo = field(row, 'ammo')
    if ammo in AMMO:
        data['弹种'] = AMMO[ammo]
    elif kind in (5, 13) and ammo == 5:
        data['弹种'] = '通常鱼雷'
    damage = field(row, 'damage')
    if damage:
        data['伤害'] = damage.replace('<[WAVE]>', ' / 轮').replace(' x ', ' × ')
    if kind in AIR:
        # 航空装备的第二个武器可为自动迎击用的不同配置。此处展示第一组主动出击挂载。
        plane = inherited(tables['aircraft_template'], weapon_ids[0])
        for key, name in (('max_hp', '飞机基础耐久'), ('speed', '飞机速度')):
            if field(plane, key) is not None:
                data[name] = field(plane, key)
        for n, idx in enumerate(numbers(plane, 'weapon_ID'), start=1):
            mounted = inherited(weapons, idx)
            if field(mounted, 'damage') is not None:
                data[f'挂载 {n} 单发伤害'] = field(mounted, 'damage')
            group = projectile_ratios(mounted, bullets)
            if len(group) == 1:
                data[f'挂载 {n} 对轻 / 中 / 重甲'] = ' / '.join(f'{v:g}%' for v in next(iter(group)))
        return data, ratios
    for idx in weapon_ids:
        weapon = inherited(weapons, idx)
        corrected = field(weapon, 'corrected')
        if corrected is not None:
            data['伤害补正'] = str(corrected) + '%'
        if kind not in (6, 21):
            ratios.update(projectile_ratios(weapon, bullets))
    return data, ratios


def enrich_equipment(item, tables):
    stats = tables['equip_data_statistics']
    templates = tables['equip_data_template']
    code = item['id']
    top, level = maximum(templates, code)
    base, maximum_row = stats[code], inherited(stats, top)
    if field(base, 'type') != item['type_id'] or field(maximum_row, 'base') != code:
        raise ValueError(f'装备分类或强化编号不一致 {code}')
    item['stats'] = {'base': attributes(base), 'max': attributes(maximum_row), 'max_level': level}
    item['forbidden_type_ids'] = numbers(templates[code], 'ship_type_forbidden')
    item['main_type_ids'] = numbers(base, 'part_main')
    item['secondary_type_ids'] = numbers(base, 'part_sub')
    start, rates = weapon_view(base, item, tables)
    end, final_rates = weapon_view(maximum_row, item, tables)
    if rates != final_rates:
        raise ValueError(f'强化改变了对甲修正，请单独核对 {code}')
    armor = list(next(iter(rates))) if len(rates) == 1 else None
    if not rates and code in WIKI_ARMOR:
        item['armor_wiki_revision'], armor = WIKI_ARMOR[code]
        item['notes'].append('对甲修正来自该装备的 Wiki 单页。')
    if item['type_id'] in AIR:
        item['notes'].append('按首组出击挂载分别列出单发数值，不合计多种弹药的伤害。')
    item['weapon'] = {'base': start, 'max': end, 'armor_modifiers': armor} if start or end else None
    return base


def enrich_augment(item, tables):
    data = tables['spweapon_data_statistics']
    base = data[item['id']]
    _, level = maximum(data, item['id'])
    item['stats'] = {'base': {}, 'max': {}, 'max_level': level}
    for key, values in item['augment_stats'].items():
        item['stats']['base'][key] = values['base']
        item['stats']['max'][key] = values['max']
        if values['bonus']:
            item['notes'].append(f"改装可额外增加{key} {values['bonus']}。")
    item['weapon'] = None
    item['forbidden_type_ids'] = []
    return base


def compatible(item, slots):
    """逐舰逐形态核对普通槽位及禁用表，专属兵装只按所有者处理。"""
    forbidden = set(item['forbidden_type_ids'])
    types = slots['ship_types']
    item['forbidden_ship_types'] = [types[str(i)] for i in sorted(forbidden) if str(i) in types]
    item['wiki_ship_types'] = item['ship_types']
    item['ship_types'], item['eligible_ships'], item['retrofit_only_ships'] = [], [], []
    special = item['kind'] == 'augment'
    owner = item['exclusive_ship']
    if owner and owner not in slots['ships']:
        raise ValueError(f'专属舰娘未收录 {owner}')
    usable = set(item['wiki_ship_types'])
    if '导驱' in usable:
        usable.update(('导驱先锋', '导驱主力'))
    for title, record in slots['ships'].items():
        if owner and title != owner:
            continue
        stages = []
        for stage, hull in record['variants'].items():
            if special:
                allowed = owner is not None or hull['type'] in usable
            else:
                allowed = hull['type_id'] not in forbidden and any(
                    item['type_id'] in slot for slot in hull['slots'])
            if allowed:
                stages.append(stage)
                if hull['type'] not in item['ship_types']:
                    item['ship_types'].append(hull['type'])
        if stages:
            item['eligible_ships'].append(title)
            if all(stage.startswith('retrofit') for stage in stages):
                item['retrofit_only_ships'].append(title)
    if owner and set(item['ship_types']) != usable:
        item['notes'].append('按专属舰娘身份核对，图鉴的舰种筛选和实际形态有差异。')


def compatibility(slots):
    labels = slots['equipment_types']
    rows = []
    for kind, info in slots['by_ship_type'].items():
        rows.append({'ship_type': kind, 'sample_count': info['count'],
                     'common': [labels[str(i)] for i in info['common']],
                     'exceptions': [labels[str(i)] for i in info['partial']],
                     'examples': {labels[i]: list(dict.fromkeys(v)) for i, v in info['examples'].items()},
                     'note': '按满破和改造的普通装备栏统计，同人同型同栏只计一次。具体装备还要核对禁用舰种。'})
    return rows


def make_item(row, tables, slots):
    item = {**row, 'key': f"{row['kind']}_{row['id']}", 'aliases': list(row['aliases']), 'notes': []}
    if not item['in_catalog']:
        item['notes'].append('仅在 Wiki 数据模块中列出，未列入当前装备图鉴。不能据此判断是否可获取。')
    if item['wiki_id'] and int(item['wiki_id']) != item['id']:
        item['notes'].append('图鉴筛选返回同名装备组编号，实际编号以具体档次和类别为准。')
    first = enrich_equipment(item, tables) if item['kind'] == 'equipment' else enrich_augment(item, tables)
    if field(first, 'tech') != item['tech'] or field(first, 'rarity') != item['rarity_id']:
        raise ValueError(f"装备档次或稀有度不符 {item['key']}")
    alt = field(first, 'name')
    if alt and alt not in (item['name'], *item['aliases']) and not re.search(r'[<>{}]', alt):
        item['aliases'].append(alt)
    compatible(item, slots)
    return item


def export(catalog, slots, tables, output):
    records = [make_item(row, tables, slots) for row in catalog['records']]
    if not records or len(records) != len({r['key'] for r in records}):
        raise ValueError('装备编号重复或缺少记录')
    counts = dict(catalog['counts'])
    counts['by_category'] = dict(Counter(r['category'] for r in records))
    counts['with_armor_modifiers'] = sum(bool((r.get('weapon') or {}).get('armor_modifiers')) for r in records)
    sources = {**catalog['sources'], 'slots': '../ship_slots.json'}
    for name in TABLES:
        sources[name] = f'https://github.com/{REPO}/blob/{REVISION}/CN/sharecfgdata/{name}.lua'
    index = {'counts': counts, 'sources': sources,
             'retrieved_at': parsedate_to_datetime(sources['equipment.html']['retrieved_at']).isoformat(),
             'items': [], 'equipment_types': slots['equipment_types'], 'compatibility': compatibility(slots)}
    folder = output / 'items'
    folder.mkdir(parents=True, exist_ok=True)
    stale = {path.stem for path in folder.glob('*.json')} - {r['key'] for r in records}
    if stale:
        raise ValueError(f'目录有旧编号，请先检查未收录的装备 {sorted(stale)}')
    for item in records:
        filename = item['key'] + '.json'
        summary = {k: item[k] for k in ('key', 'kind', 'id', 'name', 'tech', 'category', 'rarity',
                                       'faction', 'in_catalog', 'wiki_title', 'exclusive_ship')}
        index['items'].append({**summary, 'file': 'items/' + filename})
        dump(folder / filename, item)
    dump(output / 'index.json', index)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalog', type=Path, default=ROOT / 'build/wiki-equipment-cache/catalog.json')
    parser.add_argument('--slots', type=Path, default=REFERENCE / 'ship_slots.json')
    parser.add_argument('--source', type=Path, default=SOURCE)
    parser.add_argument('--output', type=Path, default=TARGET)
    args = parser.parse_args()
    tables = {name: load_table(args.source, name) for name in TABLES}
    print(export(read(args.catalog), read(args.slots), tables, args.output))


if __name__ == '__main__':
    main()
