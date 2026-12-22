"""在岗工作餐属于工作日程，不占用可加入的自由活动。"""
from data.time.time_data import COMMAND_TIME_DATA
from game_engine.activities.daily import Eat


class WorkMeal(Eat):
    activity_name = '吃工作餐'
    duration_minutes = COMMAND_TIME_DATA['eat']

    def on_end(self, npc):
        self.apply_effect(npc)
        return f'{npc.name}吃完了工作餐。'

    def save(self):
        return {'start': self.start_time, 'remaining': self.duration, 'hunger': self.hunger_state()}

    @classmethod
    def restore(cls, saved, npc, now, entry):
        if not isinstance(saved, dict) or not npc.is_working() or not entry or not entry.meal_on_duty:
            return None
        start, remaining = saved.get('start'), saved.get('remaining')
        if (type(start) is not int or type(remaining) is not int or not 0 < remaining <= cls.duration_minutes
                or now - start != cls.duration_minutes - remaining or npc.location != entry.location):
            return None
        meal = cls('work_meal', start)
        meal.duration = remaining
        meal.restore_hunger_state(saved.get('hunger'), npc)
        return meal


def advance_work_meals(manager, npc, previous, current, minutes):
    """按实际在岗区间推进。一次跨过饭点时只计算本次参与的分钟数。"""
    now = manager.time_manager.get_total_minutes()
    working = current and current.meal_on_duty
    duty = current if working else previous
    if not duty or not duty.meal_on_duty or (not working and not npc.is_working()):
        manager.work_meals.pop(npc.id, None)
        return []
    anchor = now if working else now - minutes
    start_of_day = anchor // 1440 * 1440
    start = start_of_day + duty.start[0] * 60 + duty.start[1]
    if start > anchor:
        start -= 1440
    shift_end = start // 1440 * 1440 + duty.end[0] * 60 + duty.end[1]
    if shift_end <= start:
        shift_end += 1440
    first, last = max(now - minutes, start), min(now, shift_end)
    if not working and now < shift_end:
        # 被临时日程接管，不能继续计算离岗后的用餐时间。
        if current:
            last = min(last, start_of_day + current.start[0] * 60 + current.start[1])
        else:
            last = first
    if not working and last <= first:
        manager.work_meals.pop(npc.id, None)
        return []
    messages = []
    meal = manager.work_meals.get(npc.id)
    if meal and meal.start_time + meal.hunger_elapsed != first:
        manager.work_meals.pop(npc.id, None)
        meal = None

    def advance(meal):
        elapsed = last - meal.start_time - meal.hunger_elapsed
        if elapsed > 0:
            messages.append(meal.tick(npc, elapsed))
        if meal.duration == 0:
            messages.append(meal.on_end(npc))
            manager.meal_history[npc.id] = manager.meal_slot(meal.start_time)
            manager.work_meals.pop(npc.id, None)

    if meal:
        advance(meal)
    # 所有角色已在位置调度前统一增加过饥饿，倒推实际开饭时的值。
    for day in range(first // 1440, last // 1440 + 1):
        for begin, end in manager.MEAL_SLOTS:
            if npc.id in manager.work_meals:
                break
            at = max(first, day * 1440 + begin * 60, now - npc.hungry + 60)
            if at > last or at >= day * 1440 + end * 60 or at + WorkMeal.duration_minutes > shift_end:
                continue
            if manager.meal_history.get(npc.id) == manager.meal_slot(at):
                continue
            meal = WorkMeal('work_meal', at)
            messages.append(meal.on_start(npc))
            meal.hunger_target -= now - at
            manager.work_meals[npc.id] = meal
            advance(meal)
    if not working:
        manager.work_meals.pop(npc.id, None)
    player = manager.npc_manager.world.player
    return [msg for msg in messages if msg] if player.location == duty.location else []
