"""用独立的战斗副本和临时新档复测海域难度、训练成本与开荒路线。"""

import argparse
import json
import random
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api import Api
from game_engine.gear_boxes import TIERS
from game_engine.models.sea_chart import battle_money
from game_engine.sea_battle import STAGES, SeaBattle
from world import World


SEED = 42
LEVELS = (1, 11, 26, 40, 51, 60, 65, 70, 75, 90, 125)
TEAMS = {
    '白鹰': ['laffey', 'cleveland', 'portland', 'enterprise', 'arizona', 'nevada'],
    '双航母': ['laffey', 'cleveland', 'portland', 'enterprise', 'saratoga', 'nevada'],
    '皇家': ['javelin', 'london', 'suffolk', 'hood', 'queen_elizabeth', 'renown'],
    '炮击': ['laffey', 'helena', 'portland', 'south_dakota', 'arizona', 'pennsylvania'],
    '混编': ['Z23', 'javelin', 'cleveland', 'enterprise', 'hood', 'queen_elizabeth'],
    '低耗': ['cassin', 'downes', 'craven', 'nevada', 'oklahoma', 'long_island'],
}
PAIR = ['Z23', 'akashi']


def matrix(directory):
    """每关独立满耐久开战。即使前面有打不过的关，仍测后面各关，便于查找难度倒挂。"""
    random.seed(SEED)
    ids = list(dict.fromkeys(ship for team in TEAMS.values() for ship in team))
    world = World(ids)
    world.save_manager.sav_dir = directory
    rows = {}
    for level in LEVELS:
        world.research_manager.load({'combat_level': dict.fromkeys(ids, level)})
        rows[level] = {}
        for name, team in TEAMS.items():
            losses = [key for key in STAGES if SeaBattle(world, key, team).simulate() != '胜利']
            rows[level][name] = losses
    return rows


