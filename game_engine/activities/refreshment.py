"""商业街餐饮活动：饮品、小吃与甜品按商品动态注册为日常活动。"""

from typing import ClassVar

from game_engine.activities.daily import FoodActivity
from game_engine.managers import register_activity
from game_engine.models.refreshment import PRODUCTS, SHOP_TAGS, Refreshment
from game_engine.models.shipgirl import ShipGirl
from game_engine.models.activity_preferences import get_base_weight


class RefreshmentActivity(FoodActivity):
    """商业街餐饮活动基类：具体商品通过动态子类注入。"""

    # 商品定义，由动态子类以类属性提供
    product: ClassVar[Refreshment]

    def resource_totals(self, chara) -> tuple[int, int]:
        """整个消费期间的体力、气力变化量，委托给共享商品接口。"""
        return self.product.resource_totals(chara)

    def hunger_total(self, chara) -> int:
        return self.product.hunger_reduction

    def apply_effect(self, sg: ShipGirl) -> None:
        """正常完成时只判定心情，饥饿已分段结算。"""
        self.product.apply_completion(sg, apply_hunger=False)

    @classmethod
    def can_start(cls, sg: ShipGirl, hour: int) -> bool:
        """开始条件完全由商品自身判定，不额外限制时间段（固定日程由现有机制优先）。"""
        return cls.product.can_consume(sg)

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None) -> float:
        """获取活动权重：基础取配置值（默认0.15），下午、状态与偏好商品均有加成。"""
        product = cls.product
        # 基础权重取配置值（按 refreshment_<商品id> 查询），未配置时用默认0.15
        weight = get_base_weight(sg.id, "refreshment_" + product.id, 0.15)
        if hour is not None and 14 <= hour <= 17:
            weight += 0.35  # 下午茶时段更受欢迎
        max_energy = sg.get_max_energy()
        energy = sg.get_energy()
        mood = sg.get_mood()
        if product.kind == "drink" and max_energy > 0 and energy * 2 < max_energy:
            weight += 0.5  # 气力偏低时饮品更诱人
        elif product.kind == "snack" and sg.hungry >= 100:
            weight += 0.4  # 饥饿时小吃更想吃
        elif product.kind == "dessert" and mood <= 0:
            weight += 0.3  # 心情低落时甜品更能安慰
        if sg.id in product.preferred_ids:
            weight *= 2  # 偏好该商品类型的舰娘意愿加倍
        # 严重饥饿时优先解决正餐，非饮品吸引力下降
        if sg.hungry >= 300 and product.kind != "drink":
            weight *= 0.5
        if sg.location["region"] != "shop_street":
            weight *= 0.35  # 不在商业街时跨区前往意愿较低
        return max(weight, 0)


# 按商品动态注册活动：id = refreshment_<商品id>，其余行为由共享商品接口决定
for _product in PRODUCTS.values():
    _attrs = {
        "product": _product,
        "loc_tags": [SHOP_TAGS[_product.shop]],
        "duration_minutes": _product.minutes,
        "activity_name": _product.action,
    }
    _cls = type(
        f"Refreshment_{_product.id}",
        (RefreshmentActivity,),
        _attrs,
    )
    register_activity(f"refreshment_{_product.id}")(_cls)
