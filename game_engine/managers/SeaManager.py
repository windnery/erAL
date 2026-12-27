"""海域开拓入口。调用原有编队报价、港区时钟和背包，战斗本身不直接操作资源。"""

from copy import deepcopy
from itertools import count

from config.battle_config import ROWS, ROW_SIZE, SKILLS
from config.sea_config import (
    BUILD_MINUTES, DANGER_STEPS, MATERIALS, MINUTES_PER_WAVE, OCCUPY_MINUTES,
    FLAGSHIP_SUPPLIES, OIL_FIELDS, RESCUE_MINUTES, STARTER_DESIGNS,
)
from game_engine.character_sheet import sortie_oil
from game_engine.blueprints import POOLS
from game_engine.gear_enhancement import drop_text, enhancement_drops
from game_engine.models.port_calendar import port_date
from game_engine.models.sea_chart import ORDER, SeaChart, next_month, victory_money_range
from game_engine.sea_battle import STAGES
from game_engine.sea_contracts import escort_contracts, fleet_totals
from game_engine.sea_sortie import SeaSortie


# 多次开局、读档及不同窗口共用一条版本序列，上一局的旧按钮不能在新局重复执行。
_REVISIONS = count(1)


class SeaManager:
    def __init__(self, world):
        self.world = world
        self.clock = world.time_manager
        self.fleet = world.battle_manager
        self.load(None)

    @property
    def now(self):
        return self.clock.get_total_minutes()

    @property
    def underway(self):
        return self.sortie is not None and not self.sortie.battle.result

    @property
    def revision(self):
        # 在海图之外推进时间、换编队或消耗资源时，旧的确认框同样失效。
        player = self.world.player
        gear = self.world.research_manager.gear
        loadouts = () if self.sortie else tuple((key, tuple(row)) for key, row in gear.loadouts.items())
        # 起床时间和咖啡效果会改变长行动的疲倦预估，体力不足还会触发额外休息和日结。
        fatigue = (player.wake_time['hour'], player.wake_time['minute'], player.get_stamina(),
                   player.get_energy(), *(bool(player.cflag.get(k)) for k in ('sleeping', 'resting', 'caffeine')))
        stamp = (self.now, self.fleet.revision, player.oil, player.money, self.world.port_manager.cubes, loadouts, fatigue)
        if self._stamp != stamp:
            self._stamp = stamp
            self._revision = next(_REVISIONS)
        return self._revision

    def save(self):
        active = self.sortie.save() if self.underway else None
        if active:
            active.update(time_notes=list(self.time_notes), notices=list(self.notices))
        return {**self.chart.save(), 'selected': self.selected, 'sortie': active}

    def save_paused(self, revision, slot, version):
        """只写入刚确认过的槽位，不结算、不推进战斗，其他窗口的旧确认不能覆盖新档。"""
        saves = self.world.save_manager
        if not self.underway or type(revision) is not int or revision != self.revision:
            return {'ok': False, 'message': '战况已变化，请重新查看战斗后再存档。'}
        if type(slot) is not int or not 1 <= slot <= saves.MAX_SLOTS:
            return {'ok': False, 'message': '请选择有效的存档槽位。'}
        try:
            if not isinstance(version, str) or saves.slot_version(slot) != version:
                return {'ok': False, 'message': '该槽位已变化，请重新查看存档列表。'}
            saves.save_game(slot)
        except OSError:
            return {'ok': False, 'message': '存档未写入，请检查可用空间和目录权限。'}
        return {'ok': True, 'message': f'战况已保存到槽位 {slot}，读档后从暂停处继续。'}

    def load(self, data):
        data = data if isinstance(data, dict) else {}
        self._stamp = None
        self.summary = None
        self.notices = []
        self.time_notes = []
        self.chart = SeaChart(data, self.now)
        selected = data.get('selected')
        self.selected = selected if isinstance(selected, str) and selected in STAGES else ORDER[0]
        self.sortie = SeaSortie.restore(self.world, self.chart, data.get('sortie'))
        if self.sortie:
            self.selected = self.sortie.battle.stage_id
            for field in ('time_notes', 'notices'):
                lines = data['sortie'].get(field)
                if isinstance(lines, list):
                    setattr(self, field, [v for v in lines if isinstance(v, str)])
        elif data.get('sortie') is not None:
            self.summary = {'title': '出击记录无法恢复', 'lines': ['本场已撤退，保留海域进度，不重复扣油或发奖。']}

    def on_day_change(self, previous_day, day):
        for due, money in self.chart.trade_payments(previous_day, day):
            player = self.world.player
            player.set_money(player.money + money)
            self.clock.journal.record((due - 1) * 1440, 'sea_trade', '港区 · 都市航线',
                                      f'上月贸易结算，资金 +{money}')

    def _roster(self):
        research = self.world.research_manager
        ships = [s for s in self.fleet.roster().values() if s['id'] in self.world.npc_manager.shipgirls]
        for ship in ships:
            ship['oil'] = sortie_oil(ship['id'], research.is_retrofitted(ship['id']))
        return ships

    def _contracts(self, key, ids):
        return escort_contracts(STAGES[key]['chapter'], self.chart.danger.get(key), DANGER_STEPS[0],
                                fleet_totals(self.world, ids), opened=self.chart.cleared(key))

    def _can_rescue(self, key, quote):
        # 仅供尚未打通起步油田、连一次出击都负担不起的编队使用，每日最多救急一次。
        return (key == ORDER[0] and self.chart.danger.get(key, DANGER_STEPS[0]) > 0
                and not any('since' in well for well in self.chart.islands.values())
                and self.chart.rescue_day != self.clock.day and quote['cost'] > quote['oil'])

    def _stock(self, items):
        bag = self.world.item_manager
        return [{'key': item, 'name': bag.get_item_name_by_id(item), 'owned': bag.items.get(item, 0),
                 'count': amount} for item, amount in items.items()]

    def snapshot(self, stage_id=None, ids=None):
        player = self.world.player
        common = {'revision': self.revision, 'now': self.now, 'oil': player.oil,
                  'money': player.money, 'diamonds': player.diamonds, 'cubes': self.world.port_manager.cubes,
                  'summary': deepcopy(self.summary)}
        if self.sortie:
            battle = self.sortie.battle
            return {**common, **self.fleet.commander(), 'skills': deepcopy(SKILLS),
                    'stage': dict(STAGES[battle.stage_id]), 'battle': battle.snapshot()}
        key = stage_id if isinstance(stage_id, str) and stage_id in STAGES else self.selected
        zones = [self.chart.zone(k, self.now) for k in ORDER]
        stage = zones[ORDER.index(key)]
        roster = self._roster()
        real = {s['id']: s for s in roster}
        recommended = []
        for row in ROWS:
            group = [s for s in roster if s['row'] == row and s['oil']]
            group.sort(key=lambda s: (-s['level'], s['oil']))
            recommended.extend(s['id'] for s in group[:ROW_SIZE])
        if ids is None:
            ids = self.fleet.formation if not self.fleet.validate(self.fleet.formation, real) else recommended
        if (not isinstance(ids, list) or any(not isinstance(k, str) or k not in real for k in ids)
                or len(set(ids)) != len(ids) or len(ids) > len(ROWS) * ROW_SIZE):
            ids = []
        quote = self.fleet.sortie_quote(ids)
        islands = [z['island'] for z in zones if z['island'] and z['island']['status'] == 'built']
        last = self.chart.last_trade
        stock = self.chart.supplies(key, self.clock.day) if stage['known'] else {}
        minutes = {'occupy': OCCUPY_MINUTES, 'build': BUILD_MINUTES,
                   'rescue': RESCUE_MINUTES, 'start': stage.get('waves', 0) * MINUTES_PER_WAVE}
        contracts = self._contracts(key, ids)
        durations = set(minutes.values()) | {c['minutes'] for c in contracts}
        return {
            **common, 'battle': None, 'stage': stage, 'zones': zones, 'roster': roster,
            'port_choice': bool(self.world.event_manager.pending_choice),
            'formation': list(ids), 'recommended': recommended, 'rows': list(ROWS), 'capacity': ROW_SIZE,
            'missing_rows': {r: list(kinds) for r, kinds in ROWS.items()
                             if not any(s['row'] == r and s['oil'] for s in roster)},
            'tickets': self.world.port_manager.tickets,
            'quote': quote, 'can_rescue': self._can_rescue(key, quote),
            'notices': list(self.notices),
            'drops': self._stock({k: stock.get(k, 0) for k in MATERIALS}),
            'upgrade_parts': drop_text(key, enhancement_drops(key, bool(stock))) if stage['known'] else None,
            'victory_money': victory_money_range(key) if stage['known'] else None,
            'first_clear': self.chart.first_clear(key),
            'random_design': stage['known'] and key in STARTER_DESIGNS,
            'designs': self.world.research_manager.blueprints.preview(key) if stage['known'] else [],
            'design_target': self.chart.design_target(key) if stage['known'] else None,
            'supplies_claimed': stage['known'] and key in FLAGSHIP_SUPPLIES and not stock,
            'contracts': contracts, 'escort_done': self.chart.escort_day == self.clock.day,
            'stored': sum(well['stored'] for well in islands), 'rate': sum(well['rate'] for well in islands),
            'monthly': sum(z['income'] for z in zones),
            'due': port_date(next_month(self.clock.day)).label(),
            'last_trade': {**last, 'date': port_date(last['day']).label()} if last else None,
            'minutes': minutes, 'stamina': player.get_stamina(),
            'fatigue': {str(t): self.world.player_fatigue_cost(self.now, t) for t in durations},
        }

    def _report(self, key, title, *lines, outcome=''):
        self.summary = {'title': title, 'lines': [*lines, *self.time_notes], 'outcome': outcome}
        self.clock.journal.record(self.now, 'sea_' + title, '海域 ' + key,
                                  title + '　' + '　'.join(self.summary['lines']))
        self.time_notes = []

    def _advance(self, minutes):
        before, balance = self.now, self.world.player.money
        self.notices = self.world.advance_time_with_events(minutes)
        rest = self.now - before - minutes
        extra = self.world.player.money - balance
        self.time_notes = []
        if rest > 0:
            self.time_notes.append(f'体力耗尽，另休息 {rest} 分钟。')
        trade = self.chart.last_trade
        if trade and trade['day'] > before // 1440 + 1:
            self.time_notes.append(f"上月贸易结算资金 +{trade['money']}，已计入余额。")
            extra -= trade['money']
        if extra:
            self.time_notes.append(f'期间港区结算资金 {extra:+}，已计入余额。')

    def _win_or_lose(self):
        sortie = self.sortie
        battle = sortie.battle
        key = battle.stage_id
        costs = f'石油 −{sortie.cost} · 用时 {sortie.minutes} 分钟'
        if battle.result != '胜利':
            self._report(key, '出击战败', costs, '未取得战利品，危险度不变。')
            return
        before = self.chart.danger[key]
        # 必须在危险度下降前判断首通。出发时已扣足全额油耗，首通补给只在胜利后到账。
        first = self.chart.first_clear(key)
        designs, rewards, battle_money = self.chart.victory(key, sortie.departure_day)
        player = self.world.player
        money = battle_money + (first['money'] if first else 0)
        player.set_money(player.money + money)
        after = self.chart.danger[key]
        lines = [costs, f'危险度 {before} → {after}', f'战斗掉落　资金 +{battle_money}']
        if first:
            player.set_oil(player.oil + first['oil'])
            self.world.port_manager.cubes += first['cubes']
            lines.append(f"首通额外　资金 +{first['money']}　石油 +{first['oil']}　心智魔方 +{first['cubes']}")
        lines.append(f'资金余额 {player.money}　剩余石油 {player.oil}')
        lines.extend(self.world.research_manager.blueprints.gain(designs))
        # 高阶部件与章末原料使用同一次首胜判定，避免跨日返港时提前领到下一天的奖励。
        parts = enhancement_drops(key, bool(rewards))
        for item, amount in parts.items():
            self.world.item_manager.gain_items(item, amount)
        description = drop_text(key, parts)
        lines.append('强化部件　' + description['regular'])
        # 次日返港或回看旧战报时，明确是哪一天的首胜，避免和海图的新额度混淆。
        day_label = f'出发日第 {sortie.departure_day} 天'
        if rewards:
            for item, amount in rewards.items():
                self.world.item_manager.gain_items(item, amount)
            lines.append(f'{day_label} · 首胜　' + '　'.join(f"{r['name']} +{r['count']}" for r in self._stock(rewards)))
            if description['daily']:
                lines.append('首胜强化部件　' + description['daily'])
        elif key in FLAGSHIP_SUPPLIES:
            lines.append(f'{day_label} · 本关研发原料已领取。')
        if first:
            lines.append('护航与贸易航线已开通。' + (f'已开放 {ORDER[ORDER.index(key) + 1]}，可直接出击。'
                           if key != ORDER[-1] else '已打通全部海域。'))
        if before and after == 0 and key in OIL_FIELDS:
            lines.append(f'{OIL_FIELDS[key][0]}已安全，可占领资源岛。')
        self._report(key, '海域首通' if first else '清剿胜利', *lines,
                     outcome=f'资金 +{money}　图纸 +{sum(designs.values())}')
        self.summary.update(victory_money=money, battle_money=battle_money, first_clear=first, designs=designs,
                            upgrade_parts=parts)

    def _battle_action(self, action, key):
        if action == 'leave':
            if self.underway:
                self._report(self.selected, '已撤退', f'已消耗 {self.sortie.cost} 石油和 {self.sortie.minutes} 分钟。',
                             '无战利品，危险度不变。')
            self.sortie = None
            return ''
        reason = self.sortie.advance(action, key)
        if not reason and self.sortie.battle.result:
            self._win_or_lose()
        return reason

    def _dispatch(self, action, key, payload):
        ids = payload.get('ids')
        if action in ('sweep', 'escort') and not self.chart.cleared(key):
            return '首次击破旗舰后才可扫荡或护航。'
        quote = self.fleet.sortie_quote(ids)
        cost = quote['cost']
        if type(payload.get('cost')) is not int or payload['cost'] != cost:
            return '编队油耗已变化，请重新确认。'
        if action == 'rescue':
            if not self._can_rescue(key, quote):
                return '近岸救援只供起步阶段油量不足时使用，每天限一次。'
            self.chart.rescue_day = self.clock.day
            self.world.player.set_oil(cost)
            self._advance(RESCUE_MINUTES)
            self._report(key, '近岸救援', f"石油 +{cost - quote['oil']}，仅补足本次编队油耗。")
            return ''
        if not quote['ok']:
            return quote['message']
        if action == 'escort':
            if self.chart.escort_day == self.clock.day:
                return '今天已护航，次日可重新接单。'
            contract = next((c for c in self._contracts(key, ids) if c['id'] == payload.get('contract')), None)
            if not contract or not contract['ok']:
                return '请选择编队达标的护航委托。'
        else:
            # 编队、路线和战斗数据先构建完，再一次性扣费。扫荡与手动完全共用战斗逻辑。
            target = payload.get('design_target', self.chart.design_target(key))
            if (POOLS[key] and target not in POOLS[key]) or (not POOLS[key] and target is not None):
                return '请选择本关掉落的装备图纸。'
            sortie = SeaSortie(self.world, key, ids, cost)
        charge = self.fleet.charge_sortie_oil(ids, quote['revision'])
        if not charge['ok']:
            return charge['message']
        self.fleet.formation = list(ids)
        if action == 'escort':
            self.chart.escort_day = self.clock.day
            self._advance(contract['minutes'])
            player = self.world.player
            player.set_money(player.money + contract['money'])
            player.set_diamonds(player.diamonds + contract['diamonds'])
            rewards = f"资金 +{contract['money']}" + (f"　钻石 +{contract['diamonds']}" if contract['diamonds'] else '')
            self._report(key, contract['name'] + '完成', f"石油 −{cost} · 用时 {contract['minutes']} 分钟",
                         rewards, outcome=rewards)
            return ''
        # 预览不写入进度。首次确认并成功扣油，才为在途战斗留下可恢复的记录。
        self.chart.danger.setdefault(key, DANGER_STEPS[0])
        self.sortie = sortie
        if target:
            self.chart.targets[key] = target
        self.summary = None
        self._advance(sortie.minutes)
        if action == 'sweep':
            return self._battle_action('simulate', None)
        return ''

    def _act(self, action, key, payload):
        chart, player = self.chart, self.world.player
        if self.world.is_training() or self.world.event_manager.pending_choice:
            return '请先处理港区当前行动。'
        if self.fleet.battle:
            return '请先结束舰队演习。'
        if action == 'formation':
            error = self.fleet.validate(payload.get('ids'), self.fleet._real_roster())
            if error:
                return error
            self.fleet.formation = list(payload['ids'])
            self.fleet.revision += 1
            self.notices = []
            self.summary = {'title': '编队已记录', 'lines': ['演习和出击共用这支编队。']}
            return ''
        if action == 'collect':
            amount = chart.collect(self.now)
            if not amount:
                return '油罐中暂无可收取的石油。'
            player.set_oil(player.oil + amount)
            self.notices = []
            self._report(key, '油船回港', f'全部开采点合计石油 +{amount}。', outcome=f'石油 +{amount}')
            return ''
        if not chart.accessible(key):
            return '请先通关上一海域。'
        if action in ('start', 'sweep', 'escort', 'rescue'):
            return self._dispatch(action, key, payload)
        if action not in ('occupy', 'build'):
            return '未知海域操作。'
        island = chart.island(key, self.now)
        if not island or chart.danger.get(key) != 0:
            return '请先将资源岛所在海域的危险度降至 0。'
        if action == 'occupy':
            if island['status'] != 'unclaimed':
                return '已占领此岛。'
            self._advance(OCCUPY_MINUTES)
            chart.islands[key] = {}
            self._report(key, '占领' + island['name'], '可以在此建立石油开采点。')
            return ''
        if island['status'] != 'occupied':
            return '请先占领一座尚未开发的资源岛。'
        if player.money < island['cost']:
            return '建井资金不足。'
        player.set_money(player.money - island['cost'])
        # 指挥官施工后可能因疲倦额外休息，开采点按预定完工时刻开始计产。
        ready = self.now + BUILD_MINUTES
        self._advance(BUILD_MINUTES)
        chart.islands[key] = {'since': ready, 'carry': 0}
        self._report(key, island['name'] + '开采点建成', f"每小时产油 {island['rate']}，满罐 {island['capacity']}。")
        return ''

    def execute(self, action, payload):
        """只接受界面选择。余额、资格、时间、油价和收益都由当前世界重新计算。"""
        payload = payload if isinstance(payload, dict) else {}
        key = payload.get('stage_id')
        valid = isinstance(key, str) and key in STAGES
        if type(payload.get('revision')) is not int or payload['revision'] != self.revision:
            error = '海域或港区状态已变化，请按新数据重新确认。'
        elif self.sortie:
            error = self._battle_action(action, payload.get('key'))
        elif not valid:
            error = '请选择有效海域。'
        else:
            error = self._act(action, key, payload)
            if not error:
                self.selected = key
        if not error:
            self._stamp = None
        return {'ok': not error, 'message': error,
                'state': self.snapshot(key if valid else None, payload.get('ids'))}
