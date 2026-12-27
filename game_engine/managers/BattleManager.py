"""管理港区舰队演习、编队和指挥官的通用战术。"""
from copy import deepcopy

from config.battle_config import (DRILLS, DRILL_SHIPS, MAX_RANK, POSITION, RANK_BONUS,
                                  ROW_SIZE, ROWS, SKILLS, STARTER, XP_STEP)
from game_engine.character_sheet import panel_rows, sortie_oil
from game_engine.fleet_battle import FleetBattle, unit


class BattleManager:
    def __init__(self, world):
        self.world = world
        self.revision = 0
        self.load(None)

    @property
    def rank(self):
        return min(MAX_RANK, 1 + self.xp // XP_STEP)

    @property
    def points(self):
        return self.rank - len(self.learned - set(STARTER))

    def save(self):
        # 演习需先结束或撤退才能返回港区存档。临时损伤、冷却和陪练舰不进入角色存档。
        return {'xp': self.xp, 'learned': sorted(self.learned - set(STARTER)),
                'formation': list(self.formation), 'drill': self.drill}

    def load(self, data):
        data = data if isinstance(data, dict) else {}
        self.battle = None
        self.revision += 1
        xp = data.get('xp')
        self.xp = min((MAX_RANK - 1) * XP_STEP, max(0, xp)) if type(xp) is int else 0
        self.learned = set(STARTER)
        if isinstance(data.get('learned'), list):
            for key in data['learned']:
                if self.points and isinstance(key, str) and key in SKILLS and SKILLS[key]['rank'] <= self.rank:
                    self.learned.add(key)
        drill = data.get('drill')
        self.drill = drill if isinstance(drill, str) and drill in DRILLS else 'practice'
        self.formation = []
        if data.get('formation'):
            roster = self.roster()
            if not self.validate(data['formation'], roster):
                self.formation = list(data['formation'])

    def _real_roster(self):
        """演习和正式出击共用实际入港名单、改造后舰种和前后排限制。"""
        research = self.world.research_manager
        result = {}
        for key in self.world.npc_manager.shipgirls:
            kind = research.effective_ship_type(key)
            if kind in POSITION:
                result[key] = {'type': kind, 'row': POSITION[kind]}
        return result

    def roster(self):
        result = self._real_roster()
        for key, entry in result.items():
            ship = self.world.npc_manager.shipgirls[key]
            entry.update(id=key, name=ship.name, level=ship.combat_level, armor=ship.armor_type,
                         rarity=ship.effective_rarity or ship.rarity,
                         avatar=self.world.skin_manager.get_ship_skin_paths(key).get('avatar', ''))
        # 零人开局或仅有单排舰种仍可演习。每个缺失的排仅借一艘，不占用真实库存。
        for row in ROWS:
            if not any(s['row'] == row for s in result.values()):
                key = 'drill_' + row
                _, kind, armor = DRILL_SHIPS[row][0]
                result[key] = {'id': key, 'name': row + '教练舰', 'type': kind, 'row': row,
                               'level': 1, 'armor': armor, 'rarity': '借用', 'avatar': ''}
        return result

    @staticmethod
    def validate(ids, roster):
        if not isinstance(ids, list) or any(not isinstance(k, str) or k not in roster for k in ids):
            return '编队中有不可用的舰娘，请重新选择。'
        if len(set(ids)) != len(ids):
            return '同一艘舰不能重复入队。'
        for row in ROWS:
            if not 1 <= sum(roster[k]['row'] == row for k in ids) <= ROW_SIZE:
                return f'{row}需要 1～{ROW_SIZE} 艘。'
        return ''

    def sortie_quote(self, ids):
        """正式出击试算不扣费。教练舰只能参加免费演习。"""
        error = self.validate(ids, self._real_roster())
        cost = 0
        oil = self.world.player.oil
        if not error:
            for key in ids:
                amount = sortie_oil(key, self.world.research_manager.is_retrofitted(key))
                if type(amount) is not int or amount <= 0:
                    error = '舰娘油耗资料不完整，无法出击。'
                    cost = 0
                    break
                cost += amount
            if cost > oil:
                error = f'石油不足，出击需要 {cost}，当前有 {oil}，还差 {cost - oil}。'
        return {'ok': not error, 'message': error, 'cost': cost, 'oil': oil, 'revision': self.revision}

    def charge_sortie_oil(self, ids, revision):
        """仅供正式任务通过其他检查后在同一次操作内调用，不向前端开放单独扣费。"""
        quote = self.sortie_quote(ids)
        if type(revision) is not int or revision != self.revision or self.battle:
            return {**quote, 'ok': False, 'message': '战斗状态已变化，请重新确认出击。'}
        if not quote['ok']:
            return quote
        self.world.player.set_oil(quote['oil'] - quote['cost'])
        self.revision += 1
        return {**quote, 'oil': self.world.player.oil, 'revision': self.revision}

    def commander(self):
        """指挥官资料页与演习使用同一份进度，不必为查阅资料加载全港头像。"""
        return {'name': self.world.player.name, 'rank': self.rank, 'max_rank': MAX_RANK,
                'bonus': RANK_BONUS * (self.rank - 1), 'per_rank': RANK_BONUS,
                'xp': self.xp % XP_STEP, 'step': XP_STEP, 'points': self.points,
                'learned': [key for key in SKILLS if key in self.learned],
                'active_names': [v['name'] for k, v in SKILLS.items() if k in self.learned and 'cooldown' in v],
                'passive_names': [v['name'] for k, v in SKILLS.items() if k in self.learned and 'cooldown' not in v]}

    def snapshot(self):
        result = {**self.commander(), 'revision': self.revision, 'skills': deepcopy(SKILLS),
                  'drill': self.drill, 'drills': deepcopy(DRILLS),
                  'battle': self.battle.snapshot() if self.battle else None}
        if not self.battle:
            roster = self.roster()
            recommended = []
            for row in ROWS:
                group = [s for s in roster.values() if s['row'] == row]
                group.sort(key=lambda s: -s['level'])
                recommended.extend(s['id'] for s in group[:ROW_SIZE])
            formation = recommended if self.validate(self.formation, roster) else list(self.formation)
            result.update(roster=list(roster.values()), recommended=recommended,
                          formation=formation, rows=deepcopy(ROWS), capacity=ROW_SIZE)
        return result

    def _start(self, roster):
        allies, enemies = [], []
        level = round(sum(roster[k]['level'] for k in self.formation) / len(self.formation))
        if self.drill == 'practice':
            level = 1
        elif self.drill == 'elite':
            level = min(125, level + 15)
        for row in ROWS:
            group = [roster[k] for k in self.formation if roster[k]['row'] == row]
            for i, ship in enumerate(group):
                source, kind, armor = DRILL_SHIPS[row][i]
                if ship['id'].startswith('drill_'):
                    attributes = panel_rows(source, 1, False, {})
                    enhancement = (0, 0)
                else:
                    gear = self.world.research_manager.gear
                    attributes = gear.battle_panel(ship['id'])
                    enhancement = gear.combat_effects(ship['id'])
                index = len(allies)
                allies.append(unit(ship, attributes, index, enhancement=enhancement))
                foe = {'id': f'enemy_{index}', 'name': f'敌{kind} {index + 1}', 'type': kind,
                       'row': row, 'armor': armor, 'level': level}
                enemies.append(unit(foe, panel_rows(source, level, False, {}), index, DRILLS[self.drill]['factor']))
        self.battle = FleetBattle(allies, enemies, self.rank, self.learned)

    def _configure(self, action, payload):
        if action == 'reset':
            self.learned = set(STARTER)
            return ''
        if action == 'learn':
            key = payload.get('key')
            if not isinstance(key, str) or key not in SKILLS or key in self.learned:
                return '请选择尚未学习的技能。'
            if self.rank < SKILLS[key]['rank'] or not self.points:
                return '指挥等级或战术点不足。'
            self.learned.add(key)
            return ''
        if action not in ('start', 'formation'):
            return '请先编队并开始演习。'
        ids, drill = payload.get('ids'), payload.get('drill')
        if not isinstance(drill, str) or drill not in DRILLS:
            return '演习难度无效。'
        roster = self.roster()
        error = self.validate(ids, roster)
        if error:
            return error
        self.formation, self.drill = list(ids), drill
        if action == 'start':
            self._start(roster)
        return ''

    def _act(self, action, payload):
        battle = self.battle
        if action == 'leave':
            self.battle = None
            return ''
        if battle.result:
            return '本场已结束，请返回编队。'
        key = payload.get('key')
        if action == 'aim':
            return battle.aim(key)
        if action == 'cast' and isinstance(key, str):
            return battle.cast(key)
        if action != 'tick':
            return '演习中不可更换编队或学习技能。'
        battle.tick()
        if battle.result:
            old_xp, old_rank = self.xp, self.rank
            gain = {'胜利': 3, '平局': 2, '战败': 1}[battle.result]
            self.xp = min((MAX_RANK - 1) * XP_STEP, old_xp + gain)
            battle.record(f'{battle.result}，指挥经验 +{self.xp - old_xp}。')
            if self.rank > old_rank:
                battle.record(f'指挥等级提升到 Lv.{self.rank}，战术点 +1。')
        return ''

    def execute(self, action, payload):
        """用版本号拒绝旧面板、重复请求和撤退后迟到的自动步进。"""
        if not isinstance(payload, dict) or type(payload.get('revision')) is not int or payload['revision'] != self.revision:
            error = '演习状态已变化，已刷新。'
        elif self.world.is_training() or self.world.event_manager.pending_choice:
            error = '请先处理当前行动。'
        else:
            error = self._act(action, payload) if self.battle else self._configure(action, payload)
            if not error:
                self.revision += 1
        return {'ok': not error, 'message': error, 'state': self.snapshot()}
