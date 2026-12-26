import random
from typing import ClassVar

from config.attr_defs import ATTR_DEFS
from config.mood_config import MOOD_GOOD, MOOD_BLISS
from game_engine.data_pipeline.practice import practice
from game_engine.managers import register_activity
from game_engine.models.activity import Activity
from game_engine.models.activity_progress import ActivityProgress
from game_engine.models.shipgirl import ShipGirl
from game_engine.data_pipeline.mood.mood_calc import apply_activity_completion_mood
from game_engine.models.activity_preferences import get_base_weight
from game_engine.models.rest import npc_nap_tier, npc_nap_totals
from game_engine.utils.text_color import c_resource_delta


class DailyActivity(Activity):
    """日常活动基类：分段结算持续效果，正常完成后结算其余效果。"""

    # 各类活动的持续时间(分钟)：整数为固定时长，(min, max) 元组则在区间内随机
    duration_minutes: ClassVar[int | tuple[int, int]] = 0
    practice_skill: ClassVar[str | None] = None

    def __init__(self, id: str = "", start_time=None):
        super().__init__(id=id, start_time=start_time)
        # 解析持续时间：整数直接采用，元组则 randint 随机取值
        if isinstance(self.duration_minutes, tuple):
            lo, hi = self.duration_minutes
            self.duration = random.randint(lo, hi)  # 活动持续时间(分钟)
        else:
            self.duration = self.duration_minutes
        self.total_duration = self.duration

    def on_start(self, sg: ShipGirl) -> str:
        """活动开始时的处理逻辑"""
        return f"{sg.name} 开始{self.activity_name}"

    def apply_effect(self, sg: ShipGirl) -> None:
        """活动正常完成时结算效果：默认无任何数值变化，子类覆盖"""
        pass

    def effect_message(self, sg: ShipGirl) -> str:
        """完成效果正常结算，只展示适合公开的数值变化。"""
        before = self._snapshot(sg)
        self.apply_effect(sg)
        after = self._snapshot(sg)
        parts = []
        for name, value in before.items():
            delta = after[name] - value
            if not delta:
                continue
            text = f"{name}{delta:+d}"
            if name in ("体力", "气力", "精力"):
                text = c_resource_delta(name, delta)
            parts.append(text)
        return "，".join(parts)

    @staticmethod
    def _snapshot(sg: ShipGirl) -> dict[str, int]:
        # 完成结算反馈只展示体力、气力和工作经验的变化
        return {
            "体力": sg.get_stamina(),
            "气力": sg.get_energy(),
            "工作经验": sg.get_exp("work_exp"),
        }

    def on_end(self, sg: ShipGirl) -> str:
        """活动结束时的处理逻辑：结算效果并返回包含实际差值的中文描述"""
        suffix = self.effect_message(sg)
        message = f"{sg.name} 结束了{self.activity_name}"
        return f"{message}（{suffix}）" if suffix else message

    def tick(self, sg: ShipGirl, minutes: int) -> ActivityProgress:
        """按实际推进时间结算，恢复显示原始量，消耗显示实际差值。"""
        if minutes <= 0 or not self.duration:
            return self.progress_line(sg, {})
        minutes = min(minutes, self.duration)
        elapsed = self.total_duration - self.duration
        stamina_delta, energy_delta = self.resource_delta(sg, elapsed, minutes)
        before_stamina, before_energy = sg.get_stamina(), sg.get_energy()
        sg.set_stamina(before_stamina + stamina_delta if stamina_delta >= 0 else
                       min(before_stamina, max(100, before_stamina + stamina_delta)))
        sg.set_energy(before_energy + energy_delta)
        self.duration -= minutes
        changes = {}
        # 正恢复显示原始计算量（即使已满值也照常显示），负数消耗仍显示实际变化
        for name, delta, actual in (
            ("体力", stamina_delta, sg.get_stamina() - before_stamina),
            ("气力", energy_delta, sg.get_energy() - before_energy),
        ):
            if delta > 0:
                changes[name] = delta
            elif actual < 0:
                changes[name] = actual
        # 自由活动、邀请和中途加入都由舰娘自己的活动时钟结算，指令侧只处理玩家。
        if self.practice_skill:
            gain, _ = practice(sg, self.practice_skill, minutes)
            if gain:
                changes[ATTR_DEFS['exp'][f'{self.practice_skill}_exp']['name']] = gain
        return self.progress_line(sg, changes)

    def progress_line(self, sg: ShipGirl, changes: dict[str, int]) -> ActivityProgress:
        """以活动实例和参与者区分同一指令内的各段变化。"""
        return ActivityProgress(self, sg.id, self.progress_label(sg), changes)

    def progress_label(self, sg: ShipGirl) -> str:
        return f"{sg.name} 正在{self.activity_name}"

    def resource_totals(self, chara) -> tuple[int, int]:
        """整个活动期间的目标体力、气力变化量。"""
        return 0, 0

    def resource_delta(self, chara, elapsed: int, minutes: int) -> tuple[int, int]:
        """按角色实际参与区间计算体力、气力的累计变化量。"""
        stamina, energy = self.resource_totals(chara)
        return (
            self.progress_delta(stamina, elapsed, minutes, self.total_duration),
            self.progress_delta(energy, elapsed, minutes, self.total_duration),
        )

    @staticmethod
    def progress_delta(total: int, elapsed: int, minutes: int, duration: int) -> int:
        """使用累计目标的差值，消除分段结算的舍入误差。"""
        magnitude = abs(total)
        delta = magnitude * (elapsed + minutes) // duration - magnitude * elapsed // duration
        return delta if total >= 0 else -delta

    def get_description(self, sg: ShipGirl) -> str:
        """获取活动描述"""
        return f"{sg.name} 正在{self.activity_name}"


