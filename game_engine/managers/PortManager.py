"""本局的入港名单、阵营设施、建造队列与每日补给。"""

from collections import defaultdict
from copy import deepcopy
from random import choice, choices

from config.attr_defs import ATTR_DEFS
from config.map_config import MAP_DB
from game_engine.models.shipgirl import ShipGirl
from game_engine.office_duty import arrange_offices


DORMS = {
    '白鹰': 'eagle_union_dorm', '皇家': 'royal_dorm', '重樱': 'sakura_dorm',
    '铁血': 'ironblood_dorm', '东煌': 'dragon_empiry_dorm', '北方联合': 'northern_parliament_dorm',
}
SHOPKEEPER = 'akashi'
STARTERS = {'白鹰': 'saratoga', '皇家': 'javelin', '重樱': 'ayanami',
            '铁血': 'Z23', '东煌': 'zhenhai', '北方联合': 'avrora'}
TERMINAL_APPS = ('port', 'shipyard', 'research', 'drill', 'sea', 'codex')
STAFF_HOME = {'region': 'shop_street', 'node': 'akashi_quarters'}
BUILDINGS = {
    # 建筑名称、资金、钻石、前置建筑和地图节点。
    'port': ('港区', 2000, 0, None, None),
    'dorm': ('宿舍', 1000, 0, 'port', None),
    'kitchen': ('公共厨房', 800, 8, 'dorm', 'common_kitchen'),
    'hall': ('活动室', 1200, 12, 'dorm', 'common_hall'),
    'lounge': ('公共休息室', 600, 6, 'dorm', 'lounge'),
}
RARITIES = ('N', 'R', 'SR', 'SSR')
POOLS = {
    # 名称、资金、魔方、缺少建造记录时采用的分钟数、原生稀有度权重。
    'light': ('轻型', 600, 1, 30, (55, 26, 12, 7)),
    'heavy': ('重型', 1500, 2, 120, (30, 51, 12, 7)),
    'special': ('特型', 1500, 2, 180, (30, 51, 12, 7)),
    'ticket': ('立即建造券', 0, 0, 0, (55, 26, 12, 7)),
}
# 对照国服建造表 427897 的 77 条现有舰娘记录，余秒向上取整。运行期不依赖外部图鉴。
MINUTES = {
    'cassin': 23, 'downes': 23, 'craven': 25, 'mccall': 25, 'maury': 25, 'fletcher': 28,
    'aulick': 28, 'foote': 28, 'spence': 28, 'laffey': 27, 'hammann': 26, 'omaha': 65,
    'raleigh': 65, 'brooklyn': 75, 'phoenix': 75, 'atlanta': 70, 'juneau': 70, 'san_diego': 70,
    'pensacola': 80, 'northampton': 100, 'chicago': 100, 'houston': 100, 'indianapolis': 110,
    'nevada': 240, 'oklahoma': 240, 'pennsylvania': 250, 'arizona': 250, 'tennessee': 260,
    'california': 260, 'long_island': 135, 'bogue': 140, 'langley': 120, 'lexington': 220,
    'saratoga': 220, 'ranger': 160, 'yorktown': 260, 'enterprise': 260, 'hornet': 260,
    'vestal': 120, 'amazon': 19, 'beagle': 20, 'bulldog': 20, 'comet': 21, 'crescent_jp': 21,
    'cygnet': 21, 'foxhound': 24, 'javelin': 27, 'leander': 75, 'achilles': 75, 'ajax': 75,
    'london': 90, 'shropshire': 90, 'kent': 90, 'suffolk': 90, 'norfolk': 90, 'dorsetshire': 90,
    'york': 105, 'renown': 250, 'repulse': 250, 'hood': 350, 'queen_elizabeth': 250,
    'warspite': 250, 'nelson': 280, 'hermes': 130, 'unicorn': 150, 'erebus': 60, 'terror': 60,
    'ayanami': 23, 'takao': 125, 'akashi': 95, 'Z23': 33, 'konigsberg': 70, 'karlsruhe': 70,
    'koln': 70, 'leipzig': 80, 'prinz_eugen': 120, 'zhenhai': 120, 'avrora': 77,
}


