"""单条玩家指令内的活动数值汇总，保留活动实例和参与者身份。"""
from __future__ import annotations

from game_engine.utils.text_color import c_resource_delta


class ActivityProgress(str):
    """兼容原有 tick 的字符串接口。保留原始数值，汇总时不反解析颜色或角色名。"""

    def __new__(cls, activity, actor_id: str, label: str, changes: dict[str, int],
                details: tuple[str, ...] = ()):
        values = [c_resource_delta(name, value) for name, value in changes.items() if value]
        parts = [label, *values] if values else []
        line = super().__new__(cls, ' '.join((*parts, *details)))
        line.key = (activity, actor_id)
        line.label = label
        line.changes = changes
        line.details = details
        return line

    def extend(self, changes: dict[str, int], *details: str) -> ActivityProgress:
        """同一轮的分段数值相加，钓获和新发现按原顺序保留。"""
        totals = self.changes.copy()
        for name, amount in changes.items():
            totals[name] = totals.get(name, 0) + amount
        return ActivityProgress(*self.key, self.label, totals, self.details + details)


def summarize_progress(events: list[str]) -> list[str]:
    """每轮活动的每个角色只留一行持续变化，不跨轮合并同名活动。"""
    lines = []
    positions = {}
    for event in events:
        if isinstance(event, ActivityProgress):
            if event.key in positions:
                i = positions[event.key]
                lines[i] = lines[i].extend(event.changes, *event.details)
                continue
            positions[event.key] = len(lines)
        lines.append(event)
    return [str(line) for line in lines]
