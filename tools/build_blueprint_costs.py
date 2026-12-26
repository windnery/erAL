"""从固定版国服设计图表提取本港已收录装备的合成张数和资金。只读数值，不执行外部脚本。"""

import argparse
import json
import re
from pathlib import Path
from urllib.request import urlopen


RESEARCH = Path(__file__).resolve().parents[1] / 'data' / 'research'
TARGET = RESEARCH / 'blueprint_costs.json'
# 与 tools/export_wiki_equipment.py 使用同一版装备编号。
REVISION = '3723e0fd72b670d21844351f9adfebbcf05af524'
SOURCE = (f'https://raw.githubusercontent.com/AzurLaneTools/AzurLaneLuaScripts/{REVISION}'
          '/CN/sharecfg/compose_data_template.lua')


def build(text, items):
    """以成品编号关联本港目录。图纸编号只用来校验源表完整性。"""
    index = re.search(r'pg\.compose_data_template\.all\s*=\s*\{([\d,\s]+)\}', text)
    if not index:
        raise ValueError('缺少设计图索引')
    declared = [int(value) for value in re.findall(r'\d+', index[1])]
    seen, costs = set(), {}
    pattern = r'pg\.base\.compose_data_template\[(\d+)\]\s*=\s*\{([^{}]*)\}'
    for key, body in re.findall(pattern, text):
        number = int(key)
        fields = re.findall(r'^\s*(\w+)\s*=\s*(\d+),?\s*$', body, re.M)
        row = {name: int(value) for name, value in fields}
        if (len(fields) != 5 or set(row) != {'id', 'equip_id', 'material_id', 'material_num', 'gold_num'}
                or min(row.values()) <= 0 or row['id'] != number or row['material_id'] != number):
            raise ValueError(f'设计图 {key} 的编号、张数或费用无效')
        product = f"equip_{row['equip_id']}"
        if number in seen or product in costs:
            raise ValueError(f'设计图 {key} 或成品 {product} 重复')
        seen.add(number)
        costs[product] = {'count': row['material_num'], 'money': row['gold_num']}
    if not seen or len(declared) != len(seen) or set(declared) != seen:
        raise ValueError('设计图索引与实际条目不一致')
    return {key: costs[key] for key in sorted(costs) if key in items}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, help='离线使用同版本的国服设计图表')
    parser.add_argument('--check', action='store_true', help='只核对当前数据，不写入文件')
    args = parser.parse_args()
    if args.source:
        text = args.source.read_text(encoding='utf-8')
    else:
        with urlopen(SOURCE, timeout=60) as response:
            text = response.read().decode('utf-8')
    items = json.loads((RESEARCH / 'ship_gear.json').read_text(encoding='utf-8'))['items']
    costs = build(text, items)
    if not costs:
        raise ValueError('没有匹配本港装备的设计图，请核对来源与成品编号')
    lines = [f'  "{key}": ' + json.dumps(row) for key, row in costs.items()]
    data = '{\n' + ',\n'.join(lines) + '\n}\n'
    if args.check:
        if TARGET.read_text(encoding='utf-8') != data:
            raise SystemExit('本港合成表与国服资料不一致，请重新生成后复核差异')
    else:
        TARGET.write_text(data, encoding='utf-8', newline='\n')
    print(f'已{"核对" if args.check else "导出"} {len(costs)} 件本港舰装的设计图合成费用。')


if __name__ == '__main__':
    main()
