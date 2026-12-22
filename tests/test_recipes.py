"""料理配方、库存规划与品质计算。"""
from data.data_loader import load_items
from game_engine.models.cooking import (
    DISHES,
    QUALITY_NAMES,
    RECIPES,
    dish_quality,
    plan_ingredients,
)


def test_recipe_ingredients_reference_real_kitchen_supplies():
    items = load_items()
    supplies = {key for key, item in items.items() if item.get('kitchen_supply')}
    assert {'tea_black', 'tea_milk', 'rice', 'vegetable', 'chicken', 'seasoning'} <= supplies
    for key in supplies:
        assert items[key]['is_consumable'] and not items[key]['is_usable']
        assert items[key]['desc'] and items[key]['price'] > 0
    for key in ('rice', 'vegetable', 'chicken'):
        assert key + '_fine' in supplies
        assert items[key + '_fine']['price'] > items[key]['price']


def test_recipe_index_has_all_quality_tiers_and_consistent_servings():
    assert set(RECIPES) == {'rice_box', 'chicken_rice', 'stew', 'picnic_box'}
    assert QUALITY_NAMES == ('家常', '美味', '上等')
    items = load_items()
    for recipe in RECIPES.values():
        assert recipe.servings >= 2 and recipe.minutes > 0
        assert 0 < recipe.stamina_cost < recipe.energy_cost
        assert recipe.ingredients
        for key, count in recipe.ingredients.items():
            assert items[key]['kitchen_supply'] and count > 0
            assert key in ('rice', 'vegetable', 'chicken', 'seasoning')
        for quality in range(len(QUALITY_NAMES)):
            assert DISHES[f'dish_{recipe.id}_{quality}'] == (recipe, quality)


def test_plan_ingredients_preference_and_supplement():
    """优先使用指定品质，另一品质可以补齐。"""
    rice_box = RECIPES["rice_box"]
    assert plan_ingredients(
        rice_box, {"rice": 1, "rice_fine": 1, "vegetable": 1}, prefer_fine=False
    ) == {"rice": 1, "vegetable": 1}
    assert plan_ingredients(
        rice_box, {"rice": 1, "rice_fine": 1, "vegetable_fine": 1}, prefer_fine=True
    ) == {"rice_fine": 1, "vegetable_fine": 1}
    # 优先品质不足时用另一种补齐。
    assert plan_ingredients(
        rice_box, {"rice_fine": 1, "vegetable": 1}, prefer_fine=False
    ) == {"rice_fine": 1, "vegetable": 1}
    assert plan_ingredients(
        rice_box, {"rice": 1, "vegetable_fine": 1}, prefer_fine=True
    ) == {"rice": 1, "vegetable_fine": 1}
    # 需要 2 份时，优先用完优先品质后补齐其余部分。
    picnic = RECIPES["picnic_box"]
    inventory = {
        "rice": 1,
        "rice_fine": 1,
        "vegetable": 1,
        "chicken": 1,
        "seasoning": 1,
    }
    assert plan_ingredients(picnic, inventory, prefer_fine=True) == {
        "rice_fine": 1,
        "rice": 1,
        "vegetable": 1,
        "chicken": 1,
        "seasoning": 1,
    }
    assert plan_ingredients(picnic, inventory, prefer_fine=False) == {
        "rice": 1,
        "rice_fine": 1,
        "vegetable": 1,
        "chicken": 1,
        "seasoning": 1,
    }


def test_plan_ingredients_insufficient_and_seasoning():
    """任意食材不足时返回 None；调味料不能用其他品质替代。"""
    assert plan_ingredients(
        RECIPES["rice_box"], {"rice": 1}, prefer_fine=False
    ) is None
    assert plan_ingredients(
        RECIPES["chicken_rice"],
        {"rice": 1, "chicken": 1},
        prefer_fine=False,
    ) is None
    assert plan_ingredients(
        RECIPES["chicken_rice"],
        {"rice": 1, "chicken": 1, "seasoning": 0},
        prefer_fine=True,
    ) is None
    assert plan_ingredients(
        RECIPES["picnic_box"],
        {
            "rice": 1,
            "rice_fine": 1,
            "vegetable": 1,
            "chicken": 1,
            "seasoning": 1,
        },
        prefer_fine=False,
    ) is not None
    # 只有一份大米时不足 2 份要求。
    assert plan_ingredients(
        RECIPES["picnic_box"],
        {"rice": 1, "vegetable": 1, "chicken": 1, "seasoning": 1},
        prefer_fine=False,
    ) is None


def test_plan_ingredients_does_not_mutate_inventory():
    """规划食材时不修改传入库存。"""
    inventory = {"rice": 1, "rice_fine": 1, "vegetable": 1}
    snapshot = dict(inventory)
    plan_ingredients(RECIPES["rice_box"], inventory, prefer_fine=True)
    assert inventory == snapshot


def test_dish_quality():
    """品质按精选与等级规则分档，且总分不超过 2。"""
    # 无精选且等级不足。
    assert dish_quality({"rice": 1, "vegetable": 1}, 0) == 0
    assert dish_quality({"rice": 1, "vegetable": 1}, 1) == 0
    # 仅部分精选。
    assert dish_quality({"rice_fine": 1, "vegetable": 1}, 0) == 1
    assert dish_quality({"rice_fine": 1, "vegetable": 1}, 1) == 1
    # 主材料全部精选。
    assert dish_quality({"rice_fine": 1, "vegetable_fine": 1}, 0) == 2
    # 等级加分。
    assert dish_quality({"rice": 1, "vegetable": 1}, 2) == 1
    assert dish_quality({"rice": 1, "vegetable": 1}, 4) == 1
    assert dish_quality({"rice": 1, "vegetable": 1}, 5) == 2
    # 叠加后仍不超过 2。
    assert dish_quality({"rice_fine": 1, "vegetable": 1}, 5) == 2
    assert dish_quality({"rice_fine": 1, "vegetable_fine": 1}, 5) == 2
