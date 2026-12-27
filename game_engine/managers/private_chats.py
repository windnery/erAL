"""啾信文字消息、延迟回复和不接管活动调度的主动联络。"""
from __future__ import annotations

from copy import deepcopy
from random import Random
from typing import TYPE_CHECKING

from game_engine.dialogue import get_scene
from game_engine.models.schedule import current_schedule, first_schedule_offset

if TYPE_CHECKING:
    from game_engine.models.shipgirl import ShipGirl
    from world import World


TOPICS = {'greet': '你好，今天过得怎么样？', 'status': '现在在做什么？', 'chat': '有空聊几句吗？'}
TOPIC_LABELS = {'greet': '问候', 'status': '询问近况', 'chat': '闲聊'}
MESSAGE_COOLDOWN = 15
PROACTIVE_INTERVAL = 30
PROACTIVE_DAILY_LIMIT = 3
PROACTIVE_CHANCE = 0.30
INVITABLE_ACTIVITIES = {'read', 'sea_watch', 'arcade', 'workout', 'relax'}


class PrivateChats:
    def __init__(self, world: World):
        self.world = world
        self.threads: dict[str, list[dict]] = {}
        self.pending: dict[str, str] = {}
        self.last_sent: dict[str, int] = {}
        self.last_proactive: dict[str, int] = {}
        self.last_check: int | None = None
        self.next_id = 1
        self.rng = Random()

    def _contact(self, sg_id: str) -> ShipGirl | None:
        sg = self.world.npc_manager.shipgirls.get(sg_id) if isinstance(sg_id, str) else None
        return sg if sg and sg.cflag.get('have_encountered', False) else None

    def _now(self) -> int:
        return self.world.time_manager.get_total_minutes()

    def can_reply(self, sg: ShipGirl) -> bool:
        """仅查询当前状态；消息处理本身不更改日程、路径或活动。"""
        if self.world.is_training() or sg.is_sleeping() or sg.is_working() or sg.is_resting():
            return False
        if sg.cflag.get('unconscious', False) or sg.move_steps:
            return False
        if sg.id in self.world.activity_manager.hosted_guests:
            return False
        tm = self.world.time_manager
        home = self.world.npc_manager.shipgirls_db[sg.id]['location']
        return current_schedule(sg, home, tm.hour, tm.minute, now=tm.get_total_minutes()) is None

    def unread_count(self, sg_id: str | None = None) -> int:
        threads = self.threads.values() if sg_id is None else (self.threads.get(sg_id, []),)
        return sum(message['sender'] == 'npc' and not message['read'] for thread in threads for message in thread)

    def _cooldown(self, sg_id: str) -> int:
        sent = self.last_sent.get(sg_id)
        return max(0, sent + MESSAGE_COOLDOWN - self._now()) if sent is not None else 0

    def _append(self, sg_id: str, sender: str, text: str, invitation: dict | None = None):
        message = {'id': self.next_id, 'time': self._now(), 'sender': sender, 'text': text, 'read': sender == 'player'}
        if invitation is not None:
            message['invitation'] = invitation
        self.threads.setdefault(sg_id, []).append(message)
        self.next_id += 1

    def send_office_guide(self, sg_id: str, text: str):
        self._append(sg_id, 'npc', text)
        self.threads[sg_id][-1]['guide'] = 'office'

    def _is_office_guide(self, sg, message):
        if sg.id != self.world.port_manager.initial_secretary or message['sender'] != 'npc':
            return False
        if message.get('guide') == 'office':
            return True
        # 旧存档没有指引标记，只认初始秘书舰与原稿完全相符的第一条消息。
        if message['id'] != self.threads[sg.id][0]['id']:
            return False
        from game_engine.events.orientation import ORIENTATIONS
        from game_engine.dialogue._resolver import render_line
        template = getattr(ORIENTATIONS.get(f'orientation_{sg.id}'), 'greeting_template', None)
        return bool(template and message['text'] == render_line(template, sg, self.world.player.name))

    def office_route(self):
        world = self.world
        if (world.is_training() or world.sea_manager.underway or world.event_manager.pending_choice
                or world.movement_manager.session):
            return {'disabled': True, 'label': '请先完成当前行动'}
        loc = world.player.location
        minutes = world.map_manager.get_travel_time(
            loc['region'], loc['node'], 'office', 'desk', umbrella=world.item_manager.has_item('umbrella'))
        return {'disabled': minutes == 0, 'label': f'前往办公桌 · 约 {minutes} 分钟' if minutes else '已在办公桌旁'}

    def has_office_guide(self, sg_id, message_id):
        sg = self._contact(sg_id)
        return sg is not None and type(message_id) is int and any(
            m['id'] == message_id and self._is_office_guide(sg, m) for m in self.threads.get(sg_id, ()))

    def _location_text(self, sg: ShipGirl) -> str:
        mm = self.world.map_manager
        region, node = sg.location['region'], sg.location['node']
        return f'{mm.get_region_name(region)}的{mm.get_node_name(region, node)}'

    def _reply(self, sg: ShipGirl, topic: str, invitation: dict | None = None):
        activity = self.world.activity_manager.activities.get(sg.id)
        action = getattr(activity, 'activity_name', '') if activity and activity.id != 'free' else ''
        location = self._location_text(sg)
        status = f'在{location}{action}' if action else f'在{location}这边'
        # 未有专属口上的舰娘使用简短通用文字，情境变量始终来自实际状态。
        fallback = {
            'greet': ['「你好！今天过得还不错，谢谢关心。」', '「还好，指挥官也辛苦了。」'],
            'status': ['「我现在{status}。」', '「我{status}，指挥官有什么事吗？」'],
            'chat': ['「可以呀，正好有空。」', '「嗯，偶尔这样聊聊也挺好的。」'],
            'proactive': ['「指挥官，今天还顺利吗？」', '「指挥官，最近在港区过得怎么样？」'],
            'invite': ['「我现在{status}，有空的话要不要过来一起？」'],
        }
        scene = get_scene(sg, 'juus_chat', self.world.player.name, topic)
        text = '\n'.join(scene) if scene else self.rng.choice(fallback[topic])
        text = text.replace('{status}', status).replace('{location}', location).replace('{activity}', action)
        self._append(sg.id, 'npc', text, invitation)

    def send_message(self, sg_id: str, topic: str) -> dict:
        sg = self._contact(sg_id)
        if sg is None or not isinstance(topic, str) or topic not in TOPICS:
            return {'success': False, 'message': '联系人或消息选项无效。'}
        if sg_id in self.pending or self._cooldown(sg_id):
            return {'success': False, 'message': '已有消息等待回复或尚在发送间隔内。'}
        if self.world.is_training():
            return {'success': False, 'message': '当前会话结束后才能发送消息。'}
        self._append(sg_id, 'player', TOPICS[topic])
        self.last_sent[sg_id] = self._now()
        queued = not self.can_reply(sg)
        if queued:
            self.pending[sg_id] = topic
        else:
            self._reply(sg, topic)
        return {'success': True, 'queued': queued, 'message': '消息已发送。'}

    def _invitation(self, sg: ShipGirl) -> dict | None:
        activity = self.world.activity_manager.activities.get(sg.id)
        if not activity or activity.id not in INVITABLE_ACTIVITIES or not activity.duration:
            return None
        if type(activity.start_time) is not int:
            return None
        record = {'activity_id': activity.id, 'start_time': activity.start_time, 'location': dict(sg.location)}
        return record if self._invitation_valid(sg, record) else None

    def _invitation_valid(self, sg: ShipGirl, record: dict) -> bool:
        activity = self.world.activity_manager.activities.get(sg.id)
        if not activity or not self.can_reply(sg) or sg.has_follow_assignment() or sg.is_dating():
            return False
        if (activity.id != record['activity_id'] or activity.start_time != record['start_time']
                or not activity.duration or sg.location != record['location']):
            return False
        player = self.world.player
        nm, mm = self.world.npc_manager, self.world.map_manager
        home = nm.shipgirls_db[sg.id]['location']
        if first_schedule_offset(sg, home, self._now(), activity.duration) is not None:
            return False
        if player.location == sg.location:
            return True
        path = mm.find_path(player.location['region'], player.location['node'], sg.location['region'], sg.location['node'],
                            umbrella=self.world.item_manager.has_item('umbrella'))
        if not path or any(nm.locked_home_owner(player, step['region'], step['node'], True) for step in path):
            return False
        duration = sum(step['time'] for step in path)
        return duration < activity.duration

    def invitation_available(self, sg_id: str, message_id: int) -> bool:
        sg = self._contact(sg_id)
        if sg is None or type(message_id) is not int:
            return False
        for message in self.threads.get(sg_id, []):
            if message['id'] == message_id and message.get('invitation'):
                return self._invitation_valid(sg, message['invitation'])
        return False

    def get_thread(self, sg_id: str, mark_read: bool = True) -> dict | None:
        sg = self._contact(sg_id)
        if sg is None:
            return None
        thread = self.threads.get(sg_id, [])
        if mark_read:
            for message in thread:
                message['read'] = True
        messages = deepcopy(thread)
        for message in messages:
            if self._is_office_guide(sg, message):
                message['office_route'] = self.office_route()
            if message.get('invitation'):
                message['invitation_available'] = self._invitation_valid(sg, message['invitation'])
        cooldown = self._cooldown(sg_id)
        pending = sg_id in self.pending
        disabled = pending or cooldown > 0 or self.world.is_training()
        return {'messages': messages, 'player_name': self.world.player.name, 'pending': pending,
                'cooldown': cooldown, 'is_current_location': sg.location == self.world.player.location,
                'options': [{'key': key, 'label': label, 'disabled': disabled} for key, label in TOPIC_LABELS.items()]}

    def tick(self, elapsed_minutes: int):
        """正常调度完成后才投递回复；主动消息每个检查周期最多产生一条。"""
        for sg_id, topic in list(self.pending.items()):
            sg = self._contact(sg_id)
            if sg is not None and self.can_reply(sg):
                self._reply(sg, topic)
                del self.pending[sg_id]
        now = self._now()
        day, minute = divmod(now, 1440)
        if elapsed_minutes <= 0 or not 8 * 60 <= minute < 22 * 60:
            return
        if self.last_check is not None and now - self.last_check < PROACTIVE_INTERVAL:
            return
        self.last_check = now
        if sum(value == day for value in self.last_proactive.values()) >= PROACTIVE_DAILY_LIMIT:
            return
        candidates = [sg for sg in self.world.npc_manager.get_all_npcs()
                      if sg.cflag.get('have_encountered', False) and sg.get_talent_value('relationship') >= 1
                      and sg.id not in self.pending and not self._cooldown(sg.id)
                      and self.last_proactive.get(sg.id) != day and self.can_reply(sg)
                      and sg.location != self.world.player.location and not sg.has_follow_assignment() and not sg.is_dating()]
        if not candidates or self.rng.random() >= PROACTIVE_CHANCE:
            return
        sg = self.rng.choice(candidates)
        invitation = self._invitation(sg)
        self._reply(sg, 'invite' if invitation else 'proactive', invitation)
        self.last_proactive[sg.id] = day

    def serialize(self) -> dict:
        return {'threads': deepcopy(self.threads), 'pending': dict(self.pending), 'last_sent': dict(self.last_sent),
                'last_proactive': dict(self.last_proactive), 'last_check': self.last_check, 'next_id': self.next_id}

    def deserialize(self, data: dict | None):
        """兼容旧存档，仅恢复结构有效的消息及等候回复。"""
        self.threads.clear()
        self.pending.clear()
        self.last_sent.clear()
        self.last_proactive.clear()
        self.last_check = None
        self.next_id = 1
        if not isinstance(data, dict):
            return
        now = self._now()
        known = self.world.npc_manager.shipgirls
        threads = data.get('threads')
        if isinstance(threads, dict):
            for sg_id, messages in threads.items():
                if sg_id not in known or not isinstance(messages, list):
                    continue
                valid = []
                for message in messages:
                    if (not isinstance(message, dict) or type(message.get('id')) is not int or message['id'] <= 0
                            or type(message.get('time')) is not int or not 0 <= message['time'] <= now
                            or message.get('sender') not in ('npc', 'player') or not isinstance(message.get('text'), str)):
                        continue
                    restored = {key: message[key] for key in ('id', 'time', 'sender', 'text')}
                    restored['read'] = message.get('read') is True or message['sender'] == 'player'
                    invitation = message.get('invitation')
                    if (isinstance(invitation, dict) and isinstance(invitation.get('activity_id'), str)
                            and invitation['activity_id'] in INVITABLE_ACTIVITIES
                            and type(invitation.get('start_time')) is int and isinstance(invitation.get('location'), dict)
                            and set(invitation['location']) == {'region', 'node'}
                            and all(isinstance(value, str) for value in invitation['location'].values())):
                        restored['invitation'] = deepcopy(invitation)
                    if message.get('guide') == 'office' and message['sender'] == 'npc':
                        restored['guide'] = 'office'
                    valid.append(restored)
                    self.next_id = max(self.next_id, message['id'] + 1)
                self.threads[sg_id] = valid
        pending = data.get('pending')
        if isinstance(pending, dict):
            self.pending.update({sg_id: topic for sg_id, topic in pending.items()
                                 if sg_id in known and isinstance(topic, str) and topic in TOPICS and self.threads.get(sg_id)})
        for key, target, limit in (('last_sent', self.last_sent, now), ('last_proactive', self.last_proactive, now // 1440)):
            records = data.get(key)
            if isinstance(records, dict):
                target.update({sg_id: value for sg_id, value in records.items()
                               if sg_id in known and type(value) is int and 0 <= value <= limit})
        check = data.get('last_check')
        if type(check) is int and 0 <= check <= now:
            self.last_check = check
        next_id = data.get('next_id')
        if type(next_id) is int:
            self.next_id = max(self.next_id, next_id)
