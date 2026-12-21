"""商业街餐饮商品定义与共用效果。"""

import json
from dataclasses import dataclass

from data.data_loader import DATA_DIR
from game_engine.data_pipeline.mood.mood_calc import apply_activity_completion_mood
from game_engine.models.shipgirl import ShipGirl


@dataclass(frozen=True)
class Refreshment:
    """一件可购买的餐饮商品（数据来自 data/refreshments.json）。"""

    id: str
    shop: str  # 所属店铺：cafe/snack_shop/dessert_shop
    name: str
    kind: str  # 种类：drink/snack/dessert
    price: int
    minutes: int  # 制作/食用耗时（分钟）
    min_hunger: int  # 可消费的最低饥饿值
    hunger_reduction: int  # 进食降低的饥饿值
    stamina_pct: int  # 恢复体力百分比（0~100）
    energy_pct: int  # 回复气力百分比（0~100）
    preferred_ids: tuple[str, ...]  # 偏好该商品的舰娘 id 列表

    @property
    def action(self) -> str:
        """动作文本：喝或吃 + 商品名。"""
        verb = '喝' if self.kind == 'drink' else '吃'
        return f'{verb}{self.name}'

    def can_consume(self, chara) -> bool:
        """判断角色当前饥饿值是否达到消费门槛。"""
        return chara.hungry >= self.min_hunger

    def resource_totals(self, chara) -> tuple[int, int]:
        """按百分比换算实际恢复的体力与气力数值。"""
        stamina = chara.get_max_stamina() * self.stamina_pct // 100
        energy = chara.get_max_energy() * self.energy_pct // 100
        return stamina, energy

    def apply_completion(self, chara, *, apply_hunger: bool = True) -> None:
        """完成食用：降低饥饿（不低于 0），舰娘同步按活动完成概率判定心情变化。

        注意：此处不直接恢复体力与气力，由调用方另行结算。
        """
        if apply_hunger:
            chara.hungry = max(0, chara.hungry - self.hunger_reduction)
        if isinstance(chara, ShipGirl):
            apply_activity_completion_mood(chara)


def _load_products() -> dict[str, Refreshment]:
    """从 data/refreshments.json 加载全部商品定义。"""
    with open(DATA_DIR / 'refreshments.json', 'r', encoding='utf-8') as f:
        raw = json.load(f)
    return {
        pid: Refreshment(
            id=pid,
            shop=item['shop'],
            name=item['name'],
            kind=item['kind'],
            price=item['price'],
            minutes=item['minutes'],
            min_hunger=item['min_hunger'],
            hunger_reduction=item['hunger_reduction'],
            stamina_pct=item['stamina_pct'],
            energy_pct=item['energy_pct'],
            preferred_ids=tuple(item.get('preferred_ids', [])),
        )
        for pid, item in raw.items()
    }


# 商品索引：{商品 id: Refreshment}
PRODUCTS: dict[str, Refreshment] = _load_products()

# 店铺 -> 地图位置索引变量名（对应 config/map_config.py 中的 CAN_*_LOC）
SHOP_TAGS: dict[str, str] = {
    'cafe': 'CAN_CAFE_LOC',
    'snack_shop': 'CAN_SNACK_SHOP_LOC',
    'dessert_shop': 'CAN_DESSERT_SHOP_LOC',
}
