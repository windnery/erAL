"""外出活动指令：单人及共同参与。"""
from __future__ import annotations

from typing import TYPE_CHECKING

from game_engine.activities.nature import NatureWatch, record_sightings
from game_engine.activities.outing import OUTINGS, Instrument, Karaoke, Outing
from game_engine.activities.outing_conditions import outing_restriction
from game_engine.commands._common import favor_trust_proc, new_source, source_proc
from game_engine.data_pipeline.common_src_modify import command_source
from game_engine.data_pipeline.practice import apply_practice_bonus, practice
from game_engine.models.activity_route import is_activity_location
from game_engine.utils.text_color import c_resource_delta

from .._commands import register_cmd
from .._context import CommandContext
from .activity_together import _joinable

if TYPE_CHECKING:
    from game_engine.models.shipgirl import ShipGirl
    from world import World


def _apply_resources(ctx: CommandContext, stamina_delta: int, energy_delta: int) -> None:
    """结算玩家资源：负值消耗，正值恢复并展示。"""
    if stamina_delta < 0 or energy_delta < 0:
        ctx.consume(stamina=max(0, -stamina_delta), energy=max(0, -energy_delta))
    parts = []
    if stamina_delta > 0:
        parts.append(c_resource_delta("体力", stamina_delta))
    if energy_delta > 0:
        parts.append(c_resource_delta("气力", energy_delta))
    if parts:
        ctx.recover(stamina=max(0, stamina_delta), energy=max(0, energy_delta))
        ctx.say_block("stamina", f"{ctx.world.player.name} " + " ".join(parts))


def _settle_source(ctx: CommandContext, chara, activity: Outing, minutes: int, *,
                   is_npc: bool = False, listener_only: bool = False) -> None:
    """按剩余时长比例结算互动来源。"""
    raw = {name: value * minutes // activity.total_duration for name, value in activity.source.items()}
    if is_npc:
        raw["love_source"] = raw.get("love_source", 0) + 2 * minutes
    source = command_source(new_source(raw), chara, ctx.world.player, minutes,
                            social=is_npc and not listener_only)
    if activity.practice_skill and not listener_only:
        apply_practice_bonus(source, chara, activity.practice_skill)
    label = f"{chara.name}（{minutes}分钟）" if is_npc and isinstance(activity, Karaoke) else chara.name
    ctx.say_source(source, label)
    source_proc(source, chara, chara, ctx, apply_mood=False)
    if is_npc:
        favor_trust_proc(source, chara, ctx)


def _participate(world: World, activity: Outing, npc: ShipGirl | None = None):
    """保留原节目和时间，单独记录玩家亲身参与的这一段。"""
    minutes = activity.duration
    start = world.time_manager.get_total_minutes()
    spot = world.player.location['node']
    ctx = CommandContext(world)
    who = world.player.name
    if npc:
        who += f"和{npc.name}一起"
    elif not isinstance(activity, Karaoke):
        who += "独自"
    ctx.say(f"{who}{activity.activity_name}{activity.detail()}。")
    _apply_resources(ctx, *activity.resource_delta(world.player, 0, minutes))
    if isinstance(activity, (Karaoke, Instrument)):
        with world.npc_manager.observe_room(minutes) as audience:
            ctx.advance_time(minutes)
    else:
        ctx.advance_time(minutes)
    if isinstance(activity, NatureWatch):
        ctx.say(*record_sightings(world, spot, start, minutes))
    if activity.practice_skill:
        _, message = practice(world.player, activity.practice_skill, minutes)
        ctx.say_exp(message)
    _settle_source(ctx, world.player, activity, minutes)
    if isinstance(activity, Instrument):
        ctx.say_block('exp', world.collection.repertoire.play(activity.piece(), minutes))
    if isinstance(activity, (Karaoke, Instrument)):
        # 合唱对象也在同一份名单中，旁听不影响原活动、资源消耗或日程。
        for sg_id, heard in audience.items():
            if heard > 0:
                listener = world.npc_manager.shipgirls[sg_id]
                _settle_source(ctx, listener, activity, heard, is_npc=True, listener_only=listener is not npc)
    elif npc is not None:
        _settle_source(ctx, npc, activity, minutes, is_npc=True)
    return ctx.result()


def register_outing(key: str, cls: type[Outing]) -> None:
    """注册单个外出活动的单人及共同指令。"""
    def can_solo(world: World) -> bool:
        return (not world.is_training() and is_activity_location(world.player, cls)
                and not outing_restriction(key, world.player, world.time_manager)
                and cls.can_start(world.player, world.time_manager.hour))

    def can_together(world: World, npc: ShipGirl) -> bool:
        if world.is_training() or not is_activity_location(world.player, cls):
            return False
        if outing_restriction(key, world.player, world.time_manager):
            return False
        if not _joinable(world, npc, key):
            return False
        activity = world.activity_manager.activities.get(npc.id)
        if not isinstance(activity, cls):
            return False
        minutes = activity.duration
        return (activity.can_afford(world.player, 0, minutes)
                and activity.can_afford(npc, activity.total_duration - minutes, minutes))

    @register_cmd(key, cls.activity_name, "日常", can=can_solo, needs_target=False)
    def _outing_solo(world: World, option=None):
        if not can_solo(world):
            return []
        return _participate(world, cls(key, world.time_manager.get_total_minutes()))

    @register_cmd(key + "_together", "一起" + cls.activity_name, "日常", can=can_together)
    def _outing_together(world: World, option: str):
        if type(option) is not str or not option:
            return []
        npc = world.npc_manager.shipgirls.get(option)
        if npc is None or not can_together(world, npc):
            return []
        return _participate(world, world.activity_manager.activities[npc.id], npc)


def can_listen(world, npc):
    return (not world.is_training() and is_activity_location(world.player, Instrument)
            and _joinable(world, npc, 'instrument') and world.player.get_stamina() > 100)


@register_cmd('listen_instrument', '旁听演奏', '日常', can=can_listen)
def listen_instrument(world, option):
    npc = world.npc_manager.shipgirls.get(option)
    if not npc or not can_listen(world, npc):
        return []
    ctx = CommandContext(world)
    activity = world.activity_manager.activities[npc.id]
    minutes = activity.duration
    ctx.say(f'旁听{npc.name}的演奏{activity.detail()}，还剩{minutes}分钟。')
    ctx.advance_time(minutes)
    source = new_source({'happiness_source': 2 * minutes})
    ctx.say_source(source, world.player.name)
    source_proc(source, world.player, world.player, ctx)
    return ctx.result()


for _key, _cls in OUTINGS.items():
    register_outing(_key, _cls)
register_outing(NatureWatch.key, NatureWatch)
