import random
from typing import ClassVar

from config.mood_config import MOOD_GOOD, MOOD_BLISS
from game_engine.managers import register_activity
from game_engine.models.activity import Activity
from game_engine.models.shipgirl import ShipGirl


class DailyActivity(Activity):
    """日常活动基类：推进时间并在正常完成后结算效果。"""

    # 各类活动的持续时间(分钟)：整数为固定时长，(min, max) 元组则在区间内随机
    duration_minutes: ClassVar[int | tuple[int, int]] = 0

    def __init__(self, id: str = "", start_time=None):
        super().__init__(id=id, start_time=start_time)
        # 解析持续时间：整数直接采用，元组则 randint 随机取值
        if isinstance(self.duration_minutes, tuple):
            lo, hi = self.duration_minutes
            self.duration = random.randint(lo, hi)  # 活动持续时间(分钟)
        else:
            self.duration = self.duration_minutes

    def on_start(self, sg: ShipGirl) -> str:
        """活动开始时的处理逻辑"""
        return f"{sg.name} 开始{self.activity_name}"

    def apply_effect(self, sg: ShipGirl) -> None:
        """活动正常完成时结算效果：默认无任何数值变化，子类覆盖"""
        pass

    def effect_message(self, sg: ShipGirl) -> str:
        """结算活动后展示实际数值变化，包括上限截断后的恢复量。"""
        before = self._snapshot(sg)
        self.apply_effect(sg)
        after = self._snapshot(sg)
        parts = [f"{name}{after[name] - value:+d}" for name, value in before.items() if after[name] != value]
        return "，".join(parts)

    @staticmethod
    def _snapshot(sg: ShipGirl) -> dict[str, int]:
        return {
            "体力": sg.get_stamina(),
            "气力": sg.get_energy(),
            "饥饿": sg.hungry,
            "心情": sg.get_mood(),
            "工作经验": sg.get_exp("work_exp"),
        }

    def on_end(self, sg: ShipGirl) -> str:
        """活动结束时的处理逻辑：结算效果并返回包含实际差值的中文描述"""
        suffix = self.effect_message(sg)
        message = f"{sg.name} 结束了{self.activity_name}"
        return f"{message}（{suffix}）" if suffix else message

    def tick(self, sg: ShipGirl, minutes: int) -> str:
        """活动进行中的处理逻辑：只扣减剩余时间，不返回重复文案"""
        if minutes > 0 and self.duration is not None:
            self.duration = max(self.duration - minutes, 0)
        return ""

    def get_description(self, sg: ShipGirl) -> str:
        """获取活动描述"""
        return f"{sg.name} 正在{self.activity_name}"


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
class Eat(DailyActivity):
    """吃饭活动类"""
    loc_tags: ClassVar[list[str]] = ["CAN_EAT_LOC"]  # 可吃饭的地点标签
    duration_minutes = (20, 40)  # 吃饭持续时间(分钟)，区间随机
    activity_name = "吃饭"  # 活动名称(用于文案)

    def apply_effect(self, sg: ShipGirl) -> None:
        """吃饭结算：清空饥饿、恢复体力与气力、心情+1"""
        max_stamina = sg.get_max_stamina()
        max_energy = sg.get_max_energy()
        stamina_gain = max_stamina * 10 // 100  # 体力恢复10%最大值
        energy_gain = max_energy * 20 // 100  # 气力恢复20%最大值

        sg.hungry = 0  # 饥饿清零
        sg.set_stamina(sg.get_stamina() + stamina_gain)
        sg.set_energy(sg.get_energy() + energy_gain)
        sg.apply_mood_change(1)  # 心情+1

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        """获取活动权重"""
        return 0.0


@register_activity("nap")
class Nap(DailyActivity):
    """小憩活动类"""
    loc_tags: ClassVar[list[str]] = ["HAVE_BED_LOC"]  # 有床的地点标签
    duration_minutes = (20, 45)  # 小憩持续时间(分钟)，区间随机
    activity_name = "小憩"  # 活动名称(用于文案)

    def get_description(self, sg: ShipGirl) -> str:
        if sg.id == "laffey":
            return f"{sg.name}正迷迷糊糊地打瞌睡"
        return f"{sg.name}正在闭目小憩"

    def apply_effect(self, sg: ShipGirl) -> None:
        """小憩结算：恢复体力与气力、心情+1"""
        max_stamina = sg.get_max_stamina()
        max_energy = sg.get_max_energy()
        stamina_gain = max_stamina * 10 // 100  # 体力恢复10%最大值
        energy_gain = max_energy * 15 // 100  # 气力恢复15%最大值

        sg.set_stamina(sg.get_stamina() + stamina_gain)
        sg.set_energy(sg.get_energy() + energy_gain)
        sg.apply_mood_change(1)  # 心情+1

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        """获取活动权重：拉菲+2、气力低于一半+1、12-14时+1"""
        weight = 1.0
        if sg.id == "laffey":
            weight += 2  # 拉菲更喜欢小憩
        max_energy = sg.get_max_energy()
        if max_energy > 0 and sg.get_energy() * 2 < max_energy:
            weight += 1  # 气力低于一半时更愿意小憩
        if hour is not None and 12 <= hour <= 14:
            weight += 1  # 午后时段小憩意愿增加
        return weight


