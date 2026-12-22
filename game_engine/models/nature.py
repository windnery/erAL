"""自然观察数据与判定。"""
import json
import random

from data.data_loader import DATA_DIR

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


def nature_hint(species_id: str) -> str:
    """返回物种提示，如 '花园 / 草坪 · 06:00–18:00'。"""
    info = NATURE.get(species_id)
    if not info:
        return ""
    names = [NATURE_SPOTS.get(s, s) for s in info.get("spots", [])]
    hours = info.get("hours", [])
    if len(hours) != 2:
        return " / ".join(names)
    return f"{' / '.join(names)} · {hours[0]:02d}:00–{hours[1]:02d}:00"


def available_species(spot: str, hour: int) -> list[str]:
    """返回指定地点与小时可出现的物种 ID 列表（左闭右开，支持跨午夜）。"""
    if spot not in NATURE_SPOTS:
        return []
    hour = hour % 24
    return [
        species_id
        for species_id, info in NATURE.items()
        if spot in info.get("spots", []) and _in_hours(info.get("hours", []), hour)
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
        hour = ((start_time + offset) // 60) % 24
        candidates = [
            sid for sid in available_species(spot, hour) if sid not in seen
        ]
        if not candidates:
            continue
        weights = [NATURE[sid].get("weight", 1) for sid in candidates]
        chosen = rng.choices(candidates, weights=weights, k=1)[0]
        seen.add(chosen)
        results.append((offset, chosen))
    return results
