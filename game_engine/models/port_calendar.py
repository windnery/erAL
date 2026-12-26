"""港区日历。日期与天气只由游戏内的绝对天数决定，不消耗角色调度的随机数。"""

from dataclasses import dataclass
from functools import lru_cache
from random import Random


MONTH_DAYS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
FESTIVALS = {
    (1, 1): '元旦', (2, 14): '情人节', (5, 1): '劳动节',
    (7, 7): '七夕祭', (10, 31): '万圣夜', (12, 25): '圣诞节',
}
WARNINGS = {'雷雨': '雷雨，建议安排室内活动', '雪': '降雪，注意保暖'}
WEATHER_TYPES = ('晴', '多云', '雨', '雷雨', '雪')
WEIGHTS = {
    '春': (40, 33, 23, 4, 0),
    '夏': (48, 21, 16, 15, 0),
    '秋': (50, 29, 18, 3, 0),
    '冬': (36, 33, 10, 0, 21),
}


@dataclass(frozen=True)
class PortDate:
    year: int
    month: int
    date: int

    @property
    def season(self) -> str:
        return '冬春夏秋'[self.month // 3 % 4]

    def label(self) -> str:
        return f'{self.year}年{self.month}月{self.date}日'


@lru_cache(maxsize=128)
def port_date(day: int) -> PortDate:
    """第 1 天是第 1 年 3 月 1 日周一；每年按平年计算，保留旧档天数。"""
    years, offset = divmod(day - 1 + 31 + 28, 365)
    for month, length in enumerate(MONTH_DAYS, start=1):
        if offset < length:
            return PortDate(years + 1, month, offset + 1)
        offset -= length
    raise ValueError('无效的游戏日期')


def date_summary(day: int, notes: dict[int, str]) -> dict:
    date = port_date(day)
    return {
        'day': day, 'date': date.label(), 'season': date.season,
        'weekday': '周' + '一二三四五六日'[(day - 1) % 7],
        'festival': FESTIVALS.get((date.month, date.date), ''),
        'note': notes.get(day, ''),
    }


@lru_cache(maxsize=16)
def daily_weather(day: int) -> tuple[str, ...]:
    """每六小时一次转换机会。相邻时段有概率延续，雷雨下一段先转雨或多云。"""
    if day == 1:
        return ('晴',) * 4
    rng = Random(0xE2A1 + day)
    weights = WEIGHTS[port_date(day).season]
    periods = []
    for _ in range(4):
        if periods and periods[-1] == '雷雨':
            state = rng.choice(('雨', '多云'))
        elif periods and rng.random() < 0.45:
            state = periods[-1]
        else:
            state = rng.choices(WEATHER_TYPES, weights=weights)[0]
        periods.append(state)
    return tuple(periods)


def forecast(day: int) -> dict:
    """合并相邻的同天气时段，预报与实际时钟读取同一份天气。"""
    periods = []
    for i, weather in enumerate(daily_weather(day)):
        end = f'{(i + 1) * 6:02d}:00'
        if periods and periods[-1]['weather'] == weather:
            periods[-1]['end'] = end
        else:
            periods.append({
                'start': f'{i * 6:02d}:00', 'end': end, 'weather': weather,
                'warning': WARNINGS.get(weather, ''),
            })
    return {'day': day, 'date': port_date(day).label(), 'periods': periods}
