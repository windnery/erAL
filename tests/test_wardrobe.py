"""用正式界面接口验证日常着装、地点交易以及新旧存档。"""

import json
from collections import Counter
from copy import deepcopy

import pytest

from api import Api


SHOP = {'region': 'shop_street', 'node': 'clothing_shop'}


@pytest.fixture
def api(world, tmp_path):
    world.save_manager.sav_dir = tmp_path
    client = Api.__new__(Api)
    client._bind(world)
    return client


def _items(api, ship_id='Z23'):
    result = api.call('wardrobe_manager', 'snapshot', ship_id)
    assert result['success']
    return {item['id']: item for item in result['items']}


def _purchase(world, api, *keys):
    world.player.location = SHOP.copy()
    world.player.set_money(3000)
    for key in keys:
        assert api.call('wardrobe_manager', 'buy', key)['success']


def test_clothing_shop_is_local_and_checks_the_final_price(world, api):
    def commands():
        return {c['key']: c for c in api.call('world', 'get_state')['act_com']}

    assert 'clothing_shop' not in commands()
    assert not api.call('wardrobe_manager', 'buy', 'white_tee')['success']
    _purchase(world, api)
    assert commands()['clothing_shop'] == {
        'key': 'clothing_shop', 'name': '选购服装', 'needs_target': False, 'cat': '日常', 'frontend': True}
    assert 'window_shop' in commands()
    state = api.call('wardrobe_manager', 'snapshot')
    assert len(state['groups']) == 8
    assert Counter(i['group'] for i in state['items']) == {g: 3 for g in state['groups']}
    assert all(30 <= i['price'] <= 320 for i in state['items'])
    item = _items(api)['white_tee']
    price = item['price']
    world.player.set_money(2 * price)
    world.player.set_diamonds(999)
    before = world.time_manager.get_total_minutes()
    for count in (False, True, -1, 0, 1.5, '2', 100, 3):
        assert not api.call('wardrobe_manager', 'buy', item['id'], count)['success']
    assert not api.call('wardrobe_manager', 'buy', 'unknown')['success']
    assert world.player.money == price * 2
    assert api.call('wardrobe_manager', 'buy', item['id'], 2)['success']
    assert world.player.money == 0 and world.player.diamonds == 999
    assert world.time_manager.get_total_minutes() == before
    assert _items(api)['white_tee']['available'] == 2
    world.player.set_money(3000)
    world.player.location = {'region': 'shop_street', 'node': 'shop'}
    assert not api.call('wardrobe_manager', 'buy', item['id'])['success']
    assert world.player.money == 3000
    assert _items(api)['white_tee']['owned'] == 2


def test_dress_swaps_refund_both_items_and_do_not_touch_skins_or_gear(world, api, z23):
    _purchase(world, api, 'white_tee', 'striped_shirt', 'pleated_skirt', 'summer_dress',
              'hoodie', 'loafers', 'ankle_socks', 'ribbon', 'bow')
    state = deepcopy(world.research_manager.save())
    skin = world.skin_manager.get_ship_skin_paths(z23.id)
    body = z23.body_slots.copy()
    for key in ('white_tee', 'pleated_skirt', 'hoodie', 'loafers', 'ankle_socks', 'ribbon', 'bow'):
        assert api.call('wardrobe_manager', 'change', z23.id, key, True)['success']
    assert _items(api)['summer_dress']['replaces'] == ['纯白短袖', '藏蓝百褶裙']
    assert api.call('wardrobe_manager', 'change', z23.id, 'summer_dress', True)['success']
    items = _items(api)
    assert items['white_tee']['available'] == items['pleated_skirt']['available'] == 1
    assert items['white_tee']['replaces'] == items['pleated_skirt']['replaces'] == ['浅蓝连衣裙']
    assert items['summer_dress']['available'] == 0
    assert api.call('wardrobe_manager', 'change', z23.id, 'white_tee', True)['success']
    assert _items(api)['striped_shirt']['replaces'] == ['纯白短袖']
    assert api.call('wardrobe_manager', 'change', z23.id, 'striped_shirt', True)['success']
    items = _items(api)
    assert items['summer_dress']['available'] == items['white_tee']['available'] == 1
    assert {k for k, item in items.items() if item['wearing']} == {
        'striped_shirt', 'hoodie', 'loafers', 'ankle_socks', 'ribbon', 'bow'}
    assert world.research_manager.save() == state
    assert world.skin_manager.get_ship_skin_paths(z23.id) == skin
    assert z23.body_slots == body


def test_shared_clothes_limit_and_repeated_requests(world, api):
    _purchase(world, api, 'summer_dress')
    change = lambda *args: api.call('wardrobe_manager', 'change', *args)['success']
    assert change('Z23', 'summer_dress', True)
    for args in (('Z23', 'summer_dress', True), ('Z23', 'loafers', True), ('z1', 'summer_dress', True),
                 ('z1', 'summer_dress', False), ('unknown', 'summer_dress', True), ('Z23', 'summer_dress', 1)):
        assert not change(*args)
    assert _items(api, 'z1')['summer_dress']['wearers'] == ['Z23']
    assert api.call('wardrobe_manager', 'buy', 'summer_dress')['success']
    assert change('z1', 'summer_dress', True)
    assert _items(api)['summer_dress']['available'] == 0
    for ship_id in ('Z23', 'z1'):
        assert change(ship_id, 'summer_dress', False)
        assert not change(ship_id, 'summer_dress', False)
    assert _items(api)['summer_dress']['available'] == _items(api)['summer_dress']['owned'] == 2
    assert not world.wardrobe_manager.worn


def test_save_load_and_switch_to_legacy_save_clears_previous_outfits(world, api, tmp_path):
    _purchase(world, api, 'summer_dress', 'loafers')
    assert api.call('wardrobe_manager', 'change', 'Z23', 'summer_dress', True)['success']
    api.call('save_manager', 'save_game', 1)
    data = json.loads((tmp_path / 'slot_1.json').read_text(encoding='utf-8'))
    data['data'].pop('wardrobe')
    (tmp_path / 'slot_2.json').write_text(json.dumps(data), encoding='utf-8')
    assert api.call('wardrobe_manager', 'change', 'Z23', 'summer_dress', False)['success']
    assert api.call('save_manager', 'load_game', 1) is None
    assert _items(api)['summer_dress']['wearing']
    assert _items(api)['loafers']['available'] == 1
    assert api.call('save_manager', 'load_game', 2) is None
    assert all(not i['owned'] and not i['wearers'] for i in _items(api).values())
    assert not world.wardrobe_manager.worn


def test_invalid_outfits_do_not_overwrite_current_world(world, api):
    _purchase(world, api, 'summer_dress', 'white_tee')
    data = world.save_manager.serialize_world()
    original = world.wardrobe_manager.save()
    world.player.set_money(777)
    for broken in ({'Z23': {'dress': 'summer_dress', 'top': 'white_tee'}},
                   {'Z23': {'dress': 'summer_dress'}, 'z1': {'dress': 'summer_dress'}},
                   {'missing': {'top': 'white_tee'}}, {'Z23': {'bottom': 'white_tee'}},
                   {'Z23': {'top': 'striped_shirt'}}):
        data['data']['wardrobe']['worn'] = broken
        assert world.save_manager.deserialize_world(data)
        assert world.player.money == 777
        assert world.wardrobe_manager.save() == original
