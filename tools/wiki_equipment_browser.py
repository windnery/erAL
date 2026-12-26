"""按总索引核对单件装备档案，生成不依赖服务器的离线查询页。"""

import json
import os
from pathlib import Path
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[1]
EQUIPMENT = ROOT / 'reference/azurlane/equipment'
OUTPUT = ROOT / 'build/wiki-equipment/装备资料.html'


def build_page(equipment=EQUIPMENT, output=OUTPUT):
    """读取本地档案。只接受索引中指向本目录的装备及国服 Wiki 链接。"""
    index = json.loads((equipment / 'index.json').read_text(encoding='utf-8'))
    folder = (equipment / 'items').resolve()
    items = []
    seen = set()
    for entry in index['items']:
        path = (equipment / entry['file']).resolve()
        if not path.is_relative_to(folder) or path.suffix != '.json':
            raise ValueError(f'档案超出装备目录 {path}')
        item = json.loads(path.read_text(encoding='utf-8'))
        if item['key'] in seen or any(entry[k] != item[k] for k in ('key', 'name')):
            raise ValueError(f'装备索引重复或与档案不一致 {path}')
        seen.add(item['key'])
        if item.get('wiki_url') and not item['wiki_url'].startswith('https://wiki.biligame.com/blhx/'):
            raise ValueError(f'未知装备来源 {path}')
        if path.drive.casefold() == output.parent.resolve().drive.casefold():
            item['file'] = quote(Path(os.path.relpath(path, output.parent)).as_posix())
        else:
            item['file'] = path.as_uri()
        for key in ('aliases', 'ship_types', 'notes', 'eligible_ships',
                    'forbidden_ship_types', 'retrofit_only_ships'):
            item[key] = item.get(key) or []
        if not item.get('stats'):
            item['stats'] = {'base': {}, 'max': {}}
        items.append(item)
    if not items:
        raise ValueError('装备索引为空')
    data = {
        'date': str(index.get('retrieved_at') or '')[:10], 'items': items,
        'compatibility': index.get('compatibility', []),
        'equipment_types': index.get('equipment_types', {}),
    }
    template = Path(__file__).with_suffix('.html').read_text(encoding='utf-8')
    # 不能让装备名或来源中的尖括号截断数据标签。
    raw = json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    page = template.replace('<!--EQUIPMENT_DATA-->', raw.replace('<', r'\u003c'))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page, encoding='utf-8', newline='\n')
    return len(items)


if __name__ == '__main__':
    print(f'已收录 {build_page()} 件装备，离线查询页位于 {OUTPUT}')
