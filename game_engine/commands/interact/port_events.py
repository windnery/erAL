"""主动参加的事件沿用指令菜单，选中时复核当天的实际条件。"""
from game_engine.commands._commands import register_cmd
from game_engine.commands._context import CommandContext
from game_engine.events._base import EVENT_REGISTRY
from game_engine.events._enums import EventTrigger


def _available(world, trigger, npc=None):
    for cls in EVENT_REGISTRY[trigger]:
        event = cls()
        if world.event_manager.matches(event, npc) and event.can_trigger(world, None, target=npc):
            return True
    return False


def can_festival(world):
    return _available(world, EventTrigger.FESTIVAL)


def can_photo(world, npc):
    return _available(world, EventTrigger.PHOTO, npc)


@register_cmd('festival', '参加节日活动', '日常', can=can_festival, needs_target=False)
def festival(world, option=None):
    ctx = CommandContext(world)
    if world.event_manager.trigger(EventTrigger.FESTIVAL, ctx):
        return ctx.result()
    return []


@register_cmd('commemorate', '纪念合影', '日常', can=can_photo)
def commemorate(world, option):
    npc = world.npc_manager.shipgirls.get(option) if isinstance(option, str) else None
    ctx = CommandContext(world)
    if npc and world.event_manager.trigger(EventTrigger.PHOTO, ctx, target=npc):
        return ctx.result()
    return []
