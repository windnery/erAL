from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from random import choice, randint
from types import MethodType
from typing import TYPE_CHECKING

from config.base_config import TALK_FATIGUE_RECOVER_THRESHOLD
from config.cflag_config import EXCEPT_MAPPING, NOT_MAPPING
from config.map_config import PUBLIC_NAP_LOC
from config.time_config import DATING_END_TIME, SECRETARY_FOLLOWING_END_TIME
from data.data_loader import load_shipgirls
from game_engine.managers import ACTIVITY_REGISTRY
from game_engine.managers.follower_meals import FollowerMeals
from game_engine.managers.MapManager import MapManager
from game_engine.managers.work_meals import advance_work_meals
from game_engine.models.activity_route import is_activity_location, plan_activity_route
from game_engine.models.location_preferences import (
    LOCATION_PREFERENCES,
    choose_node,
    choose_region,
    get_location_weight,
    stay_move_chance,
)
from game_engine.models.player import Player
from game_engine.models.npc_social import NpcSocial
from game_engine.models.social_scene import conscious, observers_at_start
from game_engine.models.schedule import (
    current_schedule,
    first_schedule_offset,
    time_check,  # noqa: F401  保留早期通过本模块导入的时间判断接口
)
from game_engine.models.shipgirl import ShipGirl

if TYPE_CHECKING:
    from world import World


class _RosterMethod:
    """旧指令通过类查当前名单，实例调用始终查自己所属的世界。"""

    def __init__(self, function):
        self.function = function

    def __get__(self, obj, owner):
        return MethodType(self.function, obj if obj is not None else owner)


