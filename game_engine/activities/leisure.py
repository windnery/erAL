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

# 锻炼固定花费：一次完整锻炼的时长与资源消耗
WORKOUT_MINUTES = COMMAND_TIME_DATA['workout']
WORKOUT_STAMINA_COST = 250
WORKOUT_ENERGY_COST = 350

# 看海固定时长(分钟)
SEA_WATCH_MINUTES = COMMAND_TIME_DATA['sea_watch']


def workout_ready(chara: Character) -> bool:
    """锻炼开始条件：体力至少 350、气力必须超过 350。

    体力阈值 350 高于实际花费 250，为 NPC DailyActivity tick
    最低保留 100 体力的规则留出余量。
    """
    return chara.get_stamina() >= 350 and chara.get_energy() > 350


def grow_workout(chara: Character, together: bool = False) -> tuple[int, int]:
    """锻炼成长结算：分别独立随机提升最大体力与最大气力上限。

    独自：最大体力 +1~3，最大气力 +2~5；
    共同：最大体力 +2~6，最大气力 +4~10。
    只增加上限、不补充当前值；base 字段随角色数据自动存档。
    """
    if together:
        stamina_gain = random.randint(2, 6)
        energy_gain = random.randint(4, 10)
    else:
        stamina_gain = random.randint(1, 3)
        energy_gain = random.randint(2, 5)
    chara.base['max_stamina'] += stamina_gain
    chara.base['max_energy'] += energy_gain
    return stamina_gain, energy_gain


@register_activity('workout')
class Workout(DailyActivity):
    """锻炼：在运动场地跑步或健身，消耗体力与气力并永久提升上限。"""

    loc_tags: ClassVar[list[str]] = ['CAN_WORKOUT_LOC']
    duration_minutes: ClassVar[int | tuple[int, int]] = WORKOUT_MINUTES
    activity_name = '锻炼'
    interrupted = False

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

    def tick(self, sg: ShipGirl, minutes: int) -> str:
        # 如果活动期间发生额外的体力气力消耗，无法支付剩余训练时提前结束。
        if minutes > 0 and self.duration:
            elapsed = self.total_duration - self.duration
            remaining_stamina = self.progress_delta(
                WORKOUT_STAMINA_COST, elapsed, self.duration, self.total_duration
            )
            remaining_energy = self.progress_delta(
                WORKOUT_ENERGY_COST, elapsed, self.duration, self.total_duration
            )
            if sg.get_stamina() < remaining_stamina + 100 or sg.get_energy() < remaining_energy:
                self.interrupted = True
                self.duration = 0
                return ""
        return super().tick(sg, minutes)

    def on_end(self, sg: ShipGirl) -> str:
        if self.interrupted:
            return f"{sg.name}因体力或气力不足停止了锻炼"
        return super().on_end(sg)

    def apply_effect(self, sg: ShipGirl) -> None:
        """正常完成时结算：锻炼成长并附带完成心情加成"""
        grow_workout(sg)
        apply_activity_completion_mood(sg)

    def effect_message(self, sg: ShipGirl) -> str:
        """完成反馈：记录上限初值，结算一次后返回实际增量"""
        before_stamina = sg.base['max_stamina']
        before_energy = sg.base['max_energy']
        self.apply_effect(sg)
        stamina_gain = sg.base['max_stamina'] - before_stamina
        energy_gain = sg.base['max_energy'] - before_energy
        return f"最大体力+{stamina_gain}，最大气力+{energy_gain}"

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
