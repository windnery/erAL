"""节日、纪念合影和抵达时的短事件。角色专属内容只使用当前活动事实。"""
from game_engine.events._base import BaseEvent, register_event
from game_engine.events._enums import EventTrigger
from game_engine.models.nature import NATURE, available_species
from game_engine.models.port_calendar import EXHIBITS, FESTIVALS, port_date
from game_engine.models.social_scene import witnesses
from game_engine.utils.text_color import c_resource_delta


def _exhibit(world):
    date = port_date(world.time_manager.day)
    return EXHIBITS[FESTIVALS[date.month, date.date]]


class FestivalStage(BaseEvent):
    trigger = EventTrigger.FESTIVAL
    daily = True
    calendar_dates = tuple(FESTIVALS)
    minutes = 10

    def can_trigger(self, world, ctx, target=None, **kwargs):
        clock = world.time_manager
        return (not world.is_training() and not world.event_manager.pending_choice
                and clock.hour * 60 + clock.minute + self.minutes <= self.time_window[1])

    def execute(self, world, ctx, target=None, **kwargs):
        exhibit, lantern = _exhibit(world)
        if self.requires_today:
            ctx.say(f'在公园凉亭点亮了{lantern}，完成今日庆典。')
        else:
            ctx.say(f'参观了{exhibit}。今天17:00至20:45可去公园凉亭点亮{lantern}。')
        ctx.advance_time(self.minutes)
        ctx.recover(energy=self.minutes)
        ctx.say_block('stamina', f'{world.player.name} {c_resource_delta("气力", self.minutes)}')
        return True


@register_event
class FestivalVisit(FestivalStage):
    event_id = 'festival_visit'
    name = '参观节日展览'
    locations = (('park', 'garden'),)
    time_window = (10 * 60, 17 * 60)


@register_event
class FestivalLights(FestivalStage):
    event_id = 'festival_lights'
    name = '点亮节日花灯'
    locations = (('park', 'pavilion'),)
    time_window = (17 * 60, 21 * 60)
    minutes = 15
    requires_today = ('festival_visit',)


class Photo(BaseEvent):
    """每名对象的每个关系阶段可以纪念一次，跳级不追补，沿用同室邀请约束。"""
    trigger = EventTrigger.PHOTO
    name = '纪念合影'
    locations = (('park', 'pavilion'), ('seaside', 'viewpoint'))
    time_window = (8 * 60, 18 * 60)
    once = True
    minutes = 5

    def can_trigger(self, world, ctx, target=None, **kwargs):
        from game_engine.commands.interact.participation import available_companion
        return (target is not None and target.cflag.get('have_encountered')
                and not world.event_manager.pending_choice
                and world.time_manager.get_total_minutes() % 1440 + self.minutes <= self.time_window[1]
                and min(world.player.get_energy(), target.get_energy()) > self.minutes
                and available_companion(world, target, self.minutes))

    def execute(self, world, ctx, target=None, **kwargs):
        from game_engine.commands._common import favor_trust_proc, new_source, source_proc
        from game_engine.data_pipeline.common_src_modify import command_source
        if witnesses(world, target):
            ctx.say('附近还有其他人，调整取景避开了旁人。')
        else:
            ctx.say('周围没有其他人，两人用倒计时拍照。')
        ctx.say(f"与{target.name}拍下了{target.get_talent_name('relationship')}阶段的纪念合影。")
        with world.activity_manager.host(target.id):
            ctx.advance_time(self.minutes)
        for person in (world.player, target):
            ctx.consume(energy=self.minutes, chara=person)
        raw = new_source({'happiness_source': 35, 'achievement_source': 20})
        source = command_source(raw, target, world.player, self.minutes, social=True)
        ctx.say_source(source, target.name)
        source_proc(source, world.player, target, ctx)
        favor_trust_proc(source, target, ctx)
        return True


@register_event
class FriendlyPhoto(Photo):
    event_id = 'photo_friendly'
    target_when = {'relationship': 1}


@register_event
class FondPhoto(Photo):
    event_id = 'photo_fond'
    target_when = {'relationship': 2}


@register_event
class LovePhoto(Photo):
    event_id = 'photo_love'
    target_when = {'relationship': 3}


@register_event
class OathPhoto(Photo):
    event_id = 'photo_oath'
    target_when = {'relationship': 4}


class Arrival(BaseEvent):
    """只在真正到达终点后出现提示，经过中继节点时不干预原有偶遇选择。"""
    trigger = EventTrigger.MOVE_ENTER
    daily = True

    def can_trigger(self, world, ctx, target=None, **kwargs):
        session = world.movement_manager.session
        return bool(session and not session.remaining_steps and not world.is_training())


@register_event
class NatureTip(Arrival):
    event_id = 'nature_tip'
    name = '公园观察线索'
    locations = (('park', 'lawn'), ('park', 'lakefront'))
    time_window = (7 * 60, 17 * 60)
    min_present = 1
    probability = 0.25

    def can_trigger(self, world, ctx, target=None, **kwargs):
        if not super().can_trigger(world, ctx):
            return False
        clock = world.time_manager
        self.species = available_species(world.player.location['node'], clock.hour, clock.season)
        return bool(self.species)

    def execute(self, world, ctx, target=None, **kwargs):
        names = '、'.join(NATURE[key]['name'] for key in self.species[:2])
        ctx.say(f'听到有人交流观察记录。此时在这里观察自然，有机会发现{names}。')
        return True


@register_event
class LangleyReading(Arrival):
    event_id = 'langley_reading'
    name = '兰利的阅读时间'
    locations = (('library', 'reading_room'),)
    time_window = (7 * 60, 22 * 60)
    present_ids = ('langley',)

    def can_trigger(self, world, ctx, target=None, **kwargs):
        from game_engine.commands.interact.activity_together import can_read
        npc = world.npc_manager.shipgirls.get('langley')
        return (npc is not None and super().can_trigger(world, ctx) and npc.cflag.get('have_encountered')
                and can_read(world, npc))

    def execute(self, world, ctx, target=None, **kwargs):
        if 'langley' not in world.activity_manager.activities:
            return False
        minutes = world.activity_manager.activities['langley'].duration
        ctx.say(f'兰利正在阅览室读书，还剩{minutes}分钟。选中她即可一起阅读。')
        return True