class FoodActivity(DailyActivity):
    """进食活动：饥饿缓解与其他持续数值同步结算。"""

    def __init__(self, id: str = "", start_time=None):
        super().__init__(id, start_time)
        self.hunger_target: int | None = None
        self.hunger_elapsed = 0

    def hunger_total(self, chara) -> int:
        """完整活动的饥饿减少量。"""
        return 0

    def on_start(self, sg: ShipGirl) -> str:
        self.hunger_target = self.hunger_total(sg)
        return super().on_start(sg)

    def tick(self, sg: ShipGirl, minutes: int) -> str:
        if minutes <= 0 or not self.duration:
            return ""
        if self.hunger_target is None:
            self.hunger_target = self.hunger_total(sg)
        message = super().tick(sg, minutes)
        elapsed = self.total_duration - self.duration
        reduction = self.progress_delta(
            self.hunger_target, self.hunger_elapsed,
            elapsed - self.hunger_elapsed, self.total_duration,
        )
        sg.hungry = max(0, sg.hungry - reduction)
        self.hunger_elapsed = elapsed
        return message

    def hunger_state(self) -> dict[str, int | None]:
        return {"target": self.hunger_target, "elapsed": self.hunger_elapsed}

    def restore_hunger_state(self, state, sg: ShipGirl) -> None:
        """恢复饥饿效果进度；旧版进食尚未结算饥饿，继续时补齐。"""
        elapsed = self.total_duration - self.duration
        if isinstance(state, dict):
            target, settled = state.get("target"), state.get("elapsed")
            if (
                type(target) is int and target >= 0
                and type(settled) is int and 0 <= settled <= elapsed
            ):
                self.hunger_target, self.hunger_elapsed = target, settled
                return
            # 损坏的已存进度保守处理，避免重复减少饥饿。
            if target is not None or settled != 0:
                self.hunger_elapsed = elapsed
        self.hunger_target = self.hunger_total(sg)


@register_activity("queue_for_food")
class QueueForFood(DailyActivity):
    """排队打饭活动类"""
    loc_tags: ClassVar[list[str]] = ["CAN_QUEUE_LOC"]  # 可排队的地点标签
    duration_minutes = 5  # 排队持续时间(分钟)
    activity_name = "排队"  # 活动名称(用于文案)

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        """获取活动权重"""
        return 0.0


@register_activity("eat")
class Eat(FoodActivity):
    """吃饭活动类"""
    loc_tags: ClassVar[list[str]] = ["CAN_EAT_LOC"]  # 可吃饭的地点标签
    duration_minutes = (20, 40)  # 吃饭持续时间(分钟)，区间随机
    activity_name = "吃饭"  # 活动名称(用于文案)

    def hunger_total(self, chara) -> int:
        # 正常完整用餐抵消本轮开始时的饥饿与用餐期间的自然增长。
        return chara.hungry + self.duration

    def apply_effect(self, sg: ShipGirl) -> None:
        """用餐正常完成时判定心情，饥饿已随实际进食时间减少。"""
        apply_activity_completion_mood(sg)

    @staticmethod
    def resource_totals(chara) -> tuple[int, int]:
        return chara.get_max_stamina() // 10, chara.get_max_energy() // 5

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        """获取活动权重"""
        return 0.0


@register_activity("home_eat")
class HomeEat(Eat):
    """在自己的住所用餐，沿用正餐的持续时间和效果。"""
    loc_tags: ClassVar[list[str]] = ["HAVE_BED_LOC"]


