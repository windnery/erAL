"""按设施、作息及运动后需求安排的个人洗浴。"""
from __future__ import annotations

from typing import ClassVar

from game_engine.activities.daily import DailyActivity
from game_engine.data_pipeline.mood.mood_calc import apply_activity_completion_mood
from game_engine.managers import register_activity
from game_engine.models.activity_preferences import get_base_weight

BATH_COOLDOWN = 180
SPORT_IDS = frozenset({'workout', 'swim', 'basketball', 'tennis'})


class Bathing(DailyActivity):
    """按已用分钟恢复，完整洗浴结束才判定心情和再访间隔。"""

    fee = 0

    def resource_totals(self, chara):
        return self.resources

    @classmethod
    def get_weight(cls, sg, hour=None):
        return get_base_weight(sg.id, cls.key, cls.weight)

    @classmethod
    def visit_weight(cls, sg, hour: int, now: int) -> float:
        if sg.is_cmd_cooling_down('bathe', now):
            return 0.0
        base = cls.get_weight(sg, hour)
        if cls is SportsShower:
            if sg.location['region'] != 'sports_area':
                return 0.0
            return base * (8 if sg.is_cmd_cooling_down('after_sport', now) else 0.25)
        # 清晨与晚间更容易产生洗浴需求，远处的舰娘不会在白天频繁赶来。
        if 18 <= hour < 23:
            return base
        if 6 <= hour < 9:
            return base * 0.5
        if cls is PublicBath and sg.location['region'] == 'public_bath':
            return base * 0.75
        return 0.0

    def apply_effect(self, sg):
        apply_activity_completion_mood(sg)
        sg.set_cmd_cooldown('bathe', self.start_time + self.total_duration + BATH_COOLDOWN)

    def get_description(self, sg):
        return f'{sg.name}正在{self.activity_name}，还有{self.duration}分钟结束。'


@register_activity('public_bath')
class PublicBath(Bathing):
    key = 'public_bath'
    activity_name = '泡澡'
    loc_tags: ClassVar[list[str]] = ['CAN_BATH_LOC']
    duration_minutes = 25
    resources = (140, 210)
    weight = 0.45
    fee = 20


@register_activity('sports_shower')
class SportsShower(Bathing):
    key = 'sports_shower'
    activity_name = '冲澡'
    loc_tags: ClassVar[list[str]] = ['CAN_SHOWER_LOC']
    duration_minutes = 10
    resources = (45, 75)
    weight = 0.55


@register_activity('home_bath')
class HomeBath(Bathing):
    key = 'home_bath'
    activity_name = '洗澡'
    duration_minutes = 15
    resources = (80, 120)
    weight = 0.65


def mark_after_sport(sg, now: int):
    """使用原有存档计时器记录短期运动后洗浴动机。"""
    sg.set_cmd_cooldown('after_sport', now + 90)
