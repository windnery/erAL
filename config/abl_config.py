from config.source_config import NEGATIVE_SRC, POSITIVE_SRC

# abl等级上限
JUEL2ABL_MAX_LV: int = 10
EXP2ABL_MAX_LV: int = 6

# exp->abl升级规则
ABL_LV: dict[int, int] = {
    # abl: exp
    0: 0,
    1: 1,
    2: 4,
    3: 20,
    4: 50,
    5: 200,
    6: 500
}

EXP_LV: dict[int, int] = {
    # exp: abl
    0: 0,
    1: 1,
    4: 2,
    20: 3,
    50: 4,
    200: 5,
    500: 6,
    1000: 7,
    2000: 8,
    3000: 9,
    4000: 10,
    5000: 11,
    6000: 12,
    10000: 13
}

EXP2ABL: set[str] = {
    'talk_exp', 'work_exp', 'cooking_exp', 'singing_exp', 'fishing_exp'
}

# 唱歌和垂钓各自累计练习时长，能力只加成本人实际参与的对应指令。
PRACTICE_MINUTES_PER_EXP = 10
PRACTICE_BONUS_PERCENT = 5

ABL2SRC_WEIGHTS = {
    # abl对source的加成权重
    'c_sen_abl': {
        'c_pleasure_source': 4,
        'lubrication_source': 2,
        'sex_act_source': 2,
        'lust_source': 1,
    },
    'v_sen_abl': {
        'v_pleasure_source': 4,
        'lubrication_source': 2,
        'sex_act_source': 2,
        'lust_source': 1,
    },
    'a_sen_abl': {
        'a_pleasure_source': 4,
        'lubrication_source': 2,
        'sex_act_source': 2,
        'lust_source': 1,
    },
    'b_sen_abl': {
        'b_pleasure_source': 4,
        'lubrication_source': 2,
        'sex_act_source': 2,
        'lust_source': 1,
    },
    'm_sen_abl': {
        'm_pleasure_source': 4,
        'lubrication_source': 2,
        'sex_act_source': 2,
        'lust_source': 1,
    },
    'intimacy_abl': {src: 2 for src in POSITIVE_SRC} | {src: -1 for src in NEGATIVE_SRC},
    'obedience_abl': {src: 1 for src in POSITIVE_SRC} | {src: -1 for src in NEGATIVE_SRC},
    'desire_abl': {
        'lubrication_source': 2,
        'sex_act_source': 2,
        'lust_source': 4,
        'exposure_source': 2,
        'fear_source': -2,
        'unclean_source': -1,
        'depression_source': -1,
        'escape_source': -2,
        'disgust_source': -2,
    },
    'skill_abl': {
        'achievement_source': 4,
        'conquest_source': 2
    },
    'servant_abl': {
        'love_source': 3,
        'obedience_source': 3,
        'submission_source': 2,
        'happiness_source': 2,
        'exposure_source': 2,
        'passivity_source': 3,
        'achievement_source': 2,
        'pain_source': -1,
        'fear_source': -1,
        'disgust_source': -2,
        'unclean_source': -1,
        'depression_source': -1,
        'escape_source': -2,
    },
    'exposure_abl': {
        'exposure_source': 4,
        'lust_source': 2,
        'sex_act_source': 2,
        'escape_source': -2,
    },
    'masochistic_abl': {
        'sex_act_source': 2,
        'lust_source': 2,
        'obedience_source': 2,
        'submission_source': 2,
        'passivity_source': 3,
        'conquest_source': -2,
        'fear_source': -2,
        'escape_source': -2,
    },
    'sadism_abl': {
        'sex_act_source': 2,
        'lust_source': 2,
        'obedience_source': -2,
        'submission_source': -2,
        'passivity_source': -3,
        'conquest_source': 3,
    },
    'masturbation_addiction_abl': {
        'c_pleasure_source': 4,
        'v_pleasure_source': 4,
        'a_pleasure_source': 4,
        'b_pleasure_source': 4,
        'lust_source': 2,
        'sex_act_source': 3,
        'fear_source': -1,
        'unclean_source': -2,
        'escape_source': -2,
    },
    'semen_addiction_abl': {
        'sex_act_source': 5,
        'lust_source': 5,
        'unclean_source': -3
    },
    'v_semen_addiction_abl': {
        'v_pleasure_source': 5,
        'sex_act_source': 5,
        'lust_source': 5,
        'unclean_source': -3
    },
    'a_semen_addiction_abl': {
        'a_pleasure_source': 5,
        'sex_act_source': 5,
        'lust_source': 5,
        'unclean_source': -3
    }
}
