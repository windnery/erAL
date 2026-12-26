"""护航合同和单海域月贸易试算。只读取编队，不扣油、不推进时间、不发奖。"""

from config.sea_contracts import (
    ESCORT_BONUS_PERCENT, ESCORT_REQUIREMENTS, ESCORTS, STAT_LABELS,
    TRADE_BASE, TRADE_BONUS_PERCENT, TRADE_INCREMENT,
)


def fleet_totals(world, ids):
    """使用战斗面板中的当前舰型、等级与已穿戴舰装。编队排数和油耗由出击入口复核。"""
    empty = dict.fromkeys(STAT_LABELS, 0)
    if (not isinstance(ids, (list, tuple)) or any(not isinstance(k, str) for k in ids)
            or len(set(ids)) != len(ids)):
        return empty
    totals = empty.copy()
    for key in ids:
        attributes = world.research_manager.gear.battle_panel(key)
        if not attributes:
            return empty
        stats = {row['name']: row['estimate'] for row in attributes}
        totals['level'] += world.npc_manager.shipgirls[key].combat_level
        totals['firepower'] += stats['炮击']
        totals['aviation'] += stats['航空']
    # 单舰面板精确到千分位。合计后消除浮点尾差，确保显示达标时也能接单。
    return {key: round(value, 3) for key, value in totals.items()}


def _available(tier, danger, max_danger, opened):
    """未通关、没有危险度记录或无效海域都不能产生收益。"""
    return (opened is True and type(tier) is int and tier in ESCORT_REQUIREMENTS
            and type(danger) is int and type(max_danger) is int
            and max_danger > 0 and 0 <= danger <= max_danger)


def _income(base, bonus_percent, danger, max_danger):
    # 危险度越低，能安全运抵的货物越多。按单笔资金向下取整，钻石不参加加成。
    return base + base * bonus_percent * (max_danger - danger) // (100 * max_danger)


def escort_contracts(tier, danger, max_danger, totals, *, opened=True):
    """返回可预览的三档合同。ok 仅表示这一单的属性达标，次数由管理器统一限制。"""
    if not _available(tier, danger, max_danger, opened):
        return []
    result = []
    for key, spec in ESCORTS.items():
        stat, required = ESCORT_REQUIREMENTS[tier][key]
        current = totals.get(stat, 0)
        base = spec['base'] + (tier - 1) * spec['increment']
        result.append({
            'id': key, 'name': spec['name'], 'term': spec['term'], 'difficulty': spec['difficulty'],
            'minutes': spec['minutes'], 'stat': stat, 'label': STAT_LABELS[stat],
            'required': required, 'current': current, 'gap': max(0, round(required - current, 3)),
            'ok': current >= required,
            'money': _income(base, ESCORT_BONUS_PERCENT, danger, max_danger),
            'diamonds': spec['diamonds'],
        })
    return result


def trade_income(tier, danger, max_danger, *, opened=True):
    """计算这个海域在本月为港区都市贡献的资金。"""
    if not _available(tier, danger, max_danger, opened):
        return 0
    base = TRADE_BASE + (tier - 1) * TRADE_INCREMENT
    return _income(base, TRADE_BONUS_PERCENT, danger, max_danger)
