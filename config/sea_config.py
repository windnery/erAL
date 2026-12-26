"""海域开拓的本作参数。章节资料与战斗计算分开，便于单独试调收益。"""

DANGER_STEPS = (100, 60, 30, 0)
EXPLORE_MINUTES = 15
MINUTES_PER_WAVE = 10
OCCUPY_MINUTES = 30
BUILD_MINUTES = 120
RESCUE_MINUTES = 60
TANK_HOURS = 24

# 每个海域群一座资源岛。首个开采点不扣资金，避免新档用完资金后无法启动。
# 岛名、每游戏小时产油、建井资金。
OIL_FIELDS = {
    '1-1': ('白沙屿', 6, 0),
    '2-2': ('双灯礁', 8, 200),
    '3-3': ('松风岛', 10, 300),
    '4-4': ('潮汐岩', 12, 400),
    '5-2': ('星砂洲', 14, 500),
    '6-4': ('远望岬', 16, 600),
}

# 普通海域提供设计图。研发原料只在指定章末关按出发日各给一次，不受危险度影响。
MATERIALS = ('steel_basic', 'explosive_basic', 'rubber_natural',
             'steel_fine', 'explosive_b', 'rubber_synthetic')
FLAGSHIP_SUPPLIES = {
    '2-4': (2, 2, 2, 0, 0, 0),
    '3-4': (3, 2, 2, 0, 0, 0),
    '4-4': (0, 0, 0, 2, 2, 2),
    '5-4': (0, 0, 0, 3, 2, 2),
    '6-4': (0, 0, 0, 4, 3, 3),
}
