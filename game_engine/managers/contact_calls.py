"""啾信赴约状态及实际移动时间。"""
from __future__ import annotations

from typing import TYPE_CHECKING

from config.cflag_config import NOT_MAPPING
from game_engine.models.schedule import first_schedule_offset

if TYPE_CHECKING:
    from game_engine.models.shipgirl import ShipGirl
    from world import World


WAIT_MINUTES = 10


class ContactCalls:
    def __init__(self, world: World):
        self.world = world
        self.calls: dict[str, dict] = {}

    def is_reserved(self, sg_id: str) -> bool:
        return sg_id in self.calls

    @staticmethod
    def _eta(sg: ShipGirl) -> int:
        return sum(step['time'] for step in sg.move_steps)

    def _busy_reason(self, sg: ShipGirl) -> str:
        activities = self.world.activity_manager
        nm = self.world.npc_manager
        if self.world.is_training():
            return '当前正在会话中'
        if sg is nm.secretary_ship or sg.has_follow_assignment() or sg.is_dating():
            return '当前已有同行或约会安排'
        if sg.is_sleeping():
            return '正在睡觉'
        if sg.is_working():
            return '正在工作'
        if sg.is_resting():
            return '正在休养'
        if sg.cflag.get('unconscious', False) or any(sg.cflag.get(flag, False) for flag in NOT_MAPPING['activity']):
            return '当前无法赴约'
        if (
            activities.activities[sg.id].id != 'free'
            or activities.will_activities[sg.id] != 'free'
            or sg.id in activities.hosted_guests
        ):
            return '正在活动或已有活动安排'
        return ''

    def _schedule_conflict(self, sg: ShipGirl, start: int, minutes: int) -> bool:
        home = self.world.npc_manager.shipgirls_db[sg.id]['location']
        return first_schedule_offset(sg, home, start, minutes) is not None

    def _path_valid(self, sg: ShipGirl, path: list[dict], destination: dict) -> bool:
        return bool(path) and all(
            not self.world.npc_manager.locked_home_owner(sg, step['region'], step['node'], True)
            for step in path
        ) and all(path[-1][key] == destination[key] for key in ('region', 'node'))

    def _plan(self, sg: ShipGirl, *, port: bool = False) -> tuple[str, list[dict]]:
        # 啾信仅联系已相识的舰娘。港区名单允许初次呼叫，相识仍需实际见面。
        if not port and not sg.cflag.get('have_encountered', False):
            return '尚未相识', []
        if sg.id in self.calls:
            return '已有赴约安排', []
        reason = self._busy_reason(sg)
        if reason:
            return reason, []
        destination = self.world.player.location
        if sg.location == destination:
            return '已在当前地点', []
        path = self.world.map_manager.find_path(
            sg.location['region'], sg.location['node'], destination['region'], destination['node'],
        )
        if not self._path_valid(sg, path, destination):
            return '当前地点无法到达或没有进入权限', []
        minutes = sum(step['time'] for step in path)
        now = self.world.time_manager.get_total_minutes()
        if self._schedule_conflict(sg, now, minutes + WAIT_MINUTES):
            return '已有固定日程，暂时无法赴约', []
        return '', path

    def detail(self, sg: ShipGirl, *, port: bool = False) -> dict:
        record = self.calls.get(sg.id)
        reason, path = self._plan(sg, port=port) if record is None else ('已有赴约安排', [])
        until = record['arrived_until'] if record else 0
        eta = self._eta(sg) if record and not until else sum(step['time'] for step in path)
        return {
            'call_status': 'idle' if record is None else ('arrived' if until else 'travel'),
            'call_available': not reason,
            'call_reason': reason,
            'call_eta': eta,
            'call_remaining': max(0, until - self.world.time_manager.get_total_minutes()),
        }

    def call_contact(self, sg_id: str, *, port: bool = False) -> dict:
        sg = self.world.npc_manager.shipgirls.get(sg_id) if isinstance(sg_id, str) else None
        if sg is None:
            return {'success': False, 'message': '联系人不存在'}
        reason, path = self._plan(sg, port=port)
        if reason:
            return {'success': False, 'message': reason}
        self.calls[sg.id] = {'destination': dict(self.world.player.location), 'arrived_until': 0}
        sg.move_steps = path
        minutes = self._eta(sg)
        return {'success': True, 'message': f'{sg.name}已接受呼叫，预计{minutes}分钟后到达。', 'minutes': minutes}

    def wait_minutes(self, sg: ShipGirl) -> int:
        """按实际剩余路径复核约定，防止已撤销或过时的等候按钮推进时间。"""
        record = self.calls.get(sg.id)
        if not record or record['arrived_until'] or record['destination'] != self.world.player.location:
            return 0
        if self._busy_reason(sg) or not self._path_valid(sg, sg.move_steps, record['destination']):
            return 0
        minutes = self._eta(sg)
        if self._schedule_conflict(sg, self.world.time_manager.get_total_minutes(), minutes + WAIT_MINUTES):
            return 0
        return minutes

    def _cancel(self, sg_id: str):
        record = self.calls.pop(sg_id, None)
        sg = self.world.npc_manager.shipgirls.get(sg_id)
        if record and not record['arrived_until'] and sg and sg.move_steps:
            destination = record['destination']
            if all(sg.move_steps[-1][key] == destination[key] for key in ('region', 'node')):
                sg.move_steps = []

    def cancel_call(self, sg_id: str) -> dict:
        if not isinstance(sg_id, str) or sg_id not in self.calls:
            return {'success': False, 'message': '当前没有赴约安排'}
        self._cancel(sg_id)
        return {'success': True, 'message': '已取消呼叫。'}

    def clear(self):
        for sg_id in list(self.calls):
            self._cancel(sg_id)

    def prepare(self, elapsed_minutes: int) -> list[str]:
        """日程接管前清除无法继续的呼叫，活动和日程保留原有状态。"""
        now = self.world.time_manager.get_total_minutes()
        start = max(0, now - elapsed_minutes)
        messages = []
        for sg_id, record in list(self.calls.items()):
            sg = self.world.npc_manager.shipgirls.get(sg_id)
            destination = record['destination']
            arrived_until = record['arrived_until']
            reason = self._busy_reason(sg) if sg is not None else '联系人不存在'
            if self.world.player.location != destination:
                reason = '你已离开约定地点'
            elif not reason and arrived_until:
                if sg.location != destination or now >= arrived_until:
                    self._cancel(sg_id)
                    continue
            elif not reason and not self._path_valid(sg, sg.move_steps, destination):
                reason = '赴约路线无法继续通行'
            if not reason and self._schedule_conflict(sg, start, elapsed_minutes):
                reason = '固定日程已开始'
            if reason:
                self._cancel(sg_id)
                if sg is not None:
                    messages.append(f'{sg.name}的赴约已取消（{reason}）。')
        return messages

    def advance(self, sg: ShipGirl, elapsed_minutes: int) -> list[str] | None:
        """仅在自由行动阶段推进赴约路径；到达后最多停留10分钟。"""
        record = self.calls.get(sg.id)
        if record is None:
            return None
        if record['arrived_until']:
            return []
        eta = self._eta(sg)
        self.world.npc_manager._advance_move_steps(sg, elapsed_minutes)
        if sg.location == record['destination']:
            now = self.world.time_manager.get_total_minutes()
            arrival = now - elapsed_minutes + min(eta, elapsed_minutes)
            record['arrived_until'] = arrival + WAIT_MINUTES
            if now >= record['arrived_until']:
                self._cancel(sg.id)
            return [f'{sg.name}已到达约定地点。']
        if not sg.move_steps:
            self._cancel(sg.id)
            return [f'{sg.name}的赴约路线无法继续通行。']
        return []

    def serialize(self) -> dict:
        return {
            sg_id: {'destination': dict(record['destination']), 'arrived_until': record['arrived_until']}
            for sg_id, record in self.calls.items()
        }

    def deserialize(self, data: dict | None):
        """只恢复与当前位置、自由活动、存档路径一致的赴约记录。"""
        self.calls.clear()
        if not isinstance(data, dict):
            return
        for sg_id, record in data.items():
            sg = self.world.npc_manager.shipgirls.get(sg_id)
            if sg is None or not isinstance(record, dict):
                continue
            destination, until = record.get('destination'), record.get('arrived_until')
            if (
                not isinstance(destination, dict) or set(destination) != {'region', 'node'}
                or not all(isinstance(value, str) for value in destination.values())
                or type(until) is not int or until < 0
            ):
                continue
            self.calls[sg_id] = {'destination': destination, 'arrived_until': until}
        self.prepare(0)
