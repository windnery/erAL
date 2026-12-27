"""从离线舰娘资料提取角色页的属性模板。游戏和安卓包仅读取生成的小表。"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'reference/azurlane'
DATA = ROOT / 'data'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def build():
    fleet = {s['wiki_title']: s['eral_id'] for s in read(SOURCE / 'index.json')['ships'] if s['eral_id']}
    fleet.update({s['name']: s['id'] for s in read(DATA / 'research_projects.json')})
    profiles = read(DATA / 'research/ship_gear.json')['ships']
    if set(fleet.values()) != set(profiles) or len(fleet) != len(profiles):
        raise ValueError('属性模板与舰装名单不符')
    result = {}
    for title, key in fleet.items():
        entry = read(SOURCE / 'ships' / (title + '.json'))
        stats = entry['stats']
        stages = stats['stage_overrides']
        result[key] = {}
        for variant in profiles[key]:
            refit = variant == 'retrofit'
            if refit and not entry['retrofit']:
                raise ValueError(f'{title} 缺少改造资料')
            # 与舰装栏一致，原生使用满破面板。改造专表直接覆盖零破，不再叠加三破差异。
            stage = 'g3' if refit and 'g3' in stages else '3'
            def values(group):
                return {**stats.get(group, {}), **stages[stage].get(group, {})}

            base = values('base')
            # 油耗是每艘舰的出击费用，独立于十二项成长属性。
            oil = values('oil').get('最终')
            if type(oil) is not int or oil <= 0:
                raise ValueError(f'{title} 的 {variant} 模板缺少有效油耗')
            panel = {'base': base, 'growth': values('growth_per_1000'), 'oil': oil}
            for name, group in [('extra', 'extra_growth_after_100_per_1000'), ('refit', 'retrofit_bonus')]:
                if name == 'refit' and not refit:
                    continue
                # 不计入资料中的汇总项“综合性能”。
                additions = {k: v for k, v in values(group).items() if k in base and v}
                if additions:
                    panel[name] = additions
            result[key][variant] = panel
    return result


if __name__ == '__main__':
    panels = build()
    lines = [f'  "{key}": ' + json.dumps(value, ensure_ascii=False) for key, value in panels.items()]
    (DATA / 'research/ship_panels.json').write_text(
        '{\n' + ',\n'.join(lines) + '\n}\n', encoding='utf-8', newline='\n')
    print(f'已导出 {len(panels)} 名舰娘的战斗属性模板。')
