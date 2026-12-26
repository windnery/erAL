"""同室的熟人可临时提出陪伴请求。每天至多完成一次，不涉及资金和工作。"""
from game_engine.commands._commands import REGISTER_CMD_NAME, register_cmd
from game_engine.commands.interact.participation import can_invite
from game_engine.managers import ACTIVITY_REGISTRY

ACTIVITIES = ('arcade', 'karaoke', 'instrument')


def _offers(world):
    tm, player = world.time_manager, world.player
    manager = world.npc_manager
    if not 8 <= tm.hour < 21 or world.is_training():
        return
    region, node = player.location['region'], player.location['node']
    if node not in ('common_hall', 'arcade', 'pavilion', 'karaoke'):
        return
    for npc in manager.get_npcs_at(region, node):
        if not npc.cflag.get('have_encountered') or npc.id in world.activity_manager.scheduled:
            continue
        for key in ACTIVITIES:
            if not can_invite(world, npc, key):
                continue
            minutes = ACTIVITY_REGISTRY[key].duration_minutes
            if tm.get_total_minutes() % 1440 + minutes <= 21 * 60:
                yield {'day': tm.day, 'id': npc.id, 'region': region, 'node': node,
                       'activity': key, 'minutes': minutes}


class Errands:
    def __init__(self):
        self.active = None
        self.completed = 0

    def current(self, day):
        return self.active if self.active and self.active['day'] == day else None

    def options(self, world):
        tm = world.time_manager
        active = self.current(tm.day)
        options = []
        if active and tm.hour < 21:
            options.append({'name': '放弃 · ' + _label(world, active), 'key': 'drop',
                            'value': {'drop': active.copy()}})
        elif self.completed != tm.day:
            for offer in _offers(world):
                options.append({'key': offer['id'] + '/' + offer['activity'], 'name': '接受 · ' + _label(world, offer),
                                'value': offer})
        if options:
            options.append({'name': '返回', 'key': 'return'})
        return options

    def settle(self, world, command, option, before, start_location):
        tm = world.time_manager
        active = self.current(tm.day)
        if not active or self.completed == tm.day or option != active['id']:
            return []
        if (command != active['activity'] + '_together'
                or tm.get_total_minutes() % 1440 > 21 * 60
                or start_location != (active['region'], active['node'])
                or tm.get_total_minutes() - before != active['minutes']):
            return []
        # 只接收共同指令通过在场、日程校验且确实完成全部时长的结果。
        npc = world.npc_manager.shipgirls[option]
        npc.trust += 1
        self.active, self.completed = None, tm.day
        message = f'完成求助 · {npc.name}，信赖+1'
        tm.journal.record(tm.get_total_minutes(), 'errand', world.map_manager.get_current_loc(world.player), message)
        return [message]

    def dump(self):
        return {'active': self.active.copy() if self.active else None, 'completed': self.completed}

    def load(self, data, world):
        self.active, self.completed = None, 0
        if not isinstance(data, dict):
            return
        if type(data.get('completed')) is int and 0 <= data['completed'] <= world.time_manager.day:
            self.completed = data['completed']
        item = data.get('active')
        if not isinstance(item, dict) or self.completed == world.time_manager.day:
            return
        if (item.get('day') == world.time_manager.day and item.get('activity') in ACTIVITIES
                and isinstance(item.get('id'), str) and item['id'] in world.npc_manager.shipgirls
                and isinstance(item.get('region'), str) and isinstance(item.get('node'), str)
                and item['node'] in world.map_manager.maps.get(item['region'], {})
                and item.get('minutes') == ACTIVITY_REGISTRY[item['activity']].duration_minutes):
            self.active = item.copy()


def _label(world, item):
    place = world.map_manager.get_node_name(item['region'], item['node'])
    name = world.npc_manager.shipgirls[item['id']].name
    return f"陪{name}在{place}{REGISTER_CMD_NAME[item['activity']]}{item['minutes']}分钟 · 今天21时前完成 · 信赖+1"


def can_open(world):
    if world.is_training():
        return False
    return bool(world.errands.options(world))


@register_cmd('errands', '今日求助', '日常', can=can_open, needs_target=False)
def errands(world, option):
    board = world.errands
    if not isinstance(option, dict) or not any(row.get('value') == option for row in board.options(world)):
        return []
    if 'drop' in option:
        board.active = None
        return ['已放弃求助，无影响。']
    board.active = option.copy()
    return ['已接受 · ' + _label(world, option), '选中对方，执行对应的共同活动。离开或等待不会扣除信赖。']
