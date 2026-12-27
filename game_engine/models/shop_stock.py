"""茗的超市按港区建设补充特色组合，按游戏时间轮换特卖，限量商品按天补货。"""
from bisect import bisect_right
from random import Random
from uuid import uuid4

from game_engine.models.port_calendar import FESTIVALS, port_date


DAILY_LIMITS = {'vegetable_seed': 6, 'rose_seedling': 4, 'fertilizer': 6, 'bird_feed': 3,
                'craft_kit': 12, 'care_kit': 4, 'festival_tea_box': 2, 'craft_box': 1}
HOME_OFFERS = ('fertilizer', 'bird_feed', 'rose_seedling', 'craft_kit', 'care_kit', 'vegetable_seed')
FOOD_OFFERS = ('royal_tea', 'ice_cola', 'caffe', 'rice', 'rice_fine', 'vegetable', 'vegetable_fine',
               'chicken', 'chicken_fine', 'seasoning', 'tea_black', 'tea_milk')
OFFER_END_HOURS = (12, 18, 24)
OFFER_COUNT = 3
# 折后单价按原价乘折数、向下取整。普通折扣为主，少量半价和一折。
OFFER_RATES = (9, 8, 7, 6, 5, 1)
OFFER_WEIGHTS = (30, 35, 20, 10, 4, 1)

# 组合只用常年出售、不限购的单品，结账沿用原价并按实际件数放入背包。
FACTION_BUNDLES = {
    'supply_eagle': ('白鹰', '野餐包', {'rice': 2, 'vegetable': 1, 'chicken': 1, 'seasoning': 1, 'ice_cola': 4}),
    'supply_royal': ('皇家', '下午茶包', {'royal_tea': 1, 'tea_black': 2, 'tea_milk': 2}),
    'supply_sakura': ('重樱', '饭团包', {'rice_fine': 1, 'vegetable_fine': 1}),
    'supply_ironblood': ('铁血', '值勤包', {'caffe': 2, 'ice_cola': 1}),
    'supply_dragon': ('东煌', '鸡肉饭包', {'rice_fine': 1, 'chicken_fine': 1, 'seasoning': 1}),
    'supply_northern': ('北方联合', '炖菜包', {'vegetable': 2, 'chicken': 1, 'seasoning': 1}),
}


def add_faction_bundles(available, port):
    """只组合当前货架上有的商品，查询和付款时均按本局已建港区与宿舍复核。"""
    for key, (faction, label, parts) in FACTION_BUNDLES.items():
        if not port.is_open(faction) or not parts.keys() <= available.keys():
            continue
        price = sum(available[item]['price'] * count for item, count in parts.items())
        contents = '、'.join(f"{available[item]['name']} ×{count}" for item, count in parts.items())
        available[key] = {
            'name': faction + label, 'faction': faction, 'bundle': parts.copy(),
            'price': price, 'desc': '购买后直接放入背包。' + contents + '。', 'order': len(available),
        }


def apply_shop_offers(available, clock):
    """原价组合包定价后，只改本次报价。重开柜台、读档或购买均不会重抽。"""
    slot = bisect_right(OFFER_END_HOURS, clock.hour)
    until = (clock.day - 1) * 1440 + OFFER_END_HOURS[slot] * 60
    for info in available.values():
        # 整车使用同一有效期，原价商品在下一时段也可能成为特卖品。
        info['offer_until'] = until
        # 旧界面原样回传 offer_day。早场兼容原日期，后两场带上时段，拒绝按过期报价成交。
        info['offer_day'] = clock.day if slot == 0 else f'{clock.day}/{slot}'

    rng = Random(f'eral-shop-{clock.day}')
    if slot == 0:
        # 早场保留原有每日八折商品，另选两款生活用品，不连续两天推荐前一天的主打品。
        index = (clock.day - 1) % len(HOME_OFFERS)
        featured = HOME_OFFERS[index]
        others = [key for key in HOME_OFFERS if key not in (featured, HOME_OFFERS[index - 1])]
        products = [featured, *rng.sample(others, OFFER_COUNT - 1)]
        rates = [8, *rng.choices(OFFER_RATES, OFFER_WEIGHTS, k=OFFER_COUNT - 1)]
    else:
        # 午场和晚场从同一份食材饮品名单中分段取货，当天不重复。
        products = rng.sample(FOOD_OFFERS, OFFER_COUNT * 2)
        rates = rng.choices(OFFER_RATES, OFFER_WEIGHTS, k=len(products))
        start = (slot - 1) * OFFER_COUNT
        products = products[start:start + OFFER_COUNT]
        rates = rates[start:start + OFFER_COUNT]
    for key, rate in zip(products, rates):
        if key in available:
            info = available[key]
            info['regular_price'] = info['price']
            info['price'] = max(1, info['price'] * rate // 10)


class ShopStock:
    """只保存各限量商品当天已售数量。跨日预览无副作用，首次成交切换日期。"""

    def __init__(self):
        self.day = 0
        self.sold = {}
        self.renew_quote()

    def renew_quote(self):
        """只在本次游戏有效。切档、开局或成功结账后，旧窗口必须重新取价。"""
        self.quote_id = uuid4().hex

    def offer(self, item_id, world):
        if item_id not in DAILY_LIMITS:
            return {}
        day = world.time_manager.day
        status = ''
        if item_id == 'festival_tea_box':
            date = port_date(day)
            if (day - 1) % 7 < 5 and (date.month, date.date) not in FESTIVALS:
                status = '仅周末和节日供应'
        elif item_id == 'craft_box' and world.home_life.craft_level < 1:
            status = '手作累计120分钟后解锁'
        stock = DAILY_LIMITS[item_id] - (self.sold.get(item_id, 0) if day == self.day else 0)
        if not stock:
            status = '今日售罄，明日补货'
        return {'stock': stock, 'unavailable': status}

    def record(self, item_id, count, day):
        if self.day != day:
            self.day, self.sold = day, {}
        self.sold[item_id] = self.sold.get(item_id, 0) + count

    def serialize(self):
        return {'day': self.day, 'sold': dict(self.sold)}

    def deserialize(self, data, today):
        self.__init__()
        if not isinstance(data, dict) or type(data.get('day')) is not int or data['day'] != today:
            return
        self.day = today
        if isinstance(data.get('sold'), dict):
            self.sold = {k: v for k, v in data['sold'].items()
                         if k in DAILY_LIMITS and type(v) is int and 0 < v <= DAILY_LIMITS[k]}
