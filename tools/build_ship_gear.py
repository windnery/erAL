"""用装备图鉴、逐舰栏位与研发路线生成舰装和配方。游戏运行时不依赖参考资料。"""

import json
from graphlib import TopologicalSorter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'reference/azurlane'
DATA = ROOT / 'data'
WORKSHOP = DATA / 'research/workshop.json'
ROUTES = Path(__file__).with_name('gear_routes.json')

# 沿用原白鹰两步的材料和收费。金、彩装备也只消耗本作能采购的材料。
COSTS = {
    '稀有': (50, {'steel_basic': 12, 'explosive_basic': 9, 'rubber_natural': 9}),
    '精锐': (400, {'steel_fine': 18, 'explosive_b': 15, 'rubber_synthetic': 15}),
    '超稀有': (1500, {'steel_fine': 30, 'explosive_b': 24, 'rubber_synthetic': 24}),
    '海上传奇': (4000, {'steel_fine': 60, 'explosive_b': 48, 'rubber_synthetic': 48}),
}


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def build_recipes(source, boxes):
    """每次消耗一件前置。多路汇合用备选配方，绝不能把多个前置合并收费。"""
    catalog = {row['id']: row for row in read(SOURCE / 'equipment/index.json')['items']
               if row['kind'] == 'equipment' and row['in_catalog']}
    recipes, dependencies = {}, TopologicalSorter()
    for faction, trees in source['routes'].items():
        for category, pairs in trees.items():
            # 港区没有潜艇栏位。鸢尾巡洋线跳过絮库夫专用炮，接回可装的重巡炮。
            if category == '潜艇鱼雷':
                continue
            roots = {a for a, b in pairs} - {b for a, b in pairs}
            for number in sorted(roots):
                if number in boxes:
                    continue
                if faction in source['box_items']:
                    raise ValueError(f'{faction}研发起点没有入箱 {number}')
                price, materials = COSTS[catalog[number]['rarity']]
                recipes[f'equip_{number}'] = {
                    'faction': faction, 'category': category, 'money': price,
                    'inputs': dict(materials),
                    'note': '本港没有该阵营科技箱，可直接用材料研制这件起始装备。',
                }
            for before, number in pairs:
                if number == 7340:
                    continue
                price, materials = COSTS[catalog[number]['rarity']]
                variant = {'faction': faction, 'category': category, 'money': price}
                if before == 7340:
                    before = 90800
                    variant['note'] = '本港暂未开放潜艇装备，改用单装155mm副炮直接研制。'
                variant['inputs'] = {f'equip_{before}': 1, **materials}
                key = f'equip_{number}'
                if key in recipes:
                    recipes[key].setdefault('alternatives', []).append(variant)
                else:
                    recipes[key] = variant
                dependencies.add(number, before)
    for number in dependencies.static_order():
        if number not in boxes and f'equip_{number}' not in recipes:
            raise ValueError(f'没有来源的前置装备 {number}')
    return recipes


def build_tables():
    source = read(ROUTES)
    boxes = {number: faction for faction, ids in source['box_items'].items() for number in ids}
    if len(boxes) != sum(map(len, source['box_items'].values())):
        raise ValueError('同一件舰装重复配置了科技箱来源')
    workshop = read(WORKSHOP)
    workshop['recipes'] = build_recipes(source, boxes)
    slots = read(SOURCE / 'ship_slots.json')
    types = slots['equipment_types']
    fleet = {s['wiki_title']: s['eral_id'] for s in read(SOURCE / 'index.json')['ships'] if s['eral_id']}
    fleet.update({s['name']: s['id'] for s in read(DATA / 'research_projects.json')})
    fitted, items = {}, {}
    for title, key in fleet.items():
        profiles = slots['ships'][title]['variants']
        # 当前没有突破进度，原生舰使用满破栏位，改造后切换为改造栏位。
        fitted[key] = {
            stage: {'type': profile['type'], 'slots': profile['slots']}
            for stage, profile in profiles.items() if stage in ('full', 'retrofit')
        }
    if len(fitted) != len(fleet):
        raise ValueError('舰娘标识重复')
    for key in sorted({f'equip_{i}' for i in boxes} | workshop['recipes'].keys()):
        number = int(key.removeprefix('equip_'))
        row = read(SOURCE / f'equipment/items/equipment_{number}.json')
        if row['kind'] != 'equipment' or row['id'] != number or not row['in_catalog']:
            raise ValueError(f'普通装备图鉴中未找到 {key}')
        weapon = row['weapon'] or {}
        items[key] = {
            'name': row['wiki_title'], 'type_id': row['type_id'],
            'rarity': row['rarity'], 'category': types[str(row['type_id'])],
            'gear_faction': row['faction'],
            'forbidden': row['forbidden_ship_types'], 'stats': row['stats']['base'],
            'weapon': weapon.get('base', {}), 'armor': weapon.get('armor_modifiers'),
        }
        if number in boxes:
            expected = '通用' if row['faction'] == '其他' else row['faction']
            if expected != boxes[number] or row['rarity'] == '海上传奇':
                raise ValueError(f'科技箱阵营或稀有度错误 {key}')
            items[key]['box_faction'] = expected
        compatible = False
        for title, ship_id in fleet.items():
            allowed = any(
                variant['type'] not in items[key]['forbidden'] and
                any(row['type_id'] in cell for cell in variant['slots'])
                for variant in fitted[ship_id].values()
            )
            if allowed and title not in row['eligible_ships']:
                raise ValueError(f'{title} 的适配记录冲突 {key}')
            compatible |= allowed
        if not compatible:
            raise ValueError(f'本港没有舰娘能装配 {key}')
    return {'types': types, 'ships': fitted, 'items': items}, workshop


def build():
    return build_tables()[0]


def write_table(path, output):
    # 每条舰娘和装备单独一行，便于逐条审阅与比较变更。
    blocks = []
    for section, values in output.items():
        if not isinstance(values, dict):
            blocks.append(f'  "{section}": ' + json.dumps(values, ensure_ascii=False))
            continue
        rows = [f'    "{key}": ' + json.dumps(item, ensure_ascii=False) for key, item in values.items()]
        blocks.append(f'  "{section}": {{\n' + ',\n'.join(rows) + '\n  }')
    path.write_text('{\n' + ',\n'.join(blocks) + '\n}\n', encoding='utf-8', newline='\n')


if __name__ == '__main__':
    output, workshop = build_tables()
    write_table(DATA / 'research/ship_gear.json', output)
    write_table(WORKSHOP, workshop)
    print(f'已导出 {len(output["ships"])} 名舰娘、{len(output["items"])} 件舰装、'
          f'{len(workshop["recipes"])} 件可研发装备。')
