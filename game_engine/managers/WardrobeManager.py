"""日常衣橱。与战斗装备、外观皮肤分开记录，衣物数量包含已经穿上的件数。"""

import json
from collections import Counter
from copy import deepcopy

from data.data_loader import DATA_DIR


CLOTHES = json.loads((DATA_DIR / 'daily_clothes.json').read_text(encoding='utf-8'))
GROUPS = {
    'top': '上衣', 'bottom': '下装', 'dress': '连身装', 'outer': '外套',
    'socks': '袜子', 'shoes': '鞋子', 'head': '头饰', 'neck': '颈饰',
}


def _overlaps(group):
    """同类最多穿一件。连身装同时覆盖上衣和下装，在库存中只计一件。"""
    if group == 'dress':
        return ('top', 'bottom', 'dress')
    if group in ('top', 'bottom'):
        return (group, 'dress')
    return (group,)


class WardrobeManager:
    def __init__(self, world):
        self.world = world
        self.owned = {}
        self.worn = {}

    def at_shop(self):
        return (not self.world.is_training()
                and self.world.player.location == {'region': 'shop_street', 'node': 'clothing_shop'})

    def save(self):
        return {'owned': self.owned.copy(), 'worn': deepcopy(self.worn)}

    @staticmethod
    def prepare_load(data, ship_ids):
        """在世界重置前核验总数及占用，旧档无衣橱时按空衣橱处理。"""
        if data is None:
            return {}, {}
        if not isinstance(data, dict):
            raise ValueError('衣橱数据格式无效')
        owned, worn = data.get('owned', {}), data.get('worn', {})
        if not isinstance(owned, dict) or not isinstance(worn, dict):
            raise ValueError('衣物库存格式无效')
        if any(key not in CLOTHES or type(qty) is not int or qty < 1 for key, qty in owned.items()):
            raise ValueError('衣物或持有数量无效')
        occupied = Counter()
        for ship_id, outfit in worn.items():
            if ship_id not in ship_ids or not isinstance(outfit, dict):
                raise ValueError('穿着记录缺少对应舰娘')
            for group, key in outfit.items():
                if not isinstance(key, str) or key not in owned or CLOTHES[key]['group'] != group:
                    raise ValueError('穿着记录与衣橱不符')
                if any(other in outfit for other in _overlaps(group) if other != group):
                    raise ValueError('有互斥的衣物同时穿着')
                occupied[key] += 1
                if occupied[key] > owned[key]:
                    raise ValueError('穿用件数超过衣物库存')
        return owned.copy(), deepcopy(worn)

    def load(self, state):
        self.owned, self.worn = state

    def _wearers(self, key):
        group = CLOTHES[key]['group']
        return [ship_id for ship_id, outfit in self.worn.items() if outfit.get(group) == key]

    def snapshot(self, ship_id=None):
        """在商店展示全部货品，在角色页另给出穿着、库存及替换预览。"""
        ships = self.world.npc_manager.shipgirls
        if ship_id is not None and (not isinstance(ship_id, str) or ship_id not in ships):
            return {'success': False, 'message': '未找到该舰娘'}
        outfit = self.worn.get(ship_id, {})
        items = []
        for key, info in CLOTHES.items():
            wearers = self._wearers(key)
            owned = self.owned.get(key, 0)
            replaces = [CLOTHES[outfit[g]]['name'] for g in _overlaps(info['group'])
                        if g in outfit and outfit[g] != key]
            items.append({'id': key, **info, 'owned': owned, 'available': owned - len(wearers),
                          'wearers': [ships[s].name for s in wearers], 'replaces': replaces,
                          'wearing': ship_id in wearers})
        return {'success': True, 'money': self.world.player.money, 'at_shop': self.at_shop(),
                'groups': GROUPS.copy(), 'items': items}

    def buy(self, item_id, quantity=1):
        if not self.at_shop():
            return {'success': False, 'message': '请前往商店街的服装店购买'}
        if (not isinstance(item_id, str) or item_id not in CLOTHES
                or type(quantity) is not int or not 1 <= quantity <= 99):
            return {'success': False, 'message': '请选择已有商品，每次购买 1 至 99 件'}
        info = CLOTHES[item_id]
        cost = info['price'] * quantity
        player = self.world.player
        if player.money < cost:
            return {'success': False, 'message': f'资金不足，还差 {cost - player.money}'}
        player.set_money(player.money - cost)
        self.owned[item_id] = self.owned.get(item_id, 0) + quantity
        return {'success': True, 'message': f"已购入{info['name']} × {quantity}，花费 {cost} 资金"}

    def change(self, ship_id, item_id, wear):
        """穿衣与换下操作均以实际库存为准，重复请求不扣第二件。"""
        if (not isinstance(ship_id, str) or ship_id not in self.world.npc_manager.shipgirls
                or not isinstance(item_id, str) or item_id not in CLOTHES or type(wear) is not bool):
            return {'success': False, 'message': '舰娘或衣物无效'}
        current = self.worn.get(ship_id, {}).copy()
        item = CLOTHES[item_id]
        group = item['group']
        if wear:
            if current.get(group) == item_id:
                return {'success': False, 'message': '已经穿着这件衣物'}
            if self.owned.get(item_id, 0) <= len(self._wearers(item_id)):
                return {'success': False, 'message': '衣橱中没有可用的这款衣物'}
            for slot in _overlaps(group):
                current.pop(slot, None)
            current[group] = item_id
            message = f"已穿上{item['name']}"
        else:
            if current.get(group) != item_id:
                return {'success': False, 'message': '当前没有穿着这件衣物'}
            del current[group]
            message = f"已将{item['name']}放回衣橱"
        if current:
            self.worn[ship_id] = current
        else:
            self.worn.pop(ship_id, None)
        return {'success': True, 'message': message}
