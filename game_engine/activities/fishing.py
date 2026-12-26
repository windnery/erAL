"""NPC 垂钓活动。"""
import random
from typing import ClassVar

from data.time.time_data import COMMAND_TIME_DATA
from game_engine.activities.daily import DailyActivity
from game_engine.data_pipeline.mood.mood_calc import apply_activity_completion_mood
from game_engine.managers import register_activity
from game_engine.models.activity_preferences import get_base_weight
from game_engine.models.character import Character
from game_engine.models.fishing import FISH, roll_catches
from game_engine.models.shipgirl import ShipGirl

FISHING_MINUTES = COMMAND_TIME_DATA['fishing']
FISHING_STAMINA_COST = 30
FISHING_ENERGY_COST = 45


def fishing_ready(
    chara: Character, stamina: int = FISHING_STAMINA_COST, energy: int = FISHING_ENERGY_COST,
) -> bool:
    """保留100点体力，并判断是否足够支付垂钓消耗。"""
    return chara.get_stamina() >= 100 + stamina and chara.get_energy() > energy


@register_activity('fishing')
class Fishing(DailyActivity):
    """垂钓：固定时长，逐段扣除资源并报告新增渔获。"""

    activity_name = '垂钓'
    practice_skill = 'fishing'
    loc_tags: ClassVar[list[str]] = ['CAN_FISH_LOC']
    duration_minutes = FISHING_MINUTES

    def __init__(self, id: str = 'fishing', start_time=None):
        super().__init__(id, start_time)
        self.seed = random.getrandbits(63)
        self.interrupted = False

    @classmethod
    def can_start(cls, sg: ShipGirl, hour: int) -> bool:
        return fishing_ready(sg)

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        weight = get_base_weight(sg.id, 'fishing', 0.65)
        if sg.location['region'] not in ('seaside', 'harbor'):
            weight *= 0.22
        if hour is not None and (hour >= 22 or hour < 6):
            weight *= 0.45
        return weight

    @staticmethod
    def resource_totals(chara: Character) -> tuple[int, int]:
        return -FISHING_STAMINA_COST, -FISHING_ENERGY_COST

    def catches_between(
        self, spot: str, elapsed: int, minutes: int,
    ) -> list[tuple[int, str, int]]:
        """返回 (elapsed, elapsed + minutes] 内的渔获，分钟从1开始。"""
        if minutes <= 0 or elapsed < 0 or type(self.start_time) is not int:
            return []
        end = min(elapsed + minutes, self.total_duration)
        catches = roll_catches(spot, self.start_time, end, self.seed, upgraded=False)
        return [catch for catch in catches if elapsed < catch[0] <= end]

    def tick(self, sg: ShipGirl, minutes: int) -> str:
        if minutes <= 0 or not self.duration or not self.total_duration:
            return ""
        elapsed = self.total_duration - self.duration
        stamina_delta, energy_delta = self.resource_delta(sg, elapsed, self.duration)
        if not fishing_ready(sg, -stamina_delta, -energy_delta):
            self.duration = 0
            self.interrupted = True
            return ""
        actual_minutes = min(minutes, self.duration)
        new_catches = self.catches_between(sg.location['node'], elapsed, actual_minutes)
        message = super().tick(sg, minutes)
        if not new_catches:
            return message
        catch_text = " ".join(
            f"{sg.name}钓到了{FISH[fish_id]['name']}（{size}cm）"
            for _, fish_id, size in new_catches
        )
        return message.extend({}, catch_text)

    def apply_effect(self, sg: ShipGirl) -> None:
        apply_activity_completion_mood(sg)

    def on_end(self, sg: ShipGirl) -> str:
        if self.interrupted:
            return f'{sg.name}因体力或气力不足停止了垂钓'
        caught = bool(self.catches_between(sg.location['node'], 0, self.total_duration))
        message = super().on_end(sg)
        return message if caught else f'{message}（空手）'

    def get_description(self, sg: ShipGirl) -> str:
        return f"{sg.name}正在垂钓（剩余{self.duration}分钟）"
