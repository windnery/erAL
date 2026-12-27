"""舰娘自主发起的短时活动。指挥官可以在同室时加入剩余时段。"""
from game_engine.activities.daily import DailyActivity
from game_engine.data_pipeline.mood.mood_calc import apply_activity_completion_mood
from game_engine.managers import register_activity
from game_engine.models.activity_preferences import get_base_weight


class Pastime(DailyActivity):
    loc_tags = ['CAN_SIT_LOC']
    weight = 1
    duration_minutes = 20

    @classmethod
    def can_start(cls, sg, hour):
        return (7 <= hour < 22 and sg.hungry < 240
                and min(sg.get_energy(), sg.get_stamina()) > 150)

    @classmethod
    def get_weight(cls, sg, hour=None):
        return get_base_weight(sg.id, cls.key, cls.weight)

    def apply_effect(self, sg):
        apply_activity_completion_mood(sg)

    def resource_totals(self, chara):
        return 0, -self.total_duration


@register_activity('think')
class Think(Pastime):
    key = 'think'
    activity_name = '想事情'
    duration_minutes = 10

    def resource_totals(self, chara):
        return 0, -(self.total_duration // 2)


@register_activity('play')
class Play(Pastime):
    key = 'play'
    activity_name = '玩掌机'


@register_activity('drink')
class Drink(Pastime):
    key = 'drink'
    activity_name = '小酌'
    loc_tags = ['CAN_DRINK_LOC']
    duration_minutes = 30

    @classmethod
    def can_start(cls, sg, hour):
        return (super().can_start(sg, hour) and hour >= 18
                and sg.get_talent_value('wine_tolerance') > -2)

    def resource_totals(self, chara):
        # 一次小酌的气力消耗按酒量分档。不会喝酒时，指挥官可以用茶陪同。
        tolerance = chara.get_talent_value('wine_tolerance')
        return 0, -{-2: 15, -1: 45, 0: 30, 1: 25, 2: 20, 3: 15}.get(tolerance, 30)
