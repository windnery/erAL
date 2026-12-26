from __future__ import annotations

from typing import TYPE_CHECKING

from config.cflag_config import NOT_MAPPING
from game_engine.activities.daily import CanteenChat
from game_engine.managers.MapManager import MapManager
from game_engine.models.activity_route import is_activity_location
from game_engine.models.player import Player
from game_engine.models.schedule import first_schedule_offset
from game_engine.models.shipgirl import ShipGirl

if TYPE_CHECKING:
    from game_engine.managers.activity_manager import ActivityManager


class ChatGroups:
    """食堂闲聊群组管理，同一组舰娘共享活动实例和活动剩余时间。"""

    def __init__(self, activity_manager: ActivityManager):
        self.manager = activity_manager

    def _is_eligible(self, sg: ShipGirl) -> bool:
        """判断角色是否处于可以参与闲聊的地点和状态。"""
        return (
            sg.id not in self.manager.scheduled
            and not sg.move_steps
            and not sg.cflag.get("unconscious", False)
            and not any(sg.cflag.get(key, False) for key in NOT_MAPPING["activity"])
            and is_activity_location(sg, CanteenChat)
        )

    def _get_group_instance(self, sg_id: str) -> CanteenChat | None:
        activity = self.manager.activities.get(sg_id)
        return activity if isinstance(activity, CanteenChat) else None

    def active_members(self, group: CanteenChat) -> list[ShipGirl]:
        """过滤已离场、被打断或与当前群组不一致的参与者。"""
        if group.location is None:
            return []
        valid = []
        for sg_id in dict.fromkeys(group.participants):
            sg = self.manager.npc_manager.shipgirls.get(sg_id)
            if (
                sg is not None
                and self.manager.activities.get(sg_id) is group
                and (sg.location["region"], sg.location["node"]) == group.location
                and self._is_eligible(sg)
            ):
                valid.append(sg)
        return valid

    def _find_group_at(self, sg: ShipGirl) -> CanteenChat | None:
        location = (sg.location["region"], sg.location["node"])
        for other in self.manager.npc_manager.get_npcs_at(*location):
            group = self._get_group_instance(other.id)
            if group is not None and group.location == location and len(self.active_members(group)) >= 2:
                return group
        return None

    def _partners(self, sg: ShipGirl) -> list[ShipGirl]:
        """寻找同地点且没有其他活动计划的空闲舰娘。"""
        return [
            other
            for other in self.manager.npc_manager.get_npcs_at(sg.location["region"], sg.location["node"])
            if other.id != sg.id
            and other.id in self.manager.npc_manager.shipgirls
            and not self.manager.npc_manager.world.juus_manager.contact_calls.is_reserved(other.id)
            and self._is_eligible(other)
            and self.manager.will_activities.get(other.id) in ("free", "canteen_chat")
            and self.manager.activities[other.id].id == "free"
        ]

    def can_chat(self, sg: ShipGirl) -> bool:
        """闲聊至少需要本人和另一名实际能够参与的舰娘。"""
        if not self._is_eligible(sg):
            return False
        activity = self.manager.activities.get(sg.id)
        if isinstance(activity, CanteenChat):
            members = self.active_members(activity)
            return len(members) >= 2 and any(member.id == sg.id for member in members)
        if activity is None or activity.id != "free":
            return False
        return bool(self._find_group_at(sg) or self._partners(sg))

    def activate(self, sg_id: str) -> list[str]:
        """优先加入同地点已有聊天组，否则与合格伙伴建立新组。"""
        sg = self.manager.npc_manager.get_npc_by_id(sg_id)
        if self.manager.activities[sg_id].id != "free" or self.manager.will_activities[sg_id] != "canteen_chat":
            return []
        if not self.can_chat(sg):
            self.manager.reset_will_activity(sg_id)
            return []

        group = self._find_group_at(sg)
        if group is not None:
            first_name = self.active_members(group)[0].name
            group.participants.append(sg_id)
            self.manager.activities[sg_id] = group
            self.manager.reset_will_activity(sg_id)
            message = f"{sg.name}加入了{first_name}等人的聊天话题"
        else:
            partners = self._partners(sg)
            # 收集同地点合格且同样打算闲聊的候选者，直接组成多人组
            initial_partners = [
                other for other in partners if self.manager.will_activities[other.id] == "canteen_chat"
            ]
            # 没有同类候选时找一名空闲伙伴，优先选择熟人。
            if not initial_partners and partners:
                social = self.manager.npc_manager.social
                initial_partners = [max(partners, key=lambda other: social.partner_order(sg, other))]
            if not initial_partners:
                self.manager.reset_will_activity(sg_id)
                return []
            group = CanteenChat("canteen_chat", self.manager.time_manager.get_total_minutes())
            group.location = (sg.location["region"], sg.location["node"])
            group.participants = [sg_id] + [partner.id for partner in initial_partners]
            for member_id in group.participants:
                self.manager.activities[member_id] = group
                self.manager.reset_will_activity(member_id)
            message = group.describe([sg.name] + [partner.name for partner in initial_partners])

        player = self.manager.npc_manager.world.player
        return [message] if MapManager.is_same_loc(player, sg) else []

    def _prune(self, group: CanteenChat) -> list[ShipGirl]:
        """剔除已失效成员，不足两人时同步解散整个组。"""
        valid = self.active_members(group)
        if len(valid) < 2:
            valid = []
        group.participants = [sg.id for sg in valid]
        for sg_id, activity in self.manager.activities.items():
            if activity is group and sg_id not in group.participants:
                self.manager._reset_activity(sg_id)
        return valid

    def remove(self, sg_id: str):
        """打断某位舰娘的活动，同时更新她原先参与的聊天组。"""
        group = self._get_group_instance(sg_id)
        self.manager._reset_activity(sg_id)
        if group is not None:
            self._prune(group)

    def describe(self, sg: ShipGirl) -> str:
        """显示真实的有效参与者，离场者不再显示聊天状态。"""
        group = self._get_group_instance(sg.id)
        if group is None:
            return ""
        members = self.active_members(group)
        if len(members) < 2 or not any(member.id == sg.id for member in members):
            return ""
        return group.describe([member.name for member in members])

    def record_time(self, minutes: int):
        """日程接管之前先计算聊天重叠时间，离场后不足两人就停止累计。"""
        if minutes <= 0:
            return
        nm = self.manager.npc_manager
        start = self.manager.time_manager.get_total_minutes() - minutes
        groups = {a for a in self.manager.activities.values() if isinstance(a, CanteenChat)}
        for group in groups:
            limit = min(minutes, group.duration)
            available = {}
            for sg in self.active_members(group):
                offset = first_schedule_offset(sg, nm.shipgirls_db[sg.id]['location'], start, limit)
                available[sg.id] = limit if offset is None else offset
            if len(available) >= 2:
                end = sorted(available.values())[-2]
                nm.social.record('canteen_chat', {sid: min(t, end) for sid, t in available.items()})

    def tick(self, player: Player, minutes: int) -> list[str]:
        """每组只推进一次剩余时间，结束时分别结算有效成员。"""
        messages = []
        groups = dict.fromkeys(
            activity for activity in self.manager.activities.values()
            if isinstance(activity, CanteenChat)
        )
        for group in groups:
            members = self._prune(group)
            if not members:
                continue
            group.tick(members[0], minutes)
            if group.duration != 0:
                continue

            effects = []
            for sg in members:
                effect = group.effect_message(sg)
                if effect:
                    effects.append(f"{sg.name} {effect}")
                self.manager._reset_activity(sg.id)
            group.participants.clear()
            if MapManager.is_same_loc(player, members[0]):
                names = "、".join(sg.name for sg in members)
                message = f"{names}结束了聊天"
                messages.append(f"{message}（{'；'.join(effects)}）" if effects else message)
        return messages

    def restore(self, records: dict):
        """从成员一致的存档记录中恢复群组，旧版单人闲聊自动回到自由活动。"""
        for sg_id, entry in records.items():
            if not isinstance(entry, dict) or entry.get("activity_id") != "canteen_chat":
                continue
            if not isinstance(self.manager.activities.get(sg_id), CanteenChat):
                members = entry.get("chat_members")
                location = entry.get("chat_location")
                duration = entry.get("duration")
                if (
                    not isinstance(members, list)
                    or not all(isinstance(member_id, str) for member_id in members)
                    or sg_id not in members
                    or not isinstance(location, list) or len(location) != 2
                    or not all(isinstance(value, str) for value in location)
                    or type(duration) is not int or duration <= 0
                ):
                    continue
                valid = []
                for member_id in dict.fromkeys(members):
                    member = self.manager.npc_manager.shipgirls.get(member_id)
                    record = records.get(member_id)
                    if (
                        member is not None and isinstance(record, dict)
                        and record.get("activity_id") == "canteen_chat"
                        and record.get("chat_members") == members
                        and record.get("chat_location") == location
                        and record.get("duration") == duration
                        and record.get("start_time") == entry.get("start_time")
                        and self.manager.activities[member_id].id == "free"
                        and (member.location["region"], member.location["node"]) == tuple(location)
                        and self._is_eligible(member)
                    ):
                        valid.append(member_id)
                if len(valid) < 2:
                    continue
                start_time = entry.get("start_time")
                if type(start_time) is not int:
                    start_time = self.manager.time_manager.get_total_minutes()
                group = CanteenChat("canteen_chat", start_time)
                group.participants = valid
                group.location = tuple(location)
                group.duration = duration
                for member_id in valid:
                    self.manager.activities[member_id] = group
                    self.manager.reset_will_activity(member_id)
