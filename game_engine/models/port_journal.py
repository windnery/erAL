"""留存活动发生时的日期、地点和参与者快照，不根据读档后的在场名单重建。"""
from bisect import insort_right

from game_engine.commands._commands import REGISTER_CAT, REGISTER_CMD_NAME, REGISTER_NEEDS_TARGET
from game_engine.models.challenges import CHALLENGES


class PortJournal:
    def __init__(self):
        self.days: dict[int, list[str]] = {}
        self.firsts: set[str] = set()

    def record(self, minute: int, key: str, place: str, description: str, *, once=False):
        if once and key in self.firsts:
            return
        day, clock = divmod(minute, 1440)
        first = '初次 · ' if key not in self.firsts else ''
        self.firsts.add(key)
        row = f'{clock // 60:02d}:{clock % 60:02d}　{place}　{first}{description}'
        insort_right(self.days.setdefault(day + 1, []), row, key=lambda line: line[:5])

    def visit(self, world):
        player, tm = world.player, world.time_manager
        region, node = player.location['region'], player.location['node']
        self.record(tm.get_total_minutes(), f'visit:{region}:{node}',
                    world.map_manager.get_current_loc(player), '来访', once=True)

    def before_command(self, world, command, option):
        # 只记录主动参与的日常活动。移动按真实抵达记，读档不会污染另一个存档。
        if REGISTER_CAT.get(command) not in ('日常', '亲昵') or world.is_training():
            return None
        ids = []
        if isinstance(option, dict) and REGISTER_NEEDS_TARGET.get(command):
            ids = [option.get('target_id')]
            if command in ('eat_together', 'tabletop') and isinstance(option.get('guest_ids'), list):
                ids.extend(option['guest_ids'])
        elif isinstance(option, str) and REGISTER_NEEDS_TARGET.get(command):
            ids = [option]
        guests = {}
        for sid in ids:
            npc = world.npc_manager.shipgirls.get(sid) if isinstance(sid, str) else None
            if npc and npc.location == world.player.location:
                guests[sid] = (npc.name, npc.get_talent_value('relationship'), npc.has_talent('lover'))
        return world.time_manager.get_total_minutes(), world.map_manager.get_current_loc(world.player), guests

    def after_command(self, world, command, before):
        if not before:
            return
        minute, place, guests = before
        duration = world.time_manager.get_total_minutes() - minute
        for sid, (name, level, lover) in guests.items():
            npc = world.npc_manager.shipgirls[sid]
            if npc.get_talent_value('relationship') > level or (not lover and npc.has_talent('lover')):
                relation = npc.get_talent_name('relationship') if npc.get_talent_value('relationship') > level else '恋人'
                self.record(minute, f'relation:{sid}:{relation}', place, f'与{name}的关系变为{relation}')
        # 多人活动另按实际参与分钟记录，挑战中止不算首次完成。
        if (duration <= 0 or command in ('tabletop', 'join_gathering')
                or command.removesuffix('_together') in CHALLENGES):
            return
        who = '、'.join(g[0] for g in guests.values())
        desc = (f'与{who} · ' if who else '') + REGISTER_CMD_NAME[command]
        self.record(minute, f'action:{command}', place, f'{desc} · {duration} 分钟')

    def serialize(self):
        return {'days': {str(k): list(v) for k, v in self.days.items()}, 'firsts': sorted(self.firsts)}

    def restore(self, data):
        self.days.clear()
        self.firsts.clear()
        if not isinstance(data, dict):
            return
        if isinstance(data.get('days'), dict):
            for day, rows in data['days'].items():
                if isinstance(day, str) and len(day) <= 12 and day.isdecimal() and int(day) > 0 and isinstance(rows, list):
                    self.days[int(day)] = [line for line in rows if isinstance(line, str)]
        if isinstance(data.get('firsts'), list):
            self.firsts.update(key for key in data['firsts'] if isinstance(key, str))
