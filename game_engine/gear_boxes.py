"""科技箱预览与开箱使用同一份稀有度和装备名单。"""

from collections import Counter, defaultdict
from random import choice, randrange

from game_engine.ship_gear import GEAR


# 品牌、各档出货率见 https://wiki.biligame.com/blhx/科技箱 。
# 资金按 https://wiki.biligame.com/blhx/军火商 中四个品牌的单箱物资原价结算。
BRANDS = {
    'uss': ('克洛希德', '白鹰'),
    'hms': ('威斯克', '皇家'),
    'ijn': ('藏王重工', '重樱'),
    'kms': ('伯鲁克', '铁血'),
}
TIERS = {
    1: ('普通', 80, {'普通': 100}),
    2: ('稀有', 400, {'稀有': 40, '普通': 60}),
    3: ('精锐', 2000, {'精锐': 25, '稀有': 75}),
    4: ('超稀有', 5000, {'超稀有': 15, '精锐': 85}),
}


def _catalog():
    """只有明确标记箱产的实装舰装入池，通用装备允许从任意品牌开出。"""
    boxes, sources = {}, defaultdict(list)
    for code, (brand, faction) in BRANDS.items():
        pools = defaultdict(list)
        for key, item in GEAR['items'].items():
            if item.get('box_faction') in (faction, '通用'):
                pools[item['rarity']].append(key)
        for tier, (rarity, price, rates) in TIERS.items():
            name = f'{brand}科技箱T{tier}'
            boxes[f'box_{code}_t{tier}'] = {
                'name': name, 'brand': brand, 'tier': tier, 'box_faction': faction,
                'is_tech_box': True, 'rarity': rarity, 'price': price, 'rates': rates,
                'pools': {grade: pools[grade] for grade in rates},
            }
            for grade in rates:
                for key in pools[grade]:
                    sources[key].append(name)
    return boxes, dict(sources)


BOXES, BOX_SOURCES = _catalog()


def _draw(box):
    """先按整百分比抽稀有度，再在同档内等概率抽一件。"""
    roll = randrange(100)
    for grade, rate in box['rates'].items():
        if roll < rate:
            return choice(box['pools'][grade])
        roll -= rate
    raise ValueError('科技箱掉落概率之和不足 100%')


def open_boxes(bag, key, count):
    """先核对整批请求与掉落池，生成完整结果后才结算库存。"""
    box = BOXES.get(key)
    if not box or type(count) is not int or not 1 <= count <= 99:
        return False, '请选择有效科技箱和开启数量', {}
    if bag.items.get(key, 0) < count:
        return False, '持有的科技箱不足', {}
    if not all(box['pools'].values()):
        return False, '科技箱暂无完整的掉落列表', {}
    drops = Counter(_draw(box) for _ in range(count))
    if not bag.take_items({key: count}):
        return False, '持有的科技箱不足', {}
    for item, number in drops.items():
        bag.gain_items(item, number)
    return True, f"已开启{box['name']} × {count}，获得 {count} 件舰装", dict(drops)
