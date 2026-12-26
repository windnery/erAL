"""按本局入港名单分配阵营办公室值班，不为代班者添加永久职务。"""

from game_engine.models.schedule import time_check


# 只列已确定且有对应游戏编号的旗舰。其他阵营从实际入港的舰娘中安排代班。
FLAGSHIPS = {'白鹰': 'enterprise'}
DAY_SHIFTS = ((9, 12), (14, 17))
LATE_SHIFT = (20, 21)


def _shifts(ship):
    """保留睡眠、固定活动与已有工作。超市店员仅在没有日班人选时兼任晚班。"""
    occupied = [ship.schedule['sleep']] if ship.schedule.get('sleep') else []
    for key in ('works', 'activities'):
        occupied.extend(row['time'] for row in ship.schedule.get(key) or ())

    def available(start, end):
        for block in occupied:
            begin, finish = block['start'], block['end']
            if begin != finish and (time_check(start, 0, begin, finish)
                                    or time_check(*begin, [start, 0], [end, 0])):
                return False
        return True

    normal = [slot for slot in DAY_SHIFTS if available(*slot)]
    return normal or ([LATE_SHIFT] if available(*LATE_SHIFT) else [])


def arrange_offices(port, dorms):
    """按旗舰、可值日班时长和角色编号确定人选，开局、招募、扩建和读档均可重算。"""
    world = port.world
    candidates = {}
    for ship in world.npc_manager.shipgirls.values():
        works = ship.schedule.get('works') or []
        if any(work.get('office_duty') for work in works):
            ship.schedule['works'] = [work for work in works if not work.get('office_duty')]
        faction = port.faction_of(ship.id)
        region = dorms.get(faction)
        if 'faction_office' not in world.map_manager.maps.get(region, {}):
            continue
        shifts = _shifts(ship)
        if not shifts:
            continue
        acting = ship.id != FLAGSHIPS.get(faction)
        priority = (acting, -sum(end - start for start, end in shifts), ship.id.casefold())
        if region not in candidates or priority < candidates[region][0]:
            candidates[region] = priority, ship, shifts

    duty = {}
    for region, (priority, ship, shifts) in candidates.items():
        for start, end in shifts:
            ship.schedule.setdefault('works', []).append({
                'office_duty': True,
                'desc': '{name}在阵营办公室值班',
                'time': {'start': [start, 0], 'end': [end, 0]},
                'location': {'region': region, 'node': 'faction_office'},
            })
        duty[region] = {
            'name': ship.name, 'acting': priority[0],
            'hours': ' / '.join(f'{start:02d}:00–{end:02d}:00' for start, end in shifts),
        }

    # 招募或扩建时撤销已被接替的在岗状态，后续到岗仍由正常日程调度。
    manager = world.activity_manager
    for uid, entry in list(manager.scheduled.items()):
        if entry.kind != 'work' or entry.location['node'] != 'faction_office':
            continue
        ship = world.npc_manager.shipgirls.get(uid)
        if ship and not any(work.get('office_duty') for work in ship.schedule.get('works') or ()):
            manager.scheduled.pop(uid)
            ship.cflag['working'] = False
    return duty
