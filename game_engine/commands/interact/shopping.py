"""逛街与非成人的日常亲昵互动。商品沿用原店铺、价格和食用条件。"""
from game_engine.commands._commands import register_cmd
from game_engine.commands._common import global_can
from game_engine.commands._context import CommandContext
from game_engine.commands.interact.gifts import get_preference
from game_engine.commands.interact.kitchen import recover_meal, settle_source
from game_engine.commands.interact.participation import available_companion
from game_engine.commands.interact.refreshment import TREAT_COOLDOWN, _apply_product, can_treat
from game_engine.commands.interact.request_a_lap_pillow import can as can_lap_pillow
from game_engine.models.home_life import place
from game_engine.models.refreshment import PRODUCTS
from game_engine.utils.text_color import c_resource_delta


SHOP_MENUS = {'window_shop', 'window_shop_together', 'feed_snack'}
STOREFRONTS = {'street': '浏览沿街橱窗', 'plaza': '看看广场上的摊位',
               'clothing_shop': '看看当季穿搭', 'shop': '浏览商店货架',
               'gift_shop': '挑选礼物', 'flower_shop': '观赏鲜花'}


def _ready(world, npc, minutes, *, guest_pays=True):
    if world.is_training() or world.player.get_energy() <= minutes * 2 or world.player.get_stamina() <= minutes:
        return False
    if npc is None:
        return True
    return (global_can(world.player, npc) and available_companion(world, npc, minutes)
            and min(npc.get_stamina(), npc.get_energy()) > minutes * (2 if guest_pays else 1))


def _browse(world, npc=None):
    loc = world.player.location
    return (loc['region'] == 'shop_street' and loc['node'] in STOREFRONTS and _ready(world, npc, 10))


def _feed(world, npc):
    return (npc is not None and world.player.location['node'] in ('snack_shop', 'dessert_shop')
            and can_treat(world, npc) and can_lap_pillow(world, npc) and _ready(world, npc, 1))


def _goods(world, npc):
    shop = world.player.location['node']
    if shop in ('flower_shop', 'gift_shop'):
        for item_id, info in world.item_manager.get_shop_items().items():
            yield item_id, f"{info['name']}（标价{info['price']}，只看不买）", 10, 0, ''
    else:
        yield 'browse', STOREFRONTS[shop], 10, 0, ''


def _foods(world, npc):
    for item_id, product in PRODUCTS.items():
        if product.shop != world.player.location['node'] or product.kind not in ('snack', 'dessert'):
            continue
        reason = ''
        if not product.can_consume(npc):
            reason = f'{npc.name}暂时吃不下'
        elif world.player.get_money() < product.price:
            reason = '资金不足'
        elif not _ready(world, npc, product.minutes, guest_pays=False):
            reason = '体力、气力或空闲时间不足'
        yield item_id, f'{product.name}（一份{product.price}，仅供{npc.name}食用）', product.minutes, product.price, reason


def shopping_options(world, command, target_id=None):
    npc = world.npc_manager.shipgirls.get(target_id) if isinstance(target_id, str) else None
    if (command == 'window_shop' and target_id is not None) or (command != 'window_shop' and npc is None):
        return []
    feed = command == 'feed_snack'
    if not (_feed if feed else _browse)(world, npc):
        return []
    rows = []
    for action, name, minutes, price, reason in (_foods if feed else _goods)(world, npc):
        value = {'action': action, 'target_id': target_id, 'room': place(world.player.location),
                 'start': world.time_manager.get_total_minutes(), 'minutes': minutes, 'price': price}
        detail = [world.player.name + ' ' + c_resource_delta('气力', -minutes)]
        if npc and not feed:
            detail.append(npc.name + ' ' + c_resource_delta('气力', -minutes))
        rows.append({'key': action, 'name': name + (f'（{reason}）' if reason else ''), 'time': minutes,
                     'detail': detail if not reason else None, 'disabled': bool(reason), 'value': value})
    return [*rows, {'key': 'return', 'name': '返回'}]


def _shared(ctx, npc, minutes, bonus=0, *, mood=True):
    base = {'happiness_source': minutes * 4, 'love_source': minutes * 2}
    settle_source(ctx, ctx.world.player, **base)
    if npc:
        settle_source(ctx, npc, baseline=base, completion_mood=mood, happiness_source=minutes * (4 + bonus),
                      love_source=minutes * 2)