class NpcManager:
    """NPC管理器类"""

    # 所有舰娘的初始化数据
    shipgirls_db = load_shipgirls()
    # 初始化所有舰娘对象
    shipgirls = {sg_id: ShipGirl(**sg_data) for sg_id, sg_data in shipgirls_db.items()}

    def __init__(self, world: World, roster=None):
        self.world = world
        self.reset_roster(roster)
        self.social = NpcSocial(self)
        self.follower_meals = FollowerMeals(self)
        self._room_observer = None

    def reset_roster(self, roster=None):
        """重建本局人物。None 保留全员开局，空列表表示尚无人入港。"""
        self.shipgirls_db = dict(type(self).shipgirls_db)
        names = self.shipgirls_db.keys() if roster is None else roster
        if any(uid not in self.shipgirls_db for uid in names):
            from game_engine.research_ships import research_templates
            templates = research_templates()
            for uid in names:
                if uid not in self.shipgirls_db:
                    self.shipgirls_db[uid] = templates[uid]
        self.shipgirls = {uid: ShipGirl(**deepcopy(self.shipgirls_db[uid])) for uid in names}
        NpcManager.shipgirls = self.shipgirls
        self.secretary_ship: ShipGirl | None = None
        self._secretary_origin = None
        self.home_owners = {
            (data['location']['region'], data['location']['node']): sg_id
            for sg_id, data in self.shipgirls_db.items()
        }

    def can_access_player_home(self, character) -> bool:
        """判断角色是否可以进入指挥官家。

        玩家本人、当前秘书舰及仍有同行约定的舰娘可以进入，包含用餐后步行归队的同行者。
        """
        return (character is self.world.player
                or (isinstance(character, ShipGirl)
                    and (character is self.secretary_ship or character.has_follow_assignment())))

    def locked_home_owner(self, character, region: str, node: str,
                          check_schedule: bool = False) -> ShipGirl | Player | None:
        """进入睡眠中舰娘的住所时返回房主；本人和已获许可的玩家可以进入。

        指挥官家（region == "home"）全时段门禁：无权限角色返回玩家对象。
        """
        if character.location == {"region": region, "node": node}:
            return None
        # 指挥官家全时段门禁：任何时刻都只有玩家、秘书舰和跟随者能进入
        if region == "home":
            if self.can_access_player_home(character):
                return None
            return self.world.player
        owner = self.shipgirls.get(self.home_owners.get((region, node)))
        if owner is None or character.id == owner.id:
            return None
        if character is self.world.player and owner.home_access_granted:
            return None
        home = self.shipgirls_db[owner.id]['location']
        if owner.is_sleeping() and owner.location == home:
            return owner
        if check_schedule:
            # 同轮日程尚未处理到房主时，也不能提前进入她即将睡觉的房间。
            tm = self.world.time_manager
            entry = current_schedule(owner, home, tm.hour, tm.minute, now=tm.get_total_minutes())
            if entry is not None and entry.kind == 'sleep':
                return owner
        return None

    @contextmanager
    def observe_room(self, minutes: int):
        """按走到每个节点、切换日程的时刻修正在场时长，不改变整轮调度频率。"""
        room = dict(self.world.player.location)
        finish = self.world.time_manager.get_total_minutes() + minutes
        attendance = {sg.id: minutes for sg in self.get_npcs_at(room['region'], room['node'])}

        def moved(sg: ShipGirl, destination: dict, remaining: int):
            # 开始时假设原地停留；移动后把尚未经过的时间从旧地点转到新地点。
            was_here = sg.location == room
            here = destination['region'] == room['region'] and destination['node'] == room['node']
            if was_here != here:
                # 进出场后的剩余时间还要包含本段之后尚未推进的时段。
                remaining += finish - self.world.time_manager.get_total_minutes()
                attendance[sg.id] = attendance.get(sg.id, 0) + (remaining if here else -remaining)

        previous = self._room_observer
        self._room_observer = moved
        try:
            yield attendance
        finally:
            self._room_observer = previous

    def set_loc(self, shipgirl_id: str, region: str, node: str):
        """设置舰娘位置"""
        self.shipgirls[shipgirl_id].location = {"region": region, "node": node}
        self.shipgirls[shipgirl_id].move_steps = []

    def _advance_move_steps(self, sg: ShipGirl, elapsed_minutes: int,
                            allow_home_exit: bool = False, *, after: int = 0) -> int:
        """推进真实移动，返回抵达后可以用于后续活动的分钟数。

        allow_home_exit=True 时，允许从 home 内部房间走到 home 内出口（仅限此次离家路径）。
        """
        temp_time = elapsed_minutes
        while temp_time > 0 and sg.move_steps:
            step = sg.move_steps[0]
            # 门禁检查：allow_home_exit 时豁免 home 内部离开路径
            if not (allow_home_exit and sg.location["region"] == "home"
                    and step["region"] == "home"):
                if self.locked_home_owner(sg, step['region'], step['node'], True):
                    sg.move_steps = []
                    self.world.activity_manager.reset_will_activity(sg.id)
                    break
            if temp_time >= step["time"]:
                # 到达下一节点
                temp_time -= step["time"]
                if self._room_observer:
                    self._room_observer(sg, step, temp_time + after)
                sg.location["region"] = step["region"]
                sg.location["node"] = step["node"]
                sg.move_steps.pop(0)
            else:
                # 尚未到达下一节点，扣减单步耗时，物理位置仍留在原节点
                step["time"] -= temp_time
                temp_time = 0
        return temp_time

    def get_all_npcs(self):
        """获取所有NPC列表"""
        return list(self.shipgirls.values())

    def _rest_at_home(self, sg: ShipGirl, key: str) -> bool:
        """居家活动只认本人住所；小憩可以在本区公共休息点就近进行。"""
        if key in ('home_eat', 'home_bath'):
            return True
        if key != 'nap':
            return False
        region, node = sg.location['region'], sg.location['node']
        return region not in PUBLIC_NAP_LOC or (region, node) in self.home_owners

    def _destination_load(self, region: str, node: str) -> int:
        """统计目标地点当前及正在前往的角色，同一角色只计一次。"""
        location = {'region': region, 'node': node}
        return int(self.world.player.location == location) + sum(
            1 for sg in self.shipgirls.values()
            if sg.location == location or (
                sg.move_steps and sg.move_steps[-1]['region'] == region
                and sg.move_steps[-1]['node'] == node
            )
        )

    def _free_visit_path(self, sg: ShipGirl, region: str) -> list[dict]:
        """跨区闲逛可经入口继续前往常去地点，失效或受限时只到入口。"""
        maps = self.world.map_manager
        entry = maps.regions[region]["entry_node"]
        location = sg.location
        candidates = [entry]
        if sg.id in LOCATION_PREFERENCES:
            candidates.extend(
                n for n in maps.maps[region] if n != entry
                and get_location_weight(sg.id, region, n) > 1
                and not self.locked_home_owner(sg, region, n, True)
            )
        if len(candidates) > 1:
            target = choose_node(sg.id, region, candidates)
            if target != entry:
                path = maps.find_path(location["region"], location["node"], region, target)
                if (path and (path[-1]["region"], path[-1]["node"]) == (region, target)
                        and not any(self.locked_home_owner(sg, p["region"], p["node"], True) for p in path)):
                    return path
        return maps.find_path(location["region"], location["node"], region, entry)

    def original_home(self, sg_id):
        if self._secretary_origin and self._secretary_origin[0] == sg_id:
            return self._secretary_origin[1]
        return self.shipgirls_db[sg_id]['location']

    def assign_secretary_room(self, sg_id):
        """只替换本局的作息住所。保留原宿舍和当前所在位置，换任后可自然返回。"""
        if self._secretary_origin:
            previous, location = self._secretary_origin
            self.shipgirls_db[previous] = {**self.shipgirls_db[previous], 'location': location}
        template = self.shipgirls_db[sg_id]
        self._secretary_origin = (sg_id, template['location'])
        self.shipgirls_db[sg_id] = {**template, 'location': {'region': 'home', 'node': 'secretary_room'}}
        self.home_owners[('home', 'secretary_room')] = sg_id

    def set_secretary_ship_proc(self, sg_id: str, player: Player):
        """设置秘书舰处理"""
        if self.secretary_ship:
            """当前有秘书舰的情况"""
            # 移除当前秘书舰
            self.secretary_ship.cflag["secretary_ship"] = False
            self.secretary_ship.cflag["secretary_ship_following"] = False
            if not self.secretary_ship.has_follow_assignment():
                self.follower_meals.cancel(self.secretary_ship)

        self.assign_secretary_room(sg_id)
        self.secretary_ship = self.shipgirls[sg_id]
        self.secretary_ship.cflag["secretary_ship"] = True
        self.secretary_ship.cflag_set_attach("secretary_ship")

    def _expire_follow(self, sg, now, messages):
        """只结束普通同行。已经开吃的饭可以吃完，失去所有同行身份后不再归队。"""
        if sg.follow_until is None:
            return
        if not sg.cflag.get('following'):
            sg.follow_until = None
        elif now >= sg.follow_until:
            sg.cflag['following'] = False
            sg.follow_until = None
            if not sg.has_follow_assignment():
                self.follower_meals.cancel(sg)
            messages.append(f'{sg.name}的同行时间到了。')

    def update_positions(
        self, elapsed_minutes: int, map_manager: MapManager, player: Player
    ) -> list[str]:
        """根据当前时间和推进时长更新所有舰娘位置
        elapsed_minutes: 本次推进的分钟数（用于移动、活动以及状态自然变化）
        map_manager: 地图管理器（用于查询可前往的节点/区域）
        player: 玩家对象（秘书舰/约会舰娘跟随需要）

        当前时间（hour/minute）直接读 self.world.time_manager，不靠参数传入
        """
        activity_msgs: list[str] = []
        self.follower_meals.announced.clear()
        activities = self.world.activity_manager
        contact_calls = self.world.juus_manager.contact_calls
        current = self.world.time_manager.get_total_minutes()
        secretary_end_time = (self.world.time_manager.day - 1) * 24 * 60 + SECRETARY_FOLLOWING_END_TIME

        # 先清理不再存在的节点和无效耗时，避免赴约、选址或候选活动复核读取损坏路线。
        for sg in self.shipgirls.values():
            # 睡眠时段结束后自动解除主动叫醒的清醒豁免。
            if sg.awake_until is not None and current >= sg.awake_until:
                sg.awake_until = None
            # 睡眠、跨日或零分钟调度也须在移动前复核过期的同行。
            if sg.follow_until is not None:
                self._expire_follow(sg, current - elapsed_minutes, activity_msgs)
            if sg.move_steps and not all(
                isinstance(step, dict) and isinstance(step.get('region'), str)
                and isinstance(step.get('node'), str)
                and step['node'] in map_manager.maps.get(step['region'], {})
                and type(step.get('time')) is int and step['time'] > 0
                for step in sg.move_steps
            ):
                sg.move_steps = []
                activities.reset_will_activity(sg.id)

        # 更新秘书舰情况
        if self.secretary_ship:
            self.secretary_ship.cflag["secretary_ship"] = True
            # 设置秘书舰的附属状态
            self.secretary_ship.cflag_set_attach("secretary_ship")
            if (
                self.secretary_ship.is_resting()
                or self.secretary_ship.is_sleeping()
                # 本轮中途到期时先保留随行身份，结清之前的行程后再解除。
                or current - elapsed_minutes >= secretary_end_time
            ):
                # 秘书舰在休息/睡觉/不在秘书时间时，取消秘书舰同行状态
                self.secretary_ship.cflag["secretary_ship_following"] = False

        # 先撤销与玩家位置、角色状态或固定日程冲突的赴约。
        activity_msgs.extend(contact_calls.prepare(elapsed_minutes))

        for sg in self.shipgirls.values():
            # 情绪&理性&心情自然变化
            sg.emotion_natural_change(elapsed_minutes)
            sg.rationality_natural_change(elapsed_minutes)
            sg.mood_natural_change(elapsed_minutes)
            sg.hunger_natural_change(elapsed_minutes)

            # 会话疲劳值衰减 1分钟减2点
            sg.talk_fatigue_decay(elapsed_minutes * 2)
            if sg.talk_fatigue < TALK_FATIGUE_RECOVER_THRESHOLD:
                sg.is_talk_fatigue = False

        # 桌游结算先于位置或日程变化；每位参与者按实际离场时间独立扣费。
        activities.chat_groups.record_time(elapsed_minutes)
        tabletop_messages, tabletop_processed = activities.tabletop_groups.advance(player, elapsed_minutes)
        activity_msgs.extend(tabletop_messages)

        for sg in self.shipgirls.values():
            # 调教状态下忽略所有调度
            if self.world.is_training():
                continue

            # 固定日程和随行期到点之前的路程、排队、进食都按真实分钟数结算。
            meal_settled = False
            if sg.meal_trip or (sg.is_following() and sg.is_hungry()
                                and activities.activities[sg.id].id == 'free'
                                and sg.id not in activities.hosted_guests):
                home = self.shipgirls_db[sg.id]['location']
                start = current - elapsed_minutes
                offset = first_schedule_offset(sg, home, start, elapsed_minutes)
                expiry = self.follower_meals.expiry_during(sg, start, current)
                if offset is not None:
                    if offset:
                        deadline = min(expiry or current, start + offset)
                        activity_msgs.extend(self.follower_meals.advance(
                            sg, offset, after=elapsed_minutes - offset, deadline=deadline))
                    self.follower_meals.cancel(sg, interrupt=True)
                    for flag in ('following', 'secretary_ship_following', 'dating_following'):
                        sg.cflag[flag] = False
                elif expiry is not None:
                    activity_msgs.extend(self.follower_meals.advance(sg, elapsed_minutes, deadline=expiry))
                    # 到期后在本段 tick_all 前交还用餐，避免跳过下一段的实际进食时间。
                    self._expire_follow(sg, current, activity_msgs)
                    # 过期后交回普通活动调度。本轮时间已经支付，不能重复移动或进食。
                    meal_settled = True
                    if activities.activities[sg.id].id in self.follower_meals.FOOD:
                        activities.newly_started.add(sg.id)
            else:
                activity_msgs.extend(activities.settle_before_schedule(player, sg, elapsed_minutes))
            # 固定日程统一接管位置和当前活动，保留原睡眠和工作状态。
            previous = activities.scheduled.get(sg.id)
            entry = activities.update_schedule(sg)
            if (entry and entry.meal_on_duty) or (previous and previous.meal_on_duty) or sg.id in activities.work_meals:
                activity_msgs.extend(advance_work_meals(activities, sg, previous, entry, elapsed_minutes))
            sg.cflag["sleeping"] = False
            sg.cflag["working"] = False
            if entry is not None:
                self.follower_meals.cancel(sg, interrupt=True)
                if self.locked_home_owner(sg, entry.location['region'], entry.location['node'], True):
                    activities.scheduled.pop(sg.id, None)
                    activities.reset_activity(sg.id)
                    sg.move_steps = []
                    continue
                if self._room_observer:
                    home = self.shipgirls_db[sg.id]['location']
                    offset = first_schedule_offset(sg, home, current - elapsed_minutes, elapsed_minutes)
                    if offset is not None:
                        self._room_observer(sg, entry.location, elapsed_minutes - offset)
                self.set_loc(sg.id, entry.location["region"], entry.location["node"])
                if entry.kind == "sleep":
                    sg.cflag_clear_except(EXCEPT_MAPPING["sleeping"])
                    sg.cflag["sleeping"] = True
                else:
                    sg.cflag["working"] = entry.kind == "work"
                    for flag in ("following", "secretary_ship_following", "dating_following"):
                        sg.cflag[flag] = False
                activities.reset_activity(sg.id)
                continue

            # 睡觉结束后再判断一次秘书舰
            if sg == self.secretary_ship:
                if not sg.is_sleeping() and not sg.is_resting() and current < secretary_end_time:
                    # 由下方的同行移动统一更新位置，不在离队期间把秘书舰传送回来。
                    sg.cflag_set_attach("secretary_ship")
                else:
                    sg.cflag["secretary_ship_following"] = False

            # 约会中
            if sg.is_dating():
                # 设置约会的附属状态
                sg.cflag_set_attach("dating")
                # 判断约会是否已到期
                dating_day = sg.cflag.get("dating_day")
                if dating_day is None:
                    dating_day = self.world.time_manager.day
                end_time = (dating_day - 1) * 24 * 60 + DATING_END_TIME
                if current >= end_time:
                    # 取消约会状态
                    from game_engine.commands.interact.end_date import end_date

                    end_date(self.world, sg.id, True)

            if sg.meal_trip and not sg.has_follow_assignment():
                self.follower_meals.cancel(sg)
            if meal_settled:
                continue
            if sg.meal_trip:
                activity_msgs.extend(self.follower_meals.advance(sg, elapsed_minutes))
                continue
            if sg.is_following() and not sg.is_sleeping() and not sg.is_resting():
                # 同行中(且不在休息/睡觉)
                if not self.locked_home_owner(sg, player.location['region'], player.location['node'], True):
                    self.set_loc(sg.id, player.location["region"], player.location["node"])
                # 本段时间已用于桌游，结束后由指令结算发起离队，不能重复用于赶路。
                if sg.is_hungry() and sg.id not in activities.hosted_guests and sg.id not in tabletop_processed:
                    activity_msgs.extend(self.follower_meals.advance(sg, elapsed_minutes))
                    if sg.meal_trip:
                        continue

            # 旧存档或同行权限取消后，已在指挥官家中的舰娘沿正常路径离开。
            if sg.location["region"] == "home" and not self.can_access_player_home(sg):
                activities.reset_activity(sg.id)
                activities.reset_will_activity(sg.id)
                # 若无通往 home 以外的移动路径，规划回自己住所的路径
                if not sg.move_steps or sg.move_steps[-1]["region"] == "home":
                    home = self.shipgirls_db[sg.id]["location"]
                    sg.move_steps = map_manager.find_path(
                        sg.location["region"], sg.location["node"], home["region"], home["node"]
                    )
                # 推进离家路径（允许从 home 内部房间走到 home 出口）
                self._advance_move_steps(sg, elapsed_minutes, allow_home_exit=True)
                continue

            can_act = all(sg.cflag.get(key, False) is False for key in NOT_MAPPING["free"])
            if not can_act:
                sg.move_steps = []
                continue

            if sg.id in activities.hosted_guests:
                # 同步请客托管期间由请客流程接管，跳过自由行动调度。
                sg.move_steps = []
                continue

            # 赴约只接管自由行动阶段，固定日程及其他高优先级行为已经处理。
            call_messages = contact_calls.advance(sg, elapsed_minutes)
            if call_messages is not None:
                activity_msgs.extend(call_messages)
                continue

            if sg.id in tabletop_processed and activities.activities[sg.id].id == "free":
                # 本次时间已用于桌游，结束或离桌后从下一轮开始自由调度。
                continue

            if not activities.pending_valid(sg.id):
                activities.reset_will_activity(sg.id)
                sg.move_steps = []

            if elapsed_minutes > 0:
                # 自由行动中
                will_activity = activities.will_activities[sg.id]
                activity = activities.activities[sg.id]
                # 决定舰娘的活动
                if will_activity == "free" and activity.id == "free":
                    # 只有空闲时才考虑地点偏好，既有路线和日程不受影响。
                    region, node = sg.location["region"], sg.location["node"]
                    preferred = sg.id in LOCATION_PREFERENCES
                    move_ratio = min(50, elapsed_minutes)
                    home_ratio = min(60, elapsed_minutes * 4)
                    if preferred and not sg.move_steps:
                        move_ratio = stay_move_chance(sg.id, region, node, move_ratio)
                        home_ratio = stay_move_chance(sg.id, region, node, home_ratio)
                    if (
                        not sg.move_steps
                        and region in ("canteen", "library")
                        and randint(1, 100) <= home_ratio
                    ):
                        # 公共设施内闲置时可自行回宿舍，避免活动结束后长期聚集。
                        home = self.shipgirls_db[sg.id]["location"]
                        sg.move_steps = map_manager.find_path(
                            sg.location["region"], sg.location["node"], home["region"], home["node"]
                        )
                    elif randint(1, 100) <= move_ratio:
                        # ========== 同区域移动 ==========
                        if not sg.move_steps:
                            # 随机选取一个同区域的节点
                            nodes = list(
                                self.world.map_manager.maps[
                                    sg.location["region"]
                                ].keys()
                            )
                            if sg.location["node"] in nodes:
                                nodes.remove(
                                    sg.location["node"]
                                )  # 移除当前节点，避免原地移动
                            nodes = [node for node in nodes if not self.locked_home_owner(
                                sg, sg.location['region'], node, True)]
                            if nodes:
                                target_node = choose_node(sg.id, region, nodes) if preferred else choice(nodes)
                                sg.move_steps = self.world.map_manager.find_path(
                                    sg.location["region"],
                                    sg.location["node"],
                                    sg.location["region"],
                                    target_node,
                                )

                    elif (
                        # 跨区域移动的概率减半
                        randint(1, 100) <= move_ratio // 2
                        and not sg.move_steps
                    ):
                        # ========== 跨区域移动 ==========
                        # 随机选取一个跨区域的节点，过滤掉无权限进入的区域入口（如指挥官家）
                        regions = [
                            r for r in self.world.map_manager.regions.keys()
                            if r != sg.location["region"]
                            and not self.locked_home_owner(
                                sg, r, self.world.map_manager.regions[r]["entry_node"], True)
                        ]
                        if regions:
                            target_region = choose_region(sg.id, regions, map_manager.maps) if preferred else None
                            if target_region is None:
                                target_region = choice(regions)
                            sg.move_steps = self._free_visit_path(sg, target_region)

                    if not sg.move_steps:
                        # 双自由且不在移动 -> roll候选活动
                        activities.roll_activity(sg.id)

                elif will_activity != "free" and activity.id == "free" and not sg.move_steps:
                    # 候选活动有明确目的地；已在途中时继续原路线。
                    if self._rest_at_home(sg, will_activity):
                        # 居家活动直接以本人住所为目标。
                        home = self.shipgirls_db[sg.id]["location"]
                        at_home = (
                            sg.location["region"] == home["region"]
                            and sg.location["node"] == home["node"]
                        )
                        path = map_manager.find_path(
                            sg.location["region"], sg.location["node"], home["region"], home["node"]
                        )
                        # find_path 在当前位置即家时返回空列表，这是合法路径而非失败；
                        # 仅当不在家且路径为空/末步不是住所，或路径门禁被锁住的房主阻塞时取消候选。
                        last_step = path[-1] if path else None
                        blocked = any(
                            self.locked_home_owner(sg, step['region'], step['node'], True) is not None
                            for step in path
                        )
                        if (not at_home and (not path or (
                                last_step['region'], last_step['node']) != (home['region'], home['node']))) or blocked:
                            activities.reset_will_activity(sg.id)
                        else:
                            sg.move_steps = path
                    else:
                        meal_floor = activities.pending_meal_floors.get(sg.id)
                        # 取餐、同层选座及户外活动在同一区域内兼顾距离和拥挤程度。
                        destination_load = (
                            self._destination_load
                            if will_activity in ('queue_for_food', 'sky_watch', 'stargaze', 'nature_watch')
                            or (will_activity == 'eat' and meal_floor is not None)
                            else None
                        )
                        # 按取餐时记录的楼层选座，日程或同行导致的位置变化不影响目标楼层。
                        destination_floor = (
                            ('canteen', meal_floor)
                            if will_activity == 'eat' and meal_floor is not None
                            else None
                        )
                        path = plan_activity_route(
                            sg, ACTIVITY_REGISTRY[will_activity], map_manager,
                            can_enter=lambda r, n, who=sg, nap=will_activity == 'nap': (
                                not self.locked_home_owner(who, r, n, True)
                                and (not nap or self.home_owners.get((r, n), who.id) == who.id)
                            ),
                            destination_load=destination_load,
                            destination_floor=destination_floor,
                            destination_region=(activities.gatherings.destination(sg)
                                                if will_activity == 'gathering' else None),
                        )
                        if path is None:
                            activities.reset_will_activity(sg.id)
                        else:
                            sg.move_steps = path

            # 处理舰娘移动逻辑（统一被动时间消耗）
            self._advance_move_steps(sg, elapsed_minutes)

            # 候选活动只能在合适地点且移动结束后激活。
            will_id = activities.will_activities[sg.id]
            if (
                will_id != "free"
                and will_id not in ("canteen_chat", "tabletop")
                and activities.activities[sg.id].id == "free"
                and not sg.move_steps
                and activities.pending_valid(sg.id)
                and (
                    will_id != 'eat'
                    or sg.id not in activities.pending_meal_floors
                    or (
                        sg.location['region'] == 'canteen'
                        and map_manager.maps['canteen'][sg.location['node']].get('floor')
                        == activities.pending_meal_floors[sg.id]
                    )
                )
                and (
                    is_activity_location(sg, ACTIVITY_REGISTRY[will_id])
                    if not self._rest_at_home(sg, will_id)
                    else sg.location == self.shipgirls_db[sg.id]["location"]
                )
            ):
                activity_msgs.extend(activities.activate_activity(sg.id, defer_tick=True))

        mes_lst = activities.tick_all(player, elapsed_minutes, tabletop_advanced=True)
        activity_msgs.extend([m for m in mes_lst if m])

        # 多人活动在全部位置调度及时间结算后再激活，避免新加入者获得此前的时间效果。
        for sg in self.shipgirls.values():
            if sg.follow_until is not None:
                self._expire_follow(sg, current, activity_msgs)
            if (
                not self.world.is_training()
                and activities.will_activities[sg.id] in ("canteen_chat", "tabletop")
                and activities.activities[sg.id].id == "free"
                and not sg.move_steps
                and activities.pending_valid(sg.id)
                and (
                    activities.will_activities[sg.id] != "tabletop"
                    or is_activity_location(sg, ACTIVITY_REGISTRY["tabletop"])
                )
            ):
                if activities.will_activities[sg.id] == "tabletop":
                    activity_msgs.extend(activities.tabletop_groups.activate(sg.id, excluded=tabletop_processed))
                else:
                    activity_msgs.extend(activities.activate_activity(sg.id))

        # 私聊的等候回复和主动消息在本轮日程、位置及活动更新完毕后处理。
        self.world.juus_manager.private_chats.tick(elapsed_minutes)
        self.world.juus_manager.social.tick(elapsed_minutes)
        return activity_msgs

    @_RosterMethod
    def get_npcs_at(self, region: str, node: str):
        """获取指定位置的NPC列表"""
        return [
            sg
            for sg in self.shipgirls.values()
            if sg.location["region"] == region and sg.location["node"] == node
        ]

    @_RosterMethod
    def get_npc_by_id(self, shipgirl_id: str):
        """根据舰娘ID获取舰娘对象
        shipgirl_id: 舰娘ID
        return: ShipGirl对象
        """
        return self.shipgirls[shipgirl_id]

    @_RosterMethod
    def with_mob(self, region: str, node: str) -> bool:
        """普通互动按开始时旁人判定，其他来源按同室清醒人数判定。"""
        observed = observers_at_start(region, node)
        if observed is not None:
            return observed
        return sum(conscious(npc) for npc in self.get_npcs_at(region, node)) > 1
