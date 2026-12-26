"""茗的超市轮换、整车核价、跨时段库存及存读档回归。"""
import random
from concurrent.futures import ThreadPoolExecutor

import pytest

from api import Api
from game_engine.gear_boxes import BOXES
from game_engine.managers.ResearchManager import WORKSHOP
from game_engine.models.shop_stock import DAILY_LIMITS, FACTION_BUNDLES, FOOD_OFFERS, HOME_OFFERS


@pytest.fixture
def market(world, tmp_path):
    """按实际排班开店，通过游戏接口结账，所有文件只写入测试目录。"""
    world.save_manager.sav_dir = tmp_path
    world.player.location = {'region': 'shop_street', 'node': 'shop'}
    world.player.set_money(5000)
    world.time_manager.hour, world.time_manager.minute = 8, 30
    world.npc_manager.update_positions(0, world.map_manager, world.player)
    assert world.npc_manager.shipgirls['shiranui'].is_working()
    api = Api.__new__(Api)
    api._bind(world)
    return api


def catalog(api):
    return api.call('item_manager', 'get_shop_items')


def specials(rows):
    return {key: info['price'] for key, info in rows.items() if 'regular_price' in info}


def buy(api, counts, until):
    version = api.call('item_manager', 'get_shop_quote')['version']
    return api.call('item_manager', 'buy_cart', counts, until, version)


def test_checkout_version_expires_on_purchase_or_load_even_in_same_time_slot(market, world):
    quote = market.call('item_manager', 'get_shop_quote')
    assert quote['items'] == catalog(market)
    market.call('save_manager', 'save_game', 3)

    def checkout(_):
        return market.call('item_manager', 'buy_cart', {'fertilizer': 1}, 720, quote['version'])

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(checkout, range(2)))
    assert sorted(r[0] for r in results) == [False, True]
    assert world.player.money == 4994 and world.item_manager.items == {'fertilizer': 1}
    quote = market.call('item_manager', 'get_shop_quote')
    assert market.call('save_manager', 'load_game', 3) is None
    assert not checkout(0)[0]
    assert not market.call('item_manager', 'buy_cart', {'fertilizer': 1}, 720)[0]
    assert world.player.money == 5000 and not world.item_manager.items
    assert buy(market, {'fertilizer': 1}, 720)[0]


def test_rotation_uses_game_clock_and_keeps_original_catalog(market, world):
    items = world.item_manager.items_db
    regular = {key: info['price'] for key, info in items.items()}
    seed = random.getstate()
    seen = set()
    for day in range(1, 31):
        world.time_manager.day = day
        today = set()
        for hour, end in ((9, 12), (12, 18), (18, 24)):
            world.time_manager.hour = hour
            rows = catalog(market)
            deals = specials(rows)
            assert len(deals) == 3 and not today.intersection(deals)
            today.update(deals)
            assert set(deals) <= set(HOME_OFFERS if hour < 12 else FOOD_OFFERS)
            assert {row['offer_until'] for row in rows.values()} == {(day - 1) * 1440 + end * 60}
            for key, price in deals.items():
                assert 1 <= price < rows[key]['regular_price'] == regular[key]
            for key, (_, _, parts) in FACTION_BUNDLES.items():
                assert rows[key]['price'] == sum(regular[k] * n for k, n in parts.items())
            assert all(row['price'] == 200 for row in rows.values() if row.get('retrofit_faction'))
            assert not (WORKSHOP['supplies'].keys() | BOXES.keys()) & rows.keys()
        seen.update(today)
    assert seen == set(HOME_OFFERS + FOOD_OFFERS)
    assert random.getstate() == seed
    assert regular == {key: info['price'] for key, info in items.items()}


