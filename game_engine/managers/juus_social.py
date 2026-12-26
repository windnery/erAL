"""啾信的秘书舰晨报、已相识成员群聊和朋友圈。读写消息不接管角色调度。"""
from copy import deepcopy


LIMITS = {'briefing': 30, 'group': 160, 'moments': 60}
PLAYER = '@player'
SECRETARY = '@briefing'
PUBLIC_ACTIVITIES = {
    'arcade', 'tabletop', 'karaoke', 'cinema', 'fishing', 'sea_watch',
    'nature_watch', 'sky_watch', 'stargaze', 'basketball', 'tennis', 'workout', 'read',
}
PUBLIC_AREAS = {'library', 'sports_area', 'entertainment_center', 'park', 'seaside', 'harbor'}


class JuusSocial:
    def __init__(self, world):
        self.world = world
        self.feeds = {key: [] for key in LIMITS}
        self.next_id = 1
        self.last_check = self.last_share = self.last_query = None

    @property
    def now(self):
        return self.world.time_manager.get_total_minutes()

    def _contacts(self):
        return [sg for sg in self.world.npc_manager.get_all_npcs() if sg.cflag.get('have_encountered')]

    def _online(self):
        chats = self.world.juus_manager.private_chats
        return [sg for sg in self._contacts() if chats.can_reply(sg) and not sg.meal_trip]

    def _name(self, sender):
        if sender == PLAYER:
            return self.world.player.name
        if sender == SECRETARY:
            return '秘书舰晨报'
        return self.world.npc_manager.shipgirls[sender].name

    def _append(self, view, sender, text):
        entry = {'id': self.next_id, 'sender': sender, 'time': self.now, 'text': text,
                 'read': sender == PLAYER, 'likes': [], 'comments': []}
        self.next_id += 1
        self.feeds[view].append(entry)
        self.feeds[view] = self.feeds[view][-LIMITS[view]:]
        return entry

    def morning_report(self):
        """睁眼时汇总真实日历和工作安排。任命秘书舰不会解锁尚未相识的私聊。"""
        tm = self.world.time_manager
        sg = self.world.npc_manager.secretary_ship
        reports = self.feeds['briefing']
        if not sg or (reports and reports[-1]['time'] // 1440 == self.now // 1440):
            return
        info = tm.get_state()['calendar']
        calendar = tm.get_calendar()
        weather = '　'.join(f"{p['start']}–{p['end']} {p['warning'] or p['weather']}"
                           for p in calendar['forecast'][0]['periods'])
        lines = [f"{sg.name}　{info['date']} {info['weekday']} {info['festival']}".strip(),
                 weather, f'今日剩余工作量 {self.world.work_manager.works}', *calendar['schedule']]
        if info['note']:
            lines.append('今日备忘　' + info['note'])
        self._append('briefing', SECRETARY, '\n'.join(lines))

    def _activity(self, sg):
        """只分享当下的公共场所活动，不把住所、在途路线和私人日程发到群内。"""
        activity = self.world.activity_manager.activities.get(sg.id)
        if (not activity or activity.id not in PUBLIC_ACTIVITIES or not activity.duration or activity.duration < 0
                or sg.location['region'] not in PUBLIC_AREAS or sg.is_dating()):
            return ''
        mm = self.world.map_manager
        place = mm.get_node_name(sg.location['region'], sg.location['node'])
        return f'{place} · {activity.activity_name}（剩余 {activity.duration} 分钟）'

    def tick(self, elapsed_minutes):
        """正常调度后最多每 15 分钟检查一次，公开分享至少间隔 3 游戏小时。"""
        now = self.now
        if (elapsed_minutes <= 0 or self.world.is_training() or not 8 <= self.world.time_manager.hour < 22
                or (self.last_check is not None and now - self.last_check < 15)
                or (self.last_share is not None and now - self.last_share < 180)):
            return
        self.last_check = now
        online = self._online()
        candidates = [sg for sg in online if self._activity(sg)]
        if not candidates:
            return
        author = candidates[(now // 180) % len(candidates)]
        status = self._activity(author)
        post = self._append('moments', author.id, status)
        self.last_share = now
        peers = [sg for sg in online if sg is not author]
        if peers:
            peer = peers[(now // 180) % len(peers)]
            self._append('group', author.id, '分享了活动　' + status)
            self._append('group', peer.id, f'回应了{author.name}的活动分享。')
            post['likes'].append(peer.id)

    def unread(self):
        return {key: sum(not msg['read'] for msg in entries) for key, entries in self.feeds.items()}

    def view(self, mode):
        if not isinstance(mode, str) or mode not in self.feeds:
            return None
        entries = self.feeds[mode]
        result = []
        for item in entries:
            item['read'] = True
            row = dict(item, name=self._name(item['sender']), liked=PLAYER in item['likes'])
            row['likes'] = [self._name(sid) for sid in item['likes']]
            row['comments'] = [dict(c, name=self._name(c['sender'])) for c in item['comments']]
            result.append(row)
        remaining = max(0, self.last_query + 15 - self.now) if self.last_query is not None else 0
        return {'items': result, 'unread': self.unread(), 'cooldown': remaining,
                'members': [sg.name for sg in self._contacts()] if mode == 'group' else []}

    def interact(self, mode, action, text='', item_id=None):
        """用户输入仅作为文本，状态询问只由已相识且此刻能回复的成员响应。"""
        if self.world.is_training() or mode not in ('group', 'moments'):
            return False
        if action in ('send', 'comment') and (not isinstance(text, str) or not text.strip() or len(text) > 80):
            return False
        if mode == 'group':
            if not self._contacts():
                return False
            if action == 'send':
                self._append('group', PLAYER, text.strip())
                return True
            if action != 'status' or (self.last_query is not None and self.now - self.last_query < 15):
                return False
            self.last_query = self.now
            self._append('group', PLAYER, '询问了大家的近况。')
            for sg in self._online()[:3]:
                self._append('group', sg.id, self._activity(sg) or '已收到群内问候。')
            return True
        if action == 'send':
            self._append('moments', PLAYER, text.strip())
            return True
        if type(item_id) is not int:
            return False
        post = next((item for item in self.feeds['moments'] if item['id'] == item_id), None)
        if not post:
            return False
        if action == 'like':
            likes = post['likes']
            if PLAYER in likes:
                likes.remove(PLAYER)
            else:
                likes.append(PLAYER)
            return True
        if action == 'comment':
            post['comments'].append({'sender': PLAYER, 'text': text.strip()})
            post['comments'] = post['comments'][-20:]
            return True
        return False

    def serialize(self):
        return {'feeds': deepcopy(self.feeds), 'last_query': self.last_query,
                'last_share': self.last_share, 'last_check': self.last_check}

    def deserialize(self, data):
        """旧档默认为空。逐条恢复有限历史，跳过无效编号、未知成员、未来时间与非法互动。"""
        self.feeds = {key: [] for key in LIMITS}
        self.next_id = 1
        self.last_check = self.last_share = self.last_query = None
        if not isinstance(data, dict) or not isinstance(data.get('feeds'), dict):
            return
        now = self.now
        for key in ('last_check', 'last_share', 'last_query'):
            value = data.get(key)
            if type(value) is int and 0 <= value <= now:
                setattr(self, key, value)
        known = {PLAYER, *(sg.id for sg in self._contacts())}
        seen = set()
        for mode, limit in LIMITS.items():
            entries = data['feeds'].get(mode)
            if not isinstance(entries, list):
                continue
            for row in entries[-limit:]:
                if not isinstance(row, dict):
                    continue
                sid, text, minute, mid = (row.get(k) for k in ('sender', 'text', 'time', 'id'))
                if (not isinstance(sid, str) or (sid != SECRETARY if mode == 'briefing' else sid not in known)
                        or type(mid) is not int or mid < 1 or mid in seen
                        or type(minute) is not int or not 0 <= minute <= now
                        or not isinstance(text, str) or not text.strip() or len(text) > 4096):
                    continue
                seen.add(mid)
                self.next_id = max(self.next_id, mid + 1)
                entry = {'id': mid, 'time': minute, 'sender': sid, 'text': text,
                         'read': row.get('read') is True or sid == PLAYER, 'likes': [], 'comments': []}
                if mode == 'moments':
                    likes, comments = row.get('likes'), row.get('comments')
                    if isinstance(likes, list):
                        entry['likes'] = list(dict.fromkeys(x for x in likes if isinstance(x, str) and x in known))
                    if isinstance(comments, list):
                        entry['comments'] = [{'sender': c['sender'], 'text': c['text']} for c in comments[-20:]
                                             if isinstance(c, dict) and isinstance(c.get('sender'), str)
                                             and c['sender'] in known and isinstance(c.get('text'), str)
                                             and 0 < len(c['text']) <= 80]
                self.feeds[mode].append(entry)
