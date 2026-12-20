from random import randint
from typing import ClassVar

from game_engine.managers import register_activity
from game_engine.models.activity import Activity
from game_engine.models.shipgirl import ShipGirl
from game_engine.models.activity_preferences import get_base_weight
from game_engine.utils.text_color import c_recover


@register_activity("relax")
class Relax(Activity):
    """放松活动类"""
    loc_tags: ClassVar[list[str]] = ["CAN_SIT_LOC"]  # 可进行放松活动的地点标签
    weight = 1

    def __init__(self, id: str = "relax", start_time = None):
        super().__init__(id=id, start_time=start_time)
        self.duration = randint(60, 90)  # 放松活动持续时间(分钟)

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

    def tick(self, sg: ShipGirl, minutes: int):
        """放松活动进行中的处理逻辑"""
        mes = ""
        if minutes > 0:
            minutes = min(minutes, self.duration)
            # 每分钟恢复0.3%体力和0.5%气力，显示实际恢复量。
            stamina_recovery = int(sg.get_max_stamina() * 0.003 * minutes)
            energy_recovery = int(sg.get_max_energy() * 0.005 * minutes)
            # 直接显示原始计算恢复量（即使已满值也照常显示）
            before_stamina, before_energy = sg.get_stamina(), sg.get_energy()
            sg.set_stamina(before_stamina + stamina_recovery)
            sg.set_energy(before_energy + energy_recovery)
            # 更新活动持续时间
            self.duration = max(self.duration - minutes, 0)
            mes = f"{sg.name} 正在放松 " + c_recover(f"体力+{stamina_recovery} 气力+{energy_recovery}")
            if sg.id == "laffey":
                mes = f"{sg.name} 懒洋洋地躺在一边 " + c_recover(f"体力+{stamina_recovery} 气力+{energy_recovery}")
        return mes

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
