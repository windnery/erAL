"""从真实营业日程、商品、预算和角色状态验证货架及情境指令。"""
import json

import pytest

from game_engine.models.refreshment import PRODUCTS
from game_engine.models.shop_stock import DAILY_LIMITS
from world import World


def _shop(world, day=1):
    shiranui = world.npc_manager.shipgirls['shiranui']
    world.player.location = {'region': 'shop_street', 'node': 'shop'}
    work = next(w for w in shiranui.schedule['works'] if w['location'] == world.player.location)
    world.time_manager.day = day
    world.time_manager.hour, world.time_manager.minute = work['time']['start']
    world.npc_manager.update_positions(0, world.map_manager, world.player)
    assert shiranui.is_working()
    world.player.set_money(2000)
    return world.item_manager


def _place(world, npc, node='gift_shop'):
    world.player.location = {'region': 'shop_street', 'node': node}
    world.npc_manager.set_loc(npc.id, **world.player.location)


def _roundtrip(world, old=False):
    data = json.loads(json.dumps(world.save_manager.serialize_world()))
    if old:
        data['data'].pop('shop_stock')
    other = World()
    assert other.save_manager.deserialize_world(data) is None
    return other


def test_shop_stock_discount_daily_reset_and_legacy_save(world):
    shop = _shop(world)
    info = shop.get_shop_items()['fertilizer']
    assert info['price'] == 6 and info['regular_price'] == 8 and info['stock'] == 6
    assert shop.buy_items('fertilizer', 2, 1)[0]
    assert shop.get_shop_items()['fertilizer']['stock'] == 4
    assert world.player.get_money() == 1988
    for count in (5, -1, True, 0):
        assert not shop.buy_items('fertilizer', count)[0]
    assert shop.items == {'fertilizer': 2} and world.player.get_money() == 1988
    assert shop.buy_items('fertilizer', 4)[0]
    assert not shop.buy_items('fertilizer')[0]
    assert shop.get_shop_items()['fertilizer']['unavailable']
    world = _roundtrip(world)
    shop = world.item_manager
    assert shop.get_shop_items()['fertilizer']['stock'] == 0
    assert world.player.get_money() == 1964
    world.time_manager.day += 1
    next_day = shop.get_shop_items()
    assert next_day['fertilizer']['price'] == 8 and next_day['fertilizer']['stock'] == 6
    assert next_day['bird_feed']['regular_price'] == 6
    assert not shop.buy_items('fertilizer', 1, 1)[0]
    assert not shop.buy_items('fertilizer', 1, True)[0]
    assert shop.buy_items('fertilizer', 1, 2)[0]
    assert world.player.get_money() == 1956
    old = _roundtrip(world, old=True)
    assert old.item_manager.get_shop_items()['fertilizer']['stock'] == 6
    assert old.item_manager.items == {'fertilizer': 7}


def test_shop_unlocks_and_weekend_delivery_are_real_items(world):
    manager = _shop(world)
    assert not manager.buy_items('festival_tea_box')[0]
    assert not manager.buy_items('craft_box')[0]
    assert manager.items == {}
    world.home_life.craft_minutes = 120
    assert manager.buy_items('craft_box')[0]
    assert not manager.buy_items('craft_box')[0]
    assert manager.items == {'craft_kit': 4}
    world.time_manager.day = 6
    assert manager.buy_items('festival_tea_box', 2)[0]
    assert manager.items == {'craft_kit': 4, 'tea_black': 4, 'tea_milk': 4}
    assert not manager.buy_items('festival_tea_box')[0]
    assert manager.get_shop_items()['craft_box']['stock'] == 1
    world.time_manager.day = 62
    assert world.time_manager.get_calendar(62)['dates'][0]['festival'] == '劳动节'
    assert manager.buy_items('festival_tea_box')[0]


def test_catalog_valid_and_insufficient_money_does_not_reserve(world):
    manager = _shop(world)
    world.player.set_money(0)
    for key, limit in DAILY_LIMITS.items():
        assert not manager.buy_items(key)[0]
        assert manager.get_shop_items()[key]['stock'] == limit
        assert manager.items_db[key].get('bundle', {}).keys() <= manager.items_db.keys()
    assert manager.shop_stock.sold == {}
    world.npc_manager.set_loc('shiranui', 'shop_street', 'street')
    assert not DAILY_LIMITS.keys() & manager.get_shop_items().keys()


