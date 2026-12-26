"""管理逐舰栏位、背包间的实物转移和角色资料、战斗共用的舰装加成。"""

import json
from collections import Counter, defaultdict
from copy import deepcopy

from data.data_loader import DATA_DIR
from game_engine.character_sheet import combat_panel


GEAR = json.loads((DATA_DIR / 'research/ship_gear.json').read_text(encoding='utf-8'))


def _fits(profile, slot, key):
    item = GEAR['items'].get(key) if isinstance(key, str) else None
    return (item is not None and item['type_id'] in profile['slots'][slot]
            and profile['type'] not in item['forbidden'])


class ShipGear:
    def __init__(self, research):
        self.research = research
        self.bag = research.world.item_manager
        self.loadouts = {}

    @property
    def _ships(self):
        return self.research.world.npc_manager.shipgirls

    def _profile(self, ship_id):
        if not isinstance(ship_id, str) or ship_id not in self._ships or ship_id not in GEAR['ships']:
            return None
        stage = 'retrofit' if self.research.is_retrofitted(ship_id) else 'full'
        return GEAR['ships'][ship_id][stage]

    def save(self):
        return deepcopy(self.loadouts)

    def load(self, data):
        """已安装件与背包分别存档，恢复时不重复扣件，也不从异常记录生成库存。"""
        self.loadouts.clear()
        if not isinstance(data, dict):
            return
        for ship_id, slots in data.items():
            profile = self._profile(ship_id)
            if not profile or not isinstance(slots, list) or len(slots) != len(profile['slots']):
                continue
            self._store(ship_id, [key if _fits(profile, i, key) else None for i, key in enumerate(slots)])

    def _store(self, ship_id, slots):
        if any(slots):
            self.loadouts[ship_id] = slots
        else:
            self.loadouts.pop(ship_id, None)

    def holders(self):
        result = defaultdict(list)
        for ship_id, slots in self.loadouts.items():
            for i, key in enumerate(slots):
                if key:
                    result[key].append(f'{self._ships[ship_id].name} · {i + 1} 号位')
        return result

    def _panel_and_bonus(self, ship_id):
        # 栏位在读档、改造和换装时已经核准。重复安装的实物按实际件数相加。
        bonus = Counter()
        for key in self.loadouts.get(ship_id, ()):
            if key:
                bonus.update(self.research.products[key]['stats'])
        return combat_panel(self._ships[ship_id], bonus), bonus

    def battle_panel(self, ship_id):
        """只读取已装备的实物，省去为每个栏位枚举全部候选、库存和持有者。"""
        if not self._profile(ship_id):
            return []
        return self._panel_and_bonus(ship_id)[0]

    def snapshot(self, ship_id):
        profile = self._profile(ship_id)
        if not profile:
            return None
        slots, stock = [], {}
        attributes, bonus = self._panel_and_bonus(ship_id)
        holders = self.holders()
        worn = self.loadouts.get(ship_id, [None] * len(profile['slots']))
        for i, types in enumerate(profile['slots']):
            choices = [key for key in GEAR['items'] if _fits(profile, i, key)]
            for key in choices:
                stock[key] = {**self.research.products[key], 'owned': self.bag.items.get(key, 0),
                              'equipped': holders[key]}
            slots.append({'types': [GEAR['types'][str(t)] for t in types],
                          'item': worn[i], 'choices': choices})
        ship = self._ships[ship_id]
        return {'id': ship_id, 'name': ship.name, 'type': profile['type'],
                'level': ship.combat_level, 'rarity': ship.effective_rarity or ship.rarity,
                'armor': ship.armor_type, 'attributes': attributes,
                'retrofitted': self.research.is_retrofitted(ship_id), 'slots': slots, 'items': stock,
                'bonus': dict(bonus), 'total': len(GEAR['items'])}

    def change(self, ship_id, payload):
        profile = self._profile(ship_id)
        i = payload.get('slot')
        if not profile or type(i) is not int or not 0 <= i < len(profile['slots']):
            return False, '请选择已入港舰娘的有效栏位'
        slots = self.loadouts.get(ship_id, [None] * len(profile['slots']))
        old = slots[i]
        if 'item' not in payload or 'expected' not in payload or old != payload['expected']:
            return False, '栏位已变化，请重新选择'
        key = payload['item']
        if old == key:
            return False, '该栏位无需变更'
        if key is not None:
            if not _fits(profile, i, key):
                return False, '这件舰装不适合当前舰种或栏位'
            if not self.bag.take_items({key: 1}):
                return False, '背包中没有空闲的这件舰装'
        if old:
            self.bag.gain_items(old)
        slots[i] = key
        self._store(ship_id, slots)
        note = f"已装上{GEAR['items'][key]['name']}" if key else ''
        if old:
            note += ('，' if note else '') + f"{GEAR['items'][old]['name']}已放回背包"
        return True, note

    def conflicts(self, ship_id):
        """改造前的确认提示和完成时的卸装都使用同一套适配规则。"""
        slots = self.loadouts.get(ship_id, [])
        if not slots:
            return {}
        after = GEAR['ships'][ship_id]['retrofit']
        return {i: key for i, key in enumerate(slots) if key and not _fits(after, i, key)}

    def apply_retrofit(self, ship_id):
        removed = []
        for i, key in self.conflicts(ship_id).items():
            self.bag.gain_items(key)
            self.loadouts[ship_id][i] = None
            removed.append(GEAR['items'][key]['name'])
        if removed:
            self._store(ship_id, self.loadouts[ship_id])
        return removed
