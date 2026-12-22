"""商业街点单与请客指令。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from game_engine.commands._commands import register_cmd
from game_engine.commands._common import favor_trust_proc, new_source, say_chara_line
from game_engine.commands._context import CommandContext
from game_engine.managers.MapManager import MapManager
from game_engine.models.refreshment import PRODUCTS, SHOP_TAGS, Refreshment
from game_engine.utils.text_color import c_resource_delta

if TYPE_CHECKING:
    from game_engine.models.character import Character
    from game_engine.models.shipgirl import ShipGirl
    from world import World


TREAT_COOLDOWN = 120


def _current_shop(world: World) -> str | None:
    """从玩家所在区域和节点确定当前餐饮店。"""
    location = world.player.location
    node = location['node']
    if location['region'] == 'shop_street' and node in SHOP_TAGS:
        return node
    return None


def can_buy(world: World, npc=None) -> bool:
    """在餐饮店即可查看菜单，商品资格在点单时判断。"""
    return _current_shop(world) is not None


def can_treat(world: World, npc: ShipGirl | None = None) -> bool:
    """判断是否可以向同室舰娘提出请客。"""
    if not can_buy(world) or npc is None or not MapManager.is_same_loc(world.player, npc):
        return False
    if npc.is_sleeping() or npc.is_working() or npc.meal_trip:
        return False
    activity = world.activity_manager.activities.get(npc.id)
    if activity is not None and activity.id.startswith('refreshment_'):
        return False
    return not npc.is_cmd_cooling_down('treat_refreshment', world.time_manager.get_total_minutes())


def _unavailable_reason(world: World, product: Refreshment, npc: ShipGirl | None = None) -> str:
    """菜单展示及执行校验共用的商品消费条件。"""
    price = product.price * (2 if npc is not None else 1)
    if world.player.get_money() < price:
        return '资金不足'
    if not product.can_consume(world.player):
        return '暂时吃不下'
    if npc is not None and not product.can_consume(npc):
        return f'{npc.name}暂时吃不下'
    return ''


def get_refreshment_options(world: World, npc: ShipGirl | None = None) -> list[dict]:
    """返回当前店铺的商品菜单及不可选择的原因。"""
    shop = _current_shop(world)
    if shop is None or (npc is not None and not can_treat(world, npc)):
        return []
    options = []
    for product in PRODUCTS.values():
        if product.shop != shop:
            continue
        reason = _unavailable_reason(world, product, npc)
        price = product.price * (2 if npc is not None else 1)
        price_label = '两份共' if npc is not None else '价格'
        name = f'{product.name}（{price_label}{price}）'
        if reason:
            name += f' [{reason}]'
        options.append({
            'key': product.id,
            'name': name,
            'time': product.minutes,
            'disabled': bool(reason),
            'value': {'target_id': npc.id, 'product_id': product.id} if npc is not None else product.id,
        })
    options.append({'key': 'return', 'name': '返回'})
    return options


def _apply_product(ctx: CommandContext, chara: Character, product: Refreshment):
    """结算本次消费；恢复量按原始计算值显示，饥饿与心情在后台更新。"""
    stamina, energy = product.resource_totals(chara)
    chara.set_stamina(chara.get_stamina() + stamina)
    chara.set_energy(chara.get_energy() + energy)
    product.apply_completion(chara)
    changes = [
        c_resource_delta(name, amount) for name, amount in (('体力', stamina), ('气力', energy))
        if amount > 0
    ]
    if changes:
        ctx.say_block('stamina', f'{chara.name} ' + ' '.join(changes))


def _purchase(world: World, product: Refreshment, npc: ShipGirl | None = None):
    """执行已通过资格校验的消费，共用商品效果与时间结算。"""
    ctx = CommandContext(world)
    player = world.player
    activities = world.activity_manager
    price = product.price * (2 if npc is not None else 1)
    player.set_money(player.get_money() - price)
    ctx.say_block('work', f'资金-{price}（剩余{player.get_money()}）')

    if npc is None:
        ctx.say(f'{player.name}点了一份{product.name}。')
    else:
        ctx.say(f'{player.name}请客，和{npc.name}一起{product.action}。')
        say_chara_line(npc, ctx, 'treat_refreshment')
        # 请客结束原来的自由活动，消费期间由本次指令接管目标。
        activities.reset_activity(npc.id)
        activities.reset_will_activity(npc.id)
        npc.move_steps.clear()
        activities.hosted_guests.add(npc.id)

    try:
        ctx.advance_time(product.minutes)
    finally:
        if npc is not None:
            activities.hosted_guests.discard(npc.id)

    _apply_product(ctx, player, product)
    if npc is not None:
        _apply_product(ctx, npc, product)
        favor_trust_proc(new_source({}), npc, ctx, ex_favor=2, ex_trust=1)
        npc.set_cmd_cooldown('treat_refreshment', world.time_manager.get_total_minutes() + TREAT_COOLDOWN)
    return ctx.result()


@register_cmd('buy_refreshment', '点单', '日常', can=can_buy, needs_target=False)
def buy_refreshment(world: World, option=None):
    """现场购买一份商品。"""
    if not isinstance(option, str):
        return []
    product = PRODUCTS.get(option)
    if product is None or product.shop != _current_shop(world) or _unavailable_reason(world, product):
        return []
    return _purchase(world, product)


@register_cmd('treat_refreshment', '请客', '日常', can=can_treat, cooldown=0)
def treat_refreshment(world: World, option=None):
    """为自己及选中的同室舰娘各购买同款商品，成功后才设置冷却。"""
    if not isinstance(option, dict):
        return []
    target_id, product_id = option.get('target_id'), option.get('product_id')
    if not isinstance(target_id, str) or not isinstance(product_id, str):
        return []
    npc = world.npc_manager.shipgirls.get(target_id)
    product = PRODUCTS.get(product_id)
    if (product is None or product.shop != _current_shop(world)
            or not can_treat(world, npc) or _unavailable_reason(world, product, npc)):
        return []
    return _purchase(world, product, npc)
