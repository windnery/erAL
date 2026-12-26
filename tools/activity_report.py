"""在隔离的新开局中复现日程、候选权重、活动和人流，不接触正式存档。

例如 python tools/activity_report.py --days 7 --seed 42 --npc 明石 --roundtrip
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import game_engine.commands  # noqa: F401  加载新开局所需的指令注册表
from game_engine.managers import ACTIVITY_REGISTRY
from game_engine.managers.NpcManager import NpcManager
from game_engine.models.activity_route import is_activity_location
from game_engine.models.schedule import current_schedule
from world import World


def _clock(world):
    tm = world.time_manager
    return f'第{tm.day}天 {tm.hour:02}:{tm.minute:02}'


def _label(key):
    fixed = {'working': '工作', 'sleeping': '睡眠', 'scheduled': '固定活动', 'free': '空闲',
             'moving': '移动', 'pending': '准备活动', 'resting': '休养', 'home_eat': '居家用餐',
             'following': '同行', 'returning': '归队'}
    if key in fixed:
        return fixed[key]
    return getattr(ACTIVITY_REGISTRY.get(key), 'activity_name', '') or key


def _state(world, npc):
    manager = world.activity_manager
    entry = manager.scheduled.get(npc.id)
    if entry:
        return {'sleep': 'sleeping', 'work': 'working'}.get(entry.kind, 'scheduled')
    if npc.is_resting():
        return 'resting'
    activity = manager.activities[npc.id]
    if activity.id != 'free':
        return activity.id
    if npc.meal_trip == 'returning':
        return 'returning'
    if npc.is_following():
        return 'following'
    if npc.move_steps:
        return 'moving'
    return 'pending' if manager.will_activities[npc.id] != 'free' else 'free'


class Recorder:
    """记录真实抽取和定时采样。所有概率均以发生抽取为前提。"""

    def __init__(self, world, focus):
        self.world = world
        self.focus = focus
        self.rolls = Counter()
        self.started = Counter()
        self.time = Counter()
        self.regions = Counter()
        self.crowd = Counter()
        self.late = Counter()
        self.late_states = Counter()
        self.focus_time = Counter()
        self.duty_meals = Counter()
        self.last = {}
        self.events = []
        self.problems = []
        self.checkpoints = 0
        self.minutes = 0

    def roll(self, key, weights, chosen):
        self.rolls[chosen] += 1
        if key in self.focus:
            total = sum(weights.values())
            self.events.append({
                'time': _clock(self.world), 'id': key, 'draw': chosen,
                'percent': {k: round(w * 100 / total, 4) for k, w in weights.items() if w > 0},
            })

    def check(self, npc, activity):
        manager = self.world.npc_manager
        home = manager.shipgirls_db[npc.id]['location']
        tm = self.world.time_manager
        entry = current_schedule(npc, home, tm.hour, tm.minute)
        if entry:
            if entry.location != npc.location or activity.id != 'free' or npc.move_steps:
                return '日程地点或活动冲突'
            if (entry.kind == 'work') != npc.is_working() or (entry.kind == 'sleep') != npc.is_sleeping():
                return '日程标记错误'
        if npc.meal_trip and not npc.has_follow_assignment():
            return '同行已结束但仍在离队用餐'
        if npc.is_following() and npc.location != self.world.player.location:
            return '显示同行但与玩家异地'
        if npc.id in self.world.activity_manager.work_meals and not npc.is_working():
            return '未在岗却正在吃工作餐'
        if activity.id in ('home_eat', 'home_bath') and npc.location != home:
            return '居家活动发生在外面'
        room = npc.location['region'], npc.location['node']
        if activity.id == 'nap' and manager.home_owners.get(room, npc.id) != npc.id:
            return '在他人卧室小憩'
        if activity.id != 'free':
            if activity.duration <= 0 or npc.move_steps:
                return '活动已过期或仍在赶路'
            if not is_activity_location(npc, type(activity)):
                return '地点与活动不符'
            if activity.id in ('canteen_chat', 'tabletop'):
                am = self.world.activity_manager
                groups = am.chat_groups if activity.id == 'canteen_chat' else am.tabletop_groups
                active = {sg.id for sg in groups.active_members(activity)}
                if len(active) < 2 or npc.id not in active or len(active) != len(activity.participants):
                    return '同组成员与实际在场人员不符'
        if not 0 <= npc.hungry <= 1440:
            return '饥饿值越界'

    def sample(self, minutes):
        world, manager = self.world, self.world.activity_manager
        self.minutes += minutes
        rooms = Counter()
        for npc in world.npc_manager.get_all_npcs():
            key = npc.id
            activity = manager.activities[key]
            state = _state(world, npc)
            self.time[state] += minutes
            duty = manager.work_meals.get(key)
            if duty:
                self.duty_meals[key] += minutes
            self.regions[npc.location['region']] += minutes
            room = npc.location['region'], npc.location['node']
            rooms[room] += 1
            if npc.hungry > 480:
                self.late[key] += minutes
                self.late_states[state] += minutes
            planned = manager.will_activities[key]
            destination = npc.move_steps[-1] if npc.move_steps else None
            target = (destination['region'], destination['node']) if destination else None
            started = activity.start_time if activity.id != 'free' else None
            signature = (activity.id, started, state, room, planned, target, bool(duty), npc.meal_trip)
            previous = self.last.get(key)
            if activity.id != 'free' and (not previous or previous[:2] != signature[:2]):
                self.started[activity.id] += 1
            if key in self.focus:
                self.focus_time[key, state] += minutes
                if signature != previous:
                    self.events.append({
                        'time': _clock(world), 'id': key, 'state': state, 'pending': planned,
                        'place': world.map_manager.get_current_loc(npc),
                        'destination': world.map_manager.get_node_name(*target) if target else None,
                        'remaining': duty.duration if duty else activity.duration, 'hunger': npc.hungry,
                        'work_meal': bool(duty), 'meal_trip': npc.meal_trip,
                    })
            self.last[key] = signature
            problem = self.check(npc, activity)
            if problem:
                self.problems.append(f'{_clock(world)} {key} {activity.id} {room} {problem}')
        self.crowd |= rooms

    def roundtrip(self):
        """用真正的 JSON 存读档流程核对中午尚未完成的活动、路线和候选。"""
        manager = self.world.save_manager
        encoded = json.dumps(manager.serialize_world())
        # 重建活动时构造函数会先抽取初始值，再用存档覆盖。还原抽取前的随机状态，
        # 使插入读档校验的模拟仍能与同种子的连续运行直接对比。
        rng = random.getstate()
        try:
            error = manager.deserialize_world(json.loads(encoded))
        finally:
            random.setstate(rng)
        if error:
            raise ValueError(error)
        before = json.loads(encoded)
        if self.world.npc_manager.social.serialize() != before['data']['npc_social']:
            self.problems.append(f'{_clock(self.world)} 读档后共同活动或交往分钟发生变化')
        restored = json.loads(json.dumps(self.world.activity_manager.serialize()))
        for key, entry in before['data']['activities'].items():
            npc = self.world.npc_manager.shipgirls[key]
            character = before['data']['shipgirls'][key]
            if npc.location != character['location'] or npc.hungry != character['hungry']:
                self.problems.append(f'{_clock(self.world)} {key} 读档后地点或饥饿值发生变化')
            after = restored[key]
            # 空闲对象会以读档时刻重建，没有计时效果。活动开始时间、实际路线、
            # 取餐楼层、分段进度和共享组成员等其他字段仍须全部一致。
            fields = entry.keys() | after.keys()
            if entry['activity_id'] == 'free':
                fields -= {'start_time'}
            changed = sorted(k for k in fields if entry.get(k) != after.get(k))
            if changed:
                self.problems.append(f'{_clock(self.world)} {key} 读档后发生变化 {changed}')
        self.checkpoints += 1

    def report(self, days, seed, step):
        world = self.world
        social = world.npc_manager.social
        actual = Counter()
        for times in social.activity_minutes.values():
            actual.update(times)
        rooms = {f'{world.map_manager.get_region_name(r)} · {world.map_manager.get_node_name(r, n)}': count
                 for (r, n), count in self.crowd.most_common(8)}
        actors = {key: {'name': world.npc_manager.shipgirls[key].name,
                        'activity_minutes': dict(social.activity_minutes.get(key, {})),
                        'minutes': {s: v for (k, s), v in self.focus_time.items() if k == key}}
                  for key in sorted(self.focus)}
        return {
            'seed': seed, 'days': days, 'step': step, 'minutes': self.minutes,
            'max_interval': world.time_manager.NPC_STEP_MINUTES,
            'characters': len(world.npc_manager.shipgirls), 'checkpoints': self.checkpoints,
            'rolls': dict(self.rolls), 'observed_starts': dict(self.started),
            'state_minutes': dict(self.time), 'region_minutes': dict(self.regions),
            'activity_minutes': dict(actual), 'shared_minutes': social.serialize()['pairs'],
            'room_peaks': rooms, 'hunger_over_480': dict(self.late.most_common()),
            'hungry_states': dict(self.late_states), 'focus': actors, 'events': self.events,
            'work_meal_minutes': dict(self.duty_meals),
            'problems': self.problems,
        }


def run_report(days=1, step=10, seed=42, npc=(), roundtrip=False, secretary=None):
    """只使用新的世界，每日自然醒来后观察至 22 点，以各段起点估算停留时间。"""
    if days < 1 or not 1 <= step <= 60:
        raise ValueError('天数须为正整数，采样步长为 1 到 60 分钟')
    rng, roster = random.getstate(), NpcManager.shipgirls
    try:
        random.seed(seed)
        world = World()
        lookup = {alias: s.id for s in world.npc_manager.get_all_npcs() for alias in (s.id, s.name)}
        tracked = list(npc) + ([secretary] if secretary else [])
        if any(key not in lookup for key in tracked):
            raise ValueError('没有找到舰娘 ' + '、'.join(k for k in tracked if k not in lookup))
        if secretary:
            world.npc_manager.set_secretary_ship_proc(lookup[secretary], world.player)
        recorder = Recorder(world, {lookup[k] for k in tracked})
        world.activity_manager.roll_observer = recorder.roll
        world.time_manager.step_observer = recorder.sample
        build = ROOT / 'build'
        build.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=build, prefix='activity-report-') as folder:
            world.save_manager.sav_dir = Path(folder)
            tm = world.time_manager
            for day in range(days):
                if day:
                    world.settle_day(sleep=True)
                world.command_manager.do_cmd('open_your_eyes')
                checkpoint = roundtrip
                while tm.hour < 22:
                    minutes = min(step, (22 - tm.hour) * 60 - tm.minute)
                    world.advance_time_with_events(minutes)
                    if checkpoint and tm.hour >= 12:
                        recorder.roundtrip()
                        checkpoint = False
            return recorder.report(days, seed, step)
    finally:
        # 旧有静态查询入口依赖类级角色表。测试进程中归还调用方的世界和随机数状态。
        random.setstate(rng)
        NpcManager.shipgirls = roster


def _summary(values, label=str):
    return '、'.join(f'{label(key)} {count}' for key, count in values.items()) or '无'


def show(report):
    print(f"种子 {report['seed']}　{report['characters']} 名舰娘　{report['days']} 天　"
          f"每条指令 {report['step']} 分钟　每段至多 {report['max_interval']} 分钟　读档复核 {report['checkpoints']} 次")
    print('时间按各采样片段起点估算。短活动可能漏采，组员可直接加入，抽到也可能未能到场。')
    print('状态　抽中次数　观测到的开始人次　采样人分钟')
    keys = report['state_minutes'].keys() | report['rolls'].keys()
    for key in sorted(keys, key=lambda k: (-report['state_minutes'].get(k, 0), k)):
        print(_label(key), report['rolls'].get(key, 0), report['observed_starts'].get(key, 0),
              report['state_minutes'].get(key, 0), sep='　')
    print('房间峰值人数', _summary(report['room_peaks']))
    print('实际活动人分钟（按结算）', _summary(report['activity_minutes'], _label))
    print('实际共同活动的角色组合', len(report['shared_minutes']))
    print('在岗用餐采样分钟', _summary(report['work_meal_minutes'], lambda key: NpcManager.shipgirls_db[key]['name']))
    print('饥饿超过 480 的人分钟', sum(report['hunger_over_480'].values()), _summary(report['hungry_states'], _label))
    top = dict(list(report['hunger_over_480'].items())[:8])
    print('累计时间较长的角色', _summary(top, lambda key: NpcManager.shipgirls_db[key]['name']))
    for key, actor in report['focus'].items():
        print(actor['name'], _summary(actor['minutes'], _label))
    for event in report['events']:
        if 'draw' in event:
            dist = sorted(event['percent'].items(), key=lambda pair: -pair[1])
            print(event['time'], event['id'], '抽中', _label(event['draw']), '　候选概率',
                  '、'.join(f'{_label(k)} {v:.1f}%' for k, v in dist))
        else:
            print(event['time'], event['id'], event['place'], _label(event['state']),
                  '工作餐' if event['work_meal'] else '',
                  f"计划{_label(event['pending'])}" if event['pending'] != 'free' else '',
                  f"前往{event['destination']}" if event['destination'] else '',
                  f"剩余{event['remaining']}分钟" if event['remaining'] else '', f"饥饿{event['hunger']}")
    print('异常记录', len(report['problems']))
    for problem in report['problems'][:12]:
        print(problem)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--days', type=int, default=1, help='连续模拟的游戏日数')
    parser.add_argument('--step', type=int, default=10, help='模拟每条玩家指令的分钟数，按实际调度分段采样')
    parser.add_argument('--seed', type=int, default=42, help='随机种子')
    parser.add_argument('--npc', action='append', default=[], help='按名字或编号跟踪，可重复指定')
    parser.add_argument('--secretary', help='按名字或编号设定秘书舰并跟踪离队和归队')
    parser.add_argument('--roundtrip', action='store_true', help='每天中午在内存中保存并重新读取')
    parser.add_argument('--json', action='store_true', help='向标准输出写入完整 JSON 报告')
    args = parser.parse_args()
    try:
        report = run_report(args.days, args.step, args.seed, args.npc, args.roundtrip, args.secretary)
    except ValueError as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, ensure_ascii=False))
    else:
        show(report)
    return int(bool(report['problems']))


if __name__ == '__main__':
    raise SystemExit(main())
