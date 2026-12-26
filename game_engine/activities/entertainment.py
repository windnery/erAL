"""娱乐中心的街机及桌游活动。"""
import random
from typing import ClassVar

from data.time.time_data import COMMAND_TIME_DATA
from game_engine.activities.daily import DailyActivity
from game_engine.data_pipeline.mood.mood_calc import apply_activity_completion_mood
from game_engine.managers import register_activity
from game_engine.models.activity_preferences import get_base_weight
from game_engine.models.character import Character
from game_engine.models.shipgirl import ShipGirl

ARCADE_MINUTES = COMMAND_TIME_DATA['arcade']
ARCADE_STAMINA_COST = 30
ARCADE_ENERGY_COST = 60
ARCADE_SUCCESS_RATE = 0.6

TABLETOP_MINUTES = COMMAND_TIME_DATA['tabletop']
TABLETOP_ENERGY_PER_MINUTE = 1


def arcade_ready(
    chara: Character, stamina: int = ARCADE_STAMINA_COST, energy: int = ARCADE_ENERGY_COST,
) -> bool:
    return chara.get_stamina() >= 100 + stamina and chara.get_energy() > energy


@register_activity('arcade')
class Arcade(DailyActivity):
    """一轮街机挑战，按时间消耗体力和气力，正常结束判定成绩。"""

    activity_name = '玩街机'
    loc_tags: ClassVar[list[str]] = ['CAN_ARCADE_LOC']
    duration_minutes = ARCADE_MINUTES

    def __init__(self, id: str = "", start_time=None):
        super().__init__(id, start_time)
        self.success: bool | None = None
        self.interrupted = False

    @classmethod
    def can_start(cls, sg: ShipGirl, hour: int) -> bool:
        return arcade_ready(sg)

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        weight = get_base_weight(sg.id, 'arcade', 0.8)
        return weight if sg.location['region'] == 'entertainment_center' else weight * 0.25

    @staticmethod
    def resource_totals(chara: Character) -> tuple[int, int]:
        return -ARCADE_STAMINA_COST, -ARCADE_ENERGY_COST

    def tick(self, sg: ShipGirl, minutes: int) -> str:
        if minutes <= 0 or not self.duration:
            return ""
        stamina, energy = self.resource_delta(sg, self.total_duration - self.duration, self.duration)
        if sg.get_stamina() < 100 - stamina or sg.get_energy() < -energy:
            self.duration = 0
            self.interrupted = True
            return ""
        return super().tick(sg, minutes)

    def apply_effect(self, sg: ShipGirl) -> None:
        apply_activity_completion_mood(sg)

    def on_end(self, sg: ShipGirl) -> str:
        if self.interrupted:
            return f'{sg.name}因体力或气力不足停止了街机挑战'
        self.success = random.random() < ARCADE_SUCCESS_RATE
        message = super().on_end(sg)
        result = '挑战成功' if self.success else '未能达到目标分数'
        return f'{message}（{result}）'


@register_activity('tabletop')
class Tabletop(DailyActivity):
    """桌游共享一轮时间，每位成员的参与进度由组管理器独立维护。"""

    min_players = 2
    max_players = 8
    activity_name = '玩桌游'
    loc_tags: ClassVar[list[str]] = ['CAN_TABLETOP_LOC']
    duration_minutes = TABLETOP_MINUTES

    def __init__(self, id: str = "", start_time=None):
        super().__init__(id, start_time)
        self.participants: list[str] = []
        self.location: tuple[str, str] | None = None
        self.member_minutes: dict[str, int] = {}
        # 玩家只在同步指令期间临时参与，组中其他成员仍有各自的参与进度。
        self.player_joined = False
        self.player_minutes = 0
        self.shared_minutes: dict[str, int] = {}
        self.extra_guest_minutes: dict[str, int] = {}
        self.finished = False
        self.winner_id: str | None = None

    def record_shared_time(self, player_id: str, minutes: int, availability: dict[str, int]) -> None:
        """统计本段与玩家同桌的时长，日程或气力导致段内离场时按各自重叠时间计数。"""
        if minutes <= 0:
            return
        self.player_minutes += minutes
        seated = {player_id: minutes}
        for member_id, available in availability.items():
            shared = min(available, minutes)
            if shared > 0:
                seated[member_id] = shared
                self.shared_minutes[member_id] = self.shared_minutes.get(member_id, 0) + shared
        # 各人的参与区间都从本段起点开始。扣除自己和一名基本对手，只留额外同桌的人分钟。
        for member_id, shared in seated.items():
            extra = sum(min(shared, span) for span in seated.values()) - self.min_players * shared
            self.extra_guest_minutes[member_id] = self.extra_guest_minutes.get(member_id, 0) + extra

    @classmethod
    def can_start(cls, sg: ShipGirl, hour: int) -> bool:
        return sg.get_energy() > TABLETOP_MINUTES * TABLETOP_ENERGY_PER_MINUTE

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        weight = get_base_weight(sg.id, 'tabletop', 0.8)
        return weight if sg.location['region'] == 'entertainment_center' else weight * 0.25

    def resource_totals(self, chara: Character) -> tuple[int, int]:
        return 0, -TABLETOP_ENERGY_PER_MINUTE * self.total_duration

    def apply_effect(self, sg: ShipGirl) -> None:
        apply_activity_completion_mood(sg)

    @classmethod
    def describe(cls, names: list[str]) -> str:
        return f'{"、".join(names)}正在玩桌游' if len(names) >= cls.min_players else ''