class Campaign:
    """开局后只通过正式接口行动，直接读取余额、等级和时钟做前后对照。"""

    def __init__(self, directory, ids):
        random.seed(SEED)
        self.ids = ids
        self.world = World([])
        self.world.save_manager.sav_dir = directory
        # 正式构造函数会打开本机图鉴，测试只绑定刚建好的临时世界。
        api = Api.__new__(Api)
        api._bind(self.world)
        self.call = api.call
        setup = {'mode': 'new', 'faction': '铁血' if ids == PAIR else '白鹰',
                 'ship_ids': [key for key in ids if key != 'akashi']}
        reply = self.call('setting_manager', 'apply_initial_settings', '海域测试', 2000, 2000, setup)
        if not reply['success']:
            raise RuntimeError(reply)
        self.command('open_your_eyes')
        self.player = self.world.player
        self.clock = self.world.time_manager.get_total_minutes
        self.report = {'ids': ids, 'starting': self.balance(), 'stages': [], 'escorts': [],
                       'training_money': 0, 'training_minutes': 0}

    def balance(self):
        return {'clock': self.clock(), 'money': self.player.money, 'oil': self.player.oil,
                'cubes': self.world.port_manager.cubes, 'diamonds': self.player.diamonds}

    def command(self, name, option=None):
        return self.call('command_manager', 'do_cmd', name, option)

    def sea(self, action, **args):
        payload = {'revision': self.world.sea_manager.revision, **args}
        reply = self.call('sea_manager', 'execute', action, payload)
        if not reply['ok']:
            raise RuntimeError(f"{action} 失败，{reply['message']}")
        return reply['state']

    def dispatch(self, stage, action, **args):
        state = self.call('sea_manager', 'snapshot', stage, self.ids)
        return self.sea(action, stage_id=stage, ids=self.ids, cost=state['quote']['cost'], **args)

    def train(self, count):
        before = self.balance()
        for key in self.ids:
            reply = self.call('research_manager', 'execute', 'train', {'id': key, 'count': count})
            if not reply['ok']:
                raise RuntimeError(f"{key} 训练失败，{reply['message']}，剩余资金 {self.player.money}")
        self.report['training_money'] += before['money'] - self.player.money
        self.report['training_minutes'] += self.clock() - before['clock']

    def travel(self, region, node):
        target = {'region': region, 'node': node}
        self.command('leave', target)
        if self.world.event_manager.pending_choice:
            self.call('event_manager', 'choose_option', 'continue_to_end')
        if self.player.location != target:
            raise RuntimeError(f'未能抵达 {target}，请检查沿途事件和路线。')

    def earn_training_money(self, stage):
        # 两次委托之间正常上班、回卧室睡觉。跨日和工资结算由游戏处理。
        for day in range(2):
            if day:
                self.travel('office', 'desk')
                while self.world.work_manager.works:
                    left = self.world.work_manager.works
                    self.command('work')
                    if self.world.work_manager.works >= left:
                        raise RuntimeError('当天工作未能继续，请检查体力和气力。')
                self.travel('home', 'bedroom')
                before = self.player.money
                self.command('sleep')
                self.report['wages'] = self.player.money - before
                self.command('open_your_eyes')
            before = self.balance()
            self.dispatch(stage, 'escort', contract='long')
            self.report['escorts'].append({'stage': stage, 'day': self.world.time_manager.day,
                                           'money': self.player.money - before['money'],
                                           'oil': before['oil'] - self.player.oil,
                                           'minutes': self.clock() - before['clock']})

    def command_battle(self, battle):
        """只用初始两项指令。有人掉到八成耐久时优先抢修，其余时间尽早速射。"""
        while not battle['result']:
            damaged = any(0 < ship['hp'] <= .8 * ship['max_hp'] for ship in battle['allies'])
            if damaged and not battle['active']['heal']['reason']:
                self.sea('cast', key='heal')
            elif not battle['active']['reload']['reason']:
                self.sea('cast', key='reload')
            battle = self.sea('tick')['battle']
        return battle

    def finish_sortie(self, stage, battle):
        """只统计本场战利品，跨日港区收支另算。首通和扫荡读取同一份战报。"""
        summary = self.sea('leave')['summary']
        money, designs = summary.get('victory_money', 0), summary.get('designs', {})
        first = summary.get('first_clear') or {}
        if battle['result'] == '胜利':
            if not designs or summary['battle_money'] <= 0 or money != summary['battle_money'] + first.get('money', 0):
                raise RuntimeError(f'{stage} 胜利战报资金或图纸有误，{summary}')
        elif money or designs or first:
            raise RuntimeError(f'{stage} 未胜利却发放了战利品，{summary}')
        return summary

    def play(self, *, active=False, train=False, fund=False, retrain=False):
        if train:
            self.train(25)
        for stage in STAGES:
            before = self.balance()
            start = self.dispatch(stage, 'start')
            battle = self.command_battle(start['battle']) if active else self.sea('simulate')['battle']
            summary = self.finish_sortie(stage, battle)
            first = summary.get('first_clear') or {}
            money = summary.get('victory_money', 0)
            if (bool(first) != (battle['result'] == '胜利') or self.player.money - start['money'] != money
                    or self.player.oil - start['oil'] != first.get('oil', 0)
                    or self.world.port_manager.cubes - start['cubes'] != first.get('cubes', 0)):
                raise RuntimeError(f'{stage} 首通战报和实际入账不一致')
            self.report['stages'].append({
                'stage': stage, 'result': battle['result'], 'wave': battle['wave'],
                'victory_money': money, 'battle_money': summary.get('battle_money', 0),
                'first_clear': first, 'designs': summary.get('designs', {}),
                'level': battle['allies'][0]['level'], 'survivors': sum(u['hp'] > 0 for u in battle['allies']),
                'seconds': battle['elapsed'], 'minutes': self.clock() - before['clock'],
                'oil': before['oil'] - start['oil'], 'reason': battle['log'][-1],
            })
            if battle['result'] != '胜利':
                break
            if (retrain or fund) and stage == '2-1':
                if fund:
                    self.earn_training_money(stage)
                for _ in range(4):
                    self.train(10)
        stages = self.report['stages']
        pieces = sum(sum(s['designs'].values()) for s in stages)
        if pieces != sum(self.world.research_manager.blueprints.pieces.values()):
            raise RuntimeError('新档开荒战报和图纸仓库的张数不一致')
        first_clear = {k: sum(s['first_clear'].get(k, 0) for s in stages) for k in ('money', 'oil', 'cubes')}
        spent = sum(s['oil'] for s in stages) + sum(s['oil'] for s in self.report['escorts'])
        if self.report['starting']['oil'] + first_clear['oil'] - spent != self.player.oil:
            raise RuntimeError('出击、护航与首通补给的油量无法对账')
        return {**self.report, 'ending': self.balance(), 'wins': sum(s['result'] == '胜利' for s in stages),
                'battle_money': sum(s['battle_money'] for s in stages), 'first_clear': first_clear,
                'victory_money': sum(s['victory_money'] for s in stages), 'blueprints': pieces,
                'sea_minutes': sum(s['minutes'] for s in stages), 'sortie_oil': sum(s['oil'] for s in stages),
                'oil_spent': spent}


