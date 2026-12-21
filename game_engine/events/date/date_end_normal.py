from __future__ import annotations
from typing import TYPE_CHECKING

from game_engine.commands._common import say_chara_line
from game_engine.events._base import BaseEvent, register_event
from game_engine.events._enums import EventTrigger
from game_engine.utils.text_color import c_dialogue

if TYPE_CHECKING:
    from world import World
    from game_engine.commands._context import CommandContext
    from game_engine.models.shipgirl import ShipGirl


@register_event
class DateEndNormalEvent(BaseEvent):
    """约会归途通常道别事件：根据综合约会得分分档进行反馈道别（兜底事件）"""
    event_id = "date_end_normal"
    name = "约会通常道别"
    trigger = EventTrigger.DATE_END
    priority = 0
    exclusive = True
    once = False

    def can_trigger(
        self,
        world: World,
        ctx: CommandContext,
        target: ShipGirl | None = None,
        **kwargs
    ) -> bool:
        return target is not None

    def execute(
        self,
        world: World,
        ctx: CommandContext,
        target: ShipGirl | None = None,
        **kwargs
    ) -> bool:
        if target is None:
            return False

        score = kwargs.get('score', 0)
        time_out = kwargs.get('time_out', False)

        if time_out:
            outcome = 'timeout'
            ctx.say("时间已经这么晚了，约会也到了结束的时候。")
            fallback = "「虽然有点舍不得，不过今天就先到这里吧。下次再见。」"
        elif score >= 350:
            outcome = 'satisfied'
            ctx.say(f"{target.name}对这次约会感到心满意足。")
            fallback = "「今天玩得很开心！谢谢指挥官，下次也一起出来吧。」"
        elif score >= 150:
            outcome = 'normal'
            ctx.say(f"这次约会让{target.name}感到很充实。")
            fallback = "「今天过得很充实呢。指挥官也记得好好休息。」"
        else:
            outcome = 'tired'
            ctx.say(f"{target.name}显得有些疲倦。")
            fallback = "「有点累了呢，那今天就到这里吧。」"

        # 地文保留实际约会反馈，角色专属对白与通用对白只选择一种。
        if not say_chara_line(target, ctx, 'date_end', outcome=outcome):
            ctx.say(c_dialogue(fallback, target.color))
        return True
