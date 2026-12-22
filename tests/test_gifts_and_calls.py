"""礼物购买、赠送、赴约和日程优先的实际入口验证。"""
import json

from config.attr_defs import ATTR_DEFS
from game_engine.commands._common import new_source
from game_engine.commands.interact.gifts import GIFT_PREFERENCES, GIFT_SOURCES, get_preference
from game_engine.data_pipeline.common_src_modify import common_src_modify
from game_engine.data_pipeline.favor.favor_calc import favor_calc
from game_engine.data_pipeline.trust.trust_calc import trust_calc
from game_engine.activities.daily import Read


def _gift_result(world, npc, preference):
    """独立计算经角色修正后的来源与关系变化，防止叠加旧的固定加成。"""
    src = common_src_modify(new_source(GIFT_SOURCES[preference]), npc)
    deltas = favor_calc(world.player, npc, src), trust_calc(world.player, npc, src)
    return src, deltas


def _check_gift(world, npc, option, preference):
    source, expected = _gift_result(world, npc, preference)
    before = npc.favor, npc.trust, dict(npc.palam)
    messages = world.command_manager.do_cmd('give_gift', option)
    assert (npc.favor - before[0], npc.trust - before[1]) == expected
    assert npc.palam != before[2]
    lines = [line for block in messages.blocks if block['kind'] == 'source' for line in block['lines']]
    assert len(lines) == 1 and lines[0].startswith(npc.name + ' ')
    for key, amount in source.items():
        if amount:
            assert f"{ATTR_DEFS['source'][key]['name']}({amount})" in lines[0]
    return messages


def _place(world, npc_id, npc_location, player_location=None):
    world.time_manager.hour, world.time_manager.minute = 12, 0
    npc = world.npc_manager.shipgirls[npc_id]
    npc.schedule['works'] = []
    npc.schedule['activities'] = []
    npc.cflag['have_encountered'] = True
    world.npc_manager.set_loc(npc.id, *npc_location)
    world.activity_manager.reset_activity(npc.id)
    world.activity_manager.reset_will_activity(npc.id)
    world.player.location = dict(zip(('region', 'node'), player_location or npc_location))
    return npc


def test_gift_catalog_and_purchase_guards(world):
    im = world.item_manager
    world.player.set_money(1000)
    assert 'oath_ring' in im.get_shop_items()
    assert not im.buy_items('gift_book')[0]
    world.player.location = {'region': 'shop_street', 'node': 'gift_shop'}
    command = next(c for c in world.command_manager.get_act_com() if c['key'] == 'gift_store')
    assert command['frontend'] and not command['needs_target']
    assert set(im.get_shop_items()) == {'gift_plush', 'gift_game', 'gift_book', 'gift_tea_set', 'gift_card_deck',
                                       'gift_star_atlas', 'gift_hairclip'}
    assert not im.buy_items('gift_rose')[0]
    assert not im.buy_items('gift_book', -1)[0]
    assert not im.buy_items('gift_book', True)[0]
    assert im.buy_items('gift_book', 2)[0]
    assert world.player.get_money() == 760 and im.items['gift_book'] == 2
    assert not im.use_items('gift_book')[0]
    assert im.items['gift_book'] == 2
    world.player.location['node'] = 'flower_shop'
    assert set(im.get_shop_items()) == {'gift_potted_plant', 'gift_rose', 'gift_lily', 'gift_bouquet', 'gift_silvervine'}
    assert im.buy_items('gift_rose')[0]
    assert not im.buy_items('gift_book')[0]


def test_persona_preferences_reference_real_roles_and_catalog(world):
    assert len(GIFT_PREFERENCES) == 18
    for npc_id, gifts in GIFT_PREFERENCES.items():
        assert npc_id in world.npc_manager.shipgirls
        for item_id, preference in gifts.items():
            assert world.item_manager.items_db[item_id]['gift']
            assert preference in ('like', 'dislike')
    assert get_preference('ayanami', 'gift_game') == 'like'
    assert get_preference('cleveland', 'gift_rose') == 'dislike'
    assert get_preference('atlanta', 'gift_star_atlas') == 'like'
    assert get_preference('atlanta', 'gift_book') == 'neutral'
    assert get_preference('javelin', 'gift_hairclip') == 'like'
    assert get_preference('akashi', 'gift_silvervine') == 'like'
    assert get_preference('akashi', 'gift_book') == 'neutral'
    assert get_preference('enterprise', 'gift_game') == 'neutral'


