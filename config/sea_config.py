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

# 数量顺序与研发配方相同。前三次近岸胜利正好凑齐一次基础研发的材料。
MATERIALS = ('steel_basic', 'explosive_basic', 'rubber_natural',
             'steel_fine', 'explosive_b', 'rubber_synthetic')
CHAPTER_DROPS = {
    1: (4, 3, 3, 0, 0, 0),
    2: (5, 4, 4, 2, 1, 1),
    3: (5, 4, 4, 3, 2, 2),
    4: (6, 5, 5, 4, 3, 3),
    5: (6, 5, 5, 5, 4, 4),
    6: (7, 6, 6, 6, 5, 5),
}
