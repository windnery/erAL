from collections.abc import Callable
from contextlib import contextmanager
from random import choices

import game_engine.activities
from config.cflag_config import NOT_MAPPING
from game_engine.activities.daily import CanteenChat, DailyActivity, FoodActivity
from game_engine.activities.bathing import Bathing, SPORT_IDS, mark_after_sport
from game_engine.activities.free import Free
from game_engine.activities.gathering import Gathering, GatheringManager
from game_engine.activities.entertainment import Tabletop
from game_engine.activities.fishing import FISHING_MINUTES, Fishing
from game_engine.activities.home_life import HomeTask, BirdCare
from game_engine.activities.leisure import Workout
from game_engine.activities.outing_conditions import adjust_outing_weights, outing_restriction
from game_engine.activities.refreshment import RefreshmentActivity
from game_engine.managers import ACTIVITY_REGISTRY
from game_engine.managers.chat_groups import ChatGroups
from game_engine.managers.tabletop_groups import TabletopGroups
from game_engine.managers.work_meals import WorkMeal
from game_engine.managers.MapManager import MapManager
from game_engine.managers.NpcManager import NpcManager
from game_engine.managers.TimeManager import TimeManager
from game_engine.models.activity import Activity
from game_engine.models.player import Player
from game_engine.models.npc_social import apply_personality
from game_engine.models.schedule import ScheduleEntry, current_schedule, first_schedule_offset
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
        self.work_meals: dict[str, WorkMeal] = {}
        self.pending_meals: dict[str, int] = {}
        # 待用餐舰娘取餐时所在的食堂楼层，防止日程移动或读档造成跨楼用餐。
        self.pending_meal_floors: dict[str, int] = {}
        self.library_visits: dict[str, int] = {}
        self.last_activities: dict[str, str] = {}
        self.newly_started: set[str] = set()
        # 同步指令中的参与者不再随机移动，仅在当轮推进中使用，无需存档。
        self.hosted_guests: set[str] = set()
        # 离线模拟只观察真实的抽取，不额外调用随机数；正常游戏不收集记录。
        self.roll_observer: Callable[[str, dict[str, float], str], None] | None = None
        self.time_manager = time_manager
        self.npc_manager = npc_manager
        self.chat_groups = ChatGroups(self)
        self.gatherings = GatheringManager(self)
        self.tabletop_groups = TabletopGroups(self)
        self.ex_init()

    def ex_init(self):
        """初始化活动状态，读旧存档时也可清除当前世界的活动。"""
        self.activities.clear()
        self.will_activities.clear()
        self.scheduled.clear()
        self.meal_history.clear()
        self.work_meals.clear()
        self.pending_meals.clear()
        self.pending_meal_floors.clear()
        self.library_visits.clear()
        self.last_activities.clear()
        self.newly_started.clear()
        self.hosted_guests.clear()
        self.gatherings.segments.clear()
        self.gatherings.visiting = None
        for sg in self.npc_manager.get_all_npcs():
            sg.meal_trip = None
            self.reset_activity(sg.id)
            self.reset_will_activity(sg.id)

    def _reset_activity(self, sg_id: str):
        """重置指定舰娘正在进行的自由活动。"""
        self.activities[sg_id] = Free("free", self.time_manager.get_total_minutes())
        self.newly_started.discard(sg_id)

    def reset_activity(self, sg_id: str):
        """重置指定舰娘的活动，共享活动由相应组管理器同步处理。"""
        if isinstance(self.activities.get(sg_id), Tabletop):
            self.tabletop_groups.remove(sg_id)
        else:
            self.chat_groups.remove(sg_id)

    def reset_will_activity(self, sg_id: str):
        """重置指定舰娘即将开始的活动。"""
        self.will_activities[sg_id] = "free"
        self.pending_meals.pop(sg_id, None)
        self.pending_meal_floors.pop(sg_id, None)

    def add_activity(self, sg_id: str, activity_id: str):
        """记录候选活动以及用餐候选所属的餐次。"""
        self.reset_will_activity(sg_id)
        self.will_activities[sg_id] = activity_id
        slot = self.meal_slot()
        if activity_id in ("queue_for_food", "home_eat", "eat") and slot is not None:
            self.pending_meals[sg_id] = slot
        if activity_id == "eat":
            # 排队取餐完成后记录当前所在食堂楼层，后续用餐应留在同一层。
            sg = self.npc_manager.get_npc_by_id(sg_id)
            if sg.location["region"] == "canteen":
                floor = self.npc_manager.world.map_manager.maps["canteen"][sg.location["node"]].get("floor")
                if type(floor) is int and floor > 0:
                    self.pending_meal_floors[sg_id] = floor

    def meal_slot(self, total_minutes: int | None = None) -> int | None:
        """返回当前餐次编号，非用餐时段返回空值。"""
        if total_minutes is None:
            total_minutes = self.time_manager.get_total_minutes()
        day, minute = divmod(total_minutes, 1440)
        for slot, (start, end) in enumerate(self.MEAL_SLOTS):
            if start * 60 <= minute < end * 60:
                return day * len(self.MEAL_SLOTS) + slot
        return None

    def meal_weight(self, sg: ShipGirl) -> float:
        """根据饥饿度和餐次计算排队取餐的抽取权重。"""
        if sg.hungry < 60:
            return 0.0
        slot = self.meal_slot()
        if 60 <= sg.hungry < 180 and (slot is None or self.meal_history.get(sg.id) == slot):
            # 低饥饿时只在未吃过的饭点排队，非饭点不产生动机。
            return 0.0
        weight = 1.0
        if sg.hungry >= 300:
            weight += 3
        elif sg.hungry >= 240:
            weight += 1
        if slot is not None:
            # 饭点内取餐更顺畅，额外加权。
            weight += 1.5
        if sg.hungry >= 300:
            # 严重饥饿时整体权重翻三倍，相对 free 的默认权重产生强烈取餐动机。
            return weight * 3
        return weight

    def pending_valid(self, sg_id: str) -> bool:
        """校验候选活动在当前时刻是否仍然成立。"""
        will_id = self.will_activities.get(sg_id, "free")
        if will_id == "free":
            return True
        sg = self.npc_manager.get_npc_by_id(sg_id)
        hour = self.time_manager.hour
        if outing_restriction(will_id, sg, self.time_manager):
            return False
        if issubclass(ACTIVITY_REGISTRY[will_id], Bathing):
            return not sg.is_cmd_cooling_down('bathe', self.time_manager.get_total_minutes())
        if issubclass(ACTIVITY_REGISTRY[will_id], HomeTask):
            return ACTIVITY_REGISTRY[will_id].ready(self.npc_manager.world, sg)
        if will_id.startswith("refreshment_"):
            # 自主消费候选在冷却期内视为无效，避免重复抽取；
            # 移动途中饥饿或状态变化时还需重新校验活动自身的开始条件。
            return not sg.is_cmd_cooling_down(
                "refreshment_visit", self.time_manager.get_total_minutes()
            ) and ACTIVITY_REGISTRY[will_id].can_start(sg, hour)
        if will_id in ("queue_for_food", "home_eat"):
            # 排队取餐与回房进食的动机都由饥饿度和餐次决定。
            slot = self.meal_slot()
            return self.meal_weight(sg) > 0 and (
                sg.hungry >= 180 or self.pending_meals.get(sg_id, slot) == slot
            )
        if will_id == "eat":
            # 已取餐候选：只要还没吃饱就有效，可跨饭点进食。
            return sg.hungry >= 60
        if will_id == "canteen_chat":
            return self.can_chat(sg)
        if will_id == 'gathering':
            return self.gatherings.may_attend(sg)
        if will_id == "read":
            # 保留原有图书室时段限制，并叠加活动自身的开始条件。
            return 7 <= hour < 22 and ACTIVITY_REGISTRY[will_id].can_start(sg, hour)
        return ACTIVITY_REGISTRY[will_id].can_start(sg, hour)

    def can_chat(self, sg: ShipGirl) -> bool:
        """闲聊资格判定委托给聊天组管理器。"""
        return self.chat_groups.can_chat(sg)

    @contextmanager
    def host(self, *ids: str):
        """仅在同步活动期间保留参与者，嵌套指令结束时不提前解除外层托管。"""
        added = set(ids) - self.hosted_guests
        self.hosted_guests.update(added)
        try:
            yield
        finally:
            self.hosted_guests.difference_update(added)

    def activity_blocked(self, sg: ShipGirl) -> bool:
        """同行可以一起参与玩家发起的活动，睡眠、工作和休息仍优先。"""
        if sg.id in self.hosted_guests or sg.meal_trip:
            return sg.is_sleeping() or sg.is_working() or sg.is_resting()
        return any(map(sg.cflag.get, NOT_MAPPING['activity']))

    def activate_activity(self, sg_id: str, defer_tick: bool = False):
        """激活候选，移动抵达后开始的活动从下次推进扣时。"""
        activity_id = self.will_activities[sg_id]
        if activity_id == "free":
            return []
        if activity_id == "tabletop":
            return self.tabletop_groups.activate(sg_id)
        if activity_id == "canteen_chat":
            # 闲聊走聊天组流程：加入已有组或开新组。
            messages = self.chat_groups.activate(sg_id)
            if self.activities[sg_id].id == "canteen_chat":
                # 记录每位参与者的最近活动，用于防重复抽取。
                for member_id in self.activities[sg_id].participants:
                    self.last_activities[member_id] = "canteen_chat"
            return messages
        sg = self.npc_manager.get_npc_by_id(sg_id)
        if (outing_restriction(activity_id, sg, self.time_manager)
                or (issubclass(ACTIVITY_REGISTRY[activity_id], HomeTask)
                    and (not ACTIVITY_REGISTRY[activity_id].at_site(sg) or not self.pending_valid(sg_id)))
                or (activity_id == 'gathering' and not self.gatherings.may_attend(sg, arriving=True))):
            self.reset_will_activity(sg_id)
            return []
        activity = ACTIVITY_REGISTRY[activity_id](
            activity_id, self.time_manager.get_total_minutes()
        )
        if isinstance(activity, BirdCare):
            activity.action = activity.next_action(self.npc_manager.world)
        if activity_id == 'nap':
            activity.rest_percent = self.npc_manager.world.home_life.rest_percent(sg.location, activity.start_time)
        message = activity.on_start(sg)
        self.activities[sg_id] = activity
        if isinstance(activity, RefreshmentActivity):
            # 新店自主消费结束后共享再访冷却，覆盖活动时长再加60分钟。
            sg.set_cmd_cooldown(
                "refreshment_visit",
                self.time_manager.get_total_minutes() + activity.duration + 60,
            )
        # 记录最近一次实际开始的活动，供 roll_activity 降权使用。
        self.last_activities[sg_id] = activity_id
        if activity_id == "read":
            self.library_visits[sg_id] = self.time_manager.get_total_minutes()
        self.reset_will_activity(sg_id)
        if defer_tick:
            self.newly_started.add(sg_id)
        return [message] if message and MapManager.is_same_loc(self.npc_manager.world.player, sg) else []

    def get_description(self, sg: ShipGirl) -> str:
        """优先显示当前日程，再显示正在进行的自由活动。"""
        entry = self.scheduled.get(sg.id)
        if entry is not None:
            meal = self.work_meals.get(sg.id)
            if entry.meal_on_duty and meal:
                return f'{sg.name}正在工作，顺便吃工作餐，还有{meal.duration}分钟吃完。'
            description = "工作" if entry.kind == "work" else entry.description
            return f"{sg.name} 正在{description}"
        activity = self.activities.get(sg.id)
        if sg.meal_trip == 'returning':
            return f'{sg.name}正在归队。'
        if sg.meal_trip and activity and activity.id == 'free':
            return f'{sg.name}正在去吃饭。'
        if sg.meal_trip and activity and activity.id in ('eat', 'home_eat'):
            return f'{sg.name}正在吃饭，还有{activity.duration}分钟结束。'
        if activity is None:
            return ""
        if activity.id == "canteen_chat":
            # 聊天组描述由 ChatGroups 解析真实成员名字。
            return self.chat_groups.describe(sg)
        if activity.id == "tabletop":
            return self.tabletop_groups.describe(sg)
        return activity.get_description(sg)

    def update_schedule(self, sg: ShipGirl) -> ScheduleEntry | None:
        """统一解析当前时刻的日程并缓存结果。"""
        home = self.npc_manager.shipgirls_db[sg.id]["location"]
        entry = current_schedule(
            sg, home, self.time_manager.hour, self.time_manager.minute,
            now=self.time_manager.get_total_minutes(),
        )
        if entry is None:
            self.scheduled.pop(sg.id, None)
        else:
            self.scheduled[sg.id] = entry
        return entry

    def _tick_single(self, player: Player, sg: ShipGirl, minutes: int) -> list[str]:
        """推进一个已开始的单人活动，统一处理正常完成和衔接活动。"""
        activity = self.activities[sg.id]
        messages = []
        same_loc = MapManager.is_same_loc(player, sg)
        before = activity.duration
        message = activity.tick(sg, minutes)
        if before and activity.duration is not None and not getattr(activity, 'interrupted', False):
            actual = min(minutes, before - activity.duration)
            if actual > 0:
                if isinstance(activity, Gathering):
                    self.gatherings.segments.setdefault(sg.location['region'], {})[sg.id] = actual
                else:
                    self.npc_manager.social.record(activity.id, {sg.id: actual})
        if message and same_loc:
            messages.append(message)
        if activity.duration != 0:
            return messages
        if isinstance(activity, HomeTask):
            activity.complete(self.npc_manager.world, sg)
        message = activity.on_end(sg)
        if message and same_loc:
            messages.append(message)
        if activity.id in SPORT_IDS and not getattr(activity, 'interrupted', False):
            end = (activity.start_time + activity.total_duration if type(activity.start_time) is int
                   else self.time_manager.get_total_minutes())
            mark_after_sport(sg, end)
        if activity.id == "queue_for_food":
            # 排到队时只要饥饿度达标即可取餐，不再强制同一餐次。
            if sg.hungry >= 60:
                self.add_activity(sg.id, "eat")
        elif activity.id in ("home_eat", "eat"):
            slot = self.meal_slot(activity.start_time)
            if slot is not None:
                self.meal_history[sg.id] = slot
        self.reset_activity(sg.id)
        return messages

    def settle_before_schedule(self, player: Player, sg: ShipGirl, minutes: int) -> list[str]:
        """跨越固定日程开始时，保留此前已经实际进行的单人活动效果。"""
        activity = self.activities[sg.id]
        if (
            minutes <= 0 or activity.id in ("free", "canteen_chat", "tabletop")
            or sg.id in self.newly_started
            or self.activity_blocked(sg)
        ):
            return []
        home = self.npc_manager.shipgirls_db[sg.id]["location"]
        start = self.time_manager.get_total_minutes() - minutes
        # 本轮内才开始的活动不能被起点之前的日程打断。
        if type(activity.start_time) is int and activity.start_time > start:
            return []
        offset = first_schedule_offset(sg, home, start, minutes)
        if offset is None:
            return []
        messages = self._tick_single(player, sg, offset) if offset > 0 else []
        # 未正常完成的活动由固定日程中断，已累计的持续效果保留。
        if self.activities[sg.id] is activity:
            self.reset_activity(sg.id)
        return messages

    def tick_all(self, player: Player, minutes: int, *, tabletop_advanced: bool = False):
        """推进活动生命周期，仅向玩家显示同地点的文字。"""
        messages: list[str] = []
        if not tabletop_advanced:
            self.chat_groups.record_time(minutes)
            tabletop_messages, _ = self.tabletop_groups.advance(player, minutes)
            messages.extend(tabletop_messages)
        for sg_id, activity in self.activities.items():
            # 共享活动由各自的组管理器推进，这里只推进单人活动。
            if activity.id in ("free", "canteen_chat", "tabletop"):
                continue
            sg = self.npc_manager.get_npc_by_id(sg_id)
            # 离队期间的赶路、取餐和进食共用同一段时间，由同行用餐流程推进。
            if sg.meal_trip:
                continue
            if sg_id in self.scheduled or self.activity_blocked(sg):
                self.reset_activity(sg_id)
                continue
            if sg_id in self.newly_started:
                self.newly_started.discard(sg_id)
                continue
            messages.extend(self._tick_single(player, sg, minutes))
        self.gatherings.finish_step()
        messages.extend(self.chat_groups.tick(player, minutes))
        return messages

    def activity_weights(self, sg_id: str) -> dict[str, float]:
        """返回当前状态下的候选权重，查询本身不抽取或启动活动。"""
        sg = self.npc_manager.get_npc_by_id(sg_id)
        hour = self.time_manager.hour
        weights: dict[str, float] = {}
        now = self.time_manager.get_total_minutes()
        # 餐饮商品共用再访冷却，同一次抽取只需判断一次。
        cooling = sg.is_cmd_cooling_down("refreshment_visit", now)
        for activity_id, activity_cls in ACTIVITY_REGISTRY.items():
            if issubclass(activity_cls, Bathing):
                weights[activity_id] = activity_cls.visit_weight(sg, hour, now)
            elif (cooling and issubclass(activity_cls, RefreshmentActivity)) or not activity_cls.can_start(sg, hour):
                weights[activity_id] = 0.0
            else:
                weights[activity_id] = max(0, activity_cls.get_weight(sg, hour))
                if (weights[activity_id] and issubclass(activity_cls, HomeTask)
                        and not activity_cls.ready(self.npc_manager.world, sg)):
                    weights[activity_id] = 0
        # 明显饥饿时先解决正餐，避免新运动和洗浴与已有用餐动机竞争。
        if sg.hungry >= 240:
            for key in (*SPORT_IDS, 'home_bath', 'public_bath', 'sports_shower'):
                weights[key] *= 0.15
        # 总取餐动机按食堂2/3与自己居住房间1/3拆分。
        total_meal_weight = self.meal_weight(sg)
        weights["queue_for_food"] = total_meal_weight * (2 / 3)
        weights["home_eat"] = total_meal_weight * (1 / 3)
        weights["eat"] = 0
        last_visit = self.library_visits.get(sg_id, -self.LIBRARY_REVISIT_MINUTES)
        if (
            not 7 <= self.time_manager.hour < 22
            or self.time_manager.get_total_minutes() - last_visit < self.LIBRARY_REVISIT_MINUTES
        ):
            weights["read"] = 0
        elif sg.location["region"] != "library":
            # 在其他区域时主动前往图书室的意愿较低，避免所有人集中于同一地点。
            weights["read"] *= 0.25
        if not self.can_chat(sg):
            weights["canteen_chat"] = 0
        if weights['gathering'] and not self.gatherings.may_attend(sg):
            weights['gathering'] = 0
        apply_personality(sg, weights)
        last = self.last_activities.get(sg_id)
        # 旧版防重复机制：连续相同活动权重下降80%，但不阻断饥饿相关的取餐。
        if (
            last in weights
            and last not in ("free", "queue_for_food", "home_eat", "eat")
        ):
            weights[last] *= 0.2
        adjust_outing_weights(weights, sg, self.time_manager)
        return weights

    def roll_activity(self, sg_id: str):
        """根据角色状态、餐次、时段和地点抽取自由活动。"""
        weights = self.activity_weights(sg_id)
        activity_id = choices(list(weights), weights=list(weights.values()))[0]
        if self.roll_observer is not None:
            self.roll_observer(sg_id, weights, activity_id)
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
                "pending_meal_floor": self.pending_meal_floors.get(sg.id),
                "library_visit": self.library_visits.get(sg.id),
                "last_activity": self.last_activities.get(sg.id),
                "move_steps": [dict(step) for step in sg.move_steps],
            }
            if sg.meal_trip:
                result[sg.id]['meal_trip'] = sg.meal_trip
            if sg.id in self.work_meals:
                result[sg.id]['work_meal'] = self.work_meals[sg.id].save()
            if isinstance(activity, CanteenChat):
                members = [member.id for member in self.chat_groups.active_members(activity)]
                if sg.id in members and len(members) >= 2:
                    result[sg.id]["chat_members"] = members
                    result[sg.id]["chat_location"] = list(activity.location)
            elif isinstance(activity, Tabletop):
                members = [member.id for member in self.tabletop_groups.active_members(activity)]
                if sg.id in members and Tabletop.min_players <= len(members) <= Tabletop.max_players:
                    result[sg.id].update({
                        "total_duration": activity.total_duration,
                        "tabletop_members": members,
                        "tabletop_location": list(activity.location),
                        "tabletop_minutes": {mid: activity.member_minutes[mid] for mid in members},
                    })
            elif isinstance(activity, DailyActivity):
                result[sg.id]["total_duration"] = activity.total_duration
                if isinstance(activity, BirdCare):
                    result[sg.id]['bird_action'] = activity.action
                if activity.id == 'nap':
                    result[sg.id]['rest_percent'] = activity.rest_percent
                if isinstance(activity, Workout):
                    result[sg.id]["workout_growth"] = activity.growth_state()
                if isinstance(activity, FoodActivity):
                    result[sg.id]["food_hunger"] = activity.hunger_state()
                if isinstance(activity, Fishing):
                    result[sg.id]["fishing_seed"] = activity.seed
        return result

    def deserialize(self, data: dict[str, dict] | None):
        """恢复活动状态，兼容没有活动字段的旧存档。"""
        self.ex_init()
        records = data if isinstance(data, dict) else {}
        map_manager = self.npc_manager.world.map_manager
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

            # 恢复最近活动记录，旧存档缺省该字段时不记录。
            last_activity = entry.get("last_activity")
            if isinstance(last_activity, str) and last_activity in ACTIVITY_REGISTRY:
                self.last_activities[sg.id] = last_activity

            activity_id = entry.get("activity_id")
            duration = entry.get("duration")
            if activity_id == 'gathering' and not self.gatherings.valid_snapshot(sg, entry, now):
                activity_id = 'free'
            if (isinstance(activity_id, str) and activity_id in ACTIVITY_REGISTRY
                    and issubclass(ACTIVITY_REGISTRY[activity_id], HomeTask)
                    and not ACTIVITY_REGISTRY[activity_id].valid_snapshot(sg, entry)):
                activity_id = 'free'
            if (
                isinstance(activity_id, str) and activity_id not in ("free", "canteen_chat", "tabletop")
                and activity_id in ACTIVITY_REGISTRY
                and type(duration) is int and duration > 0
            ):
                start_time = entry.get("start_time")
                if type(start_time) is not int:
                    start_time = now
                activity = ACTIVITY_REGISTRY[activity_id](activity_id, start_time)
                activity.duration = duration
                if isinstance(activity, DailyActivity):
                    total = entry.get("total_duration")
                    # 旧存档尚未结算进行中效果，剩余时长内发放完整效果。
                    activity.total_duration = total if type(total) is int and total >= duration else duration
                    if isinstance(activity, BirdCare):
                        activity.action = entry['bird_action']
                    if activity.id == 'nap' and entry.get('rest_percent') in (90, 100, 110):
                        activity.rest_percent = int(entry['rest_percent'])
                    if isinstance(activity, Workout):
                        activity.restore_growth_state(entry.get("workout_growth"))
                    if isinstance(activity, FoodActivity):
                        activity.restore_hunger_state(entry.get("food_hunger"), sg)
                    if isinstance(activity, Fishing):
                        seed = entry.get("fishing_seed")
                        if type(seed) is int and 0 <= seed < 2**63:
                            activity.seed = seed
                        activity.duration = min(activity.duration, FISHING_MINUTES)
                        activity.total_duration = FISHING_MINUTES
                self.activities[sg.id] = activity

            steps = entry.get("move_steps")
            # 旧存档中 will_id 为 study/exercise 的候选已删除，不再恢复移动路径，避免继续前往对应地点。
            if will_id in ("study", "exercise"):
                steps = []
            sg.move_steps = map_manager.restore_saved_path(sg.location, steps)

            # 食堂待用餐者恢复取餐楼层，旧存档缺省时按其当前所在楼层推断。
            if will_id == "eat":
                floor = entry.get("pending_meal_floor")
                if (type(floor) is not int or floor <= 0) and sg.location["region"] == "canteen":
                    floor = map_manager.maps["canteen"][sg.location["node"]].get("floor")
                if type(floor) is int and floor > 0:
                    self.pending_meal_floors[sg.id] = floor
                    # 旧路线跨楼层时交由正常调度重新规划，其他区域的用餐路线正常恢复。
                    if sg.move_steps:
                        target = sg.move_steps[-1]
                        if (target["region"] != "canteen" or
                                map_manager.maps["canteen"][target["node"]].get("floor") != floor):
                            sg.move_steps = []

            # 日程从静态角色数据重建，位置以存档为准。
            schedule = self.update_schedule(sg)
            if schedule is not None and schedule.location != sg.location:
                self.scheduled.pop(sg.id, None)
            self.npc_manager.follower_meals.restore(sg, entry.get('meal_trip'), schedule)
            meal = WorkMeal.restore(entry.get('work_meal'), sg, now, schedule)
            if meal is not None:
                self.work_meals[sg.id] = meal

        # 多人聊天必须在所有角色和路径恢复后重建共享实例。
        self.chat_groups.restore(records)
        self.tabletop_groups.restore(records)
