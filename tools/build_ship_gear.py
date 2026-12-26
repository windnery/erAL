"""用本地装备与逐舰栏位资料，生成本作开放的舰装小表。运行时不依赖 reference 目录。"""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'reference/azurlane'
DATA = ROOT / 'data'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def build():
    workshop = read(DATA / 'research/workshop.json')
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
    for key in sorted(workshop['gear_prices'].keys() | workshop['recipes'].keys()):
        number = int(key.removeprefix('equip_'))
        row = read(SOURCE / f'equipment/items/equipment_{number}.json')
        if row['kind'] != 'equipment' or row['id'] != number or not row['in_catalog']:
            raise ValueError(f'普通装备图鉴中未找到 {key}')
        weapon = row['weapon'] or {}
        items[key] = {
            'name': row['wiki_title'], 'type_id': row['type_id'],
            'rarity': row['rarity'], 'category': types[str(row['type_id'])],
            'forbidden': row['forbidden_ship_types'], 'stats': row['stats']['base'],
            'weapon': weapon.get('base', {}), 'armor': weapon.get('armor_modifiers'),
        }
        for title, ship_id in fleet.items():
            allowed = any(
                variant['type'] not in items[key]['forbidden'] and
                any(row['type_id'] in cell for cell in variant['slots'])
                for variant in fitted[ship_id].values()
            )
            if allowed and title not in row['eligible_ships']:
                raise ValueError(f'{title} 的适配记录冲突 {key}')
    return {'types': types, 'ships': fitted, 'items': items}


if __name__ == '__main__':
    output = build()
    path = DATA / 'research/ship_gear.json'
    # 每条舰娘和装备单独一行，便于逐条审阅与比较变更。
    blocks = []
    for section, values in output.items():
        rows = [f'    "{key}": ' + json.dumps(item, ensure_ascii=False) for key, item in values.items()]
        blocks.append(f'  "{section}": {{\n' + ',\n'.join(rows) + '\n  }')
    path.write_text('{\n' + ',\n'.join(blocks) + '\n}\n', encoding='utf-8', newline='\n')
    print(f'已导出 {len(output["ships"])} 名舰娘、{len(output["items"])} 件舰装。')
