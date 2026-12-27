from dataclasses import dataclass, field
from typing import Any, ClassVar, Literal

from config.attr_defs import ATTR_DEFS
from config.base_config import MAX_EMOTION, MAX_RATIONALITY, MIN_EMOTION
from config.mood_config import MOOD_BAD, MOOD_BLISS, MOOD_COLORS, MOOD_LABELS
from config.talent_config import RELATIONSHIP
from game_engine.models.character import Character


ShipRarity = Literal['N', 'R', 'SR', 'SSR', 'UR', 'PR', 'DR']


@dataclass
class ShipGirl(Character):
    """舰娘类"""

    favor: int = 0  # 好感度
    trust: int = 0  # 信赖度
    mark: dict[str, int] = field(default_factory=dict)  # 刻印
    talk_fatigue: int = 0  # 会话疲劳值
    is_talk_fatigue: bool = False  # 是否会话疲劳
    home_access_granted: bool = False  # 住所已永久向玩家解锁
    good_mood_days: int = 0  # 日终好心情累计，不要求连续
    mood_counted_day: int = 0
    meal_trip: str | None = None  # 临时离队用餐，保留原同行约定以便步行归队
    follow_until: int | None = None  # 普通同行截止的绝对游戏分钟，不影响秘书舰和约会
    awake_until: int | None = None  # 被主动叫醒后本次睡眠时段保持清醒的截止绝对游戏分钟
    schedule: dict[str, Any] = field(default_factory=dict)  # 作息时间表
    color: str = '#ffffff'
    armor_type: str | None = None  # 读取舰娘的基础装甲，独立于舰种与存档内的素质
    rarity: ShipRarity | None = None  # 原生稀有度，由舰娘配置提供，改造和皮肤不改变此值
    combat_level: int = 1
    retrofitted: bool = False
    effective_ship_type: str | None = None
    effective_rarity: ShipRarity | None = None
    HUNGRY_THRESHOLD: ClassVar[int] = 300
    DEFAULT_BODY_SLOTS: ClassVar[dict[str, int]] = {
        'hands': 2,
        'mouth': 1,
        'breasts': 2,
        'clitoris': 1,
        'vagina': 1,
        'ass': 1,
        'feet': 2
    }

    def __post_init__(self):
        from copy import deepcopy
        super().__post_init__()
        # 身体槽位
        self.body_slots = deepcopy(self.DEFAULT_BODY_SLOTS)

    def _relationship_reference(self) -> dict[str, str | int]:
        """资料页参考下一阶段门槛，达到爱或誓约后沿用最高自动阶段。"""
        names = ATTR_DEFS['talent']['relationship']['value']
        raw = str(self.talent.get('relationship', '0'))
        current = int(raw) if raw in names else 0
        target = str(min(current + 1, max(map(int, RELATIONSHIP))))
        return {'name': names[target], **RELATIONSHIP[target]}

    def get_state(self):
        """返回舰娘状态"""
        return {
            "id": self.id,
            "name": self.name,
            "color": self.color,
            "favor": self.favor,
            "trust": self.trust,
            "relationship_reference": self._relationship_reference(),
            "base": self.base,
            "abl": self.abl,
            "cflag": self.cflag if not self.meal_trip else {
                **self.cflag, 'following': False, 'dating_following': False, 'secretary_ship_following': False,
            },
            "exp": self.exp,
            "palam": self.palam,
            "palam_lv": self.palam_lv,
            "talent": self.get_talent_list(),
            "talent_details": self.get_talent_details(),
            "armor_type": self.armor_type,
            "rarity": self.rarity,
            "combat_level": self.combat_level,
            "retrofitted": self.retrofitted,
            "effective_ship_type": self.effective_ship_type,
            "effective_rarity": self.effective_rarity or self.rarity,
            "schedule": self.schedule,
            "mood": self.get_mood(),
            "mood_label": self.get_mood_label(),
            "mood_color": self.get_mood_color(),
            "hungry": self.hungry,
            "is_hungry": self.is_hungry(),
        }

    def get_emotion(self):
        """获取情绪值"""
        return self.base.get("emotion", MIN_EMOTION)

    def set_emotion(self, value: int):
        """设置情绪值"""
        self.base['emotion'] = min(max(value, 0), MAX_EMOTION)

    def emotion_natural_change(self, dt: int):
        """情绪自然变化"""
        emotion = self.get_emotion()
        self.set_emotion(emotion - dt * 4 * (emotion + 500) // 500)

    def reset_emotion(self):
        """重置情绪值"""
        self.set_emotion(MIN_EMOTION)

    def get_rationality(self):
        """获取理性值"""
        return self.base.get("rationality", MAX_RATIONALITY)

    def set_rationality(self, value: int):
        """设置理性值"""
        self.base['rationality'] = min(max(value, 0), MAX_RATIONALITY)

    def rationality_natural_change(self, dt: int):
        """理性自然变化"""
        rationality = self.get_rationality()
        self.set_rationality(rationality + dt * (MAX_RATIONALITY + 500) // (rationality + 500))

    def reset_rationality(self):
        """重置理性值"""
        self.set_rationality(MAX_RATIONALITY)

    def get_mood(self) -> int:
        """获取心情值"""
        return self.base.get("mood", 0)

    def set_mood(self, value: int):
        """设置心情值"""
        value = min(max(value, MOOD_BAD), MOOD_BLISS)
        self.base['mood'] = value

    def get_mood_label(self) -> str:
        """获取心情标签"""
        return MOOD_LABELS[self.get_mood()]

    def get_mood_color(self) -> str:
        """获取心情颜色"""
        return MOOD_COLORS.get(self.get_mood(), '')

    def apply_mood_change(self, value: int):
        """应用心情变化"""
        self.set_mood(self.get_mood() + value)

    def mood_natural_change(self, dt: int):
        """心情自然变化"""
        from game_engine.data_pipeline.mood.mood_calc import mood_natural_change
        mood_natural_change(self, dt)

    def is_sleeping(self) -> bool:
        """是否正在睡觉"""
        return self.cflag.get("sleeping", False)

    def is_working(self) -> bool:
        """是否正在工作"""
        return self.cflag.get("working", False)

    def has_follow_assignment(self) -> bool:
        """是否仍有有效的同行约定（包括临时离队用餐）。"""
        return (
            self.cflag.get("following", False)
            or self.cflag.get("secretary_ship_following", False)
            or self.cflag.get("dating_following", False)
        )

    def is_following(self) -> bool:
        """临时离队期间不会随指挥官同步移动。"""
        return not self.meal_trip and self.has_follow_assignment()

    def is_resting(self) -> bool:
        """是否正在休息"""
        return self.cflag.get("resting", False)

    def talk_fatigue_decay(self, dt: int):
        """会话疲劳值衰减"""
        self.talk_fatigue = max(self.talk_fatigue - dt, 0)

    def is_hungry(self) -> bool:
        """是否处于饥饿状态（饥饿度达到300及以上）"""
        return self.hungry >= self.HUNGRY_THRESHOLD
