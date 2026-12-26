"""把参考目录中的舰娘档案打包成可以离线打开的单页查询工具。"""

import json
import os
from pathlib import Path
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[1]
ROSTER = ROOT / 'reference/azurlane'
RESEARCH = ROOT / 'data/research_projects.json'
OUTPUT = ROOT / 'build/wiki-roster/舰娘资料.html'


def build_page(roster=ROSTER, output=OUTPUT):
    index = json.loads((roster / 'index.json').read_text(encoding='utf-8'))
    projects = {p['name']: p for p in json.loads(RESEARCH.read_text(encoding='utf-8'))}
    ships = []
    for item in index['ships']:
        path = (roster / item['file']).resolve()
        if not path.is_relative_to((roster / 'ships').resolve()):
            raise ValueError(f'档案超出舰娘目录 {path}')
        ship = json.loads(path.read_text(encoding='utf-8'))
        if any(item[k] != ship[k] for k in ('wiki_title', 'catalog_id', 'ship_id')):
            raise ValueError(f'索引和档案的舰娘信息不一致 {path}')
        if not ship['wiki_url'].startswith('https://wiki.biligame.com/blhx/'):
            raise ValueError(f'未知 Wiki 链接 {path}')
        # 科研舰仅在查询页补充本地身份，保留参考档案的常规舰映射。
        project = projects.get(ship['wiki_title'])
        if project:
            if ship['eral_id'] or ship['faction'] != project['faction']:
                raise ValueError(f'科研舰与参考档案不一致 {path}')
            ship['research_id'] = project['id']
        # Windows 临时目录可能和仓库在不同盘符，此时不能计算相对路径。
        if path.drive.casefold() == output.parent.resolve().drive.casefold():
            ship['file'] = quote(Path(os.path.relpath(path, output.parent)).as_posix())
        else:
            ship['file'] = path.as_uri()
        ships.append(ship)
    data = {'date': index['sources']['catalog.html']['retrieved_at'][:10], 'ships': ships}
    template = Path(__file__).with_suffix('.html').read_text(encoding='utf-8')
    # 只嵌入 JSON，不允许档案中的字符提前结束数据标签。
    raw = json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    page = template.replace('<!--ROSTER_DATA-->', raw.replace('<', r'\u003c'))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page, encoding='utf-8', newline='\n')
    return len(ships)


if __name__ == '__main__':
    print(f'已收录 {build_page()} 名舰娘，离线查询页位于 {OUTPUT}')
