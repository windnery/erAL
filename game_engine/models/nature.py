"""自然观察数据与判定。"""
import json
import random

from data.data_loader import DATA_DIR
from game_engine.models.port_calendar import port_date

# 地点节点 -> 中文名称
NATURE_SPOTS = {
    "garden": "花园",
    "lawn": "草坪",
    "lakefront": "湖畔",
    "beach": "沙滩",
    "promenade": "海滨步道",
}

# 从 data/nature.json 加载物种数据
with open(DATA_DIR / "nature.json", encoding="utf-8") as f:
    NATURE: dict = json.load(f)


def _in_hours(hours: list, hour: int) -> bool:
    """判断小时是否在 [start, end) 内，支持跨午夜。"""
    start, end = hours
    if start == end:
        return False
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end


def nature_hint(species_id: str, season: str | None = None) -> str:
    """按物种自己的出现条件给出地点、时段、季节和当前季节提示。"""
    info = NATURE.get(species_id)
    if not info:
        return ""
    names = [NATURE_SPOTS.get(s, s) for s in info.get("spots", [])]
    hours = info.get("hours", [])
    if len(hours) != 2:
        return " / ".join(names)
    seasons = info.get("seasons")
    period = "".join(seasons) if seasons else "全年"
    if seasons and season and season not in seasons:
        period += "（非当季）"
    return f"{' / '.join(names)} · {hours[0]:02d}:00–{hours[1]:02d}:00 · {period}"


def available_species(spot: str, hour: int, season: str | None = None) -> list[str]:
    """返回指定地点与小时可出现的物种。省略季节时查询全年候选。"""
    if spot not in NATURE_SPOTS:
        return []
    hour = hour % 24
    return [
        species_id
        for species_id, info in NATURE.items()
        if spot in info.get("spots", []) and _in_hours(info.get("hours", []), hour)
        and (not season or "seasons" not in info or season in info["seasons"])
    ]


def roll_sightings(spot: str, start_time: int, minutes: int, seed: int) -> list[tuple[int, str]]:
    """按分钟判定观察结果，偏移从 1 开始；同物种只报告第一次。"""
    if spot not in NATURE_SPOTS or minutes <= 0:
        return []
    rng = random.Random(seed)
    seen: set[str] = set()
    results: list[tuple[int, str]] = []
    for offset in range(1, minutes + 1):
        if rng.random() >= 0.12:
            continue
        # 按该分钟结束时刻判定（绝对分钟 start_time + offset）
        day, minute = divmod(start_time + offset, 1440)
        season = port_date(day + 1).season
        candidates = [
            sid for sid in available_species(spot, minute // 60, season) if sid not in seen
        ]
        if not candidates:
            continue
        weights = [NATURE[sid].get("weight", 1) for sid in candidates]
        chosen = rng.choices(candidates, weights=weights, k=1)[0]
        seen.add(chosen)
        results.append((offset, chosen))
    return results
