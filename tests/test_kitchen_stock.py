# -*- coding: utf-8 -*-
"""厨房库存与存档兼容回归测试。"""
import json

import pytest

from world import World


def _shop_work(sg):
    """返回不知火在商店的工作日程。"""
    for work in sg.schedule.get('works') or []:
        if work.get('location') == {'region': 'shop_street', 'node': 'shop'}:
            return work
    pytest.fail('未找到不知火在商店的工作日程')


def _arrive_shop(world):
    """按真实日程把不知火带到商店，并让玩家到达同一位置。"""
    sg = world.npc_manager.shipgirls['shiranui']
    work = _shop_work(sg)
    world.time_manager.day = 1
    world.time_manager.hour, world.time_manager.minute = work['time']['start']
    world.npc_manager.update_positions(0, world.map_manager, world.player)
    assert sg.is_working()
    assert sg.location == {'region': 'shop_street', 'node': 'shop'}
    world.player.location = {'region': 'shop_street', 'node': 'shop'}


def _roundtrip(data):
    """通过真实 JSON 往返后返回数据副本。"""
    return json.loads(json.dumps(data, ensure_ascii=False))


def test_buy_plain_fine_and_tea(world):
    """工作时可买普通、精选食材和茶叶，且返回 owned。"""
    _arrive_shop(world)
    assert 'dish_rice_box_0' not in world.item_manager.get_shop_items()
    assert not world.item_manager.buy_items('dish_rice_box_0')[0]
    for item_id in ('rice', 'rice_fine', 'tea_black'):
        assert world.item_manager.get_shop_items()[item_id]['owned'] == 0
        world.player.set_money(world.item_manager.items_db[item_id]['price'] + 10)
        ok, _ = world.item_manager.buy_items(item_id)
        assert ok
        assert world.item_manager.items[item_id] == 1
        assert world.item_manager.get_shop_items()[item_id]['owned'] == 1


def test_buy_multiple_and_failures(world):
    """多份按总价扣款；移走、非工作、他处和资金不足购买失败。"""
    _arrive_shop(world)
    price = world.item_manager.items_db['rice']['price']
    world.player.set_money(price * 2)
    ok, _ = world.item_manager.buy_items('rice', 2)
    assert ok and world.player.get_money() == 0 and world.item_manager.items == {'rice': 2}
    assert not world.item_manager.buy_items('rice')[0]
    world.player.set_money(price * 3)
    world.npc_manager.set_loc('shiranui', 'shop_street', 'street')
    assert not world.item_manager.buy_items('rice')[0]
    _arrive_shop(world)
    world.player.location = {'region': 'shop_street', 'node': 'gift_shop'}
    assert not world.item_manager.buy_items('rice')[0]
    _arrive_shop(world)
    work = _shop_work(world.npc_manager.shipgirls['shiranui'])
    world.time_manager.day = 1
    world.time_manager.hour, world.time_manager.minute = work['time']['end']
    world.npc_manager.update_positions(0, world.map_manager, world.player)
    world.player.location = {'region': 'shop_street', 'node': 'shop'}
    assert not world.npc_manager.shipgirls['shiranui'].is_working()
    assert not world.item_manager.buy_items('rice')[0]
    world.npc_manager.set_loc('shiranui', 'shop_street', 'shop')
    assert not world.item_manager.buy_items('rice')[0]
    assert world.item_manager.items == {'rice': 2}
    assert world.player.get_money() == price * 3


def test_use_and_take_items(world):
    """成品和原料不能直接使用；take_items 失败不扣、成功原子扣减。"""
    world.item_manager.items = {'dish_rice_box_0': 1, 'rice': 1, 'vegetable': 1, 'tea_black': 1}
    for item_id in ('dish_rice_box_0', 'rice', 'tea_black'):
        assert not world.item_manager.use_items(item_id)[0]
    assert world.item_manager.items == {'dish_rice_box_0': 1, 'rice': 1, 'vegetable': 1, 'tea_black': 1}
    assert not world.item_manager.take_items({'rice': 1, 'vegetable': 2})
    assert world.item_manager.items == {'dish_rice_box_0': 1, 'rice': 1, 'vegetable': 1, 'tea_black': 1}
    assert world.item_manager.take_items({'rice': 1, 'vegetable': 1})
    assert world.item_manager.items == {'dish_rice_box_0': 1, 'tea_black': 1}


def test_new_game_cooking_defaults_zero(world):
    """新开局玩家和舰娘料理能力与经验均为 0。"""
    assert world.player.abl.get('cooking_abl') == 0
    assert world.player.exp.get('cooking_exp') == 0
    for sg in world.npc_manager.get_all_npcs():
        assert sg.abl.get('cooking_abl') == 0, sg.id
        assert sg.exp.get('cooking_exp') == 0, sg.id


def test_old_save_missing_cooking_fields_restores_zero(world):
    """旧存档缺少料理字段时读回为 0。"""
    data = _roundtrip(world.save_manager.serialize_world())
    data['data']['player']['abl'].pop('cooking_abl', None)
    data['data']['player']['exp'].pop('cooking_exp', None)
    for state in data['data']['shipgirls'].values():
        state['abl'].pop('cooking_abl', None)
        state['exp'].pop('cooking_exp', None)
    other = World()
    assert other.save_manager.deserialize_world(data) is None
    assert other.player.abl.get('cooking_abl') == 0
    assert other.player.exp.get('cooking_exp') == 0
    for sg in other.npc_manager.get_all_npcs():
        assert sg.abl.get('cooking_abl') == 0, sg.id
        assert sg.exp.get('cooking_exp') == 0, sg.id


def test_nonzero_cooking_and_items_roundtrip(world):
    """非零料理进度、成品和原料经 JSON 往返后读回。"""
    world.player.abl['cooking_abl'] = 2
    world.player.exp['cooking_exp'] = 5
    sg = next(iter(world.npc_manager.get_all_npcs()))
    sg.abl['cooking_abl'] = 1
    sg.exp['cooking_exp'] = 7
    world.item_manager.items = {'dish_rice_box_0': 1, 'rice': 2}
    data = _roundtrip(world.save_manager.serialize_world())
    other = World()
    assert other.save_manager.deserialize_world(data) is None
    assert other.player.abl['cooking_abl'] == 2
    assert other.player.exp['cooking_exp'] == 5
    restored = other.npc_manager.shipgirls[sg.id]
    assert restored.abl['cooking_abl'] == 1
    assert restored.exp['cooking_exp'] == 7
    assert other.item_manager.items == {'dish_rice_box_0': 1, 'rice': 2}