def test_whole_cart_expires_at_noon_and_evening_without_refilling(market, world):
    clock = world.time_manager
    clock.hour, clock.minute = 11, 59
    morning = catalog(market)
    assert buy(market, {'fertilizer': 2}, 720)[0]
    assert specials(catalog(market)) == specials(morning)
    assert world.player.money == 4988
    clock.advance_time(1)
    cart = {'oath_ring': 1, 'fertilizer': 3}
    ok, reason = buy(market, cart, 720)
    assert not ok and '重新确认' in reason
    assert not market.call('item_manager', 'buy_items', 'fertilizer', 1, morning['fertilizer']['offer_day'])[0]
    assert world.item_manager.items == {'fertilizer': 2} and world.player.money == 4988
    noon = catalog(market)
    assert noon['fertilizer']['stock'] == 4 and noon['fertilizer']['price'] == 8
    key, price = next(iter(specials(noon).items()))
    assert buy(market, {'fertilizer': 4, key: 3, 'part_warspite': 1}, 1080)[0]
    assert world.item_manager.items == {'fertilizer': 6, key: 3, 'part_warspite': 1}
    assert world.player.money == 4988 - 32 - price * 3 - 200
    clock.hour, clock.minute = 17, 59
    assert market.call('item_manager', 'buy_items', key, 1, noon[key]['offer_day'])[0]
    balance = world.player.money
    clock.advance_time(1)
    assert not buy(market, {key: 1}, 1080)[0]
    assert not market.call('item_manager', 'buy_items', key, 1, noon[key]['offer_day'])[0]
    assert world.player.money == balance and world.item_manager.items[key] == 4
    assert catalog(market)['fertilizer']['stock'] == 0
    assert not buy(market, {'fertilizer': 1}, 1440)[0]


def test_midnight_self_service_and_slot_switch(market, world):
    setup = {'mode': 'new', 'faction': '白鹰', 'ship_ids': []}
    assert market.call('setting_manager', 'apply_initial_settings', '测试', 2150, 2200, setup)['success']
    world.player.location = {'region': 'shop_street', 'node': 'shop'}
    assert 'self_service_shop' in {c['key'] for c in world.get_state()['act_com']}
    world.time_manager.hour, world.time_manager.minute = 23, 59
    assert buy(market, {'fertilizer': 6}, 1440)[0]
    evening = catalog(market)
    assert evening['fertilizer']['stock'] == 0
    market.call('save_manager', 'save_game', 1)
    world.time_manager.advance_time(1)
    morning = catalog(market)
    assert morning['fertilizer']['stock'] == DAILY_LIMITS['fertilizer']
    assert not buy(market, {'fertilizer': 1}, 1440)[0]
    assert morning['fertilizer']['offer_until'] == 2160
    market.call('save_manager', 'save_game', 2)
    for slot, expected in ((1, evening), (2, morning), (1, evening)):
        assert market.call('save_manager', 'load_game', slot) is None
        assert catalog(market) == expected


def test_cart_rechecks_every_item_and_rejects_invalid_prices(market, world):
    before = catalog(market)
    assert buy(market, {'ice_cola': 1}, None)[0] is False
    for end in (True, '720', 720.0, -1, 721):
        assert not buy(market, {'fertilizer': 1}, end)[0]
    for counts in (None, {}, [], {'rice': True}, {'rice': -2}, {'rice': 0}, {'rice': 1.5},
                   {'ice_cola': 1, 'fertilizer': 7}, {'fertilizer': 1, 'festival_tea_box': 1},
                   {'rice': 1, 'craft_box': 1}, {'rice': 1, 'oath_ring': 5}):
        assert not buy(market, counts, 720)[0]
    for key in (*WORKSHOP['supplies'], *BOXES, 'part_fusou', 'dish_rice_box_0', 'gift_rose'):
        assert not buy(market, {'rice': 1, key: 1}, 720)[0]
    assert catalog(market) == before and not world.item_manager.shop_stock.sold
    world.npc_manager.set_loc('shiranui', 'shop_street', 'street')
    assert not buy(market, {'ice_cola': 1}, 720)[0]
    assert world.player.money == 5000 and not world.item_manager.items


@pytest.mark.parametrize(('node', 'key'), [('gift_shop', 'gift_book'), ('flower_shop', 'gift_rose')])
def test_gift_counters_have_no_timed_offer(market, world, node, key):
    world.player.location = {'region': 'shop_street', 'node': node}
    rows = catalog(market)
    assert not specials(rows) and all('offer_until' not in info for info in rows.values())
    assert not buy(market, {key: 1, 'ice_cola': 1}, None)[0]
    assert buy(market, {key: 2}, None)[0]
    assert world.player.money == 5000 - rows[key]['price'] * 2
    assert world.item_manager.items == {key: 2}
