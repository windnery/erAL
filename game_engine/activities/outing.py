"""公园与娱乐设施外出活动。"""
from typing import ClassVar

from game_engine.activities.daily import DailyActivity
from game_engine.data_pipeline.mood.mood_calc import apply_activity_completion_mood
from game_engine.managers import register_activity
from game_engine.models.activity_preferences import get_base_weight
from game_engine.models.shipgirl import ShipGirl


def _has_resources(chara, stamina: int, energy: int) -> bool:
    """消耗后保留 100 点体力和 1 点气力，恢复不设门槛。"""
    return ((stamina >= 0 or chara.get_stamina() + stamina >= 100)
            and (energy >= 0 or chara.get_energy() + energy > 0))


class Outing(DailyActivity):
    """外出活动共用基类：固定时长，统一时段与资源判定。"""

    key: ClassVar[str] = ""
    activity_name: ClassVar[str] = ""
    loc_tags: ClassVar[list[str]] = []
    duration_minutes: ClassVar[int] = 0
    active_hours: ClassVar[tuple[int, int]] = (0, 24)  # [开始, 结束)，可跨夜
    weight: ClassVar[float] = 0.0
    resources: ClassVar[tuple[int, int]] = (0, 0)  # (体力, 气力) 完整时长变化
    source: ClassVar[dict[str, int]] = {}
    target_regions: ClassVar[tuple[str, ...]] = ()

    @classmethod
    def active_at(cls, hour: int) -> bool:
        """判断给定小时是否在活动时段内。"""
        if type(hour) is not int:
            return False
        start, end = cls.active_hours
        return start <= hour < end if start <= end else hour >= start or hour < end

    @classmethod
    def can_start(cls, sg: ShipGirl, hour: int) -> bool:
        """时段内且完整消耗后保留 100 体力、1 气力（正恢复不要求资源）。"""
        return cls.active_at(hour) and _has_resources(sg, *cls.resources)

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        """基础权重；时段外为 0，非目标区域降低。"""
        if hour is not None and not cls.active_at(hour):
            return 0.0
        weight = get_base_weight(sg.id, cls.key, cls.weight)
        return weight if sg.location['region'] in cls.target_regions else weight * 0.12

    def resource_totals(self, chara) -> tuple[int, int]:
        """返回完整时长的体力、气力变化。"""
        return self.resources

    def can_afford(self, chara, elapsed: int, minutes: int) -> bool:
        """按该段资源变化检查，扣后保留 100 体力、1 气力。"""
        return _has_resources(chara, *self.resource_delta(chara, elapsed, minutes))

    def apply_effect(self, sg: ShipGirl) -> None:
        """正常完成时统一结算心情。"""
        apply_activity_completion_mood(sg)

    def detail(self) -> str:
        """附加状态描述，默认无。"""
        return ""

    def get_description(self, sg: ShipGirl) -> str:
        """描述当前活动，含附加信息与剩余时间。"""
        return f"{sg.name}正在{self.activity_name}{self.detail()}，还有{self.duration}分钟结束。"


@register_activity("sky_watch")
class SkyWatch(Outing):
    """看云。"""

    key = "sky_watch"
    activity_name = "看云"
    loc_tags: ClassVar[list[str]] = ["CAN_SKY_WATCH_LOC"]
    duration_minutes = 15
    active_hours = (6, 18)
    weight = 0.40
    resources = (0, 30)
    source: ClassVar[dict[str, int]] = {"happiness_source": 48}
    target_regions = ("park",)


@register_activity("sunbathe")
class Sunbathe(Outing):
    """晒太阳。"""

    key = "sunbathe"
    activity_name = "晒太阳"
    loc_tags: ClassVar[list[str]] = ["CAN_SUNBATHE_LOC"]
    duration_minutes = 20
    active_hours = (9, 16)
    weight = 0.50
    resources = (55, 20)
    source: ClassVar[dict[str, int]] = {"happiness_source": 52}
    target_regions = ("park", "seaside")


@register_activity("stargaze")
class Stargaze(Outing):
    """观星。"""

    key = "stargaze"
    activity_name = "观星"
    loc_tags: ClassVar[list[str]] = ["CAN_STARGAZE_LOC"]
    duration_minutes = 20
    active_hours = (19, 5)
    weight = 0.60
    resources = (0, 45)
    source: ClassVar[dict[str, int]] = {"happiness_source": 68}
    target_regions = ("park",)


