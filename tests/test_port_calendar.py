"""核对日历、天气、公开班次与旧档恢复。"""
import json
import random

from api import Api
from game_engine.commands._context import CommandContext
from game_engine.events._base import BaseEvent, EVENT_REGISTRY
from game_engine.events._enums import EventTrigger
from game_engine.models.port_calendar import daily_weather, port_date


def test_month_boundaries_and_weekdays():
    api = Api()
    month = api.call('time_manager', 'get_calendar')
    assert month['today'] == month['selected'] == 1
    assert len(month['dates']) == 31
    assert month['dates'][0]['weekday'] == '周一'
    assert month['dates'][0]['date'] == '1年3月1日'
    assert any('08:30' in line and '茗的超市' in line for line in month['schedule'])
    assert any('《荒原来信》' in line for line in month['schedule'])
    assert any('《邻座的闹剧》' in line for line in api.call('time_manager', 'get_calendar', 2)['schedule'])
    assert port_date(306).label() == '1年12月31日'
    assert api.call('time_manager', 'get_calendar', 307)['dates'][0]['festival'] == '元旦'
    feb = api.call('time_manager', 'get_calendar', 365)['dates']
    assert len(feb) == 28 and feb[-1]['date'] == '2年2月28日'
    assert [port_date(d).season for d in (1, 93, 185, 276, 366)] == list('春夏秋冬春')
    assert api.call('time_manager', 'get_state')['day'] == 1


def test_forecast_matches_clock_across_midnight_and_does_not_draw_random(world):
    tm = world.time_manager
    state = random.getstate()
    forecast = tm.get_calendar(60)['forecast']
    assert [row['day'] for row in forecast] == [1, 2]
    assert random.getstate() == state
    tm.hour, tm.minute = 23, 59
    tm.advance_time(1)
    for period in forecast[1]['periods']:
        assert tm.weather == period['weather']
        assert tm.get_state()['calendar']['warning'] == period['warning']
        tm.advance_time((int(period['end'][:2]) - tm.hour) * 60)
    assert tm.day == 3
    for day in range(1, 366):
        kinds = daily_weather(day)
        assert len(kinds) == 4
        if '雪' in kinds:
            assert port_date(day).season == '冬'
    bad_day = next(d for d in range(1, 366) if '雷雨' in daily_weather(d))
    tm.day, tm.hour = bad_day, daily_weather(bad_day).index('雷雨') * 6
    assert '雷雨' in tm.get_state()['calendar']['warning']


def test_note_roundtrip_and_restore_without_notes(world, tmp_path):
    tm, saves = world.time_manager, world.save_manager
    saves.sav_dir = tmp_path
    for day, note in ((0, 'a'), (True, 'a'), (1.5, 'a'), (2, 3), (2, '字' * 81)):
        assert not tm.set_calendar_note(day, note)
    assert tm.set_calendar_note(1, '  去钓鱼  ') and tm.set_calendar_note(50, '买茶叶')
    before = tm.get_state()
    saves.save_game(1)
    assert tm.set_calendar_note(1, '  ') and 1 not in tm.calendar_notes
    assert saves.load_game(1) is None
    assert tm.get_state() == before
    assert tm.calendar_notes == {1: '去钓鱼', 50: '买茶叶'}
    old = json.loads(json.dumps(saves.serialize_world()))
    del old['data']['time']['calendar_notes']
    assert saves.deserialize_world(old) is None
    assert not tm.calendar_notes
    tm.restore_calendar_notes({'1': '正常', '2': [], '-1': '坏日期', 'xyz': '坏日期'})
    assert tm.calendar_notes == {1: '正常'}


def test_event_can_require_month_and_day(world, monkeypatch):
    class Holiday(BaseEvent):
        event_id = 'test_holiday'
        calendar_dates = ((1, 1),)

        def can_trigger(self, world, ctx, **kwargs):
            return True

        def execute(self, world, ctx, **kwargs):
            ctx.say('元旦')
            return True

    monkeypatch.setitem(EVENT_REGISTRY, EventTrigger.DAY_START, [Holiday])
    ctx = CommandContext(world)
    trigger = world.event_manager.trigger
    assert not trigger(EventTrigger.DAY_START, ctx)
    world.time_manager.day = 307
    assert trigger(EventTrigger.DAY_START, ctx)
    assert ctx.messages == ['元旦']
