from __future__ import annotations
from typing import TYPE_CHECKING
from random import randint

from config.map_config import CAN_EAT_LOC, CAN_PICNIC_LOC, NAP_LOC, SLEEP_LOC, WORK_LOC
from game_engine.commands._commands import register_cmd
from game_engine.activities.daily import Eat
from game_engine.commands._common import work_abl_modifier
from game_engine.commands._context import CommandContext
from data.time.time_data import COMMAND_TIME_DATA
from game_engine.data_pipeline.exp_calc import exp_calc
from game_engine.models.cooking import DISHES
from game_engine.models.rest import player_nap_tier, player_nap_totals
from game_engine.utils.text_color import c_resource_delta

if TYPE_CHECKING:
    from world import World


def can_nap(world: World, npc=None):
    """判断是否可以小睡"""
    player = world.player
    if player.location['region'] not in NAP_LOC:
        return False
    if player.location['node'] not in NAP_LOC[player.location['region']]:
        return False
    if player.is_dating():
        return False
    return True

def can_sleep(world: World, npc=None):
    """判断是否可以睡觉"""
    player = world.player
    if player.location['region'] not in SLEEP_LOC:
        return False
    if player.location['node'] not in SLEEP_LOC[player.location['region']]:
        return False
    if player.is_dating():
        return False
    return True

def regular_meal_location(world: World) -> bool:
    """日常餐点和自制热菜共用原有就餐地点。"""
    loc = world.player.location
    return loc['node'] in CAN_EAT_LOC.get(loc['region'], ())


def available_dishes(world: World, portions: int = 1):
    """户外野餐点只允许使用便当，不会凭空产生普通餐点。"""
    loc = world.player.location
    regular = regular_meal_location(world)
    if not regular and loc['node'] not in CAN_PICNIC_LOC.get(loc['region'], []):
        return {}
    return {key: count for key, count in world.item_manager.items.items()
            if key in DISHES and count >= portions and (regular or DISHES[key][0].portable)}


def can_eat_player(world: World, npc=None):
    """玩家需满足原有饥饿和约会条件，邀请时另查份数。"""
    return (world.player.can_eat() and not world.player.is_dating() and not world.is_training()
            and (regular_meal_location(world) or bool(available_dishes(world, 2 if npc else 1))))


def can_work(world: World, npc=None):
    """判断是否可以工作"""
    player = world.player
    if player.location['region'] not in WORK_LOC:
        return False
    if player.location['node'] not in WORK_LOC[player.location['region']]:
        return False
    if world.work_manager.works <= 0:
        return False
    if world.player.is_energy_empty():
        return False
    if player.is_dating():
        return False
    return True

@register_cmd('nap', '小睡', '日常', can=can_nap, needs_target=False)
def nap(world: World, option=None):
    """小睡"""
    ctx = CommandContext(world)
    player = world.player

    # 按实际位置判断设施档位。
    tier = player_nap_tier(player.location['region'], player.location['node'])
    percent = world.home_life.rest_percent(player.location, world.time_manager.get_total_minutes())
    if tier == 'bed':
        ctx.say(f"{player.name}在床上躺下……")
    elif tier == 'sofa':
        ctx.say(f"{player.name}在沙发上躺下……")
    else:
        ctx.say(f"{player.name}在长椅上坐下……")

    # 推进时间
    ctx.advance_time(COMMAND_TIME_DATA['nap'])

    # 回复体力和气力（完整 30 分钟按档位固定比例）
    stamina_recovered, energy_recovered = player_nap_totals(
        player.get_max_stamina(), player.get_max_energy(), tier)
    if percent != 100:
        ctx.say(f'房间环境使本次小睡的恢复量调整为平时的{percent}%。')
        stamina_recovered = stamina_recovered * percent // 100
        energy_recovered = energy_recovered * percent // 100
    ctx.recover(stamina=stamina_recovered, energy=energy_recovered)

    ctx.say_block(
        'stamina',
        f'{player.name} {c_resource_delta("体力", stamina_recovered)} '
        f'{c_resource_delta("气力", energy_recovered)}',
    )
    return ctx.result()


@register_cmd('sleep', '睡觉', '日常', can=can_sleep, needs_target=False)
def sleep(world: World, option=None):
    """睡觉"""
    # 调用settle_day方法进行日终结算
    mes = world.settle_day(sleep=True)
    return mes


@register_cmd('eat', '吃饭', '日常', can=can_eat_player, needs_target=False)
def eat(world: World, option=None):
    """吃饭"""
    if option is not None or not can_eat_player(world) or not regular_meal_location(world):
        return []
    ctx = CommandContext(world)
    player = world.player

    ctx.say(f"{player.name}享用餐点……")

    # 推进时间（单独用餐固定30分钟）
    minutes = COMMAND_TIME_DATA['eat']
    meal_end = world.time_manager.get_total_minutes() + minutes
    ctx.advance_time(minutes)

    # 复用吃饭活动的恢复量：体力10%、气力20%（原始计算值，按上限截断）
    stamina_total, energy_total = Eat.resource_totals(player)
    ctx.recover(stamina=stamina_total, energy=energy_total)

    # 用餐结束时清零饥饿，保留可能发生的后续强制休息时间。
    player.hungry = 0
    player.hunger_natural_change(world.time_manager.get_total_minutes() - meal_end)

    ctx.say_block(
        'stamina', f'{player.name} {c_resource_delta("体力", stamina_total)} '
        f'{c_resource_delta("气力", energy_total)}',
    )
    return ctx.result()


@register_cmd('work', '工作', '日常', can=can_work, needs_target=False)
def work(world: World, option=None):
    """工作"""
    ctx = CommandContext(world)
    work_manager = world.work_manager

    ctx.say("埋头认真工作……")

    # 推进时间
    ctx.advance_time(COMMAND_TIME_DATA['work'])

    # 做工作
    works = randint(120, 180)
    work_abl = world.player.abl['work_abl']
    # abl加成
    works = work_abl_modifier(work_abl, works)
    work_manager.do_work(works)

    # 消耗体力和气力
    stamina_cost = 150
    energy_cost = 200
    ctx.consume(stamina_cost, energy_cost, world.player)
    ctx.say_block('work', f"{world.player.name}完成了{works}工作量，还剩{work_manager.works}工作量")

    # 经验
    ctx.say_exp(exp_calc('work_exp', world.player))

    return ctx.result()
