from game_engine.activities.outing import Cinema
from game_engine.activities.gathering import meeting_schedule
from game_engine.dialogue import get_scene
from game_engine.events.visits import arrival_scene
from game_engine.managers.MapManager import MapManager
from game_engine.managers.NpcManager import NpcManager
from game_engine.models.activity_progress import summarize_progress
from game_engine.models.player import Player
from game_engine.models.port_journal import PortJournal
from game_engine.models.social_scene import may_interact
from game_engine.models.port_calendar import (
    MONTH_DAYS, WARNINGS, daily_weather, date_summary, festival_schedule, forecast, port_date,
)
from game_engine.utils.text_color import c_chara, c_dialogue, c_loc


class TimeManager:
    # 只拆分港区模拟，玩家指令、资源扣除与结算界面始终执行一次。
    NPC_STEP_MINUTES = 5

    def __init__(self, player: Player, npc_manager: NpcManager, map_manager: MapManager):
        self.day = 1
        self.hour = 7
        self.minute = 0
        self.calendar_notes: dict[int, str] = {}
        self.journal = PortJournal()
        self.player = player
        self.npc_manager = npc_manager
        self.map_manager = map_manager
        # 离线活动报告按实际模拟分段采样，不改变游戏内的随机抽取和时间。
        self.step_observer = None
        self.on_day_change = None

    def get_total_minutes(self) -> int:
        """获取从第1天0点开始的绝对游戏总分钟数"""
        return (self.day - 1) * 1440 + self.hour * 60 + self.minute

    def advance_time(self, minutes: int):
        # 统一推进时钟及指挥官自然饥饿，舰娘调度由调用方处理。
        self.player.hunger_natural_change(minutes)
        self.minute += minutes
        while self.minute >= 60:
            self.minute -= 60
            self.hour += 1
        previous_day = self.day
        while self.hour >= 24:
            # 处理跨天
            self.hour -= 24
            self.day += 1
        if self.day != previous_day and self.on_day_change:
            self.on_day_change(previous_day, self.day)

    def get_period(self):
        # 获取当前时间段
        if 4 <= self.hour < 6:
            return {'key': 'dawn', 'name': '凌晨'}
        elif 6 <= self.hour < 11:
            return {'key': 'morning', 'name': '早晨'}
        elif 11 <= self.hour < 13:
            return {'key': 'noon', 'name': '中午'}
        elif 13 <= self.hour < 18:
            return {'key': 'afternoon', 'name': '下午'}
        elif 18 <= self.hour < 22:
            return {'key': 'evening', 'name': '夜晚'}
        else:
            return {'key': 'night', 'name': '深夜'}

    @property
    def weather(self) -> str:
        return daily_weather(self.day)[self.hour // 6]

    @property
    def season(self) -> str:
        return port_date(self.day).season

    def get_calendar(self, day: int = 0) -> dict:
        """按选中日查看整月，天气预报始终只显示游戏中的今天和明天。"""
        day = day if type(day) is int and day > 0 else self.day
        date = port_date(day)
        first = day - date.date + 1
        dates = [date_summary(d, self.calendar_notes)
                 for d in range(first, first + MONTH_DAYS[date.month - 1])]
        for item in dates:
            item['has_records'] = bool(self.journal.days.get(item['day']))
        wake = self.player.wake_time
        schedule = [f"{wake['hour']:02d}:{wake['minute']:02d} 指挥官起床"]
        # 只展示公开的固定班次，不泄漏角色的私人安排或把临时到场误认为排班。
        for npc in self.npc_manager.get_all_npcs():
            for shift in npc.schedule.get('works') or ():
                start, end = shift['time']['start'], shift['time']['end']
                loc = shift['location']
                name = self.map_manager.get_node_name(loc['region'], loc['node'])
                schedule.append(f'{start[0]:02d}:{start[1]:02d}–{end[0]:02d}:{end[1]:02d} {name} · {npc.name}值班')
        # 电影依据开始日期轮换，翻看未来排片不创建预约或消耗游戏时间。
        film = Cinema('cinema', (day - 1) * 1440)
        schedule.append(f'全天 电影院 · {film.detail()}')
        schedule.extend(meeting_schedule(day, self.map_manager))
        schedule.extend(festival_schedule(day))
        return {
            'today': self.day, 'selected': day, 'dates': dates, 'schedule': sorted(schedule),
            'journal': list(self.journal.days.get(day, ())),
            'forecast': [forecast(self.day), forecast(self.day + 1)],
        }

    def set_calendar_note(self, day: int, text: str) -> bool:
        """写入或清空一天的备忘，拒绝无效输入且不推进游戏时间。"""
        if type(day) is not int or day < 1 or not isinstance(text, str) or len(text) > 80:
            return False
        text = text.strip()
        if text:
            self.calendar_notes[day] = text
        else:
            self.calendar_notes.pop(day, None)
        return True

    def restore_calendar_notes(self, notes) -> None:
        """旧档没有备忘时清空当前数据，逐条跳过损坏的日期或文本。"""
        self.calendar_notes.clear()
        if isinstance(notes, dict):
            for key, text in notes.items():
                if type(key) is int or (isinstance(key, str) and len(key) <= 16 and key.isdecimal()):
                    self.set_calendar_note(int(key), text)

    def get_state(self):
        # 获取当前时间状态
        return {
            'day': self.day,
            'hour': self.hour,
            'minute': self.minute,
            'period': self.get_period(),
            'calendar': {
                **date_summary(self.day, self.calendar_notes),
                'weather': self.weather, 'warning': WARNINGS.get(self.weather, ''),
            },
        }

    def get_sleep_time(self):
        # 获取正常睡觉的时间
        current = self.hour * 60 + self.minute
        target = self.player.wake_time['hour'] * \
            60 + self.player.wake_time['minute']  # 醒来的时间
        if current >= target:
            # 如果当前时间已经超过设定的醒来时间，则推进到第二天
            minutes_to_advance = (24 * 60 - current) + target
        else:
            minutes_to_advance = target - current
        return minutes_to_advance

    def get_exhaustion_time(self):
        # 获取体力耗尽的休息时间
        # 体力耗尽后会一直睡到体力和气力恢复到最大值，假设每小时恢复体力和气力的1/10
        # 恢复速率: max/10 每小时 = max/600 每分钟，所需分钟数 = remaining * 600 / max
        stamina_recovery_time = (
            self.player.base['max_stamina'] - self.player.base['stamina']) * 600 // self.player.base['max_stamina']
        energy_recovery_time = (
            self.player.base['max_energy'] - self.player.base['energy']) * 600 // self.player.base['max_energy']
        return max(stamina_recovery_time, energy_recovery_time)

    def advance_simulation(self, minutes: int) -> list[str]:
        """让全港区按小段演进，长指令也能连续完成赶路、取餐和活动。"""
        events = []
        announced = set()
        remaining = minutes
        while True:
            # 零分钟调度仍用于开局、移动抵达及日程切换。会话冻结期间沿用原有时钟处理。
            step = remaining if self.npc_manager.world.is_training() else min(remaining, self.NPC_STEP_MINUTES)
            if step > 1 and not self.npc_manager.world.is_training():
                # 按普通同行的结束时刻拆段，未满五分钟的尾段交回自由调度。
                now = self.get_total_minutes()
                for sg in self.npc_manager.shipgirls.values():
                    if sg.follow_until is not None and now < sg.follow_until < now + step:
                        step = sg.follow_until - now
            if self.step_observer is not None and step > 0:
                self.step_observer(step)
            self.advance_time(step)
            events.extend(self.npc_manager.update_positions(step, self.map_manager, self.player))
            announced.update(self.npc_manager.follower_meals.announced)
            events.extend(self.npc_manager.world.settle_npc_conditions(step))
            remaining -= step
            if remaining <= 0:
                break
        self.npc_manager.follower_meals.announced.update(announced)
        return summarize_progress(events)

    def advance_time_with_events(self, minutes: int, player_move: bool = False) -> list[str]:
        """推进时间并返回玩家附近舰娘的变动消息
        返回: list[str] 事件消息列表"""
        r, n = self.player.location['region'], self.player.location['node']

        # 推进前：谁在这
        before = {sg.id: sg.name for sg in self.npc_manager.get_npcs_at(r, n)}

        activity_events = self.advance_simulation(minutes)

        # 推进后：谁在这
        after = {sg.id: sg.name for sg in self.npc_manager.get_npcs_at(r, n)}

        # 对比生成消息
        events = []
        for sg_id, name in before.items():
            if sg_id not in after:
                sg = self.npc_manager.get_npc_by_id(sg_id)
                if sg.meal_trip or sg_id in self.npc_manager.follower_meals.announced:
                    continue
                region_str = c_loc(self.map_manager.get_region_name(sg.location["region"]))
                node_str = c_loc(self.map_manager.get_node_name(sg.location["region"], sg.location["node"]))
                events.append(f'{name}前往了{region_str}的{node_str}')
        for sg_id, name in after.items():
            if sg_id not in before:
                if sg_id in self.npc_manager.follower_meals.announced:
                    continue
                events.append(f'{name}走了过来。')

        # 先登记相遇。每次抵达至多接一场专属剧情，放在同室人员与行程消息之后。
        visit = []
        for sg_id, name in after.items():
            sg = self.npc_manager.get_npc_by_id(sg_id)
            if not may_interact(self.npc_manager.world, sg):
                continue
            # 既有存档可能早已登记通讯录。升级后再次真实相遇时点亮图鉴。
            self.npc_manager.world.codex_manager.encounter(sg_id)
            if player_move and not sg.is_following():
                # 未跟随
                events.append(f'在目的地遇到了{c_chara(name, sg.color)}。')

            first = not sg.cflag['have_encountered']
            if first:
                sg.cflag['have_encountered'] = True
                events.append(f'第一次遇到{name}。')
                events.append(f'将{c_chara(name, sg.color)}加入到了通讯录中。')
            replaces_intro = False
            if player_move and not visit:
                visit, replaces_intro = arrival_scene(self.npc_manager.world, sg, first)
            if first and not replaces_intro:
                scene = get_scene(sg, 'first_encounter', self.player.name)
                if scene:
                    for msg in scene:
                        events.append(c_dialogue(msg, sg.color))

        if activity_events:
            events.extend(activity_events)
        if visit:
            events.extend(['', *visit])

        return events

    def to_next_day(self):
        # 推进到正常睡觉的醒来时间
        minutes_to_advance = self.get_sleep_time()
        self.advance_time(minutes_to_advance)
