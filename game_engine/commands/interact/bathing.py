"""指挥官在住所及公共设施洗浴。"""
from game_engine.activities.bathing import (
    BATH_COOLDOWN,
    HomeBath,
    PublicBath,
    SportsShower,
)
from game_engine.commands._commands import register_cmd
from game_engine.commands._common import new_source, source_proc
from game_engine.commands._context import CommandContext
from game_engine.data_pipeline.common_src_modify import common_src_modify
from game_engine.models.activity_route import is_activity_location
from game_engine.utils.text_color import c_resource_delta


def facility(world):
    """住所沿用已有卧室入口，公共地点根据地图标签判定。"""
    if world.player.location == {'region': 'home', 'node': 'bedroom'}:
        return HomeBath
    for cls in (PublicBath, SportsShower):
        if is_activity_location(world.player, cls):
            return cls
    return None


def can_bathe(world):
    return not world.is_training() and facility(world) is not None


def bath_label(world):
    cls = facility(world)
    cost = f' · {cls.fee}资金' if cls.fee else ''
    return f'{cls.activity_name}（{cls.duration_minutes}分钟{cost}）'


@register_cmd('bathe', '洗浴', '日常', can=can_bathe, needs_target=False)
def bathe(world, option=None):
    cls = facility(world)
    if cls is None or world.is_training():
        return []
    player = world.player
    ctx = CommandContext(world)
    if player.get_money() < cls.fee:
        ctx.say(f'资金不足，{cls.activity_name}需要{cls.fee}资金。')
        return ctx.result()
    if cls.fee:
        player.set_money(player.get_money() - cls.fee)
        ctx.say_block('work', f'资金-{cls.fee}（剩余{player.get_money()}）')
    ctx.say(f'{player.name}{cls.activity_name}。')
    stamina, energy = cls.resources
    ctx.recover(stamina, energy)
    ctx.say_block('stamina', f'{player.name} {c_resource_delta("体力", stamina)} {c_resource_delta("气力", energy)}')
    source = common_src_modify(new_source({'happiness_source': 3 * cls.duration_minutes}), player)
    ctx.say_source(source, player.name)
    source_proc(source, player, player, ctx, apply_mood=False)
    ctx.advance_time(cls.duration_minutes)
    player.set_cmd_cooldown('bathe', world.time_manager.get_total_minutes() + BATH_COOLDOWN)
    return ctx.result()
