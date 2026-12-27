"""管理逐舰栏位、背包间的实物转移和角色资料、战斗共用的舰装加成。"""

import json
from collections import Counter, defaultdict
from copy import deepcopy
from itertools import count

from data.data_loader import DATA_DIR
from game_engine.character_sheet import combat_panel
from game_engine.gear_enhancement import LEVELS, PARTS, STEPS, effect_text, performance, quote


GEAR = json.loads((DATA_DIR / 'research/ship_gear.json').read_text(encoding='utf-8'))
_REVISIONS = count(1)


def _inventory_info(name, desc, gear=False):
    return {'name': name, 'price': 0, 'is_usable': False, 'is_consumable': False,
            'research_only': True, 'is_gear': gear, 'desc': desc}


# 全局仅保存背包所需的只读名称和说明。舰装列表只展开本局确实持有的强化件。
_INVENTORY = {key: _inventory_info(name, '用于装备强化。' + source) for key, (name, source) in PARTS.items()}
_INVENTORY.update({
    key: _inventory_info(f"{GEAR['items'][base]['name']} +{level}", '可在舰装管理中安装，研发不会消耗已强化的装备。', True)
    for key, (base, level) in LEVELS.items() if level
})


def _performance(key):
    base, level = LEVELS[key]
    return performance(GEAR['items'][base], base, level)


def _fits(profile, slot, key):
    item = GEAR['items'][LEVELS[key][0]] if isinstance(key, str) and key in LEVELS else None
    return (item is not None and item['type_id'] in profile['slots'][slot]
            and profile['type'] not in item['forbidden'])


