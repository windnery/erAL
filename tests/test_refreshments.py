"""商业街商品、消费指令、舰娘活动及存档的回归验证。"""

import json

from game_engine.utils.text_color import c_resource_delta
from game_engine.managers import ACTIVITY_REGISTRY
from game_engine.models.refreshment import PRODUCTS, SHOP_TAGS


def _place(world, node, npc=None):
    world.player.location = {'region': 'shop_street', 'node': node}
    if npc is not None:
        world.npc_manager.set_loc(npc.id, 'shop_street', node)


def test_product_menus_and_location_rules(world):
    player, cm = world.player, world.command_manager
    player.set_money(1000)
    player.hungry = 0
    for node in SHOP_TAGS:
        _place(world, node)
        assert 'buy_refreshment' in {cmd['key'] for cmd in cm.get_act_com()}
        options = cm.get_cmd_options('buy_refreshment')
        goods = [product for product in PRODUCTS.values() if product.shop == node]
        assert len(goods) == 3
        assert {opt['key'] for opt in options[:-1]} == {product.id for product in goods}
        assert options[-1]['key'] == 'return'
        for product, option in zip(goods, options):
            assert product.name in option['name']
            assert str(product.price) in option['name']
            assert option['time'] == product.minutes
            assert option['disabled'] is (product.kind != 'drink')
        assert world.map_manager.get_travel_time('shop_street', 'street', 'shop_street', node) == 3

    _place(world, 'shop')
    assert not cm.get_cmd_options('buy_refreshment')
    assert 'buy_refreshment' not in {cmd['key'] for cmd in cm.get_act_com()}
    assert not cm.do_cmd('buy_refreshment', 'coffee')


def test_solo_consumption_and_invalid_orders(world):
    player, cm = world.player, world.command_manager
    product = PRODUCTS['coffee']
    _place(world, 'cafe')
    player.set_money(product.price)
    player.hungry = 0
    player.set_stamina(player.get_max_stamina())
    player.set_energy(500)
    start = world.time_manager.get_total_minutes()
    inventory = dict(world.item_manager.items)
    assert not cm.do_cmd('buy_refreshment', 'onigiri')
    assert not cm.do_cmd('buy_refreshment', {'product_id': 'coffee'})
    assert not cm.do_cmd('buy_refreshment', 'return')
    assert player.get_money() == product.price
    assert world.time_manager.get_total_minutes() == start
    messages = cm.do_cmd('buy_refreshment', product.id)
    stamina, energy = product.resource_totals(player)
    assert any(c_resource_delta('体力', stamina) in line and c_resource_delta('气力', energy) in line for line in messages)
    assert any(f'资金-{product.price}' in line for line in messages)
    assert player.get_money() == 0
    assert player.get_stamina() == player.get_max_stamina()
    assert player.get_energy() == 500 + energy
    assert player.hungry == product.minutes
    assert world.time_manager.get_total_minutes() == start + product.minutes
    assert world.item_manager.items == inventory
    assert all(opt['disabled'] for opt in cm.get_cmd_options('buy_refreshment')[:-1])
    assert not cm.do_cmd('buy_refreshment', product.id)

    snack = PRODUCTS['onigiri']
    _place(world, 'snack_shop')
    player.set_money(snack.price)
    player.hungry = snack.min_hunger - 1
    assert not cm.do_cmd('buy_refreshment', snack.id)
    player.hungry += 1
    assert cm.do_cmd('buy_refreshment', snack.id)
    assert player.hungry == max(0, snack.min_hunger + snack.minutes - snack.hunger_reduction)


def test_treat_two_portions_individual_effects_and_shared_cooldown(world, monkeypatch):
    monkeypatch.setattr('game_engine.data_pipeline.mood.mood_calc.random', lambda: 0.44)
    player, cm, nm = world.player, world.command_manager, world.npc_manager
    npc = nm.shipgirls['Z23']
    npc.schedule['works'] = []
    world.time_manager.hour = 12
    product = PRODUCTS['coffee']
    _place(world, 'cafe', npc)
    player.set_money(1000)
    player.hungry = npc.hungry = 0
    npc.favor = npc.trust = 0
    npc.set_mood(0)
    npc.base['max_stamina'] = 3000
    npc.base['max_energy'] = 2500
    player.set_stamina(500)
    player.set_energy(500)
    npc.set_stamina(500)
    npc.set_energy(500)

    opts = cm.get_cmd_options('treat_refreshment', npc.id)
    option = next(opt for opt in opts if opt['key'] == product.id)
    assert f'两份共{2 * product.price}' in option['name']
    assert option['value'] == {'target_id': npc.id, 'product_id': product.id}
    assert 'treat_refreshment' in {cmd['key'] for cmd in cm.get_act_com(npc.id)}
    start = world.time_manager.get_total_minutes()
    money = player.get_money()
    assert not cm.do_cmd('treat_refreshment', {'target_id': npc.id, 'product_id': 'pudding'})
    assert not cm.do_cmd('treat_refreshment', {'target_id': npc.id, 'product_id': []})
    assert player.get_money() == money
    assert world.time_manager.get_total_minutes() == start
    assert not npc.is_cmd_cooling_down('treat_refreshment', start)

    messages = cm.do_cmd('treat_refreshment', option['value'])
    assert messages
    assert player.get_money() == money - 2 * product.price
    assert world.time_manager.get_total_minutes() == start + product.minutes
    for chara in (player, npc):
        stamina, energy = product.resource_totals(chara)
        assert chara.get_stamina() == 500 + stamina
        assert chara.get_energy() == 500 + energy
        assert chara.hungry == product.minutes
    assert npc.get_mood() >= 1
    assert npc.favor > 0 and npc.trust > 0
    assert npc.location == player.location
    assert not world.activity_manager.hosted_guests
    assert world.activity_manager.activities[npc.id].id == 'free'
    assert world.activity_manager.serialize()[npc.id]['activity_id'] == 'free'

    # 换店不能绕过对同一目标的请客冷却，另一目标独立。
    _place(world, 'dessert_shop', npc)
    assert not cm.get_cmd_options('treat_refreshment', npc.id)
    other = nm.shipgirls['javelin']
    # 先前喝咖啡的十几分钟里另一位可能已自主小憩。这里比较两名空闲对象的独立冷却。
    world.activity_manager.reset_activity(other.id)
    world.activity_manager.reset_will_activity(other.id)
    other.move_steps = []
    nm.set_loc(other.id, 'shop_street', 'dessert_shop')
    assert cm.get_cmd_options('treat_refreshment', other.id)
    snapshot = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(snapshot) is None
    npc = nm.shipgirls[npc.id]
    assert cm.get_cmd_cooldown_remaining('treat_refreshment', npc) == 120
    world.time_manager.advance_time(119)
    assert not cm.get_cmd_options('treat_refreshment', npc.id)
    world.time_manager.advance_time(1)
    assert cm.get_cmd_options('treat_refreshment', npc.id)


