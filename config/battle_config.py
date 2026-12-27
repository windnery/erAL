"""舰队演习参数。只作用于演习中的战斗副本，不改变港区的日程或资源。"""

ROWS = {
    '前排': ('驱逐', '轻巡', '重巡', '超巡'),
    '后排': ('战列', '战巡', '重炮', '航战', '航母', '轻航', '维修'),
}
POSITION = {ship_type: row for row, types in ROWS.items() for ship_type in types}
ROW_SIZE = 3
TIME_LIMIT = 120
MAX_RANK = 10
XP_STEP = 3
RANK_BONUS = 2

# 陪练舰仅取离线面板参数。即使本局没有对应舰娘，也不会将其加入港区或图鉴。
DRILL_SHIPS = {
    '前排': (('javelin', '驱逐', 'light'), ('cleveland', '轻巡', 'light'), ('portland', '重巡', 'medium')),
    '后排': (('queen_elizabeth', '战列', 'heavy'), ('enterprise', '航母', 'medium'), ('hood', '战巡', 'medium')),
}
DRILLS = {
    'practice': {'name': '基础演习', 'factor': 0.8, 'level': '固定 1 级，敌方耐久和伤害为 80%'},
    'peer': {'name': '同级对抗', 'factor': 1, 'level': '敌方等级取我方平均等级'},
    'elite': {'name': '强化挑战', 'factor': 1.1, 'level': '敌方高 15 级，最高 125 级，耐久和伤害为 110%'},
}
# 演习采用按主攻类型区分的装甲系数，暂不模拟单件武器的弹道、弹药和齐射次数。
ARMOR_FACTOR = {
    '炮击': {'light': 1.15, 'medium': 1, 'heavy': .85},
    '雷击': {'light': .85, 'medium': 1, 'heavy': 1.2},
    '航空': {'light': 1, 'medium': 1.05, 'heavy': 1},
}
# 首两项随开局解锁。其余项目消耗一点战术点，可在编队时重新分配。
SKILLS = {
    'reload': dict(name='速射指令', effect='全队装填速度', value=60, duration=6, cooldown=16, rank=1),
    'heal': dict(name='全舰抢修', effect='全队恢复最大耐久的', value=20, duration=0, cooldown=22, rank=1),
    'barrage': dict(name='火力全开', effect='全队伤害', value=35, duration=7, cooldown=19, rank=1),
    'screen': dict(name='烟幕掩护', effect='全队受到伤害', value=-40, duration=6, cooldown=18, rank=2),
    'supply': dict(name='紧急补给', effect='全队立即补充装填进度', value=50, duration=0, cooldown=20, rank=3),
    'sight': dict(name='射击校准', effect='全队伤害', value=6, rank=1),
    'armor': dict(name='损管训练', effect='全队最大耐久', value=8, rank=1),
    'drill': dict(name='装填训练', effect='全队装填速度', value=8, rank=2),
    'escort': dict(name='先锋护卫', effect='前排受到伤害', value=-10, rank=2),
    'support': dict(name='主力协同', effect='后排伤害', value=12, rank=3),
    'medic': dict(name='救援专精', effect='全舰抢修恢复量', value=25, rank=3),
    'pursuit': dict(name='乘胜追击', effect='对耐久不足一半的目标伤害', value=18, rank=4),
}
STARTER = ('reload', 'heal')
