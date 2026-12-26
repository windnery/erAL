"""自由活动的天气、季节倾向和外出限制。只在选取与开始时检查。"""
from game_engine.activities.nature import NatureWatch
from game_engine.activities.outing import OUTINGS
from game_engine.models.activity_route import is_activity_location
from game_engine.models.nature import available_species


# 天空能见度影响能否开始活动。其余活动只调整主动选择的概率。
SKY_WEATHER = {
    'sky_watch': ('晴', '多云'),
    'sunbathe': ('晴',),
    'stargaze': ('晴',),
}
LIMITED_OUTINGS = tuple(OUTINGS[key] for key in SKY_WEATHER) + (NatureWatch,)
SEASONAL = {'beachcombing': ('夏', ('晴', '多云')), 'snowman': ('冬', ('雪',))}
OUTDOOR = (*SKY_WEATHER, 'nature_watch', 'fishing', 'sea_watch', 'basketball', 'tennis')
INDOOR = ('read', 'cinema', 'karaoke', 'arcade', 'tabletop')
WEATHER_WEIGHTS = {
    '晴': (1.0, 1.0),
    '多云': (0.90, 1.05),
    '雨': (0.45, 1.25),
    '雷雨': (0.12, 1.50),
    '雪': (0.35, 1.30),
}
SEASON_WEIGHTS = {
    '夏': {'swim': 1.55, 'sunbathe': 1.30, 'sea_watch': 1.25, 'fishing': 1.10},
    '秋': {'nature_watch': 1.40, 'sky_watch': 1.20, 'stargaze': 1.25, 'tennis': 1.15},
    '冬': {'swim': 0.55, 'sunbathe': 0.50, 'sea_watch': 0.55, 'fishing': 0.65,
          'nature_watch': 0.65, 'read': 1.30, 'cinema': 1.20},
}


def outing_restriction(key: str, chara, clock) -> str:
    """玩家、邀请和舰娘候选共用同一套条件。不替代原来的时段与体力要求。"""
    if key in SEASONAL:
        season, allowed = SEASONAL[key]
        if clock.season != season or clock.weather not in allowed:
            return f"{OUTINGS[key].activity_name}仅限{season}季的{'或'.join(allowed)}天"
    allowed = SKY_WEATHER.get(key)
    if allowed and clock.weather not in allowed:
        conditions = '或'.join('晴天' if weather == '晴' else weather for weather in allowed)
        return f'{OUTINGS[key].activity_name}需要{conditions}'
    if key == NatureWatch.key and is_activity_location(chara, NatureWatch):
        spot = chara.location['node']
        if not available_species(spot, clock.hour, clock.season) and available_species(spot, clock.hour):
            return f'{clock.season}季此时在这里没有可观察的物种'
    return ''


def outing_notice(player, clock) -> str:
    """只在对应地点和开放时段解释因天气或季节无法开始的指令。"""
    notes = []
    for cls in LIMITED_OUTINGS:
        if cls.active_at(clock.hour) and is_activity_location(player, cls):
            reason = outing_restriction(cls.key, player, clock)
            if reason:
                notes.append(reason)
    for key, (season, _) in SEASONAL.items():
        cls = OUTINGS[key]
        if clock.season == season and cls.active_at(clock.hour) and is_activity_location(player, cls):
            if reason := outing_restriction(key, player, clock):
                notes.append(reason)
    return '，'.join(notes) + '。' if notes else ''


def adjust_outing_weights(weights: dict[str, float], sg, clock) -> None:
    """在已有偏好、地点、饥饿和冷却等修正后调整相对权重，禁止项保持为零。"""
    outdoor, indoor = WEATHER_WEIGHTS[clock.weather]
    for key in SEASONAL:
        if weights[key] and outing_restriction(key, sg, clock):
            weights[key] = 0
    for key in OUTDOOR:
        if weights[key] > 0:
            weights[key] *= 0 if outing_restriction(key, sg, clock) else outdoor
    for key in INDOOR:
        weights[key] *= indoor
    for key, factor in SEASON_WEIGHTS.get(clock.season, {}).items():
        weights[key] *= factor
