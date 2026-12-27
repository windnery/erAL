from __future__ import annotations
import random
from typing import TYPE_CHECKING

from config.initiative_config import (
    INITIATIVE_BASE_GROWTH,
    INITIATIVE_S_MAX,
    LEADER_STEAL_BASE_CHANCE,
    LEADER_STEAL_DIFF_THRESHOLD,
    LEADER_STEAL_MAX_CHANCE,
    LEADER_STEAL_STEP_CHANCE,
    LEADER_STEAL_STEP_DIFF,
    ORGASM_INITIATIVE_RATE_LV,
    ORGASM_INITIATIVE_MULT_NUM,
)
from config.source_config import PLEASURE_SRC
from game_engine.models.character import Character
from game_engine.utils.text_color import c_initiative

if TYPE_CHECKING:
    from game_engine.managers.TrainManager import Train


def leader_steal_chance(leader_init: int, challenger_init: int) -> float:
    """按挑战者与当前命令方的主导权差值计算单轮反夺概率。"""
    diff = challenger_init - leader_init
    if diff <= LEADER_STEAL_DIFF_THRESHOLD:
        return 0.0
    extra_steps = (diff - LEADER_STEAL_DIFF_THRESHOLD) / max(1, LEADER_STEAL_STEP_DIFF)
    return min(LEADER_STEAL_MAX_CHANCE, LEADER_STEAL_BASE_CHANCE + extra_steps * LEADER_STEAL_STEP_CHANCE)


def initiative_leader_steal_proc(
    train: Train,
    chara_map: dict[str, Character],
    rng: random.Random | None = None,
) -> str:
    """回合结算后的主导权反夺判定：
    - 顺其自然（leader == ''）时不强行指定命令方；
    - 当前命令方陷入神志不清时自动清空命令方；
    - 本轮实际参与互动（执行方/目标方）中主导权最高且清醒有气力的其他角色，
      若领先当前命令方超过阈值，按概率夺取命令方身份。
    """
    if not train.leader or train.leader not in train.participants:
        return ''

    leader_entity = chara_map.get(train.leader)
    if leader_entity is None or leader_entity.cflag.get('unconscious'):
        train.leader = ''
        return ''

    active_ids = set(train.actors) | set(train.targets)
    candidates: list[tuple[int, int, Character]] = []
    for idx, cid in enumerate(train.participants):
        if cid == train.leader or cid not in active_ids:
            continue
        chara = chara_map.get(cid)
        if chara is None or chara.cflag.get('unconscious') or chara.is_energy_empty():
            continue
        candidates.append((train.initiative.get(cid, 0), -idx, chara))

    if not candidates:
        return ''

    challenger_init, _, challenger = max(candidates, key=lambda item: (item[0], item[1]))
    leader_init = train.initiative.get(train.leader, 0)
    chance = leader_steal_chance(leader_init, challenger_init)
    if chance <= 0.0:
        return ''

    roll = rng.random() if rng is not None else random.random()
    if roll >= chance:
        return ''

    old_leader_name = leader_entity.name
    train.leader = challenger.id
    return c_initiative(f'{challenger.name}凭借压倒性的气势从{old_leader_name}手中夺走了主导权！')
    

def pleasure_sum(source: dict) -> int:
    """该份source中的快感系source之和"""
    return int(sum(source.get(k, 0) or 0 for k in PLEASURE_SRC))


def growth_delta(received: int) -> int:
    """按受到的快感source之和计算本轮主导权增长值（下限0）"""
    suppress = max(0.0, 1.0 - received / INITIATIVE_S_MAX)
    return int(INITIATIVE_BASE_GROWTH * suppress)


def initiative_grow_proc(train: Train, chara_pleasures: list[tuple[Character, int]]) -> list[str]:
    """每轮主导权增长结算：所有参与者基础增长，受快感越多增长越少

    chara_pleasures: [(角色, 本轮受到的快感系source之和), ...]
    """
    mes: list[str] = []
    for chara, received in chara_pleasures:
        if chara.id not in train.initiative:
            continue
        # 神志不清：主导权不再增长
        if chara.cflag.get('unconscious'):
            continue
        delta = growth_delta(received)
        # talent:强势修正
        if chara.get_talent_value("personality") == 1:
            delta = int(delta * 1.5)
        if delta <= 0:
            continue
        train.initiative[chara.id] += delta
        mes.append(f'主导权+{delta}（{chara.name}）')
    return mes


def initiative_orgasm_proc(train, target: Character, max_lv: int, orgasm_num: int) -> str:
    """舰娘绝顶主导权衰减：衰减率 = 等级系数 × 部位数乘数"""
    if max_lv < 1 or target.id not in train.initiative:
        return ''
    rate = ORGASM_INITIATIVE_RATE_LV.get(max_lv, 0.0)
    mult = ORGASM_INITIATIVE_MULT_NUM.get(orgasm_num, 1.0)
    loss = int(train.initiative[target.id] * rate * mult)
    if loss <= 0:
        return ''
    train.initiative[target.id] = max(0, train.initiative[target.id] - loss)
    return c_initiative(f'{target.name}被玩弄到顶峰！主导权-{loss}')


def initiative_ejaculation_proc(train, player: Character) -> str:
    """玩家射精主导权整除2"""
    pid = player.id
    if pid not in train.initiative:
        return ''
    old = train.initiative[pid]
    new = old // 2
    train.initiative[pid] = new
    if new == old:
        return ''
    return c_initiative(f'{player.name}射精失神，主导权 {old} → {new}！')
