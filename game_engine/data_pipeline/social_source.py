"""在指令的通用修正和会话收益基准之后，按共同参与时间补充互动来源。"""
from config.source_config import NEGATIVE_SRC, POSITIVE_SRC
from game_engine.models.character import Character
from game_engine.models.shipgirl import ShipGirl


def with_relationship_source(source: dict[str, int], chara: Character, minutes: int) -> dict[str, int]:
    """只补充缺少情爱来源的友好互动。约会与喜欢取较高档，不重复乘关系倍率。"""
    if (not isinstance(chara, ShipGirl) or minutes <= 0 or source.get('love_source', 0)
            or any(source.get(key, 0) > 0 for key in NEGATIVE_SRC)
            or not any(source.get(key, 0) > 0 for key in POSITIVE_SRC)):
        return source
    if chara.is_dating():
        return source | {'love_source': 2 * minutes}
    if chara.get_talent_value('relationship') >= 2:
        return source | {'love_source': minutes}
    return source


def with_group_source(source: dict[str, int], extra_guest_minutes: int) -> dict[str, int]:
    """两人以上，每多一人同场一分钟，每位参与者多获得一点欢乐。"""
    if extra_guest_minutes <= 0:
        return source
    return source | {'happiness_source': source['happiness_source'] + extra_guest_minutes}
