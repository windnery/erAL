from config.source_config import ALL_SOURCE_KEYS, NEGATIVE_SRC, POSITIVE_SRC
from data.time.time_data import COMMAND_TIME_DATA
from game_engine.data_pipeline.social_source import with_relationship_source
from game_engine.data_pipeline.abl.abl2src import abl2src
from game_engine.data_pipeline.base.emo_rat2src import emo_rat2src
from game_engine.data_pipeline.favor.favor2src import favor2source
from game_engine.data_pipeline.mark.mark2src import mark2src
from game_engine.data_pipeline.mood.mood2src import mood2src
from game_engine.data_pipeline.palam.palam2src import palam2src
from game_engine.data_pipeline.talent.talent2src import talent2src
from game_engine.models.character import Character
from game_engine.models.shipgirl import ShipGirl


def common_src_modify(source: dict[str, int | float], chara: Character) -> dict[str, int]:
    """对source进行通用修正"""
    # 好感对source修正
    if isinstance(chara, ShipGirl):
        positive_favor_multi, negative_favor_multi = favor2source(chara.favor)

        for k, v in source.items():
            if k in POSITIVE_SRC:
                source[k] = int(v * positive_favor_multi)
            elif k in NEGATIVE_SRC:
                source[k] = int(v * negative_favor_multi)

    # abl对source修正
    abl2src(chara.abl, source)

    # palam对source修正
    palam2src(chara.palam_lv, source)

    # talent对source修正
    talent2src(chara, source)

    # mark对source修正
    if isinstance(chara, ShipGirl):
        mark2src(chara.mark, source)

    # 约会状态下source的修正
    if isinstance(chara, ShipGirl) and chara.is_dating():
        source = {k: (source[k] * 1.1) for k in POSITIVE_SRC} | {k: (source[k] * 0.9) for k in NEGATIVE_SRC}

    # 情绪&理性、心情对source的修正
    if isinstance(chara, ShipGirl):
        emo_rat2src(chara, source)
        mood2src(chara.get_mood(), source)

    return {k: int(v) for k, v in source.items()}


def talk_source(player: Character, chara: Character) -> dict[str, int]:
    """用实际会话的同一套公式计算基准，不执行指令，不改时间、经验或疲劳。"""
    source = dict.fromkeys(ALL_SOURCE_KEYS, 0)
    source.update(happiness_source=200, conquest_source=100, passivity_source=100)
    # abl对source修正
    # abl: 亲密
    if chara.abl['intimacy_abl'] <= 1:
        source['happiness_source'] += chara.abl['intimacy_abl'] * 30
    elif chara.abl['intimacy_abl'] <= 3:
        source['happiness_source'] += 200 + chara.abl['intimacy_abl'] * 30
    elif chara.abl['intimacy_abl'] <= 5:
        source['happiness_source'] += 500 + chara.abl['intimacy_abl'] * 30
    elif chara.abl['intimacy_abl'] <= 8:
        source['happiness_source'] += 750 + chara.abl['intimacy_abl'] * 50
    elif chara.abl['intimacy_abl'] <= 10:
        source['happiness_source'] += 1000 + chara.abl['intimacy_abl'] * 50
    else:
        source['happiness_source'] += 1600 + chara.abl['intimacy_abl'] * 30

    source['conquest_source'] += chara.abl['obedience_abl'] * 100
    source['passivity_source'] += chara.abl['sadism_abl'] * 100

    # abl: 话术
    abl_multi_dict = {0: 0.2, 1: 0.4, 2: 0.7, 3: 1.0, 4: 1.2, 5: 1.5}
    for k in source:
        source[k] = int(source[k] * abl_multi_dict.get(player.abl['talk_abl'], 2.0))

    return common_src_modify(source, chara)


def apply_talk_floor(source: dict[str, int], chara: Character, player: Character, minutes: int,
                     *, raw: dict[str, int] | None = None) -> dict[str, int]:
    """按参与时长比较修正后的正向来源总量。只提高原有正项，负面效果原样保留。"""
    positive = {k: v for k, v in source.items() if k in POSITIVE_SRC and v > 0}
    total = sum(positive.values())
    if not positive and raw:
        # 中途加入的最后一分钟可能在多次取整后全为零。仅借用原有正项的比例。
        positive = {k: v for k, v in raw.items() if k in POSITIVE_SRC and v > 0}
    if minutes <= 0 or not positive:
        return source
    reference = talk_source(player, chara)
    duration = COMMAND_TIME_DATA['talk']
    minimum = (sum(max(0, reference[k]) for k in POSITIVE_SRC) * minutes + duration - 1) // duration
    if total >= minimum:
        return source

    # 最大余数法按原有比例分摊差额；余数相同按来源名排序，不依赖集合顺序。
    weight = sum(positive.values())
    scaled = {k: v * minimum // weight for k, v in positive.items()}
    remainder = minimum - sum(scaled.values())
    order = sorted(positive, key=lambda k: (-(positive[k] * minimum % weight), k))
    for key in order[:remainder]:
        scaled[key] += 1
    return source | scaled


def command_source(source: dict[str, int], chara: Character, player: Character, minutes: int,
                   *, social: bool = False, baseline: dict[str, int] | None = None) -> dict[str, int]:
    """保底按基础档计算。较高档的原有奖励完整保留，避免胜利或优质成品反而减少欢乐。"""
    adjusted = common_src_modify(source.copy(), chara)
    if baseline is None:
        settled = apply_talk_floor(adjusted, chara, player, minutes, raw=source)
    else:
        # 不能把额外奖励单独送进通用修正，否则可能重复获得能力等固定加成。
        basic = common_src_modify(dict.fromkeys(ALL_SOURCE_KEYS, 0) | baseline, chara)
        guaranteed = apply_talk_floor(basic, chara, player, minutes, raw=baseline)
        settled = {k: v + guaranteed[k] - basic[k] for k, v in adjusted.items()}
    return with_relationship_source(settled, chara, minutes) if social else settled
