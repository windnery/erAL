"""资金、钻石和石油独立记账，旧存档可照常读取。"""
import pytest


def test_currency_balances_roundtrip(world, player, tmp_path):
    assert player.get_diamonds() == 0
    assert player.get_oil() == 6000
    player.set_money(1234)
    player.set_diamonds(17)
    player.set_oil(3275)
    with pytest.raises(TypeError):
        player.set_diamonds(True)
    with pytest.raises(TypeError):
        player.set_oil(True)
    world.save_manager.sav_dir = tmp_path
    world.save_manager.save_game(1)

    player.set_diamonds(-1)
    player.set_oil(-1)
    assert player.get_oil() == 0
    assert (player.get_money(), player.get_diamonds()) == (1234, 0)
    player.set_money(0)
    assert world.save_manager.load_game(1) is None
    state = world.get_state()['player']
    assert (state['money'], state['diamonds']) == (1234, 17)
    assert (world.player.get_money(), world.player.get_diamonds()) == (1234, 17)
    assert state['oil'] == world.player.get_oil() == world.port_manager.get_state()['oil'] == 3275


@pytest.mark.parametrize('value', [pytest.param(..., id='missing'), 0, None, -1, 1.5, '17', True])
def test_only_missing_oil_gets_initial_balance(world, player, value):
    player.set_money(345)
    player.set_diamonds(17)
    saved = world.save_manager.serialize_world()
    record = saved['data']['player']
    assert record.pop('oil') == 6000
    if value is not ...:
        record['oil'] = value
    player.set_oil(9)
    assert world.save_manager.deserialize_world(saved) is None
    assert world.player.get_oil() == (6000 if value is ... else 0)
    assert (world.player.get_money(), world.player.get_diamonds()) == (345, 17)


@pytest.mark.parametrize('mode', ['new', 'veteran', 'legacy'])
def test_new_port_resets_oil_and_daily_supply_does_not_refill_it(world, mode, tmp_path):
    world.save_manager.sav_dir = tmp_path
    world.player.set_oil(0)
    assert world.port_manager.start_game({'mode': mode, 'faction': '铁血'})['success']
    assert world.get_state()['player']['oil'] == world.port_manager.get_state()['oil'] == 6000
    world.player.set_oil(7)
    world.time_manager.day = 2
    assert world.port_manager.claim_supply()['success']
    assert world.player.oil == 7


@pytest.mark.parametrize('value', [pytest.param(..., id='missing'), None, -1, 1.5, '17', True])
def test_missing_or_invalid_diamonds_reset_without_losing_money(world, player, value):
    player.set_money(345)
    player.set_diamonds(17)
    saved = world.save_manager.serialize_world()
    record = saved['data']['player']
    assert record.pop('diamonds') == 17
    if value is not ...:
        record['diamonds'] = value
    player.set_money(0)
    assert world.save_manager.deserialize_world(saved) is None
    assert (world.player.get_money(), world.player.get_diamonds()) == (345, 0)


def test_shop_only_accepts_money(world, player):
    shop = world.item_manager
    price = shop.get_shop_items()['ice_cola']['price']
    player.set_money(price - 1)
    player.set_diamonds(price * 2)
    success, message = shop.buy_items('ice_cola')
    assert not success and '资金不足' in message
    assert (player.get_money(), player.get_diamonds()) == (price - 1, price * 2)
    player.set_money(price)
    assert shop.buy_items('ice_cola')[0]
    assert (player.get_money(), player.get_diamonds()) == (0, price * 2)


def test_work_settlement_only_changes_money(world, player):
    player.set_money(2000)
    player.set_diamonds(17)
    world.work_manager.works = 1000
    world.work_manager.works_done = 300
    world.settle_day()
    assert (player.get_money(), player.get_diamonds()) == (1300, 17)