def _result(success, message, **values):
    return {'success': success, 'message': message, **values}


def _options(faction):
    return {key for key in BUILDINGS if key != 'lounge' or faction in ('白鹰', '皇家', '重樱')}


def _value(data, key):
    return ATTR_DEFS['talent'][key]['value'][str(data['talent'][key])]


def _eligible(ship, pool):
    kind = ship['ship_type']
    if pool == 'light':
        return kind in ('驱逐', '轻巡') or ship['id'] == 'akashi'
    if pool == 'heavy':
        return kind in ('重巡', '战巡', '战列', '重炮')
    if pool == 'special':
        return kind in ('航母', '轻航', '重巡', '维修', '潜艇')
    return pool == 'ticket'


class PortManager:
    def __init__(self, world):
        self.world = world
        self.mode = 'legacy'
        self.staff_quarters = False
        self.initial_secretary = None
        self.orientation_pending = False
        self.office_roster = {}
        self.terminal_apps = []
        self.cubes = 0
        self.tickets = 0
        self.supply_day = 1
        self.next_order = 1
        self.orders = []
        self.buildings = {f: _options(f) for f in DORMS}
        # 普通池只从静态已实装舰娘生成，科研入港和改造不会扩大自选池。
        self.catalog = {
            uid: {'id': uid, 'name': data['name'], 'rarity': data['rarity'],
                  'faction': _value(data, 'alignment'), 'ship_type': _value(data, 'ship_type')}
            for uid, data in type(world.npc_manager).shipgirls_db.items()
            if data.get('rarity') in RARITIES
        }

    def faction_of(self, ship_id):
        record = self.world.npc_manager.shipgirls_db.get(ship_id)
        return _value(record, 'alignment') if record else None

    def is_open(self, faction):
        return {'port', 'dorm'} <= self.buildings.get(faction, set())

    def has_dorm(self, region):
        """按区域编号查询宿舍是否已建成，单独建港时只开放阵营办公室。"""
        return any(dorm == region and self.is_open(faction) for faction, dorm in DORMS.items())

    def refresh_offices(self):
        self.office_roster = arrange_offices(self, DORMS)

    def office_duty(self):
        """查玩家实际所在办公室的公示班表，秘书舰、约会和休息仍按工作例外处理。"""
        location = self.world.player.location
        if location['node'] == 'faction_office' and location['region'] in self.office_roster:
            return self.office_roster[location['region']].copy()
        return None

    def _districts(self, *, include_research=False):
        from game_engine.research_ships import research_projects
        # 登记只列普通舰，游戏内则连同该阵营可研发的舰娘一起计算入港进度。
        ships = list(self.catalog.values())
        if include_research:
            ships.extend(research_projects())
        return [{'id': f, 'name': f, 'region': region,
                 'count': sum(ship['faction'] == f for ship in ships)}
                for f, region in DORMS.items()]

    def starting_ships(self):
        ships = []
        for role in self.catalog.values():
            skins = self.world.skin_manager.skin_db.get(role['name'], {})
            avatar = next((item.get('avatar') for item in skins.values() if item.get('default')), '')
            ships.append({**role, 'avatar': avatar.removeprefix('frontend/')})
        return ships

    def get_setup(self):
        candidates = [self.catalog[uid] for uid in STARTERS.values()]
        return {'ships': self.starting_ships(), 'factions': self._districts(),
                'secretaries': [dict(ship) for ship in candidates],
                'ssr_limit': self.world.codex_manager.ssr_limit, 'guaranteed_id': SHOPKEEPER}

    def start_game(self, setup):
        """校验全部开局选项后再清空旧局。重复开局时只保留本机图鉴及存档目录。"""
        if not isinstance(setup, dict) or setup.get('mode') not in ('new', 'veteran', 'legacy'):
            return _result(False, '请选择开局模式。')
        mode, faction = setup['mode'], setup.get('faction')
        ids = setup.get('ship_ids', [])
        if (not isinstance(ids, list) or any(not isinstance(uid, str) or uid not in self.catalog for uid in ids)
                or len(set(ids)) != len(ids)):
            return _result(False, '选中的舰娘重复或不可用。')
        # 兼容旧登记界面显式选择明石的情况。赠送的店主不占人数和 SSR 名额。
        # 旧版登记请求不带秘书字段，照原名单开局；当前登记页总会提交一位。
        starter = setup.get('secretary_id')
        if 'secretary_id' in setup and (mode == 'legacy' or starter not in STARTERS.values()
                or (mode == 'new' and (not isinstance(faction, str) or STARTERS.get(faction) != starter))):
            return _result(False, '请选择本次开局可用的秘书舰。')
        ids = [uid for uid in ids if uid not in (SHOPKEEPER, starter)]
        if mode == 'new':
            if not isinstance(faction, str) or faction not in DORMS:
                return _result(False, '请选择一个起始阵营。')
            if len(ids) > 6 or any(self.catalog[uid]['faction'] != faction for uid in ids):
                return _result(False, '新手开局至多自选本阵营 6 人。')
        if mode == 'veteran' and len(ids) > 18:
            return _result(False, '老手开局至多自选 18 人。')
        world = self.world
        codex = world.codex_manager
        if sum(self.catalog[uid]['rarity'] == 'SSR' for uid in ids) > codex.ssr_limit:
            return _result(False, '超出图鉴已解锁的 SSR 自选名额。')
        directory = world.save_manager.sav_dir
        roster = [*ids, SHOPKEEPER]
        if starter:
            roster.append(starter)
        world.__init__(None if mode == 'legacy' else roster)
        world.save_manager.sav_dir = directory
        world.codex_manager = codex
        port = world.port_manager
        port.mode = mode
        if mode != 'legacy':
            world.player.set_money(1500)
            port.cubes = 2
            port.tickets = 20 if mode == 'new' and not ids else 0
            port.buildings = {
                f: {'port', 'dorm'} if mode == 'veteran' else
                {'port', 'dorm', 'kitchen', 'hall'} if f == faction else set()
                for f in DORMS
            }
            port.staff_quarters = not port.is_open('重樱')
            port._assign_staff_home()
            port._refresh_map()
            if starter:
                port.initial_secretary = starter
                port.orientation_pending = mode == 'new' or setup.get('orientation', True) is not False
                world.npc_manager.set_secretary_ship_proc(starter, world.player)
                world.npc_manager.set_loc(starter, 'home', 'secretary_room')
        return _result(True, '开局已确认。')

    def _assign_staff_home(self):
        """仅在本局替换员工住所。日后扩建重樱不搬家，保证在途路线和门禁持续有效。"""
        if not self.staff_quarters:
            return
        nm = self.world.npc_manager
        template = nm.shipgirls_db[SHOPKEEPER]
        home = template['location']
        del nm.home_owners[home['region'], home['node']]
        nm.home_owners[STAFF_HOME['region'], STAFF_HOME['node']] = SHOPKEEPER
        nm.shipgirls_db[SHOPKEEPER] = {**template, 'location': STAFF_HOME.copy()}
        nm.shipgirls[SHOPKEEPER].location = STAFF_HOME.copy()

    def _refresh_map(self):
        """道路仅连接开放的区域，未入港舰娘的住所及未建功能房不参与寻路。"""
        from game_engine.research_ships import install_research_room
        nm = self.world.npc_manager
        missing = defaultdict(set)
        for (region, node), uid in nm.home_owners.items():
            if uid not in nm.shipgirls:
                missing[region].add(node)
        if self.staff_quarters:
            original = type(nm).shipgirls_db[SHOPKEEPER]['location']
            missing[original['region']].add(original['node'])
        blocked = {}
        ports_only = {}
        for faction, region in DORMS.items():
            built = self.buildings[faction]
            blocked[region] = None if 'port' not in built else {
                spec[4] for key, spec in BUILDINGS.items() if key not in built and spec[4]
            }
            if 'port' in built and 'dorm' not in built:
                blocked[region].update(node for node in MAP_DB[region] if node.endswith('_corridor'))
                ports_only[region] = faction
        mm = self.world.map_manager
        mm.apply_port(blocked, missing, rebuild=False, staff_quarters=self.staff_quarters)
        for region, faction in ports_only.items():
            mm.regions[region]['name'] = faction + '港区'
            mm.maps[region]['corridor']['name'] = faction + '港区大厅'
        for uid in nm.shipgirls:
            if uid not in self.catalog:
                install_research_room(self.world, uid, rebuild=False)
        mm._build_all_pairs_shortest_path()
        self.refresh_offices()

    def _district_state(self, district):
        f = district['id']
        built = self.buildings[f]
        available = _options(f)
        facilities = []
        for key, (name, price, gems, required, _) in BUILDINGS.items():
            if key in available:
                facilities.append({'id': key, 'name': name, 'built': key in built, 'money': price,
                                   'diamonds': gems, 'available': key not in built and
                                   (required is None or required in built)})
        owned = sum(self.faction_of(uid) == f for uid in self.world.npc_manager.shipgirls)
        return {**district, 'owned': owned, 'buildings': facilities}

    def build(self, faction, building, currency='money'):
        if (not isinstance(faction, str) or faction not in DORMS or not isinstance(building, str)
                or building not in _options(faction) or currency not in ('money', 'diamonds')):
            return _result(False, '未识别的港区、建筑或支付方式。')
        name, money, gems, required, _ = BUILDINGS[building]
        built = self.buildings[faction]
        if building in built:
            return _result(False, '该设施已经建成。')
        if required and required not in built:
            return _result(False, '请先建设' + BUILDINGS[required][0] + '。')
        player = self.world.player
        if currency == 'diamonds':
            if not gems or player.diamonds < gems:
                return _result(False, '当前无法用钻石支付。')
            player.set_diamonds(player.diamonds - gems)
        else:
            if player.money < money:
                return _result(False, '资金不足。')
            player.set_money(player.money - money)
        built.add(building)
        self._refresh_map()
        if building == 'dorm' and sum(self.is_open(f) for f in DORMS) == 2:
            self.world.codex_manager.achieve('second_port')
        return _result(True, f'{faction}的{name}已经建成。')

    def _pool(self, key):
        name, money, cubes, default, weights = POOLS[key]
        excluded = set(self.world.npc_manager.shipgirls) | {order['ship_id'] for order in self.orders}
        candidates = [
            {**s, 'minutes': 0 if key == 'ticket' else MINUTES.get(uid, default)}
            for uid, s in self.catalog.items()
            if uid not in excluded and self.is_open(s['faction']) and _eligible(s, key)
        ]
        present = {s['rarity'] for s in candidates}
        weighted = {r: weight if r in present else 0 for r, weight in zip(RARITIES, weights)}
        total = sum(weighted.values())
        odds = {r: round(value * 100 / total, 3) if total else 0 for r, value in weighted.items()}
        return {'id': key, 'name': name, 'money': money, 'cubes': cubes, 'count': len(candidates),
                'odds': odds, 'candidates': candidates}

    def get_state(self):
        now = self.world.time_manager.get_total_minutes()
        player = self.world.player
        orders = []
        for order in self.orders:
            remaining = max(0, order['finish'] - now)
            ship = self.catalog[order['ship_id']]
            orders.append({**ship, **order, 'remaining': remaining, 'ready': not remaining})
        return {
            'mode': self.mode, 'money': player.money, 'diamonds': player.diamonds, 'oil': player.oil,
            'cubes': self.cubes, 'tickets': self.tickets,
            'can_claim_supply': self.supply_day < self.world.time_manager.day,
            'owned_count': len(self.world.npc_manager.shipgirls),
            'factions': [self._district_state(d) for d in self._districts(include_research=True)],
            'pools': [self._pool(k) for k in POOLS], 'orders': orders,
        }

    def claim_supply(self):
        day = self.world.time_manager.day
        if self.supply_day >= day:
            return _result(False, '今天的补给已经领取。')
        self.supply_day = day
        self.cubes += 2
        return _result(True, '获得 2 个心智魔方。')

    def construct(self, pool_id):
        if not isinstance(pool_id, str) or pool_id not in POOLS:
            return _result(False, '建造类型无效。')
        pool = self._pool(pool_id)
        if not pool['count']:
            return _result(False, '没有可建造的舰娘，请先开放其他阵营的港区与宿舍。')
        player = self.world.player
        if pool_id == 'ticket' and self.tickets < 1:
            return _result(False, '立即建造券不足。')
        if player.money < pool['money'] or self.cubes < pool['cubes']:
            return _result(False, '资金或心智魔方不足。')
        tiers = [r for r in RARITIES if pool['odds'][r]]
        rarity = choices(tiers, weights=[POOLS[pool_id][4][RARITIES.index(r)] for r in tiers])[0]
        ship = choice([s for s in pool['candidates'] if s['rarity'] == rarity])
        if pool_id == 'ticket':
            if not self.recruit(ship['id']):
                return _result(False, '该舰娘暂时无法入港。')
            self.tickets -= 1
            self.world.codex_manager.achieve('first_build')
            return _result(True, f"{ship['name']}已立即入港。", ship_id=ship['id'])
        player.set_money(player.money - pool['money'])
        self.cubes -= pool['cubes']
        order = {'id': f'order_{self.next_order}', 'ship_id': ship['id'], 'pool': pool_id,
                 'finish': self.world.time_manager.get_total_minutes() + ship['minutes']}
        self.next_order += 1
        self.orders.append(order)
        return _result(True, f"{ship['name']}已开始建造，需要 {ship['minutes']} 分钟。", order_id=order['id'])

    def claim(self, order_id):
        order = next((row for row in self.orders if row['id'] == order_id), None)
        if not order or order['finish'] > self.world.time_manager.get_total_minutes():
            return _result(False, '没有可领取的建造结果。')
        uid = order['ship_id']
        if not self.recruit(uid):
            return _result(False, '无法入港，请检查宿舍和已拥有名单。')
        self.orders.remove(order)
        self.world.codex_manager.achieve('first_build')
        return _result(True, self.catalog[uid]['name'] + '已入港。', ship_id=uid)

    def recruit(self, ship_id):
        """普通建造和科研共用入港操作，立即初始化独立住房和日程。"""
        from game_engine.research_ships import research_templates
        world = self.world
        nm = world.npc_manager
        if not isinstance(ship_id, str) or ship_id in nm.shipgirls:
            return False
        template = nm.shipgirls_db.get(ship_id) or research_templates().get(ship_id)
        if not template or not self.is_open(_value(template, 'alignment')):
            return False
        ship = ShipGirl(**deepcopy(template))
        nm.shipgirls_db[ship_id] = template
        nm.shipgirls[ship_id] = ship
        self._refresh_map()
        world.activity_manager.reset_activity(ship_id)
        world.activity_manager.reset_will_activity(ship_id)
        world.research_manager.sync_ship(ship_id)
        return True

    def terminal_workshop(self, app=None):
        """仅在茗实际值守超市时受理开发，首版免费即时安装。"""
        from game_engine.commands.interact.akashi_shop import can
        owner = self.world.npc_manager.shipgirls.get(SHOPKEEPER)
        available = bool(owner and can(self.world, owner))
        if not available and owner and owner is self.world.npc_manager.secretary_ship:
            message = '茗正在担任秘书舰，暂停柜台工作。请在起床菜单更换秘书舰后再来。'
        elif not available:
            message = '茗尚未在柜台值班。请在 08:30–19:30 到茗的超市，等她到岗后再试。'
        elif app is None:
            message = '选择要开发的应用，免费即时安装到本局指挥终端。'
        elif app not in TERMINAL_APPS or app in self.terminal_apps:
            return _result(False, '应用不存在或已经安装。')
        else:
            self.terminal_apps.append(app)
            message = '开发完成，已安装到指挥终端。'
        return _result(available, message, installed=list(self.terminal_apps), catalog=list(TERMINAL_APPS))

    def save(self):
        return {
            'mode': self.mode, 'staff_quarters': self.staff_quarters,
            'cubes': self.cubes, 'tickets': self.tickets, 'supply_day': self.supply_day,
            'initial_secretary': self.initial_secretary, 'orientation_pending': self.orientation_pending,
            'terminal_apps': list(self.terminal_apps),
            'next_order': self.next_order, 'orders': deepcopy(self.orders),
            'buildings': {f: sorted(built) for f, built in self.buildings.items()},
        }

    def prepare_load(self, data, roster):
        """先核对待加载的港区、订单和名单，失败时不更改当前局。"""
        from game_engine.research_ships import research_projects
        if data is None:
            data = type(self)(self.world).save()
            data.pop('terminal_apps')
        if not isinstance(data, dict) or data.get('mode') not in ('legacy', 'new', 'veteran'):
            raise ValueError('无法识别开局模式')
        if not isinstance(roster, dict) or not all(isinstance(uid, str) for uid in roster):
            raise ValueError('无法识别入港名单')
        staff = data.get('staff_quarters', False)
        if type(staff) is not bool or (staff and (data['mode'] != 'new' or SHOPKEEPER not in roster)):
            raise ValueError('超市员工住所记录无效')
        # 旧存档已有六个快捷入口，保留原有访问能力。
        apps = data.get('terminal_apps', list(TERMINAL_APPS))
        if (not isinstance(apps, list) or any(app not in TERMINAL_APPS for app in apps)
                or len(set(apps)) != len(apps)):
            raise ValueError('指挥终端应用记录无效')
        fields = {'mode': data['mode'], 'staff_quarters': staff, 'terminal_apps': list(apps)}
        starter = data.get('initial_secretary')
        pending = data.get('orientation_pending', False)
        if ((starter is not None and (starter not in STARTERS.values() or starter not in roster))
                or type(pending) is not bool or (pending and not starter)):
            raise ValueError('初始秘书舰记录无效')
        fields.update(initial_secretary=starter, orientation_pending=pending)
        for key in ('cubes', 'tickets', 'supply_day', 'next_order'):
            value = data[key]
            if type(value) is not int or value < (1 if key == 'next_order' else 0):
                raise ValueError('无效港区资源或时间')
            fields[key] = value

        buildings = {f: set(data['buildings'][f]) for f in DORMS}
        for f, built in buildings.items():
            if built - _options(f) or any(BUILDINGS[b][3] and BUILDINGS[b][3] not in built for b in built):
                raise ValueError('建筑记录与前置条件冲突')
        fields['buildings'] = buildings
        opened = {f for f in DORMS if {'port', 'dorm'} <= buildings[f]}

        # 旧档保留全员，科研舰按实际领取记录恢复，缺少新字段不影响原有角色。
        ids = list(roster) if data['mode'] != 'legacy' else [
            *self.catalog, *(uid for uid in roster if uid.startswith('research_'))]
        research = {ship['id']: ship for ship in research_projects()}
        for uid in ids:
            ship = self.catalog.get(uid) or research.get(uid)
            if not ship or (ship['faction'] not in opened and not (staff and uid == SHOPKEEPER)):
                raise ValueError('入港名单不明或已有舰娘的宿舍缺失')

        used, codes = set(ids), set()
        if not isinstance(data['orders'], list):
            raise ValueError('建造队列损坏')
        for row in data['orders']:
            uid, code, pool = row['ship_id'], row['id'], row['pool']
            if (uid not in self.catalog or uid in used or self.catalog[uid]['faction'] not in opened
                    or pool not in ('light', 'heavy', 'special') or not _eligible(self.catalog[uid], pool)
                    or not isinstance(code, str) or not code.startswith('order_') or code in codes
                    or not code[6:].isdecimal() or not 0 < int(code[6:]) < fields['next_order']
                    or type(row['finish']) is not int or row['finish'] < 0):
                raise ValueError('建造队列损坏')
            used.add(uid)
            codes.add(code)
        fields['orders'] = deepcopy(data['orders'])
        return fields, ids

    def load(self, fields, ids):
        """应用通过校验的港区记录，并根据名单重建本局住房。"""
        nm = self.world.npc_manager
        previous_mode = self.mode
        had_research = any(uid not in self.catalog for uid in nm.shipgirls)
        for key, value in fields.items():
            setattr(self, key, value)
        nm.reset_roster(ids)
        self._assign_staff_home()
        if (self.mode != 'legacy' or previous_mode != 'legacy' or had_research
                or any(uid not in self.catalog for uid in ids)):
            self._refresh_map()
        else:
            self.refresh_offices()