def test_treat_rejects_ineligible_or_already_consuming_target(world):
    player, cm = world.player, world.command_manager
    npc = world.npc_manager.shipgirls['Z23']
    product = PRODUCTS['pudding']
    _place(world, 'dessert_shop', npc)
    player.set_money(2 * product.price - 1)
    player.hungry = product.min_hunger
    npc.hungry = product.min_hunger - 1
    payload = {'target_id': npc.id, 'product_id': product.id}
    assert not cm.do_cmd('treat_refreshment', payload)
    player.set_money(2 * product.price)
    assert not cm.do_cmd('treat_refreshment', payload)
    assert next(opt for opt in cm.get_cmd_options('treat_refreshment', npc.id)
                if opt['key'] == product.id)['disabled']
    npc.hungry += 1
    activity_id = 'refreshment_' + product.id
    world.activity_manager.add_activity(npc.id, activity_id)
    world.activity_manager.activate_activity(npc.id)
    assert not cm.get_cmd_options('treat_refreshment', npc.id)
    assert not cm.do_cmd('treat_refreshment', payload)
    assert player.get_money() == 2 * product.price
    assert not npc.is_cmd_cooling_down('treat_refreshment', world.time_manager.get_total_minutes())


def test_autonomous_consumption_route_progress_and_save(world, monkeypatch):
    monkeypatch.setattr('game_engine.data_pipeline.mood.mood_calc.random', lambda: 0.44)
    nm, am = world.npc_manager, world.activity_manager
    npc = nm.shipgirls['Z23']
    npc.schedule['works'] = []
    world.time_manager.hour = 14
    product = PRODUCTS['croquette']
    activity_id = 'refreshment_' + product.id
    assert activity_id in ACTIVITY_REGISTRY
    _place(world, 'snack_shop')
    nm.set_loc(npc.id, 'shop_street', 'street')
    npc.hungry = 160
    npc.set_stamina(500)
    npc.set_energy(500)
    npc.set_mood(0)
    am.add_activity(npc.id, activity_id)
    world.advance_time_with_events(3)
    assert npc.location == world.player.location
    assert am.activities[npc.id].id == activity_id
    assert am.activities[npc.id].duration == product.minutes
    assert product.name in am.get_description(npc)
    assert npc.get_cmd_cooldown_remaining('refreshment_visit', world.time_manager.get_total_minutes()) == product.minutes + 60

    world.advance_time_with_events(7)
    snapshot = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert snapshot['data']['activities'][npc.id]['duration'] == product.minutes - 7
    assert world.save_manager.deserialize_world(snapshot) is None
    npc = nm.shipgirls[npc.id]
    total = product.resource_totals(npc)
    hunger_before = npc.hungry
    duration = am.activities[npc.id].duration
    world.advance_time_with_events(duration)
    assert am.activities[npc.id].id == 'free'
    assert npc.get_stamina() == 500 + total[0]
    assert npc.get_energy() == 500 + total[1]
    remaining_reduction = product.hunger_reduction - product.hunger_reduction * 7 // product.minutes
    assert npc.hungry == max(0, hunger_before + duration - remaining_reduction)
    assert npc.get_mood() >= 1
    assert npc.get_cmd_cooldown_remaining('refreshment_visit', world.time_manager.get_total_minutes()) == 60


def test_all_products_use_completion_mood_probability(world, monkeypatch):
    npc = world.npc_manager.shipgirls['Z23']
    for product in PRODUCTS.values():
        for roll, delta in [(0.449, 1), (0.45, 0), (0.899, 0), (0.9, -1)]:
            npc.set_mood(0)
            npc.hungry = 200
            monkeypatch.setattr('game_engine.data_pipeline.mood.mood_calc.random', lambda: roll)
            product.apply_completion(npc)
            assert npc.get_mood() == delta
            assert npc.hungry == max(0, 200 - product.hunger_reduction)
