"""同行舰娘临时离队用餐。沿用原活动进度、取餐楼层、真实移动步骤和门禁。"""
from __future__ import annotations

from random import choices

from config.map_config import CAN_EAT_LOC
from config.time_config import DATING_END_TIME, SECRETARY_FOLLOWING_END_TIME
from game_engine.managers import ACTIVITY_REGISTRY
from game_engine.models.activity_route import is_activity_location, plan_activity_route


class FollowerMeals:
    FOOD = ('queue_for_food', 'eat', 'home_eat')

    def __init__(self, npcs):
        self.npcs = npcs
        self.world = npcs.world
        # 只在当前步去重移动提示。长指令可能同时跨过离队、归队和随行结束。
        self.announced: set[str] = set()

    def _home(self, npc):
        return self.npcs.shipgirls_db[npc.id]['location']

    @staticmethod
    def _at(npc, destination):
        return all(npc.location[k] == destination[k] for k in ('region', 'node'))

    def expiry_during(self, npc, start, end):
        """按仍有效的同行身份取最晚期限。"""
        deadlines = []
        if npc.cflag.get('following'):
            if npc.follow_until is None:
                return None
            deadlines.append(npc.follow_until)
        if npc is self.npcs.secretary_ship and npc.cflag.get('secretary_ship_following'):
            deadlines.append(start // 1440 * 1440 + SECRETARY_FOLLOWING_END_TIME)
        if npc.is_dating() and npc.cflag.get('dating_following'):
            day = npc.cflag.get('dating_day') or start // 1440 + 1
            deadlines.append((day - 1) * 1440 + DATING_END_TIME)
        deadline = max(deadlines, default=start)
        return deadline if start < deadline <= end else None

    def restore(self, npc, phase, schedule):
        """只续接仍有效的同行约定，不把普通用餐或旧档当作离队。"""
        if phase not in ('meal', 'returning'):
            return
        manager = self.world.activity_manager
        tm = self.world.time_manager
        if tm.hour * 60 + tm.minute >= SECRETARY_FOLLOWING_END_TIME or npc is not self.npcs.secretary_ship:
            npc.cflag['secretary_ship_following'] = False
        date_end = ((npc.cflag.get('dating_day') or tm.day) - 1) * 1440 + DATING_END_TIME
        if not npc.is_dating() or tm.get_total_minutes() >= date_end:
            npc.cflag['dating_following'] = False
        if schedule or npc.is_resting() or not npc.has_follow_assignment():
            if phase == 'returning':
                npc.move_steps = []
            return
        active = manager.activities[npc.id].id
        planned = manager.will_activities[npc.id]
        if ((phase == 'meal' and (active in self.FOOD or planned in self.FOOD))
                or (phase == 'returning' and active == planned == 'free')):
            npc.meal_trip = phase
        if phase == 'meal' and active in self.FOOD and not self._at_food_location(npc, active):
            # 地图迁移后当前房间已不适合该活动，保留原有消耗并重新安排进食。
            manager.reset_activity(npc.id)
            manager.add_activity(npc.id, 'home_eat')
            npc.move_steps = []

    def cancel(self, npc, *, interrupt=False):
        """同行结束时不再追赶。固定日程或休养接管时同时撤销取餐和进食。"""
        if not npc.meal_trip:
            return
        if interrupt or npc.meal_trip == 'returning':
            npc.move_steps = []
            manager = self.world.activity_manager
            manager.reset_will_activity(npc.id)
            if interrupt:
                manager.reset_activity(npc.id)
        npc.meal_trip = None

    def _route(self, npc, destination):
        """玩家移动后重算返程；新路线仍经过正在走的路段时保留已走的进度。"""
        if self._at(npc, destination):
            npc.move_steps = []
            return
        steps = npc.move_steps
        if steps and all(steps[-1][k] == destination[k] for k in ('region', 'node')):
            return
        path = self.world.map_manager.find_path(
            npc.location['region'], npc.location['node'], destination['region'], destination['node'])
        if steps and path and all(steps[0][k] == path[0][k] for k in ('region', 'node')):
            path[0]['time'] = min(path[0]['time'], steps[0]['time'])
        npc.move_steps = path

    def _begin(self, npc, messages):
        manager = self.world.activity_manager
        if not (npc.is_following() and npc.is_hungry()) or (
                npc.id in manager.hosted_guests or npc.is_working() or npc.is_resting()
                or npc.is_sleeping() or npc.cflag.get('unconscious')
                or manager.activities[npc.id].id != 'free' or self.world.is_training()):
            return False
        npc.meal_trip = 'meal'
        npc.move_steps = []
        region, node = npc.location['region'], npc.location['node']
        if self._at(npc, self._home(npc)):
            key = 'home_eat'
        elif node in CAN_EAT_LOC.get(region, ()):
            key = 'eat'
        else:
            key = choices(('queue_for_food', 'home_eat'), weights=(2, 1))[0]
            where = '去食堂' if key == 'queue_for_food' else '回家'
            self.announced.add(npc.id)
            messages.append(f'{npc.name}暂时离队，{where}吃饭。')
        manager.add_activity(npc.id, key)
        return True

    def _at_food_location(self, npc, key):
        """读档或抵达后核验真实地点，路线走完不一定已经抵达原来的目的地。"""
        if key == 'home_eat':
            return self._at(npc, self._home(npc))
        if not is_activity_location(npc, ACTIVITY_REGISTRY[key]):
            return False
        if key == 'queue_for_food':
            return npc.location['region'] == 'canteen'
        floor = self.world.activity_manager.pending_meal_floors.get(npc.id)
        return floor is None or (npc.location['region'] == 'canteen'
                                 and self.world.map_manager.maps['canteen'][npc.location['node']].get('floor') == floor)

    def _plan_food(self, npc, key):
        manager = self.world.activity_manager
        if key == 'home_eat':
            self._route(npc, self._home(npc))
            return True
        floor = manager.pending_meal_floors.get(npc.id)
        # 只有在食堂排队取餐时才需要同楼层选座。合法的就地进食无需另行寻路。
        if key == 'eat' and floor is None:
            return self._at_food_location(npc, key)
        path = plan_activity_route(
            npc, ACTIVITY_REGISTRY[key], self.world.map_manager,
            can_enter=lambda r, n: not self.npcs.locked_home_owner(npc, r, n, True),
            destination_load=self.npcs._destination_load,
            destination_floor=('canteen', floor) if floor is not None else None,
            destination_region='canteen',
        )
        if path is None:
            return False
        npc.move_steps = path
        return True

    def advance(self, npc, minutes, *, after=0, deadline=None):
        """在同一段实际时间中依次支付路程、排队和进食时间，不重复推进世界时钟。"""
        manager, player = self.world.activity_manager, self.world.player
        messages = []
        end = self.world.time_manager.get_total_minutes() - after
        if not npc.meal_trip:
            # 整步饥饿已累计，阈值若在同行结束后才达到，则交给之后的自由行动。
            available = npc.hungry - after - npc.HUNGRY_THRESHOLD
            if available < 0 or (deadline is not None and end - available >= deadline):
                return messages
            if not self._begin(npc, messages):
                return messages
            minutes = min(minutes, available)
        while npc.meal_trip:
            if npc.meal_trip == 'returning':
                # 允许吃完已经开始的饭，过了随行截止时间则不再追赶指挥官。
                overtime = max(0, end - deadline) if deadline is not None else 0
                if deadline is not None and minutes <= overtime:
                    break
                nearby = self._at(npc, player.location)
                self._route(npc, player.location)
                self.npcs._advance_move_steps(npc, minutes - overtime, after=after + overtime)
                if self._at(npc, player.location):
                    npc.meal_trip = None
                    if not nearby:
                        self.announced.add(npc.id)
                        messages.append(f'{npc.name}回到了{player.name}身边。')
                break

            activity = manager.activities[npc.id]
            if activity.id == 'free':
                key = manager.will_activities[npc.id]
                if key not in self.FOOD or (not npc.move_steps and not self._plan_food(npc, key)):
                    # 目的地临时不可达时改回本人住所，不能在路上开饭。
                    manager.add_activity(npc.id, 'home_eat')
                    self._route(npc, self._home(npc))
                    key = 'home_eat'
                minutes = self.npcs._advance_move_steps(npc, minutes, after=after)
                if npc.move_steps or manager.will_activities[npc.id] != key:
                    break
                if not self._at_food_location(npc, key):
                    # 旧路线失效时留待下次重新寻路，不在中转房间排队或吃饭。
                    break
                messages.extend(manager.activate_activity(npc.id))
                activity = manager.activities[npc.id]
                activity.start_time = end - minutes
                if key in ('eat', 'home_eat'):
                    # 自然饥饿已经按整步增加，开餐目标只能包含开始前及进食中的部分。
                    activity.hunger_target = max(0, npc.hungry - minutes - after) + activity.total_duration
            if activity.id not in self.FOOD:
                self.cancel(npc)
                break
            if minutes <= 0:
                break
            spent = min(minutes, activity.duration)
            messages.extend(manager._tick_single(player, npc, spent))
            minutes -= spent
            if activity.duration:
                break
            if activity.id != 'queue_for_food':
                npc.meal_trip = 'returning'
        return messages
