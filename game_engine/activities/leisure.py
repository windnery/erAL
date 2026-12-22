"""自由活动：锻炼与看海。

锻炼消耗体力与气力，永久提升最大体力、最大气力上限；
看海无资源开销，按当前最大气力的 5% 恢复气力。
两者均沿用 DailyActivity 的分段扣除、正常完成与中断处理。
"""

import random
from typing import ClassVar

from data.time.time_data import COMMAND_TIME_DATA
from game_engine.activities.daily import DailyActivity
from game_engine.managers import register_activity
from game_engine.models.character import Character
from game_engine.models.shipgirl import ShipGirl
from game_engine.data_pipeline.mood.mood_calc import apply_activity_completion_mood
from game_engine.models.activity_preferences import get_base_weight
from game_engine.models.activity_progress import ActivityProgress

# 锻炼固定花费：一次完整锻炼的时长与资源消耗
WORKOUT_MINUTES = COMMAND_TIME_DATA['workout']
WORKOUT_STAMINA_COST = 250
WORKOUT_ENERGY_COST = 350

# 看海固定时长(分钟)
SEA_WATCH_MINUTES = COMMAND_TIME_DATA['sea_watch']


def workout_ready(
    chara: Character, stamina_cost: int = WORKOUT_STAMINA_COST,
    energy_cost: int = WORKOUT_ENERGY_COST,
) -> bool:
    """预留100点体力，并判断是否足够支付本次实际训练消耗。"""
    return chara.get_stamina() >= stamina_cost + 100 and chara.get_energy() > energy_cost


def _roll_workout_growth(together: bool) -> tuple[int, int]:
    if together:
        return random.randint(2, 6), random.randint(4, 10)
    return random.randint(1, 3), random.randint(2, 5)


def _apply_workout_growth(chara: Character, stamina: int, energy: int) -> tuple[int, int]:
    chara.base['max_stamina'] += stamina
    chara.base['max_energy'] += energy
    return stamina, energy


def grow_workout(
    chara: Character, together: bool = False, minutes: int = WORKOUT_MINUTES,
) -> tuple[int, int]:
    """完整30分钟随机增长，部分时间按实际参与比例向下取整。"""
    if minutes <= 0:
        return 0, 0
    stamina, energy = _roll_workout_growth(together)
    return _apply_workout_growth(
        chara, stamina * minutes // WORKOUT_MINUTES, energy * minutes // WORKOUT_MINUTES
    )


