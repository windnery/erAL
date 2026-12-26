"""舰娘自行打扫房间、浇灌公共花圃及照料公园小鸟。"""
from game_engine.activities.daily import DailyActivity
from game_engine.data_pipeline.mood.mood_calc import apply_activity_completion_mood
from game_engine.managers import register_activity
from game_engine.models.activity_preferences import get_base_weight
from game_engine.models.home_life import BIRD_ACTIONS, BIRDS, GARDEN, ROOMS, place


def occupant(world, key, room):
    """每处只有一个可加入的任务。途中候选在抵达时复查占用。"""
    for sg_id, activity in world.activity_manager.activities.items():
        if activity.id == key and place(world.npc_manager.shipgirls[sg_id].location) == room:
            return sg_id
    return None


class HomeTask(DailyActivity):
    base_weight = 0.0
    action = ''
    stamina_rate = 1

    @classmethod
    def get_weight(cls, sg, hour=None):
        return get_base_weight(sg.id, cls.key, cls.base_weight)

    @classmethod
    def can_start(cls, sg, hour):
        return (7 <= hour < 20 and sg.hungry < 240
                and min(sg.get_energy(), sg.get_stamina()) > 150)

    @classmethod
    def at_site(cls, sg):
        room = place(sg.location)
        if cls.key == 'clean_room':
            return room in ROOMS
        return room == (GARDEN if cls.key == 'garden' else BIRDS)

    @classmethod
    def valid_snapshot(cls, sg, entry):
        """只恢复已抵达地点、时长和动作有效的活动，保留其他日程与移动数据。"""
        remaining, total = entry.get('duration'), entry.get('total_duration')
        if (not cls.at_site(sg) or type(remaining) is not int or not 0 < remaining <= cls.duration_minutes
                or type(total) is not int or total != cls.duration_minutes):
            return False
        if cls.key == 'animal_care':
            action = entry.get('bird_action')
            return isinstance(action, str) and action in BIRD_ACTIONS
        return True

    @classmethod
    def ready(cls, world, sg):
        now = world.time_manager.get_total_minutes()
        room = place(sg.location)
        if not cls.can_start(sg, world.time_manager.hour):
            return False
        if cls.key == 'clean_room':
            if world.home_life.dirt(room, now) < 35:
                return False
        else:
            if world.time_manager.weather in ('雷雨', '雪'):
                return False
            if cls.key == 'garden':
                room = GARDEN
                plant = world.home_life.plant_at(room, now)
                if not plant or plant.mature or plant.wet_until > now or world.time_manager.weather == '雨':
                    return False
            else:
                room = BIRDS
                if not cls.next_action(world):
                    return False
        return room not in world.home_life.busy and not occupant(world, cls.key, room)

    def resource_totals(self, chara):
        return -self.stamina_rate * self.total_duration, -self.total_duration

    def get_description(self, sg):
        return f'{sg.name}正在{self.activity_name}'

    def apply_effect(self, sg):
        apply_activity_completion_mood(sg)

    def complete(self, world, sg):
        """只在正常完成后改变共享环境，自主活动不扣玩家物资。"""
        now = world.time_manager.get_total_minutes()
        if self.id == 'clean_room':
            world.home_life.cleaned[place(sg.location)] = now
        elif self.id == 'garden':
            world.home_life.water(GARDEN, now)
        elif self.action in BIRD_ACTIONS:
            world.home_life.visit_birds(self.action, now, self.total_duration)


@register_activity('clean_room')
class CleanRoom(HomeTask):
    # 只在当前房间有灰尘时抽取，不另行进入他人住所。
    key = 'clean_room'
    action = 'sweep'
    activity_name = '打扫房间'
    duration_minutes = 20
    stamina_rate = 2
    base_weight = 0.7


@register_activity('garden')
class Garden(HomeTask):
    key = 'garden'
    action = 'water'
    loc_tags = ['GARDEN_LOC']
    activity_name = '给公共花圃浇水'
    duration_minutes = 10


@register_activity('animal_care')
class BirdCare(HomeTask):
    key = 'animal_care'
    loc_tags = ['BIRD_LOC']
    activity_name = '照料小鸟'
    duration_minutes = 15

    @classmethod
    def next_action(cls, world):
        day = world.time_manager.get_total_minutes() // 1440
        return next((key for key in BIRD_ACTIONS if world.home_life.bird_visits.get(key) != day), '')

    def get_description(self, sg):
        return f'{sg.name}正在动物角{BIRD_ACTIONS.get(self.action, self.activity_name)}'