def test_browse_gift_preview_cooperation_and_no_free_items(world, z23):
    cm = world.command_manager
    _place(world, z23)
    options = cm.get_cmd_options('window_shop_together', z23.id)
    keys = {c['key'] for c in cm.get_act_com(z23.id)}
    assert 'window_shop_together' in keys and 'window_shop' not in keys
    value = next(r['value'] for r in options if r['key'] == 'gift_book')
    before = world.time_manager.get_total_minutes()
    result = cm.do_cmd('window_shop_together', value)
    assert 'Z23喜欢' in ''.join(result) and world.time_manager.get_total_minutes() == before + 10
    assert z23.favor > 0 and world.player.get_money() == 0 and not world.item_manager.items
    assert not cm.do_cmd('window_shop_together', value)
    _place(world, z23, 'clothing_shop')
    assert cm.do_cmd('window_shop', cm.get_cmd_options('window_shop')[0]['value'])
    _place(world, z23, 'snack_shop')
    assert not cm.get_cmd_options('window_shop')


def test_feeding_sells_one_compatible_snack_not_two(world, z23, monkeypatch):
    cm, player = world.command_manager, world.player
    _place(world, z23, 'dessert_shop')
    assert not cm.get_cmd_options('feed_snack', z23.id)
    z23.set_talent('relationship', '2')
    product = PRODUCTS['cake']
    player.set_money(product.price)
    z23.hungry = 0
    assert cm.get_cmd_options('feed_snack', z23.id)[0]['disabled']
    z23.hungry = 100
    z23.set_stamina(500)
    before = player.get_stamina()
    value = cm.get_cmd_options('feed_snack', z23.id)[0]['value']
    assert not cm.do_cmd('feed_snack', {**value, 'price': 0})
    assert player.get_money() == product.price
    seen = []
    monkeypatch.setattr('game_engine.models.refreshment.apply_activity_completion_mood', lambda c: seen.append(c.id))
    monkeypatch.setattr('game_engine.commands.interact.kitchen.apply_activity_completion_mood', lambda c: seen.append(c.id))
    assert cm.do_cmd('feed_snack', value)
    assert player.get_money() == 0 and player.get_stamina() == before
    assert z23.get_stamina() == 500 + product.resource_totals(z23)[0]
    assert z23.hungry < 100 and z23.favor > 0 and seen.count(z23.id) == 1
    assert not cm.get_cmd_options('feed_snack', z23.id)
    assert not cm.get_cmd_options('treat_refreshment', z23.id)


@pytest.mark.parametrize('problem', ['moved', 'busy', 'schedule', 'money'])
def test_feeding_rechecks_conditions_before_charging(world, z23, problem):
    cm = world.command_manager
    _place(world, z23, 'snack_shop')
    world.player.set_money(100)
    z23.set_talent('relationship', '2')
    z23.hungry = 100
    value = cm.get_cmd_options('feed_snack', z23.id)[0]['value']
    if problem == 'moved':
        world.npc_manager.set_loc(z23.id, 'shop_street', 'street')
    elif problem == 'busy':
        world.activity_manager.add_activity(z23.id, 'read')
    elif problem == 'schedule':
        z23.schedule['sleep']['start'] = [7, 10]
        z23.schedule['sleep']['end'] = [7, 40]
    else:
        world.player.set_money(0)
    before = world.player.get_money(), world.time_manager.get_total_minutes()
    assert not cm.do_cmd('feed_snack', value)
    assert before == (world.player.get_money(), world.time_manager.get_total_minutes())


def test_quiet_care_and_lap_followup_require_actual_context(world, z23):
    cm = world.command_manager
    _place(world, z23)
    assert not cm.do_cmd('ear_care', z23.id)
    z23.set_talent('relationship', '2')
    assert not cm.do_cmd('braid_hair', z23.id)
    assert cm.do_cmd('ear_care', z23.id)
    assert not cm.do_cmd('ear_care', z23.id)
    assert not cm.do_cmd('lap_chat', z23.id)
    assert cm.do_cmd('request_a_lap_pillow', z23.id)
    _place(world, z23, 'flower_shop')
    assert not cm.do_cmd('lap_chat', z23.id)
    _place(world, z23)
    assert cm.do_cmd('lap_chat', z23.id)
    assert not cm.do_cmd('lap_chat', z23.id)
    akagi = world.npc_manager.shipgirls['akagi']
    _place(world, akagi)
    akagi.set_talent('relationship', '2')
    world.activity_manager.reset_activity(akagi.id)
    world.activity_manager.reset_will_activity(akagi.id)
    akagi.move_steps = []
    assert cm.do_cmd('braid_hair', akagi.id)