@register_activity('workout')
class Workout(DailyActivity):
    """锻炼：在运动场地跑步或健身，消耗体力与气力并永久提升上限。"""

    loc_tags: ClassVar[list[str]] = ['CAN_WORKOUT_LOC']
    duration_minutes: ClassVar[int | tuple[int, int]] = WORKOUT_MINUTES
    activity_name = '锻炼'

    def __init__(self, id: str = "", start_time=None):
        super().__init__(id, start_time)
        self.interrupted = False
        self.growth_stamina, self.growth_energy = _roll_workout_growth(False)
        self.growth_elapsed = 0

    @classmethod
    def can_start(cls, sg: ShipGirl, hour: int) -> bool:
        """仅在满足锻炼体能条件时开始"""
        return workout_ready(sg)

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        """活动权重：不在运动区域时大幅降低"""
        weight = get_base_weight(sg.id, 'workout', 1.0)
        if sg.location['region'] != 'sports_area':
            weight *= 0.25
        return weight

    @staticmethod
    def resource_totals(chara: Character) -> tuple[int, int]:
        """整个活动固定消耗：体力 -250、气力 -350"""
        return -WORKOUT_STAMINA_COST, -WORKOUT_ENERGY_COST

    def settle_growth(self, sg: ShipGirl) -> tuple[int, int]:
        """按已训练的时间累计成长，存档记录已结算进度。"""
        elapsed = self.total_duration - self.duration
        minutes = elapsed - self.growth_elapsed
        if minutes <= 0:
            return 0, 0
        stamina = self.progress_delta(
            self.growth_stamina, self.growth_elapsed, minutes, self.total_duration
        )
        energy = self.progress_delta(
            self.growth_energy, self.growth_elapsed, minutes, self.total_duration
        )
        self.growth_elapsed = elapsed
        return _apply_workout_growth(sg, stamina, energy)

    def tick(self, sg: ShipGirl, minutes: int) -> str:
        if minutes <= 0 or not self.duration:
            return ""
        # 补齐旧版存档在此前实际训练时尚未结算的成长。
        stamina, energy = self.settle_growth(sg)
        elapsed = self.total_duration - self.duration
        remaining_stamina = self.progress_delta(
            WORKOUT_STAMINA_COST, elapsed, self.duration, self.total_duration
        )
        remaining_energy = self.progress_delta(
            WORKOUT_ENERGY_COST, elapsed, self.duration, self.total_duration
        )
        if sg.get_stamina() < remaining_stamina + 100 or sg.get_energy() < remaining_energy:
            # 已完成部分的增长保留，剩余未训练的时间不结算。
            self.interrupted = True
            self.duration = 0
            message = ""
        else:
            message = super().tick(sg, minutes)
            new_stamina, new_energy = self.settle_growth(sg)
            stamina += new_stamina
            energy += new_energy
        gains = {name: amount for name, amount in (
            ("最大体力", stamina), ("最大气力", energy)
        ) if amount > 0}
        if not gains:
            return message
        if isinstance(message, ActivityProgress):
            return message.extend(gains)
        return self.progress_line(sg, gains)

    def on_end(self, sg: ShipGirl) -> str:
        if self.interrupted:
            return f"{sg.name}因体力或气力不足停止了锻炼"
        return super().on_end(sg)

    def apply_effect(self, sg: ShipGirl) -> None:
        """完成时只判定心情，训练过程已结算最大值成长。"""
        apply_activity_completion_mood(sg)

    def growth_state(self) -> dict[str, int]:
        return {
            "stamina": self.growth_stamina,
            "energy": self.growth_energy,
            "elapsed": self.growth_elapsed,
        }

    def restore_growth_state(self, state) -> None:
        """恢复整轮成长目标和实际结算进度；旧版存档在继续训练时补齐。"""
        if state is None:
            return
        elapsed = self.total_duration - self.duration
        if isinstance(state, dict):
            stamina, energy, settled = (
                state.get("stamina"), state.get("energy"), state.get("elapsed")
            )
            if (
                type(stamina) is int and 1 <= stamina <= 3
                and type(energy) is int and 2 <= energy <= 5
                and type(settled) is int and 0 <= settled <= elapsed
            ):
                self.growth_stamina = stamina
                self.growth_energy = energy
                self.growth_elapsed = settled
                return
        # 已存在但损坏的进度记录无法判断此前增长，避免重复发放。
        self.growth_elapsed = elapsed

    def get_description(self, sg: ShipGirl) -> str:
        """按当前地点返回锻炼描述"""
        loc_name = sg.location['node']
        if loc_name == 'sports_field':
            return f"{sg.name} 正在跑步"
        if loc_name == 'gym':
            return f"{sg.name} 正在进行健身锻炼"
        return f"{sg.name} 正在锻炼"


@register_activity('sea_watch')
class SeaWatch(DailyActivity):
    """看海：无资源开销，按最大气力的 5% 恢复气力。"""

    loc_tags: ClassVar[list[str]] = ['CAN_SEA_WATCH_LOC']
    duration_minutes: ClassVar[int | tuple[int, int]] = SEA_WATCH_MINUTES
    activity_name = '看海'

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        """活动权重：跨区（不在海边）时大幅降低"""
        weight = get_base_weight(sg.id, 'sea_watch', 0.8)
        if sg.location['region'] != 'seaside':
            weight *= 0.25
        return weight

    @staticmethod
    def resource_totals(chara: Character) -> tuple[int, int]:
        """体力无变化；气力恢复量为当前最大气力的 5%"""
        return 0, chara.get_max_energy() * 5 // 100

    def apply_effect(self, sg: ShipGirl) -> None:
        """正常完成时结算心情加成（气力恢复已在 tick 中分段处理）"""
        apply_activity_completion_mood(sg)