@register_activity("cinema")
class Cinema(Outing):
    """看电影。"""

    _FILMS = (
        ("《荒原来信》", "冒险"), ("《邻座的闹剧》", "喜剧"), ("《铁轨黄昏》", "西部"),
        ("《夜场合唱》", "音乐"), ("《静默轨道》", "科幻"), ("《未寄信件》", "悬疑"),
    )
    key = "cinema"
    activity_name = "看电影"
    loc_tags: ClassVar[list[str]] = ["CAN_CINEMA_LOC"]
    duration_minutes = 60
    active_hours = (0, 24)
    weight = 0.42
    resources = (0, 80)
    source: ClassVar[dict[str, int]] = {"happiness_source": 130}
    target_regions = ("entertainment_center",)

    def detail(self) -> str:
        if type(self.start_time) is not int:
            return ""
        title, genre = self._FILMS[(self.start_time // 1440) % len(self._FILMS)]
        return f"{title}（{genre}片）"


@register_activity("karaoke")
class Karaoke(Outing):
    """唱歌。"""

    _GENRES = ("流行", "摇滚", "抒情", "民谣")
    key = "karaoke"
    practice_skill = "singing"
    activity_name = "唱歌"
    loc_tags: ClassVar[list[str]] = ["CAN_KARAOKE_LOC"]
    duration_minutes = 20
    active_hours = (0, 24)
    weight = 0.55
    resources = (-12, -28)
    source: ClassVar[dict[str, int]] = {"happiness_source": 85, "achievement_source": 35}
    target_regions = ("entertainment_center",)

    def detail(self) -> str:
        if type(self.start_time) is not int:
            return ""
        genre = self._GENRES[(self.start_time // self.duration_minutes) % len(self._GENRES)]
        return f"（{genre}）"


@register_activity("instrument")
class Instrument(Outing):
    """按开演时刻轮换练习项目，读档和中途参与均保留原场次。"""

    key = "instrument"
    activity_name = "乐器演奏"
    loc_tags: ClassVar[list[str]] = ["CAN_INSTRUMENT_LOC"]
    duration_minutes = 20
    active_hours = (8, 21)
    weight = 0.28
    resources = (-8, -24)
    source: ClassVar[dict[str, int]] = {"happiness_source": 65, "achievement_source": 50}
    target_regions = ("park", "entertainment_center")

    def piece(self):
        from game_engine.models.repertoire import PIECES
        return tuple(PIECES)[((self.start_time or 0) // 60) % len(PIECES)]

    def detail(self) -> str:
        from game_engine.models.repertoire import PIECES
        return f"（{PIECES[self.piece()]}）"


@register_activity("swim")
class Swim(Outing):
    """游泳。"""

    key = "swim"
    activity_name = "游泳"
    loc_tags: ClassVar[list[str]] = ["CAN_SWIM_LOC"]
    duration_minutes = 25
    active_hours = (6, 22)
    weight = 0.45
    resources = (-140, -175)
    source: ClassVar[dict[str, int]] = {"happiness_source": 80, "achievement_source": 70}
    target_regions = ("sports_area",)


@register_activity("basketball")
class Basketball(Outing):
    """练习投篮。"""

    key = "basketball"
    activity_name = "练习投篮"
    loc_tags: ClassVar[list[str]] = ["CAN_BASKETBALL_LOC"]
    duration_minutes = 15
    active_hours = (6, 22)
    weight = 0.45
    resources = (-65, -85)
    source: ClassVar[dict[str, int]] = {"happiness_source": 45, "achievement_source": 55}
    target_regions = ("sports_area",)


@register_activity("tennis")
class Tennis(Outing):
    """练习发球。"""

    key = "tennis"
    activity_name = "练习发球"
    loc_tags: ClassVar[list[str]] = ["CAN_TENNIS_LOC"]
    duration_minutes = 20
    active_hours = (6, 22)
    weight = 0.45
    resources = (-95, -125)
    source: ClassVar[dict[str, int]] = {"happiness_source": 60, "achievement_source": 65}
    target_regions = ("sports_area",)


@register_activity('beachcombing')
class Beachcombing(Outing):
    key = 'beachcombing'
    activity_name = '沿滩拾贝'
    loc_tags = ['CAN_BEACHCOMB_LOC']
    duration_minutes = 20
    active_hours = (7, 18)
    weight = 0.65
    resources = (-35, -15)
    source = {'happiness_source': 75, 'achievement_source': 25}
    target_regions = ('seaside',)


@register_activity('snowman')
class Snowman(Outing):
    key = 'snowman'
    activity_name = '堆雪人'
    loc_tags = ['CAN_SNOWMAN_LOC']
    duration_minutes = 20
    active_hours = (8, 17)
    weight = 0.80
    resources = (-65, -40)
    source = {'happiness_source': 80, 'achievement_source': 60}
    target_regions = ('park',)


OUTINGS = {cls.key: cls for cls in (
    SkyWatch, Sunbathe, Stargaze, Cinema, Karaoke, Instrument, Swim, Basketball, Tennis, Beachcombing, Snowman,
)}
