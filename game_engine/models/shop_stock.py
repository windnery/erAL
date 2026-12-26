"""按港区日期计算不知火商店的特卖和限量货架，不消耗调度随机数。"""
from game_engine.models.port_calendar import FESTIVALS, port_date


DAILY_LIMITS = {'vegetable_seed': 6, 'rose_seedling': 4, 'fertilizer': 6, 'bird_feed': 3,
                'craft_kit': 12, 'care_kit': 4, 'festival_tea_box': 2, 'craft_box': 1}
DISCOUNTS = ('fertilizer', 'bird_feed', 'rose_seedling', 'craft_kit', 'care_kit', 'vegetable_seed')


class ShopStock:
    """只保存各限量商品当天已售数量。跨日预览无副作用，首次成交切换日期。"""

    def __init__(self):
        self.day = 0
        self.sold = {}

    def offer(self, item_id, info, world):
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
        offer = {'stock': stock, 'offer_day': day, 'unavailable': status}
        if DISCOUNTS[(day - 1) % len(DISCOUNTS)] == item_id:
            offer.update(price=max(1, info['price'] * 8 // 10), regular_price=info['price'])
        return offer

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