def test_persona_gifts_can_be_bought_and_trigger_matching_dialogue(world, monkeypatch):
    im, cm = world.item_manager, world.command_manager
    world.player.set_money(1000)
    monkeypatch.setattr('game_engine.managers.NpcManager.randint', lambda a, b: b)
    monkeypatch.setattr(world.activity_manager, 'roll_activity', lambda sg_id: None)
    scenarios = (
        ('atlanta', 'gift_star_atlas', 'gift_shop', '星图'),
        ('javelin', 'gift_hairclip', 'gift_shop', '发饰'),
        ('akashi', 'gift_silvervine', 'flower_shop', '木天蓼'),
    )
    for npc_id, _, shop, _ in scenarios:
        _place(world, npc_id, ('shop_street', shop))
    for npc_id, item_id, shop, keyword in scenarios:
        npc = world.npc_manager.shipgirls[npc_id]
        world.player.location = {'region': 'shop_street', 'node': shop}
        assert im.buy_items(item_id)[0]
        result = _check_gift(world, npc, {'target_id': npc.id, 'item_id': item_id}, 'like')
        assert any('「' in line and keyword in line for line in result), npc_id
        assert item_id not in im.items
    assert world.player.get_money() == 710


def test_gift_per_target_daily_cooldown_and_save(world, monkeypatch):
    npc = _place(world, 'Z23', ('shop_street', 'plaza'))
    other = _place(world, 'javelin', ('shop_street', 'plaza'))
    cleveland = _place(world, 'cleveland', ('shop_street', 'plaza'))
    monkeypatch.setattr('game_engine.managers.NpcManager.randint', lambda a, b: b)
    monkeypatch.setattr(world.activity_manager, 'roll_activity', lambda sg_id: None)
    im, cm = world.item_manager, world.command_manager
    im.gain_items('gift_book', 3)
    liked, neutral, disliked = [_gift_result(world, npc, p) for p in ('like', 'neutral', 'dislike')]
    assert liked[0]['happiness_source'] > neutral[0]['happiness_source'] > 0
    assert disliked[0]['disgust_source'] > 0
    assert liked[1][0] > neutral[1][0] > disliked[1][0]
    assert liked[1][1] > neutral[1][1] > disliked[1][1]
    opt = cm.get_cmd_options('give_gift', npc.id)[0]
    assert opt['value'] == {'target_id': npc.id, 'item_id': 'gift_book'}
    _check_gift(world, npc, opt['value'], 'like')
    assert world.time_manager.minute == 1 and im.items['gift_book'] == 2
    assert not cm.do_cmd('give_gift', opt['value'])
    assert im.items['gift_book'] == 2
    _check_gift(world, other, {'target_id': other.id, 'item_id': 'gift_book'}, 'neutral')
    im.gain_items('gift_rose')
    _check_gift(world, cleveland, {'target_id': cleveland.id, 'item_id': 'gift_rose'}, 'dislike')
    assert 'gift_rose' not in im.items
    saved = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(saved) is None
    assert world.item_manager.items['gift_book'] == 1
    assert not cm.get_cmd_options('give_gift', npc.id)
    world.time_manager.day += 1
    _place(world, npc.id, ('shop_street', 'plaza'))
    assert cm.get_cmd_options('give_gift', npc.id)


def test_gift_invalid_target_and_schedule_preserve_inventory(world):
    npc = _place(world, 'Z23', ('shop_street', 'plaza'))
    im, cm = world.item_manager, world.command_manager
    im.gain_items('gift_book')
    im.gain_items('royal_tea')
    assert not cm.do_cmd('give_gift', {'target_id': npc.id, 'item_id': 'royal_tea'})
    npc.schedule['activities'] = [{'desc': '固定活动', 'location': dict(npc.location),
                                   'time': {'start': [12, 1], 'end': [13, 0]}}]
    assert not cm.do_cmd('give_gift', {'target_id': npc.id, 'item_id': 'gift_book'})
    assert im.items == {'gift_book': 1, 'royal_tea': 1}
    assert not npc.is_cmd_cooling_down('give_gift', world.time_manager.get_total_minutes())
    assert world.time_manager.minute == 0


