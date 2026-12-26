"""游戏内收藏记录。"""

import copy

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
                'count': entry.get('count', 0),
                'first_minute': entry.get('first_minute'),
                'first_spot': entry.get('first_spot'),
                'first_spot_name': NATURE_SPOTS.get(entry.get('first_spot')),
            })
        return {'fish': fish, 'plush': plush, 'nature': nature}

    def serialize(self) -> dict:
        """仅返回有收获的收藏记录（深拷贝）。"""
        result = {'fish': copy.deepcopy(self._fish), 'plush': copy.deepcopy(self._plush)}
        if self._nature:
            result['nature'] = copy.deepcopy(self._nature)
        return result

    def deserialize(self, data) -> None:
        """从存档数据恢复收藏，先清空旧状态。"""
        self._fish = {}
        self._plush = {}
        self._nature = {}
        if not isinstance(data, dict):
            return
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
