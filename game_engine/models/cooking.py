"""料理配方纯数据模型。"""

import json
from dataclasses import dataclass, field

from data.data_loader import DATA_DIR

# 菜谱只列普通食材编号。调味料等无精选档的材料不能替代。
_FINE = {item: item + '_fine' for item in ('rice', 'vegetable', 'chicken')}


@dataclass(frozen=True)
class Recipe:
    """一份菜谱定义。"""

    id: str
    name: str
    servings: int
    minutes: int
    stamina_cost: int
    energy_cost: int
    ingredients: dict[str, int] = field(default_factory=dict)
    portable: bool = False


def _load_recipes() -> dict[str, Recipe]:
    """从 data/recipes.json 加载全部菜谱定义。"""
    with open(DATA_DIR / "recipes.json", "r", encoding="utf-8") as f:
        raw = json.load(f)
    return {
        rid: Recipe(
            id=rid,
            name=item["name"],
            servings=item["servings"],
            minutes=item["minutes"],
            stamina_cost=item["stamina_cost"],
            energy_cost=item["energy_cost"],
            ingredients=dict(item["ingredients"]),
            portable=item["portable"],
        )
        for rid, item in raw.items()
    }


# 菜谱索引：{菜谱 id: Recipe}
RECIPES: dict[str, Recipe] = _load_recipes()

# 品质名称：索引与 dish_quality 的返回值对应。
QUALITY_NAMES: tuple[str, ...] = ("家常", "美味", "上等")

# 菜品索引：{dish_{菜谱 id}_{品质等级}: (菜谱, 品质等级)}
DISHES: dict[str, tuple[Recipe, int]] = {
    f"dish_{rid}_{quality}": (recipe, quality)
    for rid, recipe in RECIPES.items()
    for quality in range(len(QUALITY_NAMES))
}


def plan_ingredients(
    recipe: Recipe, inventory: dict[str, int], prefer_fine: bool
) -> dict[str, int] | None:
    """按品质偏好规划食材消耗，不修改库存。

    优先使用指定品质，另一品质可补齐；调味料仅使用普通调味料。
    任意一种食材不足时返回 None。
    """
    used: dict[str, int] = {}
    for item_id, needed in recipe.ingredients.items():
        choices = (item_id, _FINE[item_id]) if item_id in _FINE else (item_id,)
        for candidate in reversed(choices) if prefer_fine else choices:
            amount = min(needed, inventory.get(candidate, 0))
            if amount > 0:
                used[candidate] = amount
                needed -= amount
            if not needed:
                break
        if needed:
            return None
    return used


def dish_quality(used: dict[str, int], level: int) -> int:
    """精选主料混用加一档、全部精选加两档，料理等级达到 2 和 5 各加一档。"""
    fine = any(used.get(key, 0) > 0 for key in _FINE.values())
    plain = any(used.get(key, 0) > 0 for key in _FINE)
    score = int(fine) + int(fine and not plain) + int(level >= 2) + int(level >= 5)
    return min(score, len(QUALITY_NAMES) - 1)
