"""管理科研船分期、训练、武器研发和原舰改造，复用本局的资金与背包。"""

import json
from collections import Counter
from copy import deepcopy
from functools import lru_cache

from config.attr_defs import ATTR_DEFS
from config.sea_config import FLAGSHIP_SUPPLIES, MATERIALS
from data.data_loader import DATA_DIR, load_shipgirls
from game_engine.blueprints import BlueprintStock, COSTS, SOURCES
from game_engine.gear_boxes import BOXES, BOX_SOURCES, open_boxes
from game_engine.research_ships import research_projects
from game_engine.ship_gear import GEAR, ShipGear


PHASE_TIME = 10 * 24 * 60
RETROFIT_STEPS = ('舰体加固', '装备升级', '近代化改造')
TRAINING = {'max_level': 125, 'money_per_level': 8, 'minutes_per_level': 6, 'batch': [1, 10, 25]}
SHIP_TYPES = ATTR_DEFS['talent']['ship_type']['value']
FACTIONS = ATTR_DEFS['talent']['alignment']['value']


def _read(filename):
    return json.loads((DATA_DIR / 'research' / filename).read_text(encoding='utf-8'))


WORKSHOP = _read('workshop.json')
# 专属道具按舰配置，不能从稀有度推断。参见 https://wiki.biligame.com/blhx/改造#资源汇总
RETROFITS = _read('retrofits.json')


def _retrofit_cost(key, rarity, step):
    """预览与扣费共用下一步的材料清单，只有近代化改造才可能需要专属道具。"""
    if step > len(RETROFIT_STEPS):
        return {'money': 0, 'cubes': 0, 'items': {}}
    items = {'gold_bulin': 1}
    if step == len(RETROFIT_STEPS) and RETROFITS[key].get('special_item'):
        items['part_' + key] = 1
    return {**WORKSHOP['retrofit_costs'][rarity], 'items': items}


@lru_cache(maxsize=1)
def _capacity():
    """小阵营以本版常规名单为上限，不能在少选几人后降低立项门槛。"""
    return Counter(FACTIONS[str(row['talent']['alignment'])] for row in load_shipgirls().values())


def _ship_cost(project):
    light = project['ship_type'] in ('驱逐', '轻巡', '重巡')
    if project['rarity'] == 'PR':
        return 8000 if light else 12000
    if light:
        return 16000
    return 20000 if project['ship_type'] in ('航母', '超巡') else 24000


def _balances(values, ships, limit):
    if not isinstance(values, dict):
        return {}
    return {key: value for key, value in values.items()
            if key in ships and type(value) is int and 0 < value <= limit}


def _recipe(key, variant):
    """同一成品可由不同前置装备研发，按玩家选中的路线核算。"""
    base = WORKSHOP['recipes'].get(key)
    if not base or type(variant) is not int or variant < 0:
        return None
    if not variant:
        return base
    alternatives = base.get('alternatives', [])
    return alternatives[variant - 1] if variant <= len(alternatives) else None


