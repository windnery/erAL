"""住所、共享花圃与动物角。成长按游戏时钟推算，查询菜单不改变进度。"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace

from config.map_config import HAVE_BED_LOC, PUBLIC_NAP_LOC
from game_engine.models.port_calendar import daily_weather


LIVING_ROOM = 'home/living_room'
GARDEN = 'park/garden'
BIRDS = 'park/lawn'
ROOMS = {f'{region}/{node}' for locs in (HAVE_BED_LOC, PUBLIC_NAP_LOC)
         for region, nodes in locs.items() for node in nodes} | {'home/kitchen'}
PLOTS = {LIVING_ROOM: '窗台盆栽', GARDEN: '公共花圃'}
# 种苗对应名称、有效生长分钟数、收获道具和基础产量。
CROPS = {'vegetable_seed': ('时蔬', 720, 'vegetable', 3),
         'rose_seedling': ('玫瑰', 1440, 'gift_rose', 1)}
FURNITURE = {'shelf': '书架', 'bedding': '床垫'}
GENRES = {'novel': '冒险小说', 'navigation': '航海知识', 'magazine': '兴趣杂志', 'romance': '恋爱小说'}
BIRD_ACTIONS = {'feed': '喂食', 'tidy': '整理鸟舍', 'play': '陪伴小鸟'}


def place(location):
    return location['region'] + '/' + location['node']


@dataclass
class Plant:
    seed: str
    last: int
    wet_until: int = 0
    growth: int = 0
    fertilized: bool = False

    @property
    def required(self):
        return CROPS[self.seed][1]

    @property
    def mature(self):
        return self.growth >= self.required

    def at(self, now, outdoors):
        """每次浇水保湿12小时。室外按实际天气分段，雨天持续补水，降雪暂停生长。"""
        plant = replace(self)
        while plant.last < now and not plant.mature:
            begin = plant.last
            end = min(now, (begin // 360 + 1) * 360) if outdoors else now
            weather = daily_weather(begin // 1440 + 1)[begin // 360 % 4] if outdoors else None
            if weather in ('雨', '雷雨'):
                plant.wet_until = end + 720
            if weather != '雪':
                minutes = max(0, min(end, plant.wet_until) - begin)
                plant.growth = min(plant.required, plant.growth + minutes)
            plant.last = end
        return plant


class HomeLife:
    """清扫后按经过时间累积灰尘，旧档首次启用从载入时起算。"""

    def __init__(self):
        # 同步指令执行期间，避免另一位舰娘同时占用相同房间或地块。
        self.busy = set()
        self.origin = 0
        self.cleaned = {}
        self.plants = {}
        self.bird_visits = {}
        self.bird_minutes = 0
        self.craft_minutes = 0
        self.furniture = set()
        self.read_minutes = {}

    def dirt(self, room, now):
        if room not in ROOMS:
            return 0
        return min(100, max(0, now - self.cleaned.get(room, self.origin)) // 36)

    def rest_percent(self, location, now):
        room = place(location)
        benefit = 10 if room == 'home/bedroom' and 'bedding' in self.furniture else 0
        return 100 + benefit - (10 if self.dirt(room, now) >= 60 else 0)

    def plant_at(self, plot, now):
        plant = self.plants.get(plot)
        return plant.at(now, plot == GARDEN) if plant else None

    def water(self, plot, now):
        plant = self.plant_at(plot, now)
        if plant and not plant.mature and plant.wet_until <= now:
            plant.wet_until = now + 720
            self.plants[plot] = plant

    def visit_birds(self, action, now, minutes):
        self.bird_visits[action] = now // 1440
        self.bird_minutes += minutes

    @property
    def craft_level(self):
        return min(4, self.craft_minutes // 120)

    def serialize(self):
        return {'origin': self.origin, 'cleaned': dict(self.cleaned),
                'plants': {key: asdict(value) for key, value in self.plants.items()},
                'bird_visits': dict(self.bird_visits), 'bird_minutes': self.bird_minutes,
                'craft_minutes': self.craft_minutes, 'furniture': sorted(self.furniture),
                'read_minutes': dict(self.read_minutes)}

    def deserialize(self, data, now):
        self.__init__()
        data = data if isinstance(data, dict) else {}

        def number(value, default=0, limit=now):
            return value if type(value) is int and 0 <= value <= limit else default

        def entries(key):
            values = data.get(key)
            return values.items() if isinstance(values, dict) else ()

        self.origin = number(data.get('origin'), now)
        self.cleaned = {k: number(v, self.origin) for k, v in entries('cleaned') if k in ROOMS}
        for key, plant in entries('plants'):
            if key not in PLOTS or not isinstance(plant, dict):
                continue
            seed = plant.get('seed')
            if not isinstance(seed, str) or seed not in CROPS:
                continue
            last = number(plant.get('last'), now)
            self.plants[key] = Plant(seed, last, number(plant.get('wet_until'), limit=last + 720),
                                     number(plant.get('growth'), limit=CROPS[seed][1]),
                                     plant.get('fertilized') is True)
        self.bird_visits = {k: v for k, v in entries('bird_visits')
                            if k in BIRD_ACTIONS and number(v, -1, now // 1440) >= 0}
        self.bird_minutes = number(data.get('bird_minutes'), limit=now * 3)
        self.craft_minutes = number(data.get('craft_minutes'))
        self.read_minutes = {k: number(v) for k, v in entries('read_minutes') if k in GENRES}
        if isinstance(data.get('furniture'), list):
            self.furniture = {k for k in FURNITURE if k in data['furniture']}
