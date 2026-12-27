from copy import deepcopy
from dataclasses import dataclass
from typing import ClassVar

from data.data_loader import load_player
from game_engine.models.character import Character


@dataclass
class Player(Character):
    """玩家类"""
    STARTING_OIL: ClassVar[int] = 6000
    player_data = load_player()
    id: str = player_data['id']
    name: str = player_data['name']
    money: int = 0
    diamonds: int = 0
    oil: int = STARTING_OIL
    hungry: int = 300  # 饥饿度（开局醒来时即为饥饿状态）

    DEFAULT_BODY_SLOTS: ClassVar[dict[str, int]] = {
        'hands': 2,
        'mouth': 1,
        'penis': 1,
        'ass': 1
    }

    def __post_init__(self):
        self.wake_time = deepcopy(self.player_data['wake_time'])
        self.location = deepcopy(self.player_data['location'])
        self.base = deepcopy(self.player_data['base'])
        self.abl = deepcopy(self.player_data['abl'])
        self.exp = deepcopy(self.player_data['exp'])
        self.juel = deepcopy(self.player_data['juel'])
        self.palam = deepcopy(self.player_data['palam'])
        self.talent = deepcopy(self.player_data['talent'])
        # 身体槽位
        self.body_slots = deepcopy(self.DEFAULT_BODY_SLOTS)
        super().__post_init__()

    def get_state(self):
        """返回玩家状态"""
        return {
            'name': self.name,
            'wake_time': self.wake_time,
            'location': self.location,
            'base': self.base,
            'abl': self.abl,
            'exp': self.exp,
            'talent_list': self.get_talent_list(),
            'talent_details': self.get_talent_details(),
            'money': self.money,
            'diamonds': self.diamonds,
            'oil': self.oil,
            'cflag': self.cflag,
            # 仅暴露布尔值，不暴露具体饥饿数值
            'can_eat': self.can_eat()
        }

    def set_money(self, value: int):
        """设置金钱"""
        self.money = max(0, value)

    def get_money(self):
        """获取金钱"""
        return self.money

    def set_diamonds(self, value: int) -> None:
        """钻石单独记账，不用资金补足差额。"""
        if type(value) is not int:
            raise TypeError('钻石数量必须是整数')
        self.diamonds = max(0, value)

    def get_diamonds(self) -> int:
        return self.diamonds

    def set_oil(self, value: int) -> None:
        """全港共用一份石油，出击前由战斗管理器检查余额。"""
        if type(value) is not int:
            raise TypeError('石油数量必须是整数')
        self.oil = max(0, value)

    def get_oil(self) -> int:
        return self.oil

    def can_eat(self) -> bool:
        """是否可以吃饭（饥饿度达到180及以上）"""
        return self.hungry >= 180
