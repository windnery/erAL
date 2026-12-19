from typing import ClassVar

from config.mood_config import MOOD_GOOD, MOOD_BLISS
from game_engine.managers import register_activity
from game_engine.models.activity import Activity
from game_engine.models.shipgirl import ShipGirl


class DailyActivity(Activity):
    """日常活动基类：纯描述型活动，tick 只扣减剩余时间，不产生任何数值变化"""

    # 各类活动的固定持续时间(分钟)，由子类覆盖
    duration_minutes: ClassVar[int] = 0

    def __init__(self, id: str = "", start_time=None):
        super().__init__(id=id, start_time=start_time)
        self.duration = self.duration_minutes  # 活动持续时间(分钟)

    def on_start(self, sg: ShipGirl) -> str:
        """活动开始时的处理逻辑"""
        return f"{sg.name} 开始{self.activity_name}"

    def on_end(self, sg: ShipGirl) -> str:
        """活动结束时的处理逻辑"""
        return f"{sg.name} 结束了{self.activity_name}"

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
    def get_weight(cls, sg: ShipGirl) -> int:
        """获取活动权重"""
        return 0


@register_activity("eat")
class Eat(DailyActivity):
    """吃饭活动类"""
    loc_tags: ClassVar[list[str]] = ["CAN_EAT_LOC"]  # 可吃饭的地点标签
    duration_minutes = 25  # 吃饭持续时间(分钟)
    activity_name = "吃饭"  # 活动名称(用于文案)

    @classmethod
    def get_weight(cls, sg: ShipGirl) -> int:
        """获取活动权重"""
        return 0


@register_activity("canteen_chat")
class CanteenChat(DailyActivity):
    """食堂闲聊活动类"""
    loc_tags: ClassVar[list[str]] = ["CAN_CANTEEN_CHAT_LOC"]  # 可闲聊的地点标签
    duration_minutes = 15  # 闲聊持续时间(分钟)
    activity_name = "闲聊"  # 活动名称(用于文案)

    @classmethod
    def get_weight(cls, sg: ShipGirl) -> int:
        """获取活动权重：心情好时更愿意找人聊天"""
        weight = 1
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

    @classmethod
    def get_weight(cls, sg: ShipGirl) -> int:
        """获取活动权重"""
        return 1


@register_activity("study")
class Study(DailyActivity):
    """学习活动类"""
    loc_tags: ClassVar[list[str]] = ["CAN_STUDY_LOC"]  # 可学习的地点标签
    duration_minutes = 45  # 学习持续时间(分钟)
    activity_name = "学习"  # 活动名称(用于文案)

    @classmethod
    def get_weight(cls, sg: ShipGirl) -> int:
        """获取活动权重"""
        return 1