def test_call_actual_path_time_wait_and_cancel(world):
    npc = _place(world, 'Z23', ('shop_street', 'street'), ('shop_street', 'gift_shop'))
    jm = world.juus_manager
    assert jm.get_contact_detail(npc.id)['call_available']
    res = jm.call_contact(npc.id)
    assert res['success'] and res['minutes'] == 3
    assert world.time_manager.minute == 0 and npc.location['node'] == 'street'
    assert jm.get_contact_detail(npc.id)['call_status'] == 'travel'
    world.advance_time_with_events(1)
    assert npc.location['node'] == 'street'
    assert jm.get_contact_detail(npc.id)['call_eta'] == 2
    world.advance_time_with_events(2)
    assert npc.location == world.player.location
    assert jm.get_contact_detail(npc.id)['call_status'] == 'arrived'
    world.advance_time_with_events(9)
    assert npc.location == world.player.location
    assert jm.get_contact_detail(npc.id)['call_status'] == 'arrived'
    assert jm.cancel_call(npc.id)['success']
    assert jm.get_contact_detail(npc.id)['call_status'] == 'idle'


def test_call_rejects_activity_schedule_and_home_access(world):
    npc = _place(world, 'akashi', ('shop_street', 'street'), ('shop_street', 'gift_shop'))
    jm = world.juus_manager
    am = world.activity_manager
    activity = Read('read', world.time_manager.get_total_minutes())
    am.activities[npc.id] = activity
    assert not jm.call_contact(npc.id)['success']
    assert am.activities[npc.id] is activity
    am.reset_activity(npc.id)
    npc.schedule['works'] = [{'desc': '工作', 'location': {'region': 'shop_street', 'node': 'shop'},
                              'time': {'start': [12, 2], 'end': [13, 0]}}]
    assert not jm.call_contact(npc.id)['success']
    assert not npc.move_steps
    npc.schedule['works'] = []
    world.player.location = {'region': 'home', 'node': 'living_room'}
    assert not jm.call_contact(npc.id)['success']
    assert not npc.move_steps


def test_call_player_leaves_and_new_schedule_preempts(world):
    npc = _place(world, 'Z23', ('shop_street', 'street'), ('shop_street', 'gift_shop'))
    jm = world.juus_manager
    assert jm.call_contact(npc.id)['success']
    world.player.location['node'] = 'flower_shop'
    world.advance_time_with_events(0)
    assert not jm.contact_calls.is_reserved(npc.id) and not npc.move_steps

    assert jm.call_contact(npc.id)['success']
    npc.schedule['works'] = [{'desc': '临时工作', 'location': {'region': 'shop_street', 'node': 'shop'},
                              'time': {'start': [12, 1], 'end': [13, 0]}}]
    world.advance_time_with_events(1)
    assert npc.is_working() and npc.location['node'] == 'shop'
    assert not jm.contact_calls.is_reserved(npc.id)


def test_call_save_restore_and_old_save(world):
    npc = _place(world, 'Z23', ('shop_street', 'street'), ('shop_street', 'gift_shop'))
    jm = world.juus_manager
    assert jm.call_contact(npc.id)['success']
    world.advance_time_with_events(1)
    saved = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(saved) is None
    assert jm.get_contact_detail(npc.id)['call_status'] == 'travel'
    assert jm.get_contact_detail(npc.id)['call_eta'] == 2
    world.advance_time_with_events(2)
    assert jm.get_contact_detail(npc.id)['call_status'] == 'arrived'
    assert world.npc_manager.shipgirls[npc.id].location == world.player.location
    old_save = json.loads(json.dumps(world.save_manager.serialize_world()))
    old_save['data']['juus'] = {}
    assert world.save_manager.deserialize_world(old_save) is None
    assert jm.get_contact_detail(npc.id)['call_status'] == 'idle'
