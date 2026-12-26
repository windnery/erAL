"""海图进度、岛屿储油和按港区日历结算的航线贸易。"""

from copy import deepcopy
from random import Random

from config.sea_config import (
    CHAPTER_CLEAR, DANGER_STEPS, FIRST_CLEAR, FLAGSHIP_MONEY, FLAGSHIP_SUPPLIES,
    FLEET_MONEY, MATERIALS, OIL_FIELDS, TANK_HOURS,
)
from game_engine.blueprints import POOLS, default_design, victory_designs
from game_engine.models.port_calendar import MONTH_DAYS, port_date
from game_engine.sea_battle import STAGES, normal_fleet_sizes
from game_engine.sea_contracts import trade_income


ORDER = tuple(STAGES)
PREVIOUS = dict(zip(ORDER, (None, *ORDER[:-1])))
_MONEY_ROLLS = {
    key: tuple(FLEET_MONEY[size] for size in normal_fleet_sizes(key)) + (FLAGSHIP_MONEY,)
    for key in ORDER
}


def victory_money_range(key):
    """海图展示每胜可得的战斗资金，另列一次性的首通奖励。"""
    lows, highs = zip(*_MONEY_ROLLS[key])
    return {'min': sum(lows), 'max': sum(highs)}


def battle_money(key, wins):
    """按本关已胜场次独立抽取每波资金，手动、扫荡和读档重演得到同样的结果。"""
    rng = Random(f'{key}:money:{wins}')
    return sum(rng.randint(low, high) for low, high in _MONEY_ROLLS[key])


def next_month(day):
    date = port_date(day)
    return day + MONTH_DAYS[date.month - 1] - date.date + 1


def _valid(value, high):
    return type(value) is int and 0 <= value <= high


class SeaChart:
    def __init__(self, data, now):
        data = data if isinstance(data, dict) else {}
        day = now // 1440 + 1
        self.danger = {}
        self.islands = {}
        self.design_wins = {}
        self.targets = {}
        self.supply_days = {}
        self.escort_day = day if type(data.get('escort_day')) is int and data['escort_day'] == day else 0
        self.rescue_day = day if type(data.get('rescue_day')) is int and data['rescue_day'] == day else 0
        self.last_trade = None
        trade = data.get('last_trade')
        if (isinstance(trade, dict) and _valid(trade.get('day'), day) and trade['day']
                and port_date(trade['day']).date == 1 and _valid(trade.get('money'), 10**9)):
            self.last_trade = {'day': trade['day'], 'money': trade['money']}

        # 最多保留一关尚未通关的出击记录，兼容旧档中已侦察的危险度 100。
        danger = data.get('danger')
        islands = data.get('islands')
        wins = data.get('design_wins')
        targets = data.get('targets')
        supply = data.get('supply_days')
        if isinstance(danger, dict):
            for key in ORDER:
                value = danger.get(key)
                if type(value) is not int or value not in DANGER_STEPS:
                    break
                self.danger[key] = value
                if isinstance(targets, dict) and targets.get(key) in POOLS[key]:
                    self.targets[key] = targets[key]
                if not self.cleared(key):
                    break
                if isinstance(wins, dict) and _valid(wins.get(key), 10**12):
                    self.design_wins[key] = wins[key]
                if key in FLAGSHIP_SUPPLIES and isinstance(supply, dict) and _valid(supply.get(key), day):
                    self.supply_days[key] = supply[key]
                if value or key not in OIL_FIELDS or not isinstance(islands, dict):
                    continue
                well = islands.get(key)
                if not isinstance(well, dict):
                    continue
                self.islands[key] = {}
                if _valid(well.get('since'), now):
                    carry = well.get('carry')
                    self.islands[key] = {'since': well['since'], 'carry': carry if _valid(carry, 59) else 0}

    def save(self):
        return deepcopy({'danger': self.danger, 'islands': self.islands, 'escort_day': self.escort_day,
                         'targets': self.targets, 'design_wins': self.design_wins, 'supply_days': self.supply_days,
                         'rescue_day': self.rescue_day, 'last_trade': self.last_trade})

    def cleared(self, key):
        return self.danger.get(key, DANGER_STEPS[0]) < DANGER_STEPS[0]

    def accessible(self, key):
        return PREVIOUS[key] is None or self.cleared(PREVIOUS[key])

    def first_clear(self, key):
        """用原存档的通关进度判断资格，旧档即使没有图纸胜场计数也不能重复领取。"""
        if not self.accessible(key) or self.cleared(key):
            return None
        return (CHAPTER_CLEAR if key.endswith('-4') else FIRST_CLEAR).copy()

    def design_target(self, key):
        return self.targets.get(key) or default_design(key)

    def supplies(self, key, day):
        if self.supply_days.get(key, 0) >= day:
            return {}
        return {item: n for item, n in zip(MATERIALS, FLAGSHIP_SUPPLIES.get(key, ())) if n}

    def victory(self, key, day):
        """出击和扫荡共用一次结算，战败与撤退不移动掉落次序或占用当日首胜。"""
        wins = self.design_wins.get(key, 0)
        designs = victory_designs(key, wins, self.design_target(key))
        money = battle_money(key, wins)
        supplies = self.supplies(key, day)
        index = DANGER_STEPS.index(self.danger[key])
        self.danger[key] = DANGER_STEPS[min(index + 1, len(DANGER_STEPS) - 1)]
        self.design_wins[key] = wins + 1
        if supplies:
            self.supply_days[key] = day
        return designs, supplies, money

    def income(self, key):
        return trade_income(STAGES[key]['chapter'], self.danger.get(key), DANGER_STEPS[0],
                            opened=self.cleared(key))

    def trade_payments(self, previous_day, day):
        """只在日期真正跨月时调用。按跨过的月初入账，读档与查看海图不补发。"""
        due = next_month(previous_day)
        while due <= day:
            if not self.last_trade or self.last_trade['day'] < due:
                amount = sum(self.income(key) for key in self.danger)
                if amount:
                    self.last_trade = {'day': due, 'money': amount}
                    yield due, amount
            due = next_month(due)

    def _tank(self, key, now):
        """以六十分之一桶为单位保留余数。满罐停止产油，收油后不追补停产期。"""
        rate = OIL_FIELDS[key][1]
        well = self.islands[key]
        units = max(0, now - well['since']) * rate + well['carry']
        return divmod(min(rate * TANK_HOURS * 60, units), 60)

    def island(self, key, now):
        if key not in OIL_FIELDS or not self.accessible(key):
            return None
        name, rate, cost = OIL_FIELDS[key]
        status = 'unclaimed'
        stored = 0
        if key in self.islands:
            status = 'occupied'
            if 'since' in self.islands[key]:
                status = 'built'
                stored, _ = self._tank(key, now)
        return {'name': name, 'status': status, 'rate': rate, 'cost': cost,
                'capacity': rate * TANK_HOURS, 'stored': stored}

    def collect(self, now):
        amount = 0
        for key, well in self.islands.items():
            if 'since' in well:
                stored, carry = self._tank(key, now)
                if stored:
                    amount += stored
                    well.update(since=now, carry=carry)
        return amount

    def zone(self, key, now):
        stage = STAGES[key]
        known = self.accessible(key)
        visible = stage if known else {k: stage[k] for k in ('id', 'chapter', 'chapter_name')}
        return {**visible, 'name': stage['name'] if known else '未知海域',
                'known': known, 'open': known, 'previous': PREVIOUS[key],
                'cleared': self.cleared(key), 'danger': self.danger.get(key, DANGER_STEPS[0]) if known else None,
                'income': self.income(key), 'island': self.island(key, now)}
