"""角色资料和舰队演习共用只读属性模板，不改变日常数值。"""
import json
from functools import lru_cache

from config.abl_config import ABL_LV, EXP2ABL, EXP2ABL_MAX_LV, PRACTICE_MINUTES_PER_EXP
from config.attr_defs import ATTR_DEFS
from data.data_loader import DATA_DIR


@lru_cache(maxsize=1)
def _templates():
    return json.loads((DATA_DIR / 'research/ship_panels.json').read_text(encoding='utf-8'))


def combat_panel(ship, bonus):
    return panel_rows(ship.id, ship.combat_level, ship.retrofitted, bonus)


def _panel_template(ship_id, retrofitted):
    return _templates().get(ship_id, {}).get('retrofit' if retrofitted else 'full', {})


def sortie_oil(ship_id, retrofitted):
    """按当前舰型的满突破模板取单舰油耗，缺少数据时交给出击入口拦截。"""
    return _panel_template(ship_id, retrofitted).get('oil')


def panel_rows(ship_id, level, retrofitted, bonus):
    """按每千级成长换算直线参考值。保留三位小数，避免逐级取整。"""
    template = _panel_template(ship_id, retrofitted)
    if not template:
        return []
    rows = []
    for name, base in template['base'].items():
        growth = template['growth'][name]
        extra = template.get('extra', {}).get(name, 0)
        gained = ((level - 1) * growth + max(level - 100, 0) * extra) / 1000
        refit = template.get('refit', {}).get(name, 0)
        gear = bonus.get(name, 0)
        rows.append({'name': name, 'base': base, 'per_level': growth / 1000, 'extra': extra / 1000,
                     'gained': gained, 'refit': refit, 'gear': gear,
                     'estimate': round(base + gained + refit + gear, 3)})
    return rows


def daily_skills(ship):
    """供能力与经验页显示练习进度，沿用日终升级的能力名单与门槛。"""
    rows = []
    for exp_key in ATTR_DEFS['exp']:
        if exp_key not in EXP2ABL:
            continue
        skill = exp_key.removesuffix('_exp')
        ability = skill + '_abl'
        level = ship.get_abl(ability)
        row = {'name': ATTR_DEFS['abl'][ability]['name'], 'level': level,
               'exp': ship.exp.get(exp_key, 0), 'max_level': EXP2ABL_MAX_LV,
               'next': ABL_LV.get(level + 1) if level < EXP2ABL_MAX_LV else None}
        if skill in ('singing', 'fishing'):
            row.update(minutes=ship.practice_minutes.get(skill, 0), per_exp=PRACTICE_MINUTES_PER_EXP)
        rows.append(row)
    return rows


def character_summary(world, ship_id):
    """仅打开资料时读取当前穿着与安装情况，不为每次行动中的所有在场角色扩展数据。"""
    ship = world.npc_manager.shipgirls.get(ship_id) if isinstance(ship_id, str) else None
    if not ship:
        return None
    gear = world.research_manager.gear.snapshot(ship_id)
    clothes = world.wardrobe_manager.snapshot(ship_id)
    skins = world.skin_manager.get_owned_skins(ship_id)
    return {
        # 旧字段仅用于能力练习。两类技能是全员共用的设计预览，不写入角色或存档。
        'skills': daily_skills(ship),
        'combat_skills': [
            {'name': '编队协同', 'kind': '被动', 'status': '设计示例',
             'description': '同一编队中有至少 3 名同阵营舰娘时，提升全队造成的伤害。'},
            {'name': '集中火力', 'kind': '主动', 'status': '设计示例',
             'description': '主动发动后，短时间内提升自身造成的伤害。'},
        ],
        'life_skills': [
            {'name': '八面玲珑', 'kind': '', 'status': '待开放',
             'description': '与任何人互动时，好感增长加快。'},
            {'name': '天资聪慧', 'kind': '', 'status': '待开放',
             'description': '训练各项能力时，获得更多经验。'},
        ],
        'equipment': [gear['items'][slot['item']]['name'] for slot in gear['slots'] if slot['item']] if gear else [],
        'slot_count': len(gear['slots']) if gear else 0,
        'clothes': [item['name'] for item in clothes['items'] if item['wearing']],
        'skin': next((s['skin_name'] for s in skins if s['is_wearing']), None),
    }
