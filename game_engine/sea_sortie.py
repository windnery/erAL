"""已付费的单场出击。存档只记有效指令和时间，读档时在副本中重演，不再扣费或发奖。"""

from config.sea_config import MINUTES_PER_WAVE
from game_engine.sea_battle import SeaBattle


class SeaSortie:
    def __init__(self, world, key, ids, cost):
        self.battle = SeaBattle(world, key, ids)
        self.ids = list(ids)
        self.cost = cost
        self.departure_day = world.time_manager.day
        self.minutes = self.battle.waves * MINUTES_PER_WAVE
        self.orders = []

    def advance(self, action, key=None):
        battle = self.battle
        if battle.result:
            return '本次出击已结算，请返回海图。'
        if action == 'tick':
            battle.tick()
        elif action == 'simulate':
            battle.simulate()
        elif action in ('aim', 'cast'):
            reason = battle.aim(key) if action == 'aim' else battle.cast(key)
            if reason:
                return reason
            # 同一秒只能生效一次主动战术，集火目标只保留最后一次选择。
            if not self.orders or self.orders[-1]['at'] != battle.elapsed:
                self.orders.append({'at': battle.elapsed})
            self.orders[-1][action] = key
        else:
            return '战斗中请先完成出击或撤退。'
        return ''

    def save(self):
        if self.battle.result:
            return None
        return {'stage_id': self.battle.stage_id, 'ids': list(self.ids), 'cost': self.cost,
                'departure_day': self.departure_day,
                'elapsed': self.battle.elapsed, 'orders': [dict(order) for order in self.orders]}

    @classmethod
    def restore(cls, world, chart, data):
        if not isinstance(data, dict):
            return None
        stage, ids = data.get('stage_id'), data.get('ids')
        if not isinstance(stage, str) or stage not in chart.danger or world.is_training():
            return None
        # 付过款之后余额可能为零，只复查编成及原油价，不要求再备一份油。
        quote = world.battle_manager.sortie_quote(ids)
        if not quote['cost'] or type(data.get('cost')) is not int or quote['cost'] != data['cost']:
            return None
        sortie = cls(world, stage, ids, quote['cost'])
        # 出发后扣时，战斗可能在次日才读档。首胜额度仍归到当初确认出击的那一天。
        day = data.get('departure_day', sortie.departure_day)
        if type(day) is not int or not max(1, sortie.departure_day - 1) <= day <= sortie.departure_day:
            return None
        sortie.departure_day = day
        elapsed, orders = data.get('elapsed'), data.get('orders')
        if (type(elapsed) is not int or not 0 <= elapsed < sortie.battle.limit
                or not isinstance(orders, list) or len(orders) > elapsed + 1):
            return None
        last = -1
        for order in orders:
            if not isinstance(order, dict) or not ('aim' in order or 'cast' in order):
                return None
            at = order.get('at')
            if type(at) is not int or not last < at <= elapsed:
                return None
            last = at
            while sortie.battle.elapsed < at:
                if sortie.advance('tick'):
                    return None
            for command in ('aim', 'cast'):
                if command in order and sortie.advance(command, order[command]):
                    return None
        while sortie.battle.elapsed < elapsed:
            if sortie.advance('tick'):
                return None
        # 新版数值变化导致旧战斗提前结束时只保留已付成本，不能借读档领取战利品。
        return None if sortie.battle.result else sortie
