"""游戏内收藏记录。"""

import copy

from game_engine.models.challenges import CHALLENGES
from game_engine.models.repertoire import PIECES, Repertoire
from game_engine.models.fishing import FISH, SPOT_NAMES, fish_hint
from game_engine.models.nature import NATURE, NATURE_SPOTS, nature_hint

PLUSH = {'rabbit': '海盐兔', 'cat': '橘子猫', 'penguin': '苏打企鹅', 'bear': '蜜糖熊', 'seal': '雪团海豹', 'chick': '柠檬小鸡'}


def _is_int(value) -> bool:
    """判断是否为整数（布尔值不算）。"""
    return type(value) is int


class Collection:
    """玩家鱼类、自然观察与毛绒收藏记录。"""

    def __init__(self):
        self._fish: dict[str, dict] = {}
        self._plush: dict[str, dict] = {}
        self._nature: dict[str, dict] = {}
        self._records: dict[str, dict] = {}
        self.repertoire = Repertoire()
        self._goal: dict[str, str] | None = None

    def set_goal(self, kind: str, item_id: str) -> bool:
        """自选一个收藏目标。只保存类型及真实编号，不提前揭示未发现的名字。"""
        if kind == '' and item_id == '':
            self._goal = None
            return True
        catalogs = {'fish': FISH, 'nature': NATURE, 'plush': PLUSH, 'records': CHALLENGES, 'pieces': PIECES}
        if not isinstance(kind, str) or not isinstance(item_id, str) or item_id not in catalogs.get(kind, {}):
            return False
        self._goal = {'kind': kind, 'id': item_id}
        return True

    def best_score(self, key: str) -> int | None:
        return self._records.get(key, {}).get('best')

    def record_challenge(self, key: str, score: int, won: bool, minute: int) -> bool:
        """只登记自然完成的挑战；同分时保留首次创下纪录的时间。"""
        if (not isinstance(key, str) or key not in CHALLENGES or not _is_int(score)
                or not 0 <= score <= CHALLENGES[key].max_score or not _is_int(minute)
                or minute < 0 or type(won) is not bool):
            return False
        entry = self._records.setdefault(key, {'count': 0, 'wins': 0, 'first_minute': minute})
        entry['count'] += 1
        entry['wins'] += int(won)
        if score <= entry.get('best', -1):
            return False
        entry.update(best=score, best_minute=minute)
        return True

    def record_fish(self, fish_id: str, size_cm: int, minute: int, spot: str) -> bool:
        """记录一次玩家垂钓收获，返回是否为首次发现。"""
        info = FISH.get(fish_id) if isinstance(fish_id, str) else None
        if (not info or spot not in info['spots'] or not _is_int(minute) or minute < 0
                or not _is_int(size_cm) or not info['min_cm'] <= size_cm <= info['max_cm']):
            return False
        entry = self._fish.get(fish_id)
        if entry is None:
            self._fish[fish_id] = {'count': 1, 'first_minute': minute, 'first_spot': spot, 'max_cm': size_cm}
            return True
        entry['count'] += 1
        entry['max_cm'] = max(entry['max_cm'], size_cm)
        return False

    def record_plush(self, plush_id: str, minute: int) -> bool:
        """记录一次玩家毛绒收获，返回是否为首次发现。"""
        if type(plush_id) is not str or plush_id not in PLUSH or not _is_int(minute) or minute < 0:
            return False
        entry = self._plush.get(plush_id)
        if entry is None:
            self._plush[plush_id] = {'count': 1, 'first_minute': minute}
            return True
        entry['count'] += 1
        return False

    def record_nature(self, species_id: str, minute: int, spot: str) -> bool:
        """记录一次自然观察，返回是否为首次发现。"""
        info = NATURE.get(species_id) if isinstance(species_id, str) else None
        if (not info or spot not in info.get('spots', []) or spot not in NATURE_SPOTS
                or not _is_int(minute) or minute < 0):
            return False
        entry = self._nature.get(species_id)
        if entry is None:
            self._nature[species_id] = {'count': 1, 'first_minute': minute, 'first_spot': spot}
            return True
        entry['count'] += 1
        return False

    def get_state(self, season: str | None = None) -> dict:
        """返回全部收藏状态（包括未发现项）。"""
        fish = []
        for fish_id, info in FISH.items():
            entry = self._fish.get(fish_id) or {}
            fish.append({
                'id': fish_id,
                'name': info['name'] if entry else '???',
                'hint': fish_hint(fish_id),
                'places': [SPOT_NAMES[spot] for spot in info['spots']],
                'count': entry.get('count', 0),
                'first_minute': entry.get('first_minute'),
                'first_spot': entry.get('first_spot'),
                'first_spot_name': SPOT_NAMES.get(entry.get('first_spot')),
                'max_cm': entry.get('max_cm'),
            })
        plush = []
        for plush_id, plush_name in PLUSH.items():
            entry = self._plush.get(plush_id) or {}
            plush.append({
                'id': plush_id,
                'name': plush_name if entry.get('count') else '???',
                'places': ['游戏厅'],
                'count': entry.get('count', 0),
                'first_minute': entry.get('first_minute'),
            })
        nature = []
        for species_id, info in NATURE.items():
            entry = self._nature.get(species_id) or {}
            nature.append({
                'id': species_id,
                'name': info.get('name') if entry else '???',
                'category': info.get('category'),
                'hint': nature_hint(species_id, season),
                'places': [NATURE_SPOTS[spot] for spot in info['spots']],
                'count': entry.get('count', 0),
                'first_minute': entry.get('first_minute'),
                'first_spot': entry.get('first_spot'),
                'first_spot_name': NATURE_SPOTS.get(entry.get('first_spot')),
            })
        records = [
            {'id': key, 'name': spec.name, 'places': list(spec.places.values()),
             'count': 0, 'wins': 0, 'max_score': spec.max_score, **self._records.get(key, {})}
            for key, spec in CHALLENGES.items()
        ]
        return {'fish': fish, 'plush': plush, 'nature': nature, 'records': records,
                'pieces': self.repertoire.get_state(),
                'goal': self._goal.copy() if self._goal else None}

    def serialize(self) -> dict:
        """仅返回有收获的收藏记录（深拷贝）。"""
        result = {'fish': copy.deepcopy(self._fish), 'plush': copy.deepcopy(self._plush)}
        if self._nature:
            result['nature'] = copy.deepcopy(self._nature)
        if self._records:
            result['records'] = copy.deepcopy(self._records)
        if self.repertoire.minutes:
            result['pieces'] = self.repertoire.minutes.copy()
        if self._goal:
            result['goal'] = self._goal.copy()
        return result

    def deserialize(self, data) -> None:
        """从存档数据恢复收藏，先清空旧状态。"""
        self._fish = {}
        self._plush = {}
        self._nature = {}
        self._records = {}
        self.repertoire.restore(data.get('pieces') if isinstance(data, dict) else None)
        self._goal = None
        if not isinstance(data, dict):
            return
        goal = data.get('goal')
        if isinstance(goal, dict):
            self.set_goal(goal.get('kind'), goal.get('id'))
        records = data.get('records')
        if isinstance(records, dict):
            for key, entry in records.items():
                if key not in CHALLENGES or not isinstance(entry, dict):
                    continue
                fields = ('count', 'wins', 'best', 'first_minute', 'best_minute')
                if (all(_is_int(entry.get(f)) for f in fields)
                        and entry['count'] > 0 and 0 <= entry['wins'] <= entry['count']
                        and 0 <= entry['best'] <= CHALLENGES[key].max_score
                        and 0 <= entry['first_minute'] <= entry['best_minute']):
                    self._records[key] = {f: entry[f] for f in fields}
        fish_data = data.get('fish')
        if isinstance(fish_data, dict):
            for fish_id, entry in fish_data.items():
                if not isinstance(entry, dict) or fish_id not in FISH:
                    continue
                info = FISH[fish_id]
                count, minute = entry.get('count'), entry.get('first_minute')
                spot, max_cm = entry.get('first_spot'), entry.get('max_cm')
                if (not _is_int(count) or count <= 0 or not _is_int(minute) or minute < 0
                        or not _is_int(max_cm) or not info['min_cm'] <= max_cm <= info['max_cm']
                        or spot not in info.get('spots', [])):
                    continue
                self._fish[fish_id] = {'count': count, 'first_minute': minute, 'first_spot': spot, 'max_cm': max_cm}
        plush_data = data.get('plush')
        if isinstance(plush_data, dict):
            for plush_id, entry in plush_data.items():
                if not isinstance(entry, dict) or plush_id not in PLUSH:
                    continue
                count, minute = entry.get('count'), entry.get('first_minute')
                if not _is_int(count) or count <= 0 or not _is_int(minute) or minute < 0:
                    continue
                self._plush[plush_id] = {'count': count, 'first_minute': minute}
        nature_data = data.get('nature')
        if isinstance(nature_data, dict):
            for species_id, entry in nature_data.items():
                if not isinstance(entry, dict) or species_id not in NATURE:
                    continue
                count, minute = entry.get('count'), entry.get('first_minute')
                spot = entry.get('first_spot')
                if (not _is_int(count) or count <= 0 or not _is_int(minute) or minute < 0
                        or spot not in NATURE.get(species_id, {}).get('spots', [])):
                    continue
                self._nature[species_id] = {'count': count, 'first_minute': minute, 'first_spot': spot}
