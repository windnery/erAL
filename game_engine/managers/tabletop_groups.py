"""桌游组生命周期及各参与者实际分钟数的结算。"""
from __future__ import annotations

import random
from typing import TYPE_CHECKING

from game_engine.activities.entertainment import Tabletop, TABLETOP_MINUTES, TABLETOP_ENERGY_PER_MINUTE
from game_engine.managers.MapManager import MapManager
from game_engine.models.activity_route import is_activity_location
from game_engine.models.schedule import first_schedule_offset

if TYPE_CHECKING:
    from game_engine.managers.activity_manager import ActivityManager
    from game_engine.models.shipgirl import ShipGirl
    from game_engine.models.player import Player


class TabletopGroups:
    """同一局桌游共用时间，成员离场、加入和费用各自结算。"""

    def __init__(self, manager: ActivityManager):
        self.manager = manager

    def _eligible(self, sg: ShipGirl, *, with_player: bool = False) -> bool:
        # 同行者只能受指挥官邀请入座，不能被其他舰娘的自动组局拉走。
        return (
            sg.id not in self.manager.scheduled
            and sg.id not in self.manager.hosted_guests
            and not sg.move_steps
            and not sg.cflag.get('unconscious', False)
            and not sg.meal_trip
            and not sg.is_sleeping() and not sg.is_working() and not sg.is_resting()
            and (with_player or not sg.is_following())
            and sg.get_energy() > 0
            and is_activity_location(sg, Tabletop)
        )

    def _groups(self) -> list[Tabletop]:
        return list(dict.fromkeys(
            activity for activity in self.manager.activities.values()
            if isinstance(activity, Tabletop)
        ))

    def active_members(self, group: Tabletop) -> list[ShipGirl]:
        members = []
        for sg_id in dict.fromkeys(group.participants):
            sg = self.manager.npc_manager.shipgirls.get(sg_id)
            if (
                sg is not None and self.manager.activities.get(sg_id) is group
                and (sg.location['region'], sg.location['node']) == group.location
                and self._eligible(sg, with_player=self._player_at_table(group))
            ):
                members.append(sg)
        return members

    @staticmethod
    def _location(sg) -> tuple[str, str]:
        return sg.location['region'], sg.location['node']

    def _player_at_table(self, group: Tabletop) -> bool:
        """玩家必须已明确参与且仍同室，路过桌游室不计入人数。"""
        return group.player_joined and self._location(self.manager.npc_manager.world.player) == group.location

    def _has_quorum(self, group: Tabletop) -> bool:
        return len(self.active_members(group)) + int(self._player_at_table(group)) >= Tabletop.min_players

    def _add_member(self, group: Tabletop, sg: ShipGirl):
        group.participants.append(sg.id)
        group.member_minutes.setdefault(sg.id, 0)
        self.manager.activities[sg.id] = group
        self.manager.reset_will_activity(sg.id)
        self.manager.last_activities[sg.id] = 'tabletop'

    def _partners(self, sg: ShipGirl, excluded: set[str]) -> list[ShipGirl]:
        return [
            other for other in self.manager.npc_manager.get_npcs_at(*self._location(sg))
            if other.id != sg.id and other.id not in excluded
            and not self.manager.npc_manager.world.juus_manager.contact_calls.is_reserved(other.id)
            and self.manager.activities[other.id].id == 'free'
            and self.manager.will_activities[other.id] in ('free', 'tabletop')
            and self._eligible(other)
            and Tabletop.can_start(other, self.manager.time_manager.hour)
        ]

    def _can_pay(self, sg, minutes: int) -> bool:
        return sg.get_energy() > minutes * TABLETOP_ENERGY_PER_MINUTE

    def _available_minutes(self, sg: ShipGirl, start: int, cap: int, duration: int) -> int:
        home = self.manager.npc_manager.shipgirls_db[sg.id]['location']
        offset = first_schedule_offset(sg, home, start, cap)
        return min(
            sg.get_energy() // TABLETOP_ENERGY_PER_MINUTE,
            duration if offset is None else offset,
        )

    def activate(self, sg_id: str, *, excluded: set[str] | None = None) -> list[str]:
        sg = self.manager.npc_manager.get_npc_by_id(sg_id)
        if (
            self.manager.activities[sg_id].id != 'free'
            or self.manager.will_activities[sg_id] != 'tabletop'
        ):
            return []
        if not self._eligible(sg):
            self.manager.reset_will_activity(sg_id)
            return []
        start = self.manager.time_manager.get_total_minutes()
        location = self._location(sg)
        player = self.manager.npc_manager.world.player
        for group in self._groups():
            members = self.active_members(group)
            if (
                group.location == location and len(members) == len(group.participants)
                and Tabletop.min_players <= len(members) + int(self._player_at_table(group)) < Tabletop.max_players
                and self._can_pay(sg, group.duration)
            ):
                self._add_member(group, sg)
                return [f'{sg.name}加入了{members[0].name}等人的桌游。'] if MapManager.is_same_loc(player, sg) else []
        partners = self._partners(sg, excluded or set())
        if not partners or not Tabletop.can_start(sg, self.manager.time_manager.hour):
            self.manager.reset_will_activity(sg_id)
            return []
        chosen = [p for p in partners if self.manager.will_activities[p.id] == 'tabletop'][:Tabletop.max_players - 1]
        if not chosen:
            chosen = partners[:1]
        group = Tabletop('tabletop', start)
        group.location = location
        for member in [sg, *chosen]:
            self._add_member(group, member)
        message = group.describe([member.name for member in [sg, *chosen]])
        return [message] if MapManager.is_same_loc(player, sg) else []

    def can_invite(self, npc: ShipGirl | None, minutes: int) -> bool:
        """只邀请同室空闲、能参加完剩余时间的舰娘，不能从另一局拉人。"""
        world = self.manager.npc_manager.world
        start = self.manager.time_manager.get_total_minutes()
        return (
            npc is not None and MapManager.is_same_loc(world.player, npc)
            and self._eligible(npc, with_player=True)
            and self.manager.activities[npc.id].id == 'free'
            and self.manager.will_activities[npc.id] in ('free', 'tabletop')
            and self._can_pay(npc, minutes)
            and self._available_minutes(npc, start, minutes, minutes) >= minutes
        )

    def can_player_play(self, npc: ShipGirl | None) -> bool:
        world = self.manager.npc_manager.world
        player = world.player
        if npc is None or world.is_training():
            return False
        activity = self.manager.activities[npc.id]
        if isinstance(activity, Tabletop):
            start = self.manager.time_manager.get_total_minutes()
            members = self.active_members(activity)
            minutes = activity.duration
            return (
                MapManager.is_same_loc(player, npc) and npc in members
                and not activity.player_joined and minutes > 0
                and Tabletop.min_players <= len(members) < Tabletop.max_players
                and len(members) == len(activity.participants)
                and self._can_pay(player, minutes)
                and any(self._available_minutes(sg, start, minutes, minutes) >= minutes for sg in members)
            )
        return self._can_pay(player, TABLETOP_MINUTES) and self.can_invite(npc, TABLETOP_MINUTES)

    def start_or_join_player(self, npc: ShipGirl, guest_ids: list[str]) -> Tabletop | None:
        """确认时整批复核，全部通过才入座，不能只开始有效成员的那一部分。"""
        if not self.can_player_play(npc):
            return None
        activity = self.manager.activities[npc.id]
        joining = isinstance(activity, Tabletop)
        minutes = activity.duration if joining else TABLETOP_MINUTES
        occupied = activity.participants if joining else [npc.id]
        if (
            not isinstance(guest_ids, list)
            or 1 + len(occupied) + len(guest_ids) > Tabletop.max_players
            or not all(isinstance(sid, str) for sid in guest_ids)
            or len(set(guest_ids)) != len(guest_ids)
            or set(guest_ids).intersection(occupied)
        ):
            return None
        guests = [self.manager.npc_manager.shipgirls.get(sid) for sid in guest_ids]
        if not all(self.can_invite(sg, minutes) for sg in guests):
            return None
        if isinstance(activity, Tabletop):
            group = activity
        else:
            group = Tabletop('tabletop', self.manager.time_manager.get_total_minutes())
            group.location = self._location(npc)
            self._add_member(group, npc)
        for sg in guests:
            self._add_member(group, sg)
        group.player_joined = True
        group.player_minutes = 0
        group.shared_minutes = {}
        group.extra_guest_minutes = {}
        return group

    def _drop(self, group: Tabletop, sg_id: str):
        if self.manager.activities.get(sg_id) is group:
            self.manager._reset_activity(sg_id)
        if sg_id in group.participants:
            group.participants.remove(sg_id)

    def _clear(self, group: Tabletop):
        for sg_id in list(group.participants):
            self._drop(group, sg_id)
        group.player_joined = False

    def remove(self, sg_id: str):
        group = self.manager.activities.get(sg_id)
        if not isinstance(group, Tabletop):
            return
        self._drop(group, sg_id)
        if not self._has_quorum(group):
            self._clear(group)

    def leave_player(self, group: Tabletop):
        group.player_joined = False
        if not group.finished and not self._has_quorum(group):
            self._clear(group)

    def describe(self, sg: ShipGirl) -> str:
        group = self.manager.activities.get(sg.id)
        if not isinstance(group, Tabletop):
            return ''
        members = self.active_members(group)
        if sg not in members:
            return ''
        names = [member.name for member in members]
        if self._player_at_table(group):
            names.append(self.manager.npc_manager.world.player.name)
        return group.describe(names)

    def advance(self, player: Player, minutes: int) -> tuple[list[str], set[str]]:
        """先于固定日程接管结算。某成员离场时只支付实际参与分钟。"""
        messages = []
        processed = set()
        now = self.manager.time_manager.get_total_minutes()
        start = now - minutes
        for group in self._groups():
            processed.update(group.participants)
            members = self.active_members(group)
            member_ids = {sg.id for sg in members}
            for sg_id in list(group.participants):
                if sg_id not in member_ids:
                    self._drop(group, sg_id)

            visible = self._location(player) == group.location
            if not visible:
                group.player_joined = False
            # 换房或读档后即使没有流逝时间，也要及时解散人数不足的牌局。
            if len(members) + int(group.player_joined) < Tabletop.min_players:
                if visible and members:
                    messages.append('人数不足，桌游提前结束了。')
                self._clear(group)
                continue
            if minutes <= 0:
                continue
            cap = min(group.duration, minutes)
            availability = {
                sg.id: self._available_minutes(sg, start, cap, group.duration)
                for sg in members
            }
            player_limit = 0
            if group.player_joined:
                energy_remaining = max(0, player.get_energy() - group.player_minutes * TABLETOP_ENERGY_PER_MINUTE)
                player_limit = min(group.duration, energy_remaining // TABLETOP_ENERGY_PER_MINUTE)
            limits = list(availability.values())
            if group.player_joined:
                limits.append(player_limit)
            # 至少两人还能参与的时长决定本轮最多推进多少分钟。
            step = min(cap, sorted(limits, reverse=True)[Tabletop.min_players - 1])
            player_minutes = min(step, player_limit)
            group.record_shared_time(player.id, player_minutes, availability)
            self.manager.npc_manager.social.record('tabletop', {
                sid: min(step, available) for sid, available in availability.items()
            })
            for sg in members:
                actual = min(step, availability[sg.id])
                if not actual:
                    continue
                cost = actual * TABLETOP_ENERGY_PER_MINUTE
                sg.set_energy(sg.get_energy() - cost)
                group.member_minutes[sg.id] += actual
                if visible:
                    messages.append(group.progress_line(sg, {'气力': -cost}))
            group.duration -= step

            if group.duration == 0 and step > 0:
                finishers = [sg for sg in members if availability[sg.id] >= step]
                for sg in finishers:
                    group.apply_effect(sg)
                candidates = [(sg.id, sg.name) for sg in finishers]
                if group.player_joined and player_minutes == step:
                    candidates.append((player.id, player.name))
                group.winner_id, winner_name = random.choice(candidates)
                group.finished = True
                if visible:
                    messages.append(f'桌游结束，{winner_name}赢得了本局。')
                self._clear(group)
                continue

            for sg in members:
                if availability[sg.id] <= step:
                    self._drop(group, sg.id)
            if group.player_joined and player_limit <= step:
                group.player_joined = False
            if len(group.participants) + int(group.player_joined) < Tabletop.min_players:
                if visible and step:
                    messages.append('人数不足，桌游提前结束了。')
                self._clear(group)
        return messages, processed

    def restore(self, records: dict):
        """恢复完整一致的NPC桌游组及每位成员的已结算分钟。"""
        for sg_id, entry in records.items():
            if not isinstance(entry, dict) or entry.get('activity_id') != 'tabletop':
                continue
            if self.manager.activities.get(sg_id) is None or self.manager.activities[sg_id].id != 'free':
                continue
            members = entry.get('tabletop_members')
            location = entry.get('tabletop_location')
            progress = entry.get('tabletop_minutes')
            duration, total = entry.get('duration'), entry.get('total_duration')
            if (
                not isinstance(members, list) or not all(isinstance(mid, str) for mid in members)
                or not Tabletop.min_players <= len(set(members)) == len(members) <= Tabletop.max_players
                or sg_id not in members
                or not isinstance(location, list) or len(location) != 2
                or not all(isinstance(value, str) for value in location)
                or type(duration) is not int or type(total) is not int
                or not 0 < duration <= total == TABLETOP_MINUTES
                or not isinstance(progress, dict) or set(progress) != set(members)
                or not all(type(value) is int and 0 <= value <= total - duration for value in progress.values())
            ):
                continue
            valid = []
            for member_id in members:
                sg = self.manager.npc_manager.shipgirls.get(member_id)
                record = records.get(member_id)
                if (
                    sg is not None and isinstance(record, dict)
                    and all(record.get(key) == entry.get(key) for key in (
                        'activity_id', 'start_time', 'duration', 'total_duration',
                        'tabletop_members', 'tabletop_location', 'tabletop_minutes',
                    ))
                    and self.manager.activities[member_id].id == 'free'
                    and self._location(sg) == tuple(location)
                    and self._eligible(sg)
                ):
                    valid.append(sg)
            if len(valid) != len(members):
                continue
            start = entry.get('start_time')
            group = Tabletop('tabletop', start if type(start) is int else self.manager.time_manager.get_total_minutes())
            group.duration, group.total_duration = duration, total
            group.location = tuple(location)
            for sg in valid:
                self._add_member(group, sg)
                group.member_minutes[sg.id] = progress[sg.id]
