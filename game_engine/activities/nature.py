"""自然观察活动。"""
import random
from typing import ClassVar

from game_engine.activities.outing import Outing
from game_engine.managers import register_activity
from game_engine.models.activity_route import is_activity_location
from game_engine.models.nature import (
    NATURE,
    NATURE_SPOTS,
    available_species,
    roll_sightings,
)
from game_engine.models.shipgirl import ShipGirl


@register_activity("nature_watch")
class NatureWatch(Outing):
    """观察自然。"""

    key: ClassVar[str] = "nature_watch"
    activity_name: ClassVar[str] = "观察自然"
    loc_tags: ClassVar[list[str]] = ["CAN_NATURE_WATCH_LOC"]
    duration_minutes: ClassVar[int] = 15
    active_hours: ClassVar[tuple[int, int]] = (0, 24)
    weight: ClassVar[float] = 0.60
    resources: ClassVar[tuple[int, int]] = (-10, -15)
    source: ClassVar[dict[str, int]] = {"happiness_source": 52, "achievement_source": 24}
    target_regions: ClassVar[tuple[str, ...]] = ("park", "seaside")

    @classmethod
    def can_start(cls, sg: ShipGirl, hour: int) -> bool:
        """资源判断 + 已在观察地点时须有当小时可观察物种；自主出发仅 6<=hour<18。"""
        if not super().can_start(sg, hour):
            return False
        if is_activity_location(sg, cls):
            return bool(available_species(sg.location["node"], hour))
        return 6 <= hour < 18

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        if hour is not None and not cls.can_start(sg, hour):
            return 0.0
        return super().get_weight(sg, hour)

    def sightings_between(
        self, sg: ShipGirl, elapsed: int, minutes: int
    ) -> list[tuple[int, str]]:
        """返回 (elapsed, elapsed+minutes] 内的发现，偏移相对活动开始。"""
        if minutes <= 0 or elapsed < 0 or type(self.start_time) is not int:
            return []
        spot = sg.location["node"]
        seed = random.Random(f"nature_watch:{sg.id}:{spot}:{self.start_time}").getrandbits(63)
        end = min(elapsed + minutes, self.total_duration)
        all_sightings = roll_sightings(spot, self.start_time, end, seed)
        return [s for s in all_sightings if elapsed < s[0] <= end]

    def tick(self, sg: ShipGirl, minutes: int) -> str:
        if minutes <= 0 or not self.duration or not self.total_duration:
            return ""
        elapsed = self.total_duration - self.duration
        actual_minutes = min(minutes, self.duration)
        new_sightings = self.sightings_between(sg, elapsed, actual_minutes)
        message = super().tick(sg, minutes)
        if not new_sightings:
            return message
        names = "、".join(NATURE[sid]["name"] for _, sid in new_sightings)
        return message.extend({}, f"{sg.name}发现了{names}")


def record_sightings(
    world, spot: str, start_time: int, minutes: int
) -> list[str]:
    """玩家观察：独立随机判定，返回简短中文结果列表。"""
    if spot not in NATURE_SPOTS or minutes <= 0:
        return ["这次没有发现。"]
    seed = random.getrandbits(63)
    sightings = roll_sightings(spot, start_time, minutes, seed)
    if not sightings:
        return ["这次没有发现。"]
    lines: list[str] = []
    for offset, species_id in sightings:
        is_first = world.collection.record_nature(species_id, start_time + offset, spot)
        label = "（首次收录）" if is_first else ""
        lines.append(f"发现了{NATURE[species_id]['name']}{label}。")
    return lines
