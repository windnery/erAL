"""宿舍公共活动室的每周聚会。所有参与者按同一半小时场次结束。"""
from contextlib import contextmanager

from game_engine.activities.daily import DailyActivity
from game_engine.data_pipeline.mood.mood_calc import apply_activity_completion_mood
from game_engine.managers import register_activity
from game_engine.models.activity_preferences import get_base_weight
from game_engine.models.schedule import first_schedule_offset


# 游戏第 1 天是周一。主题只按公共房间的实际用途设计。
MEETINGS = {
    'royal_dorm': (0, '皇家午后茶会'),
    'ironblood_dorm': (1, '铁血读书交流会'),
    'eagle_union_dorm': (2, '白鹰俱乐部交流会'),
    'sakura_dorm': (3, '重樱和室雅集'),
    'dragon_empiry_dorm': (4, '东煌品茶会'),
    'northern_parliament_dorm': (5, '北方联合见闻分享会'),
}
ROUND = 30
MAX_GUESTS = 6


def meeting_today(region, day):
    weekday, name = MEETINGS.get(region, (-1, ''))
    return name if (day - 1) % 7 == weekday else ''


def meeting_schedule(day, map_manager):
    for region in MEETINGS:
        if 'common_hall' not in map_manager.maps.get(region, {}):
            continue
        if name := meeting_today(region, day):
            room = map_manager.get_node_name(region, 'common_hall')
            yield f'14:00–16:00 {room} · {name}（每半小时一场，可中途加入）'


@register_activity('gathering')
class Gathering(DailyActivity):
    activity_name = '阵营聚会'
    loc_tags = ['CAN_GATHER_LOC']
    duration_minutes = ROUND

    def __init__(self, id='gathering', start_time=None):
        super().__init__(id, start_time)
        if type(start_time) is int:
            self.duration = ROUND - start_time % ROUND

    @classmethod
    def can_start(cls, sg, hour):
        return 14 <= hour < 16 and sg.hungry < 240 and sg.get_energy() > 0

    @classmethod
    def get_weight(cls, sg, hour=None):
        return get_base_weight(sg.id, 'gathering', 1.4)

    def resource_totals(self, chara):
        return 0, ROUND * 2

    def apply_effect(self, sg):
        apply_activity_completion_mood(sg)

    def get_description(self, sg):
        name = MEETINGS[sg.location['region']][1]
        return f'{sg.name}正在参加{name}，本场还剩{self.duration}分钟。'


class GatheringManager:
    """分段收集每人真实参与时长，统计同场交往和玩家参加的部分。"""

    def __init__(self, manager):
        self.manager = manager
        self.segments = {}
        self.visiting = None

    def participants(self, region):
        room = {'region': region, 'node': 'common_hall'}
        return [sg for sg in self.manager.npc_manager.get_npcs_at(region, 'common_hall')
                if sg.location == room and isinstance(self.manager.activities.get(sg.id), Gathering)
                and not self.manager.activity_blocked(sg) and sg.id not in self.manager.scheduled]

    def destination(self, sg):
        """优先参加本阵营活动。已在其他阵营活动室的熟人也可就地加入。"""
        nm = self.manager.npc_manager
        tm = self.manager.time_manager
        if not Gathering.can_start(sg, tm.hour):
            return None
        home = nm.shipgirls_db[sg.id]['location']['region']
        region = sg.location['region']
        if region != home and sg.location['node'] == 'common_hall' and meeting_today(region, tm.day):
            group = self.participants(region)
            if len(group) < MAX_GUESTS and any(nm.social.affinity(sg.id, g.id) >= 30 for g in group):
                return region
        if ('common_hall' not in tm.map_manager.maps.get(home, {})
                or not meeting_today(home, tm.day) or len(self.participants(home)) >= MAX_GUESTS):
            return None
        return home

    def may_attend(self, sg, *, arriving=False):
        region = self.destination(sg)
        if not region:
            return False
        clock = self.manager.time_manager
        start = clock.get_total_minutes()
        if arriving:
            return (sg.location['region'] == region and sg.location['node'] == 'common_hall'
                    and sg.id not in self.manager.scheduled and not self.manager.activity_blocked(sg)
                    and not sg.move_steps and sg.id not in self.manager.hosted_guests)
        # 留出步行时间；已经在途的角色按原路剩余时间判断，避免闭场后仍继续赶路。
        if sg.move_steps:
            end = sg.move_steps[-1]
            if (end['region'], end['node']) != (region, 'common_hall'):
                return False
            travel = sum(step['time'] for step in sg.move_steps)
        else:
            try:
                travel = clock.map_manager.get_travel_time(
                    sg.location['region'], sg.location['node'], region, 'common_hall')
            except KeyError:
                return False
        if start % 1440 + travel >= 16 * 60:
            return False
        home = self.manager.npc_manager.shipgirls_db[sg.id]['location']
        return first_schedule_offset(sg, home, start, travel + 1) is None

    def player_round(self):
        """必须同室，有真实参与者能留到本场结束才允许玩家加入。"""
        clock = self.manager.time_manager
        player = clock.player
        region = player.location['region']
        if (player.location['node'] != 'common_hall' or not 14 <= clock.hour < 16
                or not meeting_today(region, clock.day)):
            return 0
        now = clock.get_total_minutes()
        remaining = ROUND - now % ROUND
        for sg in self.participants(region):
            home = self.manager.npc_manager.shipgirls_db[sg.id]['location']
            if (self.manager.activities[sg.id].duration == remaining
                    and first_schedule_offset(sg, home, now, remaining) in (None, remaining)):
                return remaining
        return 0

    def valid_snapshot(self, sg, entry, now):
        """在场者只按原场次和地点恢复，不重新套用开场时的体力、饥饿或选伴条件。"""
        region = sg.location['region']
        start = entry.get('start_time')
        return (sg.location['node'] == 'common_hall' and 14 <= now % 1440 // 60 < 16
                and bool(meeting_today(region, now // 1440 + 1))
                and type(start) is int and now // ROUND == start // ROUND and start <= now
                and entry.get('duration') == ROUND - now % ROUND
                and entry.get('total_duration') == ROUND and len(self.participants(region)) < MAX_GUESTS)

    @contextmanager
    def attend(self, region):
        shared, extra = {}, {}
        self.visiting = (region, shared, extra)
        try:
            yield shared, extra
        finally:
            self.visiting = None

    def finish_step(self):
        """一段内所有参与区间都从同一时刻开始，迟到者从抵达后的下一段开始计时。"""
        for region, times in self.segments.items():
            self.manager.npc_manager.social.record('gathering', times)
            if not self.visiting or self.visiting[0] != region:
                continue
            _, shared, extra = self.visiting
            player = self.manager.time_manager.player
            present = {**times, player.id: max(times.values())}
            for sid, minutes in present.items():
                shared[sid] = shared.get(sid, 0) + minutes
                additional = sum(min(minutes, t) for t in present.values()) - 2 * minutes
                extra[sid] = extra.get(sid, 0) + additional
        self.segments.clear()
