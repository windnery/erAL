"""装备设计图按成品编号分别累计，原料、科技箱和已装备的实物均不能抵扣图纸。"""

import json
from copy import deepcopy
from itertools import count
from random import Random

from config.sea_config import STARTER_DESIGNS
from data.data_loader import DATA_DIR
from game_engine.ship_gear import GEAR


POOLS = json.loads((DATA_DIR / 'sea/blueprints.json').read_text(encoding='utf-8'))
COSTS = json.loads((DATA_DIR / 'research/blueprint_costs.json').read_text(encoding='utf-8'))
SOURCES = {}
for zone, equipment in POOLS.items():
    for gear_id in equipment:
        SOURCES.setdefault(gear_id, []).append(zone)
_REVISIONS = count(1)


def _draw(key, pool, wins, fleet):
    # 分关卡、敌舰队独立洗牌。一轮内不重复抽同款，读档、切换海域不重抽或扰动港区随机数。
    cycle, index = divmod(wins, len(pool))
    choices = list(pool)
    Random(f'{key}:{fleet}:{cycle}').shuffle(choices)
    return choices[index]


def _regular(key):
    return GEAR['items'][key]['rarity'] in ('稀有', '精锐')


def regular_designs(key):
    return [k for k in POOLS[key] if _regular(k)]


def default_design(key):
    """第一条航路推荐驱逐主炮，其余优先选择本关首个普通舰队能掉的型号。"""
    if not POOLS[key]:
        return None
    if key == '1-4' and 'equip_21340' in POOLS[key]:
        return 'equip_21340'
    return (regular_designs(key) or POOLS[key])[0]


def victory_designs(key, wins, target):
    """入门关轮换一张蓝图。定向关普通舰队给两张同款，旗舰给一张。"""
    if key in STARTER_DESIGNS:
        if target is not None:
            raise ValueError('入门关卡的图纸不可指定型号')
        return {_draw(key, STARTER_DESIGNS[key], wins, 'starter'): 1}
    pool = POOLS[key]
    if not pool:
        return {}
    regular = regular_designs(key)
    if target not in pool:
        raise ValueError('图纸不在当前关卡掉落表中')
    if target in regular:
        rewards = {target: 2}
        boss = _draw(key, pool, wins, 'boss')
    else:
        rewards = {_draw(key, regular, wins, 'regular'): 2} if regular else {}
        boss = target
    rewards[boss] = rewards.get(boss, 0) + 1
    return rewards


class BlueprintStock:
    """只保存图纸数量。目录按已开放的海域掉落表和当前库存重建。"""

    def __init__(self, saved):
        saved = saved if isinstance(saved, dict) else {}
        self.pieces = {k: n for k, n in saved.items() if k in SOURCES and type(n) is int and n > 0}
        self._stamp = None

    def _revision(self, world):
        # 库存、余额变化和读档都会令旧确认作废，防止重复点击多制一件。
        stamp = (world.player.money, tuple(self.pieces.items()),
                 tuple(world.item_manager.items.get(k, 0) for k in SOURCES))
        if self._stamp != stamp:
            self._stamp = stamp
            self._version = next(_REVISIONS)
        return self._version

    def _row(self, key):
        gear = GEAR['items'][key]
        return {'id': key, 'name': gear['name'], 'rarity': gear['rarity'],
                'pieces': self.pieces.get(key, 0), 'count': COSTS[key]['count'],
                'target_yield': 2 if _regular(key) else 1}

    def preview(self, stage):
        if stage in STARTER_DESIGNS:
            return [{**self._row(k), 'target_yield': 0} for k in STARTER_DESIGNS[stage]]
        return [self._row(k) for k in POOLS[stage]]

    def gain(self, rewards):
        lines = []
        for key, amount in rewards.items():
            self.pieces[key] = self.pieces.get(key, 0) + amount
            row = self._row(key)
            prefix = '图纸已齐' if row['pieces'] >= row['count'] else '已集'
            lines.append(f"{row['name']}图纸 +{amount}　{prefix} {row['pieces']}/{row['count']}")
        return lines

    def catalog(self, world):
        stock = world.item_manager.items
        items = [{**deepcopy(GEAR['items'][key]), **self._row(key), 'money': COSTS[key]['money'],
                  'owned': stock.get(key, 0), 'stages': list(stages),
                  'random_stages': [zone for zone, pool in STARTER_DESIGNS.items() if key in pool]}
                 for key, stages in SOURCES.items()]
        return {'money': world.player.money, 'revision': self._revision(world), 'items': items}

    def compose(self, world, payload):
        key = payload.get('id')
        number, version = payload.get('count'), payload.get('revision')
        if not isinstance(key, str) or key not in SOURCES or type(number) is not int or not 1 <= number <= 10:
            return False, '请选择有效的装备图纸和制作数量。'
        if type(version) is not int or version != self._revision(world):
            return False, '图纸、成品或资金已变化，请重新确认。'
        needed = COSTS[key]['count'] * number
        cost = COSTS[key]['money'] * number
        remaining = self.pieces.get(key, 0) - needed
        if remaining < 0:
            return False, f'还缺 {-remaining} 张该装备的图纸。'
        if world.player.money < cost:
            return False, f'资金不足，还缺 {cost - world.player.money}。'
        if remaining:
            self.pieces[key] = remaining
        else:
            del self.pieces[key]
        world.player.set_money(world.player.money - cost)
        world.item_manager.gain_items(key, number)
        self._stamp = None
        name = GEAR['items'][key]['name']
        return True, f'合成{name} ×{number}，消耗图纸 {needed} 张、资金 {cost}。'
