"""垂钓鱼种配置与捕获判定。"""

import json
import random

from data.data_loader import DATA_DIR

with open(DATA_DIR / "fish.json", encoding="utf-8") as _file:
    FISH: dict = json.load(_file)

SPOT_NAMES = {
    "fishing_spot": "海滨垂钓区",
    "pier": "码头栈桥",
}

_BASE_RATE = 0.04
_UPGRADED_RATE = 0.06


def _is_available(info: dict, hour: int) -> bool:
    """判断给定小时是否在鱼种的出现时段内。"""
    start_hour, end_hour = info["hours"]
    if start_hour < end_hour:
        return start_hour <= hour < end_hour
    if start_hour > end_hour:
        return hour >= start_hour or hour < end_hour
    return False


def _format_hours(hours: list) -> str:
    """将时段配置格式化为简短线索。"""
    start_hour, end_hour = hours
    if start_hour == 0 and end_hour == 24:
        return "全天"
    if start_hour < end_hour:
        return f"{start_hour:02d}:00–{end_hour:02d}:00"
    if start_hour > end_hour:
        return f"{start_hour:02d}:00–{end_hour:02d}:00（跨日）"
    return "未知时段"


def fish_hint(fish_id: str) -> str:
    """根据配置返回鱼种的场所与时段线索。"""
    info = FISH.get(fish_id)
    if info is None:
        return "未知鱼种"
    spot_names = [
        SPOT_NAMES.get(spot, spot) for spot in info.get("spots", [])
    ]
    place = " / ".join(spot_names) if spot_names else "未知地点"
    return f"{place} · {_format_hours(info.get('hours', []))}"


def roll_catches(
    spot: str,
    start_time: int,
    minutes: int,
    seed: int,
    upgraded: bool = False,
) -> list[tuple[int, str, int]]:
    """逐分钟判定指定时段内的垂钓收获。

    返回相对分钟（从 1 开始）、鱼种 ID 与尺寸（厘米）的元组列表。
    """
    if minutes <= 0:
        return []

    rng = random.Random(seed)
    rate = _UPGRADED_RATE if upgraded else _BASE_RATE
    catches: list[tuple[int, str, int]] = []

    for offset in range(minutes):
        if rng.random() >= rate:
            continue

        # 判定与图鉴记录都以本分钟结束时的游戏时钟为准。
        hour = ((start_time + offset + 1) % 1440) // 60
        candidates = [
            (fish_id, info)
            for fish_id, info in FISH.items()
            if spot in info.get("spots", []) and _is_available(info, hour)
        ]
        if not candidates:
            continue

        selected_id, selected_info = rng.choices(
            candidates, weights=[info["weight"] for _, info in candidates]
        )[0]

        size = rng.randint(selected_info["min_cm"], selected_info["max_cm"])
        catches.append((offset + 1, selected_id, size))

    return catches
