"""只在本地测算方案，不创建游戏世界，不读写玩家存档，不修改工作或派遣规则。"""
from argparse import ArgumentParser
import json
from pathlib import Path
from random import Random
from statistics import fmean
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from game_engine.commands._common import work_abl_modifier
from game_engine.managers.WorkManager import WorkManager
from data.time.time_data import COMMAND_TIME_DATA


def simulate(seed=42, days=10000, level=0):
    """用同一批工作量、玩家能力与随机结果比较八小时内的时间分配。"""
    if days <= 0 or level not in range(7):
        raise ValueError('天数须为正数，工作等级须为 0 至 6。')
    rng = Random(seed)
    assert COMMAND_TIME_DATA['work'] == COMMAND_TIME_DATA['work_together'] == 60
    cases = {
        '独自工作': (8, False, 0, 0),
        '秘书舰协作': (8, True, 0, 0),
        '协作且每小时预留20津贴': (8, True, 20, 0),
        '独自工作7小时另做两次半小时差事': (7, False, 0, 60),
        '独自工作且另有一人离港4小时': (8, False, 0, 80),
    }
    rows = {name: [] for name in cases}
    for _ in range(days):
        quota = rng.randint(1000, 1200)
        rolls = [(work_abl_modifier(level, rng.randint(120, 180)),
                  work_abl_modifier(level, rng.randint(80, 140))) for _ in range(8)]
        for name, (limit, paired, stipend, extra) in cases.items():
            # 不调用随机初始化。只复用正式的剩余工量封顶逻辑。
            work = WorkManager.__new__(WorkManager)
            work.works, work.works_done = quota, 0
            hours = 0
            for solo, helper in rolls[:limit]:
                if not work.works:
                    break
                work.do_work(solo + (helper if paired else 0))
                hours += 1
            net = work.works_done - work.works - hours * stipend + extra
            rows[name].append((net, hours, int(not work.works)))
    return {name: {'净收入': round(fmean(net), 2), '工作小时': round(fmean(hours), 2),
                   '完工率百分比': round(100 * fmean(finished), 2)}
            for name, values in rows.items() for net, hours, finished in [zip(*values)]}


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--days', type=int, default=10000)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--level', type=int, default=0)
    args = parser.parse_args()
    print(json.dumps(simulate(args.seed, args.days, args.level), ensure_ascii=False, indent=2))
