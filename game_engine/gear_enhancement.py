"""按单件舰装的实际型号与强化等级核算费用、性能和强化部件来源。"""

import json
from collections import Counter

from data.data_loader import DATA_DIR


STEPS = json.loads((DATA_DIR / 'research/gear_enhancement.json').read_text(encoding='utf-8'))
# 旧档及新制装备仍沿用原编号。同型号同等级可叠放，研发配方只能拿到未强化的那一叠。
LEVELS = {key: (key, 0) for key in STEPS}
LEVELS.update({f'{key}+{level}': (key, level) for key, rows in STEPS.items()
               for level in range(1, len(rows) + 1)})

# 关卡按章内序号定向提供两类部件。T1～T3 的开放章按装备强化资料，数量为本作配置。
FAMILIES = ('通用', '主炮', '鱼雷', '防空炮', '舰载机')
ROUTES = {1: (1, 0), 2: (2, 3), 3: (4, 0), 4: (1, 3)}
TIERS = {1: (1, 2), 2: (3, 4), 3: (6, 8)}
ADVANCED_STAGE = '6-4'
ADVANCED_SUPPLIES = {**{f'plate_170{i}4': 10 for i in range(5)}, 'plate_17990': 1, 'plate_17991': 1}
SALVO_PERCENT = 1
AA_PER_LEVEL = 6


def _sources():
    sources = {}
    for family, name in enumerate(FAMILIES):
        stages = '、'.join(f'第 {n} 关' for n, groups in ROUTES.items() if family in groups)
        for tier, (chapter, _) in TIERS.items():
            sources[f'plate_170{family}{tier}'] = (f'{name}部件T{tier}', f'第 {chapter} 章起，每章{stages}。')
        sources[f'plate_170{family}4'] = (f'{name}部件T4', f'{ADVANCED_STAGE} 每日首胜。')
    for code, title in [('17990', '试作型突破部件'), ('17991', '特装型突破部件')]:
        sources['plate_' + code] = (title, f'{ADVANCED_STAGE} 每日首胜。')
    return sources


PARTS = _sources()


def enhancement_drops(stage, daily):
    """胜利预览和实际入库共用一份规则，沿用章末首胜的出发日和已领取记录。"""
    chapter, index = map(int, stage.split('-'))
    result = {f'plate_170{family}{tier}': count for family in ROUTES[index]
              for tier, (start, count) in TIERS.items() if chapter >= start}
    if stage == ADVANCED_STAGE and daily:
        result.update(ADVANCED_SUPPLIES)
    return result


def drop_text(stage, drops):
    """同类型的部件按档次合并，避免第六章一条战报占十多行。"""
    families = ROUTES[int(stage.split('-')[1])]
    kinds = '、'.join(FAMILIES[n] for n in families)
    quantities = [f'T{tier} 各 {drops[key]}' for tier in TIERS
                  if (key := f'plate_170{families[0]}{tier}') in drops]
    daily = ''
    if 'plate_17990' in drops:
        daily = (f"五类 T4 各 {drops['plate_17004']}，试作型突破部件 {drops['plate_17990']}，"
                 f"特装型突破部件 {drops['plate_17991']}")
    return {'regular': kinds + '　' + '　'.join(quantities), 'daily': daily}


def performance(base, key, level):
    """实装属性按逐级资料读取。齐射战斗不单独开火，武器强化按本作系数结算一次。"""
    detail = STEPS[key][level - 1] if level else base
    weapon = detail['weapon']
    aa = base['type_id'] in (6, 21)
    return {'level': level, 'stats': detail['stats'], 'weapon': weapon,
            'salvo': level * SALVO_PERCENT if weapon and not aa else 0,
            'aa': level * AA_PER_LEVEL if aa else 0}


def effect_text(salvo, aa):
    result = []
    if salvo:
        result.append(f'齐射威力 +{salvo}%')
    if aa:
        result.append(f'作战防空 +{aa}')
    return '　'.join(result)


def quote(item, base, funds, stock):
    """从当前等级累计到每个可选等级。客户端只能选择目标，不能提供价格或部件数量。"""
    key, level = LEVELS[item]
    rows = STEPS[key]
    materials, needed = {}, Counter()
    money = 0
    steps = [performance(base, key, level)]
    for target, row in enumerate(rows[level:], level + 1):
        money += row['money']
        for code, count in row['parts'].items():
            part = 'plate_' + code
            needed[part] += count
            title, source = PARTS[part]
            materials[part] = {'name': title, 'owned': stock.get(part, 0), 'source': source}
        affordable = funds >= money and all(stock.get(k, 0) >= n for k, n in needed.items())
        steps.append({**performance(base, key, target), 'money': money, 'parts': dict(needed),
                      'affordable': affordable})
    if base['type_id'] in (6, 21):
        rule = f'本港按整舰齐射结算。装舰后每级增加 {AA_PER_LEVEL} 点作战防空。'
    elif base['weapon']:
        rule = f'武器数据供对照。本港按整舰齐射结算，装舰后每级增加 {SALVO_PERCENT}% 齐射威力。'
    else:
        rule = '装舰后按强化后的属性计入舰娘面板。'
    return {'item': item, 'name': base['name'], 'type_id': base['type_id'], 'rarity': base['rarity'],
            'category': base['category'], 'gear_faction': base['gear_faction'], 'level': level,
            'max_level': len(rows), 'steps': steps, 'money': funds, 'materials': materials, 'rule': rule}
