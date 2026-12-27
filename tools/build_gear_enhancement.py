"""从离线图鉴采用的国服参数表生成本港各型号舰装的逐级强化费用与结果。"""

import json
import re

if __package__:
    from tools import export_wiki_equipment as wiki
else:
    import export_wiki_equipment as wiki


RESEARCH = wiki.ROOT / 'data/research'
TARGET = RESEARCH / 'gear_enhancement.json'


def part_cost(row):
    """只读本次消耗的二维数字表，保留同一步要求的普通部件与突破部件。"""
    match = re.search(r'^\ttrans_use_item = (\{\n.*?^\t\}),?$', row, re.M | re.S)
    if not match:
        raise ValueError('强化部件表缺失')
    pairs = json.loads(match[1].replace('{', '[').replace('}', ']'))
    parts = {}
    for key, count in pairs:
        if type(key) is not int or key <= 0 or str(key) in parts or type(count) is not int or count <= 0:
            raise ValueError('强化部件编号重复或数量无效')
        parts[str(key)] = count
    if not parts:
        raise ValueError('强化部件表为空')
    return parts


def build():
    items = wiki.read(RESEARCH / 'ship_gear.json')['items']
    tables = {name: wiki.load_table(wiki.SOURCE, name) for name in wiki.TABLES if name != 'spweapon_data_statistics'}
    costs = tables['equip_data_template']
    output = {}
    for key, item in items.items():
        current = int(key.removeprefix('equip_'))
        top, levels = wiki.maximum(costs, current)
        steps = []
        for _ in range(levels):
            # 费用在强化前的记录中。强化后的属性与武器参数需沿 base 引用补齐。
            before = costs[current]
            money = wiki.field(before, 'trans_use_gold')
            if type(money) is not int or money <= 0:
                raise ValueError(f'{key} 的强化费用无效，记录 {current}')
            current = wiki.field(before, 'next')
            after = wiki.inherited(tables['equip_data_statistics'], current)
            weapon, _ = wiki.weapon_view(after, item, tables)
            steps.append({'money': money, 'parts': part_cost(before),
                          'stats': wiki.attributes(after), 'weapon': weapon})
        if not steps or current != top:
            raise ValueError(f'{key} 的强化链不完整')
        output[key] = steps
    return output


if __name__ == '__main__':
    table = build()
    # 每个型号独占一行，数组第一个元素是升至 +1 的消耗及结果。
    rows = [f'  "{key}": ' + json.dumps(steps, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
            for key, steps in table.items()]
    TARGET.write_text('{\n' + ',\n'.join(rows) + '\n}\n', encoding='utf-8', newline='\n')
    print(f'已导出 {len(table)} 件舰装，共 {sum(map(len, table.values()))} 步强化。')
