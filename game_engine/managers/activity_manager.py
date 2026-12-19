from random import choices

import game_engine.activities
from config.cflag_config import NOT_MAPPING
from game_engine.activities.free import Free
from game_engine.managers import ACTIVITY_REGISTRY
from game_engine.managers.MapManager import MapManager
from game_engine.managers.NpcManager import NpcManager
from game_engine.managers.TimeManager import TimeManager
from game_engine.models.activity import Activity
from game_engine.models.activity_route import is_activity_location
from game_engine.models.player import Player
from game_engine.models.schedule import ScheduleEntry, current_schedule
from game_engine.models.shipgirl import ShipGirl


class ActivityManager:
    """管理舰娘的日程安排和自由活动。"""

    MEAL_SLOTS = ((7, 9), (11, 13), (17, 19))
    LIBRARY_REVISIT_MINUTES = 180

    def __init__(self, time_manager: TimeManager, npc_manager: NpcManager):
        self.activities: dict[str, Activity] = {}
        self.will_activities: dict[str, str] = {}
        self.scheduled: dict[str, ScheduleEntry] = {}
        self.meal_history: dict[str, int] = {}
        self.pending_meals: dict[str, int] = {}
        self.library_visits: dict[str, int] = {}
        self.newly_started: set[str] = set()
        self.time_manager = time_manager
        self.npc_manager = npc_manager
        self.ex_init()

    def ex_init(self):
        """初始化活动状态，读旧存档时也可清除当前世界的活动。"""
        self.activities.clear()
        self.will_activities.clear()
        self.scheduled.clear()
        self.meal_history.clear()
        self.pending_meals.clear()
        self.library_visits.clear()
        self.newly_started.clear()
        for sg in self.npc_manager.get_all_npcs():
            self.reset_activity(sg.id)
            self.reset_will_activity(sg.id)

    def reset_activity(self, sg_id: str):
        """重置指定舰娘正在进行的自由活动。"""
        self.activities[sg_id] = Free("free", self.time_manager.get_total_minutes())
        self.newly_started.discard(sg_id)

    def reset_will_activity(self, sg_id: str):
        """重置指定舰娘即将开始的活动。"""
        self.will_activities[sg_id] = "free"
        self.pending_meals.pop(sg_id, None)

    def add_activity(self, sg_id: str, activity_id: str):
        """记录候选活动以及用餐候选所属的餐次。"""
        self.reset_will_activity(sg_id)
        self.will_activities[sg_id] = activity_id
        slot = self.meal_slot()
        if activity_id in ("queue_for_food", "eat") and slot is not None:
            self.pending_meals[sg_id] = slot

    def meal_slot(self, total_minutes: int | None = None) -> int | None:
        """返回当前餐次编号，非用餐时段返回空值。"""
        if total_minutes is None:
            total_minutes = self.time_manager.get_total_minutes()
        day, minute = divmod(total_minutes, 1440)
        for slot, (start, end) in enumerate(self.MEAL_SLOTS):
            if start * 60 <= minute < end * 60:
                return day * len(self.MEAL_SLOTS) + slot
        return None

    def pending_valid(self, sg_id: str) -> bool:
        """用餐候选只在产生该需求的餐次有效。"""
        will_id = self.will_activities.get(sg_id, "free")
        if will_id in ("queue_for_food", "eat"):
            slot = self.meal_slot()
            return (
                slot is not None
                and self.pending_meals.get(sg_id, slot) == slot
                and self.meal_history.get(sg_id) != slot
            )
        if will_id == "canteen_chat":
            return self.can_chat(self.npc_manager.get_npc_by_id(sg_id))
        if will_id in ("read", "study"):
            return 7 <= self.time_manager.hour < 22
        return True

    def can_chat(self, sg: ShipGirl) -> bool:
        """食堂大厅有其他清醒舰娘时才会闲聊。"""
        return is_activity_location(sg, ACTIVITY_REGISTRY["canteen_chat"]) and any(
            other.id != sg.id and not other.is_sleeping()
            for other in self.npc_manager.get_npcs_at(sg.location["region"], sg.location["node"])
        )

    def activate_activity(self, sg_id: str, defer_tick: bool = False):
        """激活候选，移动抵达后开始的活动从下次推进扣时。"""
        activity_id = self.will_activities[sg_id]
        if activity_id == "free":
            return []
        sg = self.npc_manager.get_npc_by_id(sg_id)
        activity = ACTIVITY_REGISTRY[activity_id](
            activity_id, self.time_manager.get_total_minutes()
        )
        message = activity.on_start(sg)
        self.activities[sg_id] = activity
        if activity_id in ("read", "study"):
            self.library_visits[sg_id] = self.time_manager.get_total_minutes()
        self.reset_will_activity(sg_id)
        if defer_tick:
            self.newly_started.add(sg_id)
        return [message] if message and MapManager.is_same_loc(self.npc_manager.world.player, sg) else []

    def get_description(self, sg: ShipGirl) -> str:
        """优先显示当前日程，再显示正在进行的自由活动。"""
        entry = self.scheduled.get(sg.id)
        if entry is not None:
            description = "工作" if entry.kind == "work" else entry.description
            return f"{sg.name} 正在{description}"
        activity = self.activities.get(sg.id)
        return activity.get_description(sg) if activity else ""

    def update_schedule(self, sg: ShipGirl) -> ScheduleEntry | None:
        """统一解析当前时刻的日程并缓存结果。"""
        home = self.npc_manager.shipgirls_db[sg.id]["location"]
        entry = current_schedule(sg, home, self.time_manager.hour, self.time_manager.minute)
        if entry is None:
            self.scheduled.pop(sg.id, None)
        else:
            self.scheduled[sg.id] = entry
        return entry

    def tick_all(self, player: Player, minutes: int):
        """推进活动生命周期，仅向玩家显示同地点的文字。"""
        messages: list[str] = []
        for sg_id, activity in self.activities.items():
            if activity.id == "free":
                continue
            sg = self.npc_manager.get_npc_by_id(sg_id)
            if sg_id in self.scheduled or any(
                sg.cflag.get(key, False) for key in NOT_MAPPING["activity"]
            ):
                self.reset_activity(sg_id)
                continue
            if activity.id == "canteen_chat" and not self.can_chat(sg):
                self.reset_activity(sg_id)
                continue
            if sg_id in self.newly_started:
                self.newly_started.discard(sg_id)
                continue
            same_loc = MapManager.is_same_loc(player, sg)
            message = activity.tick(sg, minutes)
            if message and same_loc:
                messages.append(message)
            if activity.duration != 0:
                continue

            message = activity.on_end(sg)
            if message and same_loc:
                messages.append(message)
            if activity.id == "queue_for_food":
                if self.meal_slot() is not None and self.meal_slot() == self.meal_slot(activity.start_time):
                    self.add_activity(sg_id, "eat")
            elif activity.id == "eat":
                slot = self.meal_slot(activity.start_time)
                if slot is not None:
                    self.meal_history[sg_id] = slot
            self.reset_activity(sg_id)
        return messages

    def roll_activity(self, sg_id: str):
        """根据角色状态、餐次、时段和地点抽取自由活动。"""
        sg = self.npc_manager.get_npc_by_id(sg_id)
        weights: dict[str, float] = {
            activity_id: max(0, activity_cls.get_weight(sg))
            for activity_id, activity_cls in ACTIVITY_REGISTRY.items()
        }
        slot = self.meal_slot()
        weights["queue_for_food"] = 3 if slot is not None and self.meal_history.get(sg_id) != slot else 0
        weights["eat"] = 0
        last_visit = self.library_visits.get(sg_id, -self.LIBRARY_REVISIT_MINUTES)
        if (
            not 7 <= self.time_manager.hour < 22
            or self.time_manager.get_total_minutes() - last_visit < self.LIBRARY_REVISIT_MINUTES
        ):
            weights["read"] = weights["study"] = 0
        elif sg.location["region"] != "library":
            # 在其他区域时主动前往图书室的意愿较低，避免所有人集中于同一地点。
            weights["read"] *= 0.25
            weights["study"] *= 0.25
        if not self.can_chat(sg):
            weights["canteen_chat"] = 0
        activity_id = choices(list(weights), weights=list(weights.values()))[0]
        self.add_activity(sg_id, activity_id)

    def serialize(self) -> dict[str, dict]:
        """保存活动、候选、餐次历史和舰娘尚未完成的移动路径。"""
        result = {}
        for sg in self.npc_manager.get_all_npcs():
            activity = self.activities[sg.id]
            result[sg.id] = {
                "activity_id": activity.id,
                "start_time": activity.start_time,
                "duration": activity.duration,
                "will_id": self.will_activities[sg.id],
                "meal_history": self.meal_history.get(sg.id),
                "pending_meal": self.pending_meals.get(sg.id),
                "library_visit": self.library_visits.get(sg.id),
                "move_steps": [dict(step) for step in sg.move_steps],
            }
        return result

    def deserialize(self, data: dict[str, dict] | None):
        """恢复活动状态，兼容没有活动字段的旧存档。"""
        self.ex_init()
        records = data if isinstance(data, dict) else {}
        maps = self.npc_manager.world.map_manager.maps
        now = self.time_manager.get_total_minutes()
        for sg in self.npc_manager.get_all_npcs():
            sg.move_steps = []
            entry = records.get(sg.id, {})
            if not isinstance(entry, dict):
                entry = {}
            for key, history in (
                ("meal_history", self.meal_history),
                ("pending_meal", self.pending_meals),
                ("library_visit", self.library_visits),
            ):
                value = entry.get(key)
                if type(value) is int and value >= 0:
                    history[sg.id] = value

            will_id = entry.get("will_id")
            if isinstance(will_id, str) and will_id in ACTIVITY_REGISTRY:
                self.will_activities[sg.id] = will_id

            activity_id = entry.get("activity_id")
            duration = entry.get("duration")
            if (
                isinstance(activity_id, str) and activity_id != "free"
                and activity_id in ACTIVITY_REGISTRY
                and type(duration) is int and duration > 0
            ):
                start_time = entry.get("start_time")
                if type(start_time) is not int:
                    start_time = now
                activity = ACTIVITY_REGISTRY[activity_id](activity_id, start_time)
                activity.duration = duration
                self.activities[sg.id] = activity

            steps = entry.get("move_steps")
            if isinstance(steps, list) and all(
                isinstance(step, dict)
                and isinstance(step.get("region"), str)
                and isinstance(step.get("node"), str)
                and step["node"] in maps.get(step["region"], {})
                and type(step.get("time")) is int and step["time"] > 0
                for step in steps
            ):
                sg.move_steps = [dict(step) for step in steps]

            # 日程从静态角色数据重建，位置以存档为准。
            schedule = self.update_schedule(sg)
            if schedule is not None and schedule.location != sg.location:
                self.scheduled.pop(sg.id, None)
