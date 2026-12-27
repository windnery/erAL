"""用白鹰临时新档实测 6-2 定向打图、合成 Mk6、再研发 Mk7 的完整开销。"""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.sea_config import FLAGSHIP_SUPPLIES, MATERIALS
from game_engine.blueprints import COSTS, SOURCES
from game_engine.gear_boxes import BOX_SOURCES
from game_engine.managers.ResearchManager import WORKSHOP
from game_engine.sea_battle import STAGES
from game_engine.ship_gear import GEAR
from tools.sea_balance import Campaign, TEAMS


MK6 = 'equip_14340'
MK7 = 'equip_14460'


def check_routes():
    """假定能反复取得各来源物品，检查每张研发配方是否至少有一种可用的前置组合。"""
    gear = GEAR['items']
    recipes = WORKSHOP['recipes']
    rainbow = {key for key, row in gear.items() if row['rarity'] == '海上传奇'}
    supplies = {key for counts in FLAGSHIP_SUPPLIES.values()
                for key, n in zip(MATERIALS, counts) if n > 0}

    def reachable(products):
        have = supplies | SOURCES.keys() | BOX_SOURCES.keys()
        while True:
            before = len(have)
            for key in products - have:
                base = recipes[key]
                if any(r['inputs'].keys() <= have for r in [base, *base.get('alternatives', [])]):
                    have.add(key)
            if len(have) == before:
                return have & gear.keys()

    normal = reachable(recipes.keys())
    restricted = reachable(rainbow & recipes.keys())
    if normal != gear.keys():
        raise RuntimeError(f'以下装备无法获得：{sorted(gear.keys() - normal)}')
    print(f"共 {len(normal)} 款舰装可获得，前六章有 {len(SOURCES)} 款图纸。"
          f"仅保留彩装研发会失去 {len(normal - restricted)} 款，其中包含 {len(rainbow - restricted)} 款彩装。")


class BlueprintCampaign(Campaign):
    def dispatch(self, stage, action, **args):
        # 首通就选好目标，之后的扫荡沿用海图记住的选择。
        if stage == '6-2' and action == 'start':
            args['design_target'] = MK6
        return super().dispatch(stage, action, **args)

    def sweep(self, stage):
        pieces = self.world.research_manager.blueprints.pieces
        before = sum(pieces.values())
        battle = self.dispatch(stage, 'sweep')['battle']
        summary = self.finish_sortie(stage, battle)
        if battle['result'] != '胜利':
            raise RuntimeError(f"{stage} 扫荡失败，{battle['log'][-1]}")
        if summary['first_clear']:
            raise RuntimeError(f'{stage} 扫荡重复领取首通奖励')
        if sum(pieces.values()) - before != sum(summary['designs'].values()):
            raise RuntimeError(f'{stage} 扫荡战报和图纸入库张数不一致')
        return summary['victory_money']

    def work_and_sleep(self):
        self.travel('office', 'desk')
        work = self.world.work_manager
        while work.works:
            left = work.works
            self.command('work')
            if work.works >= left:
                raise RuntimeError('工作未能继续，请检查体力和气力。')
        self.travel('home', 'bedroom')
        day = self.world.time_manager.day
        money = self.player.money
        self.command('sleep')
        self.command('open_your_eyes')
        if self.world.time_manager.day <= day:
            raise RuntimeError('睡眠后未进入下一天。')
        return self.player.money - money


def run(directory):
    check_routes()
    game = BlueprintCampaign(directory, TEAMS['白鹰'])
    report = game.play(train=True, fund=True)
    wins = report['wins']
    if wins != len(STAGES):
        raise RuntimeError(f"开荒未完成，{report['stages'][-1]}")
    escorts = report['escorts']
    print(f"白鹰首通 {wins} 关，训练用 {report['training_money']} 资金，"
          f"护航 {len(escorts)} 次获得 {sum(row['money'] for row in escorts)} 资金，"
          f"首通获得 {report['victory_money']} 资金、{report['blueprints']} 张图纸，"
          f"剩余 {game.player.money} 资金、{game.player.oil} 油。")

    chart = game.world.sea_manager.chart
    pieces = game.world.research_manager.blueprints.pieces
    stock = game.world.item_manager.items
    cost = COSTS[MK6]
    sweep_money = 0
    while pieces.get(MK6, 0) < cost['count']:
        before = pieces.get(MK6, 0)
        sweep_money += game.sweep('6-2')
        wins += 1
        if pieces.get(MK6, 0) <= before:
            raise RuntimeError('6-2 扫荡未带回指定的 Mk6 图纸。')
    catalog = game.call('research_manager', 'blueprint_catalog')
    money, count = game.player.money, pieces[MK6]
    reply = game.call('research_manager', 'execute', 'compose',
                      {'id': MK6, 'count': 1, 'revision': catalog['revision']})
    if (not reply['ok'] or stock.get(MK6) != 1 or money - game.player.money != cost['money']
            or count - pieces.get(MK6, 0) != cost['count']):
        raise RuntimeError(f"Mk6 合成或扣费异常，{reply['message']}")
    print(f"第 {game.world.time_manager.day} 天，6-2 共 {chart.design_wins['6-2']} 胜，{reply['message']}")

    recipe = WORKSHOP['recipes'][MK7]
    inputs = recipe['inputs']
    wages = report['wages']
    stages = ('4-4', '5-4', '6-4')
    # 按出发日检查当日首胜。开荒已经领过的章末关不再白跑。
    while missing := {k for k, n in inputs.items() if stock.get(k, 0) < n}:
        day = game.world.time_manager.day
        for stage in stages:
            if missing.intersection(chart.supplies(stage, day)):
                sweep_money += game.sweep(stage)
                wins += 1
                break
        else:
            if not any(missing.intersection(chart.supplies(stage, day + 1)) for stage in stages):
                raise RuntimeError(f'章末关无法补足研发材料，缺少 {sorted(missing)}。')
            wages += game.work_and_sleep()

    before = {k: stock.get(k, 0) for k in inputs}
    money = game.player.money
    reply = game.call('research_manager', 'execute', 'craft', {'id': MK7, 'variant': 0})
    if (not reply['ok'] or stock.get(MK7) != 1 or money - game.player.money != recipe['money']
            or any(before[k] - stock.get(k, 0) != n for k, n in inputs.items())):
        raise RuntimeError(f"Mk7 研发或扣费异常，{reply['message']}")
    print(f"第 {game.world.time_manager.day} 天，历次工作后日结共净收入 {wages} 资金，"
          f"{reply['message']}，用 {recipe['money']} 资金和 Mk6 一件。")
    print('原料变化　' + '、'.join(f"{WORKSHOP['supplies'][k]['name']} {n}→{stock.get(k, 0)}"
                              for k, n in before.items() if k != MK6))
    start = report['starting']
    sweep_pieces = sum(pieces.values()) + cost['count'] - report['blueprints']
    print(f"追加扫荡 {wins - report['wins']} 场，获得 {sweep_money} 资金、{sweep_pieces} 张图纸。")
    oil = start['oil'] + report['first_clear']['oil'] - game.player.oil
    print(f"累计 {wins} 胜，经过 {game.clock() - start['clock']} 分钟，含护航耗油 {oil}，"
          f"首通补给 {report['first_clear']['oil']} 油、{report['first_clear']['cubes']} 魔方，"
          f"剩余 {game.player.money} 资金、{game.player.oil} 油。")


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    build = ROOT / 'build'
    build.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=build, prefix='eral-blueprint-') as tmp:
        run(Path(tmp))