@register_activity("nap")
class Nap(DailyActivity):
    """小憩活动类"""
    rest_percent = 100
    loc_tags: ClassVar[list[str]] = ["HAVE_BED_LOC", "PUBLIC_NAP_LOC"]  # 有床或公共小憩地点的地点标签
    duration_minutes = (20, 45)  # 小憩持续时间(分钟)，区间随机
    activity_name = "小憩"  # 活动名称(用于文案)
    def get_description(self, sg: ShipGirl) -> str:
        if sg.id == "laffey":
            return f"{sg.name}正迷迷糊糊地打瞌睡"
        return f"{sg.name}正在闭目小憩"

    def apply_effect(self, sg: ShipGirl) -> None:
        """小憩完成时心情按活动完成概率判定。"""
        apply_activity_completion_mood(sg)

    def resource_totals(self, chara) -> tuple[int, int]:
        """按整轮档位计算体力、气力恢复量。"""
        tier = npc_nap_tier(chara.location['region'], chara.location['node'])
        stamina, energy = npc_nap_totals(chara.get_max_stamina(), chara.get_max_energy(), tier)
        return stamina * self.rest_percent // 100, energy * self.rest_percent // 100

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        """获取活动权重：基础取配置值（默认1.0）、气力低于一半+1、12-14时+1"""
        weight = get_base_weight(sg.id, "nap", 1.0)
        # 拉菲等角色的小憩偏好改由 activity_preferences.json 基础权重配置提供
        max_energy = sg.get_max_energy()
        if max_energy > 0 and sg.get_energy() * 2 < max_energy:
            weight += 1  # 气力低于一半时更愿意小憩
        if hour is not None and 12 <= hour <= 14:
            weight += 1  # 午后时段小憩意愿增加
        return weight


@register_activity("snack")
class Snack(FoodActivity):
    """吃零食活动类"""
    loc_tags: ClassVar[list[str]] = ["CAN_SNACK_LOC", "HAVE_BED_LOC"]  # 可吃零食的地点标签：除常规零食点外，宿舍/居住地也可吃零食
    duration_minutes = (15, 30)  # 零食持续时间(分钟)，区间随机
    activity_name = "吃零食"  # 活动名称(用于文案)

    def get_description(self, sg: ShipGirl) -> str:
        if self.start_time is not None and 14 <= self.start_time % 1440 // 60 <= 16 and sg.get_talent_value("alignment") == 6:
            return f"{sg.name}正在优雅享用下午茶"
        return super().get_description(sg)

    def hunger_total(self, chara) -> int:
        return 30

    def apply_effect(self, sg: ShipGirl) -> None:
        """零食正常完成时按概率判定心情。"""
        apply_activity_completion_mood(sg)

    def resource_totals(self, chara) -> tuple[int, int]:
        return 0, chara.get_max_energy() * 8 // 100

    @classmethod
    def can_start(cls, sg: ShipGirl, hour: int) -> bool:
        """零食开始条件：30<=饥饿度<350"""
        return 30 <= sg.hungry < 350

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        """获取活动权重：基础取配置值（默认0.8）、14-16时+1.5、皇家下午茶(alignment==6)再+1"""
        weight = get_base_weight(sg.id, "snack", 0.8)
        if hour is not None and 14 <= hour <= 16:
            weight += 1.5  # 下午茶时段零食意愿增加
        if sg.get_talent_value("alignment") == 6:
            weight += 1  # 皇家阵营的舰娘更爱下午茶零食
        return weight


@register_activity("canteen_chat")
class CanteenChat(DailyActivity):
    """食堂闲聊活动类（共享实例，支持多人同时参与）"""
    loc_tags: ClassVar[list[str]] = ["CAN_CANTEEN_CHAT_LOC"]  # 可闲聊的地点标签
    duration_minutes = 15  # 闲聊持续时间(分钟)
    activity_name = "闲聊"  # 活动名称(用于文案)

    def __init__(self, id: str = "", start_time=None):
        super().__init__(id=id, start_time=start_time)
        self.participants: list[str] = []  # 参与闲聊的舰娘 ID 列表
        self.location: tuple[str, str] | None = None  # 闲聊地点（区域、节点）

    def apply_effect(self, sg: ShipGirl) -> None:
        """每位正常完成者独立按活动完成概率判定心情变化。"""
        apply_activity_completion_mood(sg)

    def describe(self, names: list[str]) -> str:
        """群组展示文案：两人'xx正在和xx聊天'，三人以上'xx、xx、xx正围在一起聊天'，少于两人返回空"""
        if len(names) < 2:
            return ""
        if len(names) == 2:
            return f"{names[0]}正在和{names[1]}聊天"
        return f"{'、'.join(names)}正围在一起聊天"

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        """获取活动权重：基础取配置值（默认1.0），心情好时更愿意找人聊天"""
        weight = get_base_weight(sg.id, "canteen_chat", 1.0)
        mood = sg.get_mood()
        if mood == MOOD_BLISS:
            weight += 2  # 幸福时闲聊意愿明显增加
        elif mood == MOOD_GOOD:
            weight += 1  # 好心情时闲聊意愿略微增加
        return weight


@register_activity("read")
class Read(DailyActivity):
    """阅读活动类"""
    loc_tags: ClassVar[list[str]] = ["CAN_READ_LOC"]  # 可阅读的地点标签
    duration_minutes = 40  # 阅读持续时间(分钟)
    activity_name = "看书"  # 活动名称(用于文案)

    def apply_effect(self, sg: ShipGirl) -> None:
        """阅读结算：心情按活动完成概率判定"""
        apply_activity_completion_mood(sg)

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        """获取活动权重"""
        return get_base_weight(sg.id, "read", 1.0)
