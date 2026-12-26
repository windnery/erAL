"""亲自带队护航与港区都市贸易的试价。每个海域的章节号从 1 开始。"""

ESCORTS = {
    'short': dict(name='补给船护航', term='短期', difficulty='基础', minutes=60,
                  base=65, increment=5, diamonds=0),
    'medium': dict(name='商船队护航', term='中期', difficulty='进阶', minutes=120,
                   base=145, increment=10, diamonds=0),
    'long': dict(name='远洋船团护航', term='长期', difficulty='高难', minutes=240,
                 base=300, increment=20, diamonds=1),
}
STAT_LABELS = {'level': '总等级', 'firepower': '总炮击', 'aviation': '总航空'}

# 每单只检查一项。长期单轮换航空与炮击，纯炮舰编队也能取得钻石。
ESCORT_REQUIREMENTS = {
    1: {'short': ('level', 2), 'medium': ('firepower', 160), 'long': ('aviation', 240)},
    2: {'short': ('level', 20), 'medium': ('aviation', 160), 'long': ('firepower', 440)},
    3: {'short': ('level', 45), 'medium': ('firepower', 320), 'long': ('aviation', 390)},
    4: {'short': ('level', 80), 'medium': ('aviation', 290), 'long': ('firepower', 670)},
    5: {'short': ('level', 140), 'medium': ('firepower', 510), 'long': ('aviation', 580)},
    6: {'short': ('level', 200), 'medium': ('aviation', 460), 'long': ('firepower', 900)},
}

# 从最高危险度降至零时，护航资金最多增加 25%，每月贸易收入最多增加 200%。
ESCORT_BONUS_PERCENT = 25
TRADE_BONUS_PERCENT = 200
TRADE_BASE = 20
TRADE_INCREMENT = 4
