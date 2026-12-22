from game_engine.dialogue import get_scene
from game_engine.managers.MapManager import MapManager
from game_engine.managers.NpcManager import NpcManager
from game_engine.models.activity_progress import summarize_progress
from game_engine.models.player import Player
from game_engine.utils.text_color import c_chara, c_dialogue, c_loc


class TimeManager:
    # 只拆分港区模拟，玩家指令、资源扣除与结算界面始终执行一次。
    NPC_STEP_MINUTES = 5

    def __init__(self, player: Player, npc_manager: NpcManager, map_manager: MapManager):
        self.day = 1
        self.hour = 7
        self.minute = 0
        self.player = player
        self.npc_manager = npc_manager
        self.map_manager = map_manager
        # 离线活动报告按实际模拟分段采样，不改变游戏内的随机抽取和时间。
        self.step_observer = None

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
        while self.hour >= 24:
            # 处理跨天
            self.hour -= 24
            self.day += 1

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

    def get_state(self):
        # 获取当前时间状态
        return {
            'day': self.day,
            'hour': self.hour,
            'minute': self.minute,
            'period': self.get_period()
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

        # encounter 事件
        for sg_id, name in after.items():
            # if sg_id in before:
            #     continue  # 已经在这里的舰娘不触发 encounter
            sg = self.npc_manager.get_npc_by_id(sg_id)
            if player_move and not sg.is_following():
                # 未跟随
                events.append(f'在目的地遇到了{c_chara(name, sg.color)}。')

            if not sg.cflag['have_encountered']:
                # 之前没见过
                sg.cflag['have_encountered'] = True
                events.append(f'第一次遇到{name}。')
                events.append(f'将{c_chara(name, sg.color)}加入到了通讯录中。')
                scene = get_scene(sg, 'first_encounter', self.player.name)
                if scene:
                    for msg in scene:
                        events.append(c_dialogue(msg, sg.color))

        if activity_events:
            events.extend(activity_events)

        return events

    def to_next_day(self):
        # 推进到正常睡觉的醒来时间
        minutes_to_advance = self.get_sleep_time()
        self.advance_time(minutes_to_advance)
