"""角色自由活动基础权重配置：从 data/activity_preferences.json 读取各舰娘对各类活动的基础权重。"""

import json
import math

from data.data_loader import DATA_DIR


def _load_preferences() -> dict[str, dict[str, float]]:
    """加载活动偏好配置 {舰娘ID: {活动ID: 非负浮点基准权重}}。

    文件缺失直接抛 FileNotFoundError；格式错误抛出带角色/活动ID的 ValueError。
    """
    with open(DATA_DIR / "activity_preferences.json", "r", encoding="utf-8") as f:
        raw = json.load(f)
    if not isinstance(raw, dict):
        raise ValueError("activity_preferences.json 根对象必须是 {舰娘ID: {活动ID: 权重}} 字典")
    preferences: dict[str, dict[str, float]] = {}
    for shipgirl_id, activities in raw.items():
        if not isinstance(shipgirl_id, str) or not isinstance(activities, dict):
            raise ValueError(f"舰娘 {shipgirl_id!r} 的偏好必须是活动ID到权重的字典")
        weights: dict[str, float] = {}
        for activity_id, value in activities.items():
            # bool 是 int 的子类，需显式排除；权重必须是非负有限数值
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"舰娘 {shipgirl_id} 的活动 {activity_id} 权重必须是数字")
            weight = float(value)
            if not math.isfinite(weight) or weight < 0:
                raise ValueError(f"舰娘 {shipgirl_id} 的活动 {activity_id} 权重必须是非负有限数值")
            weights[activity_id] = weight
        preferences[shipgirl_id] = weights
    return preferences


# 模块加载时读取一次，之后所有查询共用同一份配置
ACTIVITY_PREFERENCES: dict[str, dict[str, float]] = _load_preferences()


def get_base_weight(shipgirl_id: str, activity_id: str, default: float) -> float:
    """获取舰娘对某活动的基础权重：有配置则用配置值，缺少条目时返回传入的默认基础值。"""
    return ACTIVITY_PREFERENCES.get(shipgirl_id, {}).get(activity_id, default)