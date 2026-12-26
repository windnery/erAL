"""舰娘之间的交往、活动用时和取自既有角色配置的行为倾向。"""
from itertools import combinations

from game_engine.managers import ACTIVITY_REGISTRY
from game_engine.models.activity_preferences import ACTIVITY_PREFERENCES
from game_engine.models.social_scene import privacy_hint


# 只保留已核对的关系，不把同一阵营自动当作好友。游戏里共同活动的分钟另计。
SISTERS = {
    tuple(sorted(pair))
    for family in (('ning_hai', 'ping_hai'), ('portland', 'indianapolis'),
                   ('yorktown', 'enterprise', 'hornet'))
    for pair in combinations(family, 2)
}
TRAITS = {
    'bright': ('开朗', {'canteen_chat': 1.20, 'tabletop': 1.10, 'gathering': 1.20}),
    'morose': ('喜静', {'canteen_chat': 0.80, 'sea_watch': 1.20, 'gathering': 0.75}),
    'learning_ability': ('好学', {'read': 1.25, 'nature_watch': 1.15}),
    'self_control': ('自律', {'workout': 1.15, 'read': 1.10}),
}


def apply_personality(sg, weights):
    """明确设定的个人偏好优先，性格只微调其他已有且符合条件的活动。"""
    personal = ACTIVITY_PREFERENCES.get(sg.id, {})
    for trait, (_, factors) in TRAITS.items():
        if sg.get_talent_value(trait) > 0:
            for key, factor in factors.items():
                if key not in personal and key in weights:
                    weights[key] *= factor


class NpcSocial:
    """一对角色只存一份相处记录。用实际分钟累计，不因调度分段而多算次数。"""

    def __init__(self, manager):
        self.manager = manager
        self.shared: dict[tuple[str, str], int] = {}
        self.activity_minutes: dict[str, dict[str, int]] = {}

    def record(self, key: str, times: dict[str, int]):
        """同一起点的一段活动，只累计各对角色真正重叠的部分。"""
        present = {sid: minutes for sid, minutes in times.items()
                   if minutes > 0 and sid in self.manager.shipgirls}
        for sid, minutes in present.items():
            history = self.activity_minutes.setdefault(sid, {})
            history[key] = history.get(key, 0) + minutes
        for pair in combinations(sorted(present), 2):
            self.shared[pair] = self.shared.get(pair, 0) + min(present[pair[0]], present[pair[1]])

    def affinity(self, a: str, b: str) -> int:
        pair = tuple(sorted((a, b)))
        return self.shared.get(pair, 0) + (90 if pair in SISTERS else 0)

    def partner_order(self, host, other):
        """熟人优先，其次同阵营。相同条件维持既有同室顺序。"""
        return (self.affinity(host.id, other.id),
                host.get_talent_value('alignment') == other.get_talent_value('alignment'))

    def view(self, sg) -> dict:
        friends = []
        if sg.cflag.get('have_encountered'):
            for other in self.manager.shipgirls.values():
                if other is sg or not other.cflag.get('have_encountered'):
                    continue
                score = self.affinity(sg.id, other.id)
                if not score:
                    continue
                pair = tuple(sorted((sg.id, other.id)))
                level = '挚友' if score >= 240 else '好友' if score >= 90 else '熟悉' if score >= 30 else '相识'
                friends.append({
                    'name': other.name, 'level': level, 'sisters': pair in SISTERS,
                    'minutes': self.shared.get(pair, 0),
                })
        friends.sort(key=lambda f: (-(f['minutes'] + 90 * f['sisters']), f['name']))
        times = self.activity_minutes.get(sg.id, {})
        activities = [
            {'name': getattr(ACTIVITY_REGISTRY[key], 'activity_name', '') or key, 'minutes': minutes}
            for key, minutes in sorted(times.items(), key=lambda entry: (-entry[1], entry[0]))
        ]
        return {
            'friends': friends, 'activities': activities,
            'privacy': privacy_hint(self.manager.world, sg),
            'traits': [name for trait, (name, _) in TRAITS.items() if sg.get_talent_value(trait) > 0],
        }

    def serialize(self) -> dict:
        return {'pairs': [[a, b, minutes] for (a, b), minutes in sorted(self.shared.items())],
                'activities': {sid: dict(times) for sid, times in self.activity_minutes.items()}}

    def restore(self, data):
        self.shared.clear()
        self.activity_minutes.clear()
        if not isinstance(data, dict):
            return
        roster = self.manager.shipgirls
        pairs = data.get('pairs')
        if isinstance(pairs, list):
            for row in pairs:
                if not isinstance(row, list) or len(row) != 3:
                    continue
                a, b, minutes = row
                if (isinstance(a, str) and isinstance(b, str) and a in roster and b in roster
                        and a < b and type(minutes) is int and minutes > 0):
                    self.shared[a, b] = minutes
        activities = data.get('activities')
        if isinstance(activities, dict):
            for sid, times in activities.items():
                if sid in roster and isinstance(times, dict):
                    valid = {k: v for k, v in times.items() if k in ACTIVITY_REGISTRY
                             and k != 'free' and type(v) is int and v > 0}
                    if valid:
                        self.activity_minutes[sid] = valid
