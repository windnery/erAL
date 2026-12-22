from typing import ClassVar

from game_engine.managers import register_activity
from game_engine.activities.daily import DailyActivity
from game_engine.models.shipgirl import ShipGirl
from game_engine.models.activity_preferences import get_base_weight
from game_engine.models.rest import is_sofa_rest_location


@register_activity("relax")
class Relax(DailyActivity):
    """放松活动类"""
    loc_tags: ClassVar[list[str]] = ["CAN_SIT_LOC"]  # 可进行放松活动的地点标签
    weight = 1

    activity_name = "放松"
    duration_minutes = (60, 90)

    def __init__(self, id: str = "relax", start_time=None):
        super().__init__(id, start_time)

    def on_start(self, sg: ShipGirl):
        """放松活动开始时的处理逻辑"""
        if sg.id == "laffey":
            return f"{sg.name} 的眼睛要睁不开了…开始寻找休息点zzz……"
        return f"{sg.name} 准备坐下来放松"

    def on_end(self, sg: ShipGirl):
        """放松活动结束时的处理逻辑"""
        if sg.id == "laffey":
            return f"{sg.name} 总算是恢复了活力…大概…"
        return f"{sg.name} 结束了放松"

    def resource_totals(self, chara) -> tuple[int, int]:
        return self.resource_delta(chara, 0, self.total_duration)

    def resource_delta(self, chara, elapsed: int, minutes: int) -> tuple[int, int]:
        """用累计差值结算，沙发上每分钟的恢复额外增加 20%。"""
        factor = 12 if is_sofa_rest_location(chara.location['region'], chara.location['node']) else 10
        return (
            self.progress_delta(chara.get_max_stamina() * 3 * factor, elapsed, minutes, 10000),
            self.progress_delta(chara.get_max_energy() * 5 * factor, elapsed, minutes, 10000),
        )

    def tick(self, sg: ShipGirl, minutes: int):
        message = super().tick(sg, minutes)
        if sg.id == "laffey" and message:
            return message.replace(f"{sg.name} 正在放松", f"{sg.name} 懒洋洋地躺在一边")
        return message

    @classmethod
    def get_weight(cls, sg: ShipGirl, hour: int | None = None):
        """获取活动权重"""
        # 体力和气力低于50%权重增加
        stamina_ratio = sg.get_stamina() / sg.get_max_stamina()
        energy_ratio = sg.get_energy() / sg.get_max_energy()
        # 基础权重取配置值（拉菲等角色由 activity_preferences.json 提供加成），未配置时用类默认值
        weight = get_base_weight(sg.id, "relax", cls.weight)
        if stamina_ratio < 0.3 or energy_ratio < 0.3:
            weight += 3
        elif stamina_ratio < 0.5 or energy_ratio < 0.5:
            weight += 2
        elif stamina_ratio < 0.7 or energy_ratio < 0.7:
            pass
        else:
            weight -= 1
        return weight

    def get_description(self, sg: ShipGirl):
        """获取活动描述"""
        if sg.id == "laffey":
            return f"{sg.name} 正在打哈欠zzz…"
        return f"{sg.name} 正在放松"
