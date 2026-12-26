"""歌唱、钓鱼练习的时间累计和对应指令加成。"""
from config.abl_config import EXP2ABL_MAX_LV, PRACTICE_BONUS_PERCENT, PRACTICE_MINUTES_PER_EXP
from game_engine.data_pipeline.exp_calc import exp_calc
from game_engine.models.character import Character


def practice(chara: Character, skill: str, minutes: int) -> tuple[int, str]:
    """只累计本次实际练习的部分，余数保留到下一次活动。"""
    if minutes <= 0:
        return 0, ''
    total = chara.practice_minutes.get(skill, 0) + minutes
    gain, remainder = divmod(total, PRACTICE_MINUTES_PER_EXP)
    chara.practice_minutes[skill] = remainder
    return gain, exp_calc(f'{skill}_exp', chara, gain) if gain else ''


def apply_practice_bonus(source: dict[str, int], chara: Character, skill: str) -> None:
    """通用修正和收益保底后按本人等级加成，不放大关系等其他来源。"""
    level = min(EXP2ABL_MAX_LV, max(0, chara.get_abl(f'{skill}_abl')))
    for key in ('happiness_source', 'achievement_source'):
        value = source.get(key, 0)
        if value > 0:
            source[key] += value * level * PRACTICE_BONUS_PERCENT // 100