class ResearchManager:
    def __init__(self, world):
        self.world = world
        self.projects = {p['id']: p for p in research_projects()}
        self.products = deepcopy(WORKSHOP['supplies'])
        for i, key in enumerate(MATERIALS):
            stages = '、'.join(k for k, rewards in FLAGSHIP_SUPPLIES.items() if rewards[i])
            self.products[key]['sea_source'] = f'{stages} 各关每日首次胜利可获得，按出发日计算。'
        self.products.update(BOXES)
        self.gear = ShipGear(self)
        for key, info in GEAR['items'].items():
            self.products[key] = {**info, 'boxes': BOX_SOURCES.get(key, []),
                                  'researchable': key in WORKSHOP['recipes']}
            if key in SOURCES:
                self.products[key]['blueprint'] = COSTS[key]['count']
        for item, info in self.products.items():
            desc = '在科研区用于研发或改造。'
            if 'sea_source' in info:
                desc += info['sea_source']
            elif item in GEAR['items']:
                desc = info['category'] + '，可在「舰装管理」中安装。强化后不能作为研发前置。'
            elif item in BOXES:
                desc = f"在科研区开启，随机获得一件{info['box_faction']}或通用舰装。"
            world.item_manager.items_db[item] = {
                'name': info['name'], 'price': info.get('price', 0), 'is_usable': False,
                'is_consumable': False, 'research_only': True,
                'desc': desc, 'is_tech_box': item in BOXES, 'is_gear': item in GEAR['items'],
            }
        self._register_retrofit_items()
        self.load({})

    def _register_retrofit_items(self):
        """沿用旧组件编号，只有仍需用于近代化改造的专属道具在茗的超市出售。"""
        for key, row in RETROFITS.items():
            item = 'part_' + key
            ship_name, special = row['name'], row.get('special_item')
            if special:
                self.products[item] = {
                    'name': special, 'faction': row['faction'],
                    'ship': key, 'ship_name': ship_name,
                }
            self.world.item_manager.items_db[item] = {
                'name': special or ship_name + '专用改造组件',
                'price': WORKSHOP['retrofit_supply_price'] if special else 0,
                **({'retrofit_faction': row['faction']} if special else {}),
                'is_usable': False, 'is_consumable': False, 'research_only': True,
                'desc': (f'{ship_name}专用。在科研区进行「近代化改造」时消耗一件。' if special
                         else '旧版组件，改造已无需此物，保留原有库存。'),
            }

    @property
    def _ships(self):
        return self.world.npc_manager.shipgirls

    @property
    def _now(self):
        return self.world.time_manager.get_total_minutes()

    def save(self):
        return {'combat_level': dict(self.combat_level), 'retrofits': dict(self.retrofits),
                'jobs': deepcopy(self.jobs), 'loadouts': self.gear.save(),
                'blueprints': dict(self.blueprints.pieces)}

    def load(self, data):
        """进度按已开始的阶段存档。条件检查和下一笔付款只由玩家确认触发。"""
        data = data if isinstance(data, dict) else {}
        self.combat_level = _balances(data.get('combat_level'), self._ships, TRAINING['max_level'])
        self.retrofits = _balances(data.get('retrofits'), self._ships.keys() & RETROFITS.keys(), len(RETROFIT_STEPS))
        self.gear.load(data.get('loadouts'))
        self.blueprints = BlueprintStock(data.get('blueprints'))
        self.jobs = {}
        jobs = data.get('jobs')
        if isinstance(jobs, dict):
            for key, job in jobs.items():
                if key not in self.projects or key in self._ships or not isinstance(job, dict):
                    continue
                stage, started, finish = (job.get(k) for k in ('stage', 'started', 'finish'))
                if (type(stage) is int and 1 <= stage <= 4 and type(started) is int
                        and type(finish) is int and started >= 0 and finish == started + PHASE_TIME):
                    self.jobs[key] = {'stage': stage, 'started': started, 'finish': finish}
        for key in self._ships:
            self.sync_ship(key)

    def is_retrofitted(self, ship_id):
        return self.retrofits.get(ship_id) == len(RETROFIT_STEPS)

    def effective_rarity(self, ship_id):
        ship = self._ships.get(ship_id)
        if self.is_retrofitted(ship_id):
            return RETROFITS[ship_id]['rarity']
        return ship.rarity if ship else None

    def effective_ship_type(self, ship_id):
        ship = self._ships.get(ship_id)
        if self.is_retrofitted(ship_id):
            return RETROFITS[ship_id]['ship_type']
        return SHIP_TYPES.get(str(ship.talent.get('ship_type'))) if ship else None

    def sync_ship(self, ship_id):
        ship = self._ships.get(ship_id)
        if ship is None:
            return
        ship.combat_level = self.combat_level.setdefault(ship_id, 1)
        ship.retrofitted = self.is_retrofitted(ship_id)
        ship.effective_rarity = self.effective_rarity(ship_id)
        ship.effective_ship_type = self.effective_ship_type(ship_id)
        if ship.retrofitted:
            self.world.skin_manager.gain_skin(ship_id + '_retrofit')

    def _strength(self):
        count, trained = Counter(), Counter()
        for key in self._ships:
            faction = self.world.port_manager.faction_of(key)
            count[faction] += 1
            if self.combat_level.get(key, 1) > 100:
                trained[faction] += 1
        return count, trained

    def _project(self, key, strength):
        project = self.projects[key]
        faction = project['faction']
        dr = project['rarity'] == 'DR'
        capacity = _capacity()[faction]
        people, veterans = strength
        minimum = min(10 if dr else 6, capacity)
        high = min(4 if dr else 2, capacity)
        cubes, cost = (60 if dr else 40), _ship_cost(project)
        job = self.jobs.get(key, {})
        stage = job.get('stage', 0)
        remaining = max(0, job.get('finish', 0) - self._now)
        reason = ''
        if key in self._ships:
            reason = '已入港'
        elif not self.world.port_manager.is_open(faction):
            reason = '先建成该阵营港区与宿舍'
        elif remaining:
            reason = '本阶段研究中'
        elif not job:
            conflict = next((self.projects[k] for k in self.jobs if self.projects[k]['faction'] == faction), None)
            if conflict:
                reason = f"本阵营正在研发{conflict['name']}"
            elif not capacity or people[faction] < minimum:
                reason = f'还需 {minimum - people[faction]} 名本阵营舰娘'
        elif stage == 1 and veterans[faction] < high:
            reason = f'还需 {high - veterans[faction]} 名本阵营舰娘达到 101 级'
        elif stage == 2 and self.world.port_manager.cubes < cubes:
            reason = f'还缺 {cubes - self.world.port_manager.cubes} 个心智魔方'
        elif stage == 3 and self.world.player.money < cost:
            reason = f'还缺 {cost - self.world.player.money} 资金'
        return {**project, 'owned': key in self._ships, 'stage': stage, 'remaining': remaining,
                'finish': job.get('finish'), 'reason': reason, 'people': people[faction], 'minimum': minimum,
                'veterans': veterans[faction], 'high': high, 'cubes': cubes, 'money': cost}

    def blueprint_catalog(self):
        return self.blueprints.catalog(self.world)

    def upgrade_preview(self, ship_id, slot, item):
        return self.gear.upgrade_preview(ship_id, slot, item)

    def gear_roster(self):
        """只列本局已入港舰娘。远程管理不需要见过本人，也不会触发初遇或改变同行。"""
        result = []
        for key, ship in self._ships.items():
            profile = self.gear.profile(key)
            if not profile:
                continue
            result.append({
                'id': key, 'name': ship.name, 'type': self.effective_ship_type(key),
                'level': ship.combat_level, 'rarity': self.effective_rarity(key),
                'faction': self.world.port_manager.faction_of(key),
                'avatar': self.world.skin_manager.get_ship_skin_paths(key).get('avatar', ''),
                'equipped': sum(bool(item) for item in self.gear.loadouts.get(key, ())),
                'capacity': len(profile['slots']),
            })
        return result

    def snapshot(self, ship_id=None):
        if ship_id is not None:
            return self.gear.snapshot(ship_id)
        port = self.world.port_manager
        holders = self.gear.holders()
        members = []
        for key, ship in self._ships.items():
            refit = RETROFITS.get(key)
            step = self.retrofits.get(key, 0)
            members.append({
                'id': key, 'name': ship.name, 'faction': port.faction_of(key),
                'level': self.combat_level.get(key, 1), 'ship_type': self.effective_ship_type(key),
                'rarity': self.effective_rarity(key), 'step': step,
                'refit': {**refit, **_retrofit_cost(key, ship.rarity, step + 1)} if refit else None,
                'returns': [self.world.item_manager.get_item_name_by_id(item) for item in self.gear.conflicts(key).values()]
                if refit and step == len(RETROFIT_STEPS) - 1 else [],
            })
        strength = self._strength()
        return {
            'money': self.world.player.money, 'cubes': port.cubes, 'now': self._now,
            'factions': [f for f in _capacity() if port.is_open(f)],
            'projects': [self._project(key, strength) for key in self.projects],
            'members': members, 'training': TRAINING, 'steps': RETROFIT_STEPS, 'stage_minutes': PHASE_TIME,
            'items': {key: {**info, 'owned': self.world.item_manager.items.get(key, 0),
                            'equipped': holders.get(key, [])}
                      for key, info in self.products.items()},
            'recipes': WORKSHOP['recipes'],
        }

    def _start(self, key, stage):
        if key not in self.projects:
            return False, '没有这项科研计划'
        row = self._project(key, self._strength())
        if row['reason']:
            return False, row['reason']
        if type(stage) is not int or stage != row['stage'] + 1 or stage > 4:
            return False, '科研阶段已变化，请重新确认'
        if stage == 3:
            self.world.port_manager.cubes -= row['cubes']
        elif stage == 4:
            self.world.player.set_money(self.world.player.money - row['money'])
        self.jobs[key] = {'stage': stage, 'started': self._now, 'finish': self._now + PHASE_TIME}
        return True, f"{row['name']}第 {stage} 阶段开始，10 天后完成"

    def _collect(self, key):
        if key not in self.projects:
            return False, '没有这项科研计划'
        row = self._project(key, self._strength())
        if row['reason'] or row['stage'] != 4:
            return False, row['reason'] or '尚未完成全部科研阶段'
        if not self.world.port_manager.recruit(key):
            return False, '当前无法入港，请检查所属港区和宿舍'
        del self.jobs[key]
        self.sync_ship(key)
        return True, f"{row['name']}已入港"

    def _train(self, key, count):
        if key not in self._ships or type(count) is not int or count not in TRAINING['batch']:
            return False, '请重新选择训练对象与等级'
        current = self.combat_level.get(key, 1)
        levels = min(count, TRAINING['max_level'] - current)
        money, minutes = levels * TRAINING['money_per_level'], levels * TRAINING['minutes_per_level']
        if levels <= 0:
            return False, '已达到训练上限'
        if self.world.player.money < money:
            return False, '训练资金不足'
        self.world.player.set_money(self.world.player.money - money)
        self.combat_level[key] = current + levels
        self.sync_ship(key)
        self.world.advance_time_with_events(minutes)
        return True, f'{self._ships[key].name}战斗等级提升到 {current + levels}，消耗 {minutes} 分钟和 {money} 资金'

    def _buy_box(self, key, count):
        info = BOXES.get(key)
        if key in GEAR['items']:
            return False, '成品舰装不能直接购买。请按型号查看装备图纸、科技箱或进阶研发。'
        if not info:
            return False, '科研区仅出售科技箱'
        if type(count) is not int or not 1 <= count <= 99:
            return False, '请选择有效的科技箱购买数量'
        money = info['price'] * count
        if self.world.player.money < money:
            return False, '购买资金不足'
        self.world.player.set_money(self.world.player.money - money)
        self.world.item_manager.gain_items(key, count)
        return True, f"购入{info['name']} × {count}，消耗 {money} 资金"

    def _pay(self, cost, inputs, cubes=0):
        if self.world.player.money < cost or self.world.port_manager.cubes < cubes:
            return False
        if not self.world.item_manager.take_items(inputs):
            return False
        self.world.player.set_money(self.world.player.money - cost)
        self.world.port_manager.cubes -= cubes
        return True

    def _craft(self, key, variant):
        recipe = _recipe(key, variant)
        if not recipe:
            return False, '请选择有效配方'
        if not self._pay(recipe['money'], recipe['inputs']):
            return False, '资金或材料不足，请检查背包'
        self.world.item_manager.gain_items(key)
        return True, f"研发成功，获得{self.products[key]['name']}"

    def _retrofit(self, key, step):
        if key not in self._ships or key not in RETROFITS:
            return False, '当前无法改造这名舰娘'
        if type(step) is not int or step != self.retrofits.get(key, 0) + 1 or step > len(RETROFIT_STEPS):
            return False, '改造进度已变化，请重新确认'
        if not self.world.port_manager.is_open(RETROFITS[key]['faction']):
            return False, '对应阵营港区尚未开放'
        cost = _retrofit_cost(key, self._ships[key].rarity, step)
        if not self._pay(cost['money'], cost['items'], cost['cubes']):
            return False, '资金、魔方或改造材料不足'
        self.retrofits[key] = step
        self.sync_ship(key)
        if self.is_retrofitted(key):
            removed = self.gear.apply_retrofit(key)
            notice = '，已放回背包：' + '、'.join(removed) if removed else ''
            self.world.codex_manager.achieve('first_retrofit')
            return True, f'{self._ships[key].name}完成改造，已解锁改造换装{notice}'
        return True, f'已完成{RETROFIT_STEPS[step - 1]}'

    def execute(self, action, payload):
        """只接受对象编号和选择。阶段、资格、价格和到期时间都在当前世界重新核验。"""
        if action in ('change_gear', 'enhance_gear'):
            if self.world.battle_manager.battle or self.world.sea_manager.underway:
                return {'ok': False, 'message': '请结束当前战斗再调整舰装。'}
            if action == 'enhance_gear':
                return self.gear.enhance(payload)
        if action == 'compose':
            ok, message = self.blueprints.compose(self.world, payload if isinstance(payload, dict) else {})
            return {'ok': ok, 'message': message, 'state': self.blueprint_catalog()}
        if not isinstance(payload, dict) or not isinstance(payload.get('id'), str):
            result = False, '请求无效'
        else:
            key = payload['id']
            if action == 'start':
                result = self._start(key, payload.get('stage'))
            elif action == 'collect':
                result = self._collect(key)
            elif action == 'train':
                result = self._train(key, payload.get('count'))
            elif action == 'buy':
                result = self._buy_box(key, payload.get('count'))
            elif action == 'open_box':
                ok, message, drops = open_boxes(self.world.item_manager, key, payload.get('count'))
                return {'ok': ok, 'message': message, 'drops': drops, 'state': self.snapshot()}
            elif action == 'change_gear':
                ok, message = self.gear.change(key, payload)
                return {'ok': ok, 'message': message, 'state': self.gear.snapshot(key)}
            elif action == 'craft':
                result = self._craft(key, payload.get('variant', 0))
            elif action == 'retrofit':
                result = self._retrofit(key, payload.get('step'))
            else:
                result = False, '操作无效'
        return {'ok': result[0], 'message': result[1], 'state': self.snapshot()}
