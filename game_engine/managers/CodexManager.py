"""本机玩家图鉴和开局名额。与单局存档分开保存，重复相遇不重复发点。"""

import json
from threading import RLock

from game_engine.research_ships import research_projects


ACHIEVEMENTS = {
    'first_build': ('新舰入港', '通过普通建造或立即建造券获得一名舰娘。'),
    'second_port': ('第二座港区', '在第二个阵营建好港区和宿舍。'),
    'first_retrofit': ('焕然一新', '首次完成一名舰娘的全部改造项目。'),
}
COSTS = (20, 40)


class CodexManager:
    def __init__(self, world):
        self.world = world
        self.ships = set()
        self.achievements = set()
        self.ssr_limit = 1
        self._persistent = False
        self._profile_path = None
        self._warning = ''
        self._lock = RLock()

    @property
    def _path(self):
        return self.world.save_manager.sav_dir / 'profile_codex.json'

    @property
    def points(self):
        return len(self.ships) + len(self.achievements) - sum(COSTS[:self.ssr_limit - 1])

    @property
    def next_cost(self):
        return COSTS[self.ssr_limit - 1] if self.ssr_limit <= len(COSTS) else None

    def enable_persistence(self):
        """仅正式客户端或显式指定的测试启用磁盘读写，独立模拟默认保留在内存。"""
        self._profile_path = self._path
        self._persistent = True
        if not self._path.is_file():
            return
        try:
            profile = json.loads(self._path.read_text(encoding='utf-8'))
            entries, badges = profile['ships'], profile['achievements']
            limit = profile['ssr_limit']
            if (profile.get('version') != 1 or type(limit) is not int or not 1 <= limit <= len(COSTS) + 1
                    or not isinstance(entries, list) or not isinstance(badges, list)
                    or not all(isinstance(key, str) for key in entries + badges)
                    or len(set(entries)) + len(set(badges)) < sum(COSTS[:limit - 1])):
                raise ValueError
            self.ships, self.achievements, self.ssr_limit = set(entries), set(badges), limit
        except (KeyError, TypeError, OSError, ValueError):
            self._persistent = False
            self._warning = '原图鉴文件无法读取，已保留原文件，本次新增进度仅保留在内存中。'

    def sync_directory(self):
        """安卓桥会在构造 API 后设置应用私有目录，首次调用时切换到该目录的档案。"""
        if self._profile_path is not None and self._profile_path != self._path:
            self.ships.clear()
            self.achievements.clear()
            self.ssr_limit = 1
            self._warning = ''
            self.enable_persistence()

    def _save(self):
        if not self._persistent:
            return
        path = self._path
        data = {'version': 1, 'ships': sorted(self.ships), 'achievements': sorted(self.achievements),
                'ssr_limit': self.ssr_limit}
        temporary = path.with_suffix('.tmp')
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
            temporary.replace(path)
            self._warning = ''
        except OSError:
            self._warning = '图鉴暂时无法写入，请检查存档目录的可写权限。'

    def _award(self, bucket, key):
        with self._lock:
            if key in bucket:
                return False
            bucket.add(key)
            self._save()
            return True

    def encounter(self, ship_id):
        if ship_id not in self.world.npc_manager.shipgirls:
            return False
        return self._award(self.ships, ship_id)

    def achieve(self, key):
        if key not in ACHIEVEMENTS:
            return False
        return self._award(self.achievements, key)

    def unlock_slot(self):
        with self._lock:
            cost = self.next_cost
            if cost is None:
                return {'success': False, 'message': 'SSR 自选名额已达上限。'}
            if self.points < cost:
                return {'success': False, 'message': f'成就点不足，还差 {cost - self.points} 点。'}
            self.ssr_limit += 1
            self._save()
            if self._persistent and self._warning:
                self.ssr_limit -= 1
                return {'success': False, 'message': self._warning}
            return {'success': True, 'message': f'已解锁第 {self.ssr_limit} 个 SSR 自选名额。'}

    def get_state(self):
        ships = self.world.port_manager.starting_ships()
        ships.extend({**p, 'avatar': self.world.skin_manager.get_ship_skin_paths(p['id'])['avatar']}
                     for p in research_projects())
        return {
            'points': self.points, 'ssr_limit': self.ssr_limit, 'next_cost': self.next_cost,
            'ships': [{**s, 'unlocked': s['id'] in self.ships} for s in ships],
            'achievements': [{'id': key, 'name': name, 'description': desc,
                              'unlocked': key in self.achievements}
                             for key, (name, desc) in ACHIEVEMENTS.items()],
            'warning': self._warning,
        }