def box_wins(key):
    """首通后从零资金开始，只累计本关常规掉落。各档单独比较，不实际购买。"""
    total = 0
    wins = 0
    results = {}
    for tier, (_, price, _) in sorted(TIERS.items(), key=lambda row: row[1][1]):
        while total < price:
            wins += 1
            # 上一场已获首通，第一次重打的已胜场次为 1。
            total += battle_money(key, wins)
        results[f'T{tier}'] = {'price': price, 'wins': wins, 'money': total}
    return results


def campaign(directory):
    return {
        '双舰自动': Campaign(directory, PAIR).play(),
        '双舰下令': Campaign(directory, PAIR).play(active=True),
        '白鹰不训练': Campaign(directory, TEAMS['白鹰']).play(),
        '白鹰初训': Campaign(directory, TEAMS['白鹰']).play(train=True),
        '白鹰首通再训': Campaign(directory, TEAMS['白鹰']).play(train=True, retrain=True),
        '白鹰护航再训': Campaign(directory, TEAMS['白鹰']).play(train=True, fund=True),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--matrix', action='store_true', help='比较六套编队、各级和各关的战果')
    parser.add_argument('--campaign', action='store_true', help='用临时新档开荒，统计训练和出击开销')
    parser.add_argument('--json', action='store_true', help='输出各档全部战败关和逐关开销')
    args = parser.parse_args()
    data = {'seed': SEED}
    build = ROOT / 'build'
    build.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=build, prefix='sea-balance-') as tmp:
        if args.matrix or not args.campaign:
            data.update(teams=TEAMS, matrix=matrix(Path(tmp)))
        if args.campaign or not args.matrix:
            data['campaign'] = campaign(Path(tmp))
            data['boxes'] = {key: box_wins(key) for key in STAGES}
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    if 'matrix' in data:
        print('首次失利的关卡，每关独立模拟')
        print('等级', *TEAMS, sep='\t')
        for level, row in data['matrix'].items():
            print(level, *(losses[0] if losses else '全通' for losses in row.values()), sep='\t')
    for name, row in data.get('campaign', {}).items():
        last = row['stages'][-1]
        end, first = row['ending'], row['first_clear']
        print(f"{name}　通关 {row['wins']} 关，{last['stage']} {last['result']}，"
              f"训练用 {row['training_money']} 资金、{row['training_minutes']} 分钟，"
              f"出击 {row['sea_minutes']} 分钟、用油 {row['sortie_oil']}，"
              f"战斗 {row['battle_money']} 资金、{row['blueprints']} 张图纸，"
              f"首通另得 {first['money']} 资金、{first['oil']} 油、{first['cubes']} 魔方，"
              f"含护航共耗油 {row['oil_spent']}，剩余 {end['money']} 资金、{end['oil']} 油、{end['diamonds']} 钻石。")
    if 'boxes' in data:
        print('仅靠首通后的战斗收入，从零攒够一只科技箱需要的胜场')
        for key in ('1-1', '1-4', '2-4', '6-4'):
            print(key, *(f"{tier} {row['wins']} 场" for tier, row in data['boxes'][key].items()), sep='　')


if __name__ == '__main__':
    main()