def _visit(world, command, option):
    if not isinstance(option, dict):
        return []
    value = next((row['value'] for row in shopping_options(world, command, option.get('target_id'))
                  if not row.get('disabled') and row.get('value') == option), None)
    if not value:
        return []
    player, ctx = world.player, CommandContext(world)
    npc = world.npc_manager.shipgirls.get(value['target_id'])
    action, minutes = value['action'], value['minutes']
    feed = command == 'feed_snack'
    ctx.consume(energy=minutes)
    if feed:
        player.set_money(player.get_money() - value['price'])
        ctx.say_block('work', f"资金-{value['price']}（剩余{player.get_money()}）")
    elif npc:
        ctx.consume(energy=minutes, chara=npc)
    with world.activity_manager.host(*((npc.id,) if npc else ())):
        ctx.advance_time(minutes)
    bonus = 0
    if feed:
        product = PRODUCTS[action]
        ctx.say(f'{player.name}喂{npc.name}吃了一份{product.name}。')
        _apply_product(ctx, npc, product)
        bonus = 2 if npc.id in product.preferred_ids else 0
        npc.set_cmd_cooldown('treat_refreshment', world.time_manager.get_total_minutes() + TREAT_COOLDOWN)
    else:
        who = f'{player.name}和{npc.name}' if npc else player.name
        if action == 'browse':
            ctx.say(f"{who}在商业街闲逛，{STOREFRONTS[player.location['node']]}。")
        else:
            info = world.item_manager.items_db[action]
            ctx.say(f"{who}看了看{info['name']}。{info['desc']}")
            if npc:
                taste = get_preference(npc.id, action)
                bonus, text = {'like': (2, '喜欢'), 'neutral': (0, '觉得一般'), 'dislike': (-1, '不太喜欢')}[taste]
                ctx.say(f'{npc.name}{text}。')
    _shared(ctx, npc, minutes, bonus, mood=not feed)
    return ctx.result()


@register_cmd('clothing_shop', '选购服装', '日常', needs_target=False, frontend=True,
              can=lambda world: world.wardrobe_manager.at_shop())
def clothing_shop(world, option=None):
    """服装店由前端打开，实际交易由衣橱管理器复核。"""
    return []


@register_cmd('window_shop', '逛街', '日常', can=_browse, needs_target=False)
def window_shop(world, option=None):
    return _visit(world, 'window_shop', option)


@register_cmd('window_shop_together', '逛街', '日常', can=_browse)
def window_shop_together(world, option=None):
    return _visit(world, 'window_shop_together', option)


@register_cmd('feed_snack', '喂食', '亲昵', can=_feed)
def feed_snack(world, option=None):
    return _visit(world, 'feed_snack', option)


def _quiet(world, npc, minutes):
    return can_lap_pillow(world, npc) and _ready(world, npc, minutes)


def _after_lap(world, npc):
    key = 'lap_follow:' + place(world.player.location)
    return world.command_manager.is_cmd_cooling_down(key, npc) and _quiet(world, npc, 10)


def _braidable(world, npc):
    # 目前项目内赤城专属口上明确提及长发，其他角色留待逐一核实。
    return npc.id == 'akagi' and _quiet(world, npc, 15)


def _quiet_time(world, target_id, label, minutes, *, following=False):
    npc = world.npc_manager.shipgirls[target_id]
    ctx = CommandContext(world)
    ctx.consume(energy=minutes)
    with world.activity_manager.host(npc.id):
        ctx.advance_time(minutes)
    ctx.say(f'{world.player.name}和{npc.name}安静地度过了一段时间，完成了{label}。')
    if following:
        npc.cmd_cooldowns.pop('lap_follow:' + place(world.player.location), None)
        recover_meal(ctx, world.player, minutes * 2, 0)
    recover_meal(ctx, npc, 0, minutes * 2)
    _shared(ctx, npc, minutes)
    return ctx.result()


@register_cmd('ear_care', '掏耳朵', '亲昵', can=lambda w, n: _quiet(w, n, 10), cooldown=60)
def ear_care(world, option):
    return _quiet_time(world, option, '掏耳朵', 10)


@register_cmd('braid_hair', '编头发', '亲昵', can=_braidable, cooldown=60)
def braid_hair(world, option):
    return _quiet_time(world, option, '编头发', 15)


@register_cmd('lap_chat', '膝枕闲聊', '亲昵', can=_after_lap)
def lap_chat(world, option):
    return _quiet_time(world, option, '膝枕闲聊', 10, following=True)