class ShipGear:
    def __init__(self, research):
        self.research = research
        self.bag = research.world.item_manager
        self.bag.items_db.update(_INVENTORY)
        self.loadouts = {}
        self._stamp = None

    @property
    def _ships(self):
        return self.research.world.npc_manager.shipgirls

    def profile(self, ship_id):
        if not isinstance(ship_id, str) or ship_id not in self._ships or ship_id not in GEAR['ships']:
            return None
        stage = 'retrofit' if self.research.is_retrofitted(ship_id) else 'full'
        return GEAR['ships'][ship_id][stage]

    def save(self):
        return deepcopy(self.loadouts)

    def load(self, data):
        """已安装件与背包分别存档，恢复时不重复扣件，也不从异常记录生成库存。"""
        self.loadouts.clear()
        self._stamp = None
        # 只核对本模块的强化件和部件，保留旧存档中的其他道具。
        for key, amount in list(self.bag.items.items()):
            if isinstance(key, str) and (key.startswith('plate_') or (key.startswith('equip_') and '+' in key)):
                if key not in _INVENTORY or type(amount) is not int or amount <= 0:
                    del self.bag.items[key]
        if not isinstance(data, dict):
            return
        for ship_id, slots in data.items():
            profile = self.profile(ship_id)
            if not profile or not isinstance(slots, list) or len(slots) != len(profile['slots']):
                continue
            self._store(ship_id, [key if _fits(profile, i, key) else None for i, key in enumerate(slots)])

    def _store(self, ship_id, slots):
        self._stamp = None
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
                bonus.update(_performance(key)['stats'])
        return combat_panel(self._ships[ship_id], bonus), bonus

    def combat_effects(self, ship_id):
        """把武器强化对整舰齐射和作战防空的修正与装备面板加成分开。"""
        salvo = aa = 0
        for key in self.loadouts.get(ship_id, ()):
            if key:
                row = _performance(key)
                salvo += row['salvo']
                aa += row['aa']
        return salvo, aa

    def battle_panel(self, ship_id):
        """只读取已装备的实物，省去为每个栏位枚举全部候选、库存和持有者。"""
        if not self.profile(ship_id):
            return []
        return self._panel_and_bonus(ship_id)[0]

    def snapshot(self, ship_id):
        profile = self.profile(ship_id)
        if not profile:
            return None
        slots, stock = [], {}
        attributes, bonus = self._panel_and_bonus(ship_id)
        holders = self.holders()
        enhanced = sorted(key for key in self.bag.items.keys() | holders.keys()
                          if key in LEVELS and LEVELS[key][1])
        worn = self.loadouts.get(ship_id, [None] * len(profile['slots']))
        for i, types in enumerate(profile['slots']):
            choices = [key for key in enhanced if _fits(profile, i, key)]
            choices.extend(key for key in GEAR['items'] if _fits(profile, i, key))
            for key in choices:
                if key in stock:
                    continue
                base, _ = LEVELS[key]
                detail = _performance(key)
                stock[key] = {**self.research.products[base], **detail,
                              'name': self.bag.get_item_name_by_id(key), 'max_level': len(STEPS[base]),
                              'owned': self.bag.items.get(key, 0), 'equipped': holders[key],
                              'effect': effect_text(detail['salvo'], detail['aa'])}
            slots.append({'types': [GEAR['types'][str(t)] for t in types],
                          'item': worn[i], 'choices': choices})
        ship = self._ships[ship_id]
        return {'id': ship_id, 'name': ship.name, 'type': profile['type'],
                'level': ship.combat_level, 'rarity': ship.effective_rarity or ship.rarity,
                'armor': ship.armor_type, 'attributes': attributes,
                'retrofitted': self.research.is_retrofitted(ship_id), 'slots': slots, 'items': stock,
                'bonus': dict(bonus), 'total': len(GEAR['items']),
                'effects': effect_text(*self.combat_effects(ship_id))}

    def _revision(self):
        # 读档、换装和背包变动都会作废旧报价，连续点击不能误扣第二件同款库存。
        stamp = (self.bag.player.money, tuple(self.bag.items.items()))
        if self._stamp != stamp:
            self._stamp = stamp
            self._version = next(_REVISIONS)
        return self._version

    def upgrade_preview(self, ship_id, slot, item):
        """空栏位参数指向背包。指定栏位时只允许操作当前穿戴的那件。"""
        if not isinstance(item, str) or item not in LEVELS:
            return {'ok': False, 'message': '请选择可强化的舰装。'}
        if ship_id is not None and not self.profile(ship_id):
            return {'ok': False, 'message': '请选择已经入港的舰娘。'}
        if slot is None:
            owned = self.bag.items.get(item, 0)
            if owned < 1:
                return {'ok': False, 'message': '背包中没有这件空闲舰装，请返回重选。'}
            location = f'背包 · 同级库存 {owned} 件'
        else:
            slots = self.loadouts.get(ship_id, ())
            if type(slot) is not int or not 0 <= slot < len(slots) or slots[slot] != item:
                return {'ok': False, 'message': '舰装栏位已变化，请返回重选。'}
            location = f'{self._ships[ship_id].name} · {slot + 1} 号位'
        base, _ = LEVELS[item]
        result = quote(item, GEAR['items'][base], self.bag.player.money, self.bag.items)
        return {'ok': True, 'state': {**result, 'location': location, 'revision': self._revision()}}

    def enhance(self, payload):
        if not isinstance(payload, dict) or 'slot' not in payload:
            return {'ok': False, 'message': '请重新选择要强化的装备。'}
        ship_id, slot, item = payload.get('id'), payload['slot'], payload.get('item')
        preview = self.upgrade_preview(ship_id, slot, item)
        if not preview['ok']:
            return preview
        state = preview['state']
        target, revision = payload.get('target'), payload.get('revision')
        if type(revision) is not int or revision != state['revision']:
            return {'ok': False, 'message': '库存或栏位已变动，请重新确认。', 'state': state}
        if type(target) is not int or not state['level'] < target <= state['max_level']:
            return {'ok': False, 'message': '目标强化等级无效。', 'state': state}
        step = state['steps'][target - state['level']]
        needed = dict(step['parts'])
        if slot is None:
            needed[item] = 1
        if not self.research._pay(step['money'], needed):
            return {'ok': False, 'message': '资金或强化部件不足。', 'state': state}
        upgraded = f"{LEVELS[item][0]}+{target}"
        if slot is None:
            self.bag.gain_items(upgraded)
        else:
            self.loadouts[ship_id][slot] = upgraded
            self.research.world.battle_manager.revision += 1
        result = self.upgrade_preview(ship_id, slot, upgraded)
        spent = '、'.join(f'{PARTS[key][0]}×{n}' for key, n in step['parts'].items())
        result['message'] = f"已强化至 +{target}，消耗 {step['money']} 资金、{spent}。"
        return result

    def change(self, ship_id, payload):
        profile = self.profile(ship_id)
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
        self.research.world.battle_manager.revision += 1
        note = f"已装上{self.bag.get_item_name_by_id(key)}" if key else ''
        if old:
            note += ('，' if note else '') + f"{self.bag.get_item_name_by_id(old)}已放回背包"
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
            removed.append(self.bag.get_item_name_by_id(key))
        if removed:
            self._store(ship_id, self.loadouts[ship_id])
        return removed