@register_activity("snack")
class Snack(DailyActivity):
    """吃零食活动类"""
    loc_tags: ClassVar[list[str]] = ["CAN_SNACK_LOC", "HAVE_BED_LOC"]  # 可吃零食的地点标签：除常规零食点外，宿舍/居住地也可吃零食
    duration_minutes = (15, 30)  # 零食持续时间(分钟)，区间随机
    activity_name = "吃零食"  # 活动名称(用于文案)

    def get_description(self, sg: ShipGirl) -> str:
        if self.start_time is not None and 14 <= self.start_time % 1440 // 60 <= 16 and sg.get_talent_value("alignment") == 6:
            return f"{sg.name}正在优雅享用下午茶"
        return super().get_description(sg)

    def apply_effect(self, sg: ShipGirl) -> None:
        """零食结算：饥饿-30(不低于0)、气力+8%最大值、心情+1"""
        max_energy = sg.get_max_energy()
        energy_gain = max_energy * 8 // 100  # 气力恢复8%最大值

        sg.hungry = max(sg.hungry - 30, 0)  # 饥饿减少30，不低于0
        sg.set_energy(sg.get_energy() + energy_gain)
        sg.apply_mood_change(1)  # 心情+1

    @classmethod
    def can_start(cls, sg: ShipGirl, hour: int) -> bool:
        """零食开始条件：30<=饥饿度<350"""
        return 30 <= sg.hungry < 350

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        """获取活动权重：基础0.8、14-16时+1.5、皇家下午茶(alignment==6)再+1"""
        weight = 0.8
        if hour is not None and 14 <= hour <= 16:
            weight += 1.5  # 下午茶时段零食意愿增加
        if sg.get_talent_value("alignment") == 6:
            weight += 1  # 皇家阵营的舰娘更爱下午茶零食
        return weight


@register_activity("exercise")
class Exercise(DailyActivity):
    """锻炼活动类"""
    loc_tags: ClassVar[list[str]] = ["CAN_EXERCISE_LOC"]  # 可锻炼的地点标签
    duration_minutes = (20, 40)  # 锻炼持续时间(分钟)，区间随机
    activity_name = "锻炼"  # 活动名称(用于文案)

    def apply_effect(self, sg: ShipGirl) -> None:
        """锻炼结算：体力-120(下限100)、饥饿+30(上限1440)、心情+1"""
        # 体力消耗120，下限100（运动不可使体力增加）
        new_stamina = min(sg.get_stamina(), max(sg.get_stamina() - 120, 100))
        sg.set_stamina(new_stamina)

        sg.hungry = min(sg.hungry + 30, 1440)  # 饥饿增加30，上限1440
        sg.apply_mood_change(1)  # 心情+1

    @classmethod
    def can_start(cls, sg: ShipGirl, hour: int) -> bool:
        """锻炼开始条件：体力>=500、非tired、6<=hour<22"""
        if sg.get_stamina() < 500:
            return False
        if sg.cflag.get("tired", False):
            return False
        return 6 <= hour < 22

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        """获取活动权重：基础0.7、6-8时+0.8、16-18时+1、体力>1500再+0.5、拉菲减0.8，下限0.1"""
        weight = 0.7
        if hour is not None:
            if 6 <= hour <= 8:
                weight += 0.8  # 清晨锻炼意愿增加
            elif 16 <= hour <= 18:
                weight += 1  # 傍晚锻炼意愿增加
        if sg.get_stamina() > 1500:
            weight += 0.5  # 体力充沛时更愿意锻炼
        if sg.id == "laffey":
            weight -= 0.8  # 拉菲不喜欢锻炼
        return max(weight, 0.1)  # 权重下限0.1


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
        """闲聊结算：心情+1（由 manager 对每名正常完成者逐人调用）"""
        sg.apply_mood_change(1)

    def describe(self, names: list[str]) -> str:
        """群组展示文案：两人'xx正在和xx聊天'，三人以上'xx、xx、xx正围在一起聊天'，少于两人返回空"""
        if len(names) < 2:
            return ""
        if len(names) == 2:
            return f"{names[0]}正在和{names[1]}聊天"
        return f"{'、'.join(names)}正围在一起聊天"

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        """获取活动权重：心情好时更愿意找人聊天"""
        weight = 1.0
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
        """阅读结算：心情+1"""
        sg.apply_mood_change(1)

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        """获取活动权重"""
        return 1.0


@register_activity("study")
class Study(DailyActivity):
    """学习活动类"""
    loc_tags: ClassVar[list[str]] = ["CAN_STUDY_LOC"]  # 可学习的地点标签
    duration_minutes = 45  # 学习持续时间(分钟)
    activity_name = "学习"  # 活动名称(用于文案)

    def apply_effect(self, sg: ShipGirl) -> None:
        """学习结算：消耗5%最大气力、获得1点工作经验(work_exp)"""
        max_energy = sg.get_max_energy()
        energy_cost = max_energy * 5 // 100  # 消耗5%最大气力

        sg.set_energy(sg.get_energy() - energy_cost)
        sg.set_exp("work_exp", sg.get_exp("work_exp") + 1)  # 获得1点工作经验

    @classmethod
    def can_start(cls, sg: ShipGirl, hour: int) -> bool:
        """学习开始条件：气力足以支付5%最大气力的消耗"""
        max_energy = sg.get_max_energy()
        if max_energy <= 0:
            return True
        # 气力不足以支付5%消耗时不开始学习
        return sg.get_energy() >= max_energy * 5 // 100

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        """获取活动权重"""
        return 1.0
