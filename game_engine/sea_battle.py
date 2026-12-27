"""海域连续作战。只在开战时读取港区，费用、时间和战利品由出击入口统一结算。"""

import json
from copy import deepcopy

from config.battle_config import POSITION, ROWS, TIME_LIMIT
from data.data_loader import DATA_DIR
from game_engine.character_sheet import panel_rows
from game_engine.fleet_battle import FleetBattle, unit


_DATA = json.loads((DATA_DIR / 'sea/stages.json').read_text(encoding='utf-8'))
_LEVEL = _DATA['level_damage']
_LEVEL_HINT = (f"每相差 1 级，高等级舰的伤害提高 {_LEVEL['percent_per_level']}%，低等级舰相应降低，"
               f"最多增减 {_LEVEL['max_gap'] * _LEVEL['percent_per_level']}%。")
STAGES = {
    stage['id']: {
        'id': stage['id'], 'name': stage['name'], 'chapter': chapter_id, 'chapter_name': chapter['name'],
        'level': stage['level'], 'boss': '、'.join(stage['bosses']), 'boss_level': stage['boss_level'],
        'waves': len(stage['encounters']) + 1,
        'level_hint': _LEVEL_HINT if chapter_id >= _LEVEL['from_chapter'] else '',
    }
    for chapter_id, chapter in enumerate(_DATA['chapters'], 1)
    for stage in chapter['stages']
}
_ROUTES = {stage['id']: stage for chapter in _DATA['chapters'] for stage in chapter['stages']}


def normal_fleet_sizes(key):
    """按实际交战顺序列出普通波的编制，不把旗舰的护卫另算一队。"""
    return tuple(len(_DATA['formations'][name]) for name in _ROUTES[key]['encounters'])


def _allies(world, ids):
    """遵守演习前后排顺序，剔除借用舰。面板已包含舰装和改造加成。"""
    manager = world.battle_manager
    roster = {k: s for k, s in manager.roster().items() if k in world.npc_manager.shipgirls}
    error = manager.validate(ids, roster)
    if error:
        raise ValueError(error)
    allies = []
    for row in ROWS:
        for key in ids:
            if roster[key]['row'] == row:
                gear = world.research_manager.gear
                stats = gear.battle_panel(key)
                allies.append(unit(roster[key], stats, len(allies), enhancement=gear.combat_effects(key)))
    return allies


class SeaBattle(FleetBattle):
    """一场出击共用一个时钟，转波时只替换敌舰，保留损伤、装填、冷却及技能效果。"""

    def __init__(self, world, stage_id, ids):
        self.stage_id = stage_id
        self.stage = STAGES[stage_id]
        self.wave = 1
        self.waves = self.stage['waves']
        self.reports = []
        self._wave_start = self._last_recovery = self._past_damage = 0
        manager = world.battle_manager
        # 首波与旗舰共用演习时限，每多一波护卫再留 20 秒。
        super().__init__(_allies(world, ids), self._enemies(), manager.rank, manager.learned,
                         label=f"{stage_id} {self.stage['name']}", limit=TIME_LIMIT + 20 * (self.waves - 2))
        self._announce()

    @property
    def is_boss(self):
        return self.wave == self.waves

    @property
    def wave_name(self):
        if self.is_boss:
            return '旗舰队 · ' + self.stage['boss']
        return _ROUTES[self.stage_id]['encounters'][self.wave - 1]

    @property
    def damage_taken(self):
        return self._past_damage + sum(s['damage'] for s in self.enemies)

    def _announce(self):
        self.record(f'第 {self.wave}/{self.waves} 波　{self.wave_name}。')

    def _enemies(self):
        chapter = _DATA['chapters'][self.stage['chapter'] - 1]
        route = _ROUTES[self.stage_id]
        if self.is_boss:
            names = route['guards'] + route['bosses']
        else:
            names = _DATA['formations'][self.wave_name]
        enemies = []
        for i, name in enumerate(names):
            profile = _DATA['ships'][name]
            flagship = name in route['bosses']
            level = self.stage['boss_level' if flagship else 'level']
            factor = chapter['boss_factor' if flagship else 'normal_factor']
            info = {
                'id': f'sea_{self.wave}_{i}', 'name': name if flagship else f'敌{name} {i + 1}',
                'type': profile['type'], 'armor': profile['armor'], 'row': POSITION[profile['type']],
                'level': level, 'is_boss': flagship,
            }
            enemies.append(unit(info, panel_rows(profile['panel'], level, False, {}), i, factor))
        return enemies

    def damage(self, actor, target, friendly):
        # 按本次出手的两艘舰计算等级差，和装甲、战术等修正一起在最后取整。
        scale = 1
        if self.stage['chapter'] >= _LEVEL['from_chapter']:
            cap = _LEVEL['max_gap']
            gap = max(-cap, min(cap, actor['level'] - target['level']))
            scale += gap * _LEVEL['percent_per_level'] / 100
        return super().damage(actor, target, friendly, level_factor=scale)

    def tick(self):
        if self.result:
            return
        super().tick()
        if not self.result:
            return
        # 最后一秒消灭旗舰队仍算胜利；同秒全灭或时限内只打完了护卫均未通关。
        if self.result == '平局' or (not self.is_boss and self.elapsed >= self.limit):
            self.result = '战败'
        remaining = sum(s['hp'] > 0 for s in self.allies)
        self.reports.append({
            'wave': self.wave, 'name': self.wave_name, 'is_boss': self.is_boss, 'result': self.result,
            'seconds': self.elapsed - self._wave_start, 'remaining': remaining,
            'damage': sum(s['max_hp'] - s['hp'] for s in self.enemies),
            'damage_taken': sum(s['damage'] for s in self.enemies),
            'recovery': self.recovery - self._last_recovery,
        })
        if self.result == '战败':
            reason = '我方全员退场' if not remaining else '未在时限内消灭全部敌舰'
            self.record(f'第 {self.wave} 波战败，{reason}。')
        elif self.is_boss:
            self.record(f"{self.stage_id} 胜利，已击破旗舰队。")
        else:
            self._past_damage = self.damage_taken
            self._wave_start, self._last_recovery = self.elapsed, self.recovery
            self.wave += 1
            self.enemies = self._enemies()
            self.focus = None
            self.result = ''
            self._announce()

    def simulate(self):
        """与连续点击推进完全一致，不代替玩家选择集火或消耗主动技能。"""
        while not self.result:
            self.tick()
        return self.result

    def snapshot(self):
        return {**super().snapshot(), 'stage_id': self.stage_id, 'wave': self.wave,
                'waves': self.waves, 'is_boss': self.is_boss, 'wave_name': self.wave_name,
                'reports': deepcopy(self.reports), 'damage_taken': self.damage_taken}
