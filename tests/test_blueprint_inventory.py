"""核对装备图纸的发放、库存、张数、批量合成以及旧确认保护。"""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import random

import pytest

from api import Api
from config.sea_config import STARTER_DESIGNS
from game_engine.blueprints import COSTS, POOLS, SOURCES, default_design, victory_designs
from game_engine.ship_gear import GEAR
from world import World


GUN = 'equip_21340'
OTHER = 'equip_41040'


@pytest.fixture
def game(tmp_path):
    w = World([])
    w.save_manager.sav_dir = tmp_path
    api = Api.__new__(Api)
    api._bind(w)
    setup = {'mode': 'new', 'faction': '铁血', 'ship_ids': ['Z23']}
    assert api.call('setting_manager', 'apply_initial_settings', '图纸核验', 2050, 2050, setup)['success']
    return api


def catalog(game):
    return game.call('research_manager', 'blueprint_catalog')


def compose(game, **payload):
    return game.call('research_manager', 'execute', 'compose', payload)


def counts(game, key=GUN):
    return next(row for row in catalog(game)['items'] if row['id'] == key)


def test_pool_rotation_only_uses_the_local_table_and_does_not_change_port_rng():
    previous = random.getstate()
    for stage, choices in POOLS.items():
        if not choices:
            assert stage in ('1-1', '1-2', '1-3')
            pool = STARTER_DESIGNS[stage]
            assert default_design(stage) is None
            assert len(pool) == len(set(pool)) >= 2
            assert all(key in SOURCES and GEAR['items'][key]['rarity'] == '稀有' for key in pool)
            for cycle in range(3):
                seen = Counter()
                for i in range(len(pool)):
                    wins = cycle * len(pool) + i
                    drawn = victory_designs(stage, wins, None)
                    assert sum(drawn.values()) == 1 and victory_designs(stage, wins, None) == drawn
                    seen.update(drawn)
                assert seen == Counter(pool)
            with pytest.raises(ValueError):
                victory_designs(stage, 0, pool[0])
            continue
        gold = {k for k in choices if GEAR['items'][k]['rarity'] == '超稀有'}
        for cycle in range(3):
            seen = Counter()
            for i in range(len(choices)):
                rewards = victory_designs(stage, cycle * len(choices) + i, default_design(stage))
                assert not rewards.keys() - set(choices)
                assert sum(rewards.values()) == 3
                assert all(rewards.get(k, 0) <= 1 for k in gold)
                seen.update(rewards)
            assert set(seen) == set(choices)
            assert all(seen[key] == 1 for key in gold)
        for key in choices:
            result = victory_designs(stage, 0, key)
            assert sum(result.values()) == 3
            if key in gold:
                assert result[key] == 1
            else:
                assert result[key] >= 2
    assert previous == random.getstate()


def test_catalog_shows_only_open_recipes_and_does_not_forge_stock(game):
    a = catalog(game)
    assert len(a['items']) == len(SOURCES) == 100
    assert {row['id'] for row in a['items']} < COSTS.keys()
    for row in a['items']:
        assert row['random_stages'] == [k for k, pool in STARTER_DESIGNS.items() if row['id'] in pool]
        for stage in row['stages']:
            for win in range(len(POOLS[stage])):
                assert victory_designs(stage, win, row['id'])[row['id']] >= row['target_yield'] > 0
    assert not any(row['pieces'] or row['owned'] for row in a['items'])
    assert counts(game)['count'] == 5 and counts(game)['money'] == 60
    assert counts(game)['stages'] == ['1-4']
    assert not game.managers['item_manager'].items
    assert game.call('research_manager', 'snapshot')['items'][GUN]['blueprint'] == 5
    assert game.call('research_manager', 'snapshot', 'Z23')['items'][GUN]['blueprint'] == 5
    # 客户端即使改了自己的目录，正式配方、来源和属性都不随之改变。
    a['items'][0]['stages'].append('1-1')
    a['items'][0]['count'] = 1
    a['items'][0]['stats'].clear()
    assert '1-1' not in catalog(game)['items'][0]['stages']
    assert catalog(game)['items'][0]['count'] == 5
    assert catalog(game)['items'][0]['stats']


def test_batch_uses_only_same_model_and_server_cost_and_rejects_repeats(game):
    w = game.managers['world']
    w.research_manager.blueprints.gain({GUN: 54, OTHER: 20})
    w.item_manager.gain_items('steel_basic', 99)
    stamp = catalog(game)['revision']
    good = {'id': GUN, 'count': 10, 'revision': stamp, 'money': 0, 'pieces': 1, 'reward': OTHER}
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda _: compose(game, **good), range(3)))
    assert sum(r['ok'] for r in results) == 1
    assert all(r['state']['money'] == 900 for r in results)
    assert w.time_manager.get_total_minutes() == 420
    assert w.item_manager.items == {GUN: 10, 'steel_basic': 99}
    assert w.research_manager.blueprints.pieces == {GUN: 4, OTHER: 20}
    assert not compose(game, id=GUN, count=1, revision=catalog(game)['revision'])['ok']
    assert counts(game)['pieces'] == 4 and counts(game)['owned'] == 10
    assert w.player.money == 900


def test_old_slot_and_old_wallet_cannot_confirm_and_bad_quantities_never_charge(game):
    w = game.managers['world']
    w.research_manager.blueprints.gain({GUN: 10})
    stamp = catalog(game)['revision']
    game.call('save_manager', 'save_game', 1)
    assert game.call('save_manager', 'load_game', 1) is None
    assert not compose(game, id=GUN, count=1, revision=stamp)['ok']
    stamp = catalog(game)['revision']
    w.player.set_money(60)
    assert not compose(game, id=GUN, count=1, revision=stamp)['ok']
    expected = catalog(game)
    stamp = expected['revision']
    for bad in (None, True, 0, -1, 0.1, 11, '1', {}, [], 2):
        assert not compose(game, id=GUN, count=bad, revision=stamp)['ok']
    for key in (None, [], {}, 'steel_fine', next(k for k in COSTS if k not in SOURCES)):
        assert not compose(game, id=key, count=1, revision=stamp)['ok']
    assert not compose(game, id=GUN, count=1, revision=True)['ok']
    assert catalog(game) == expected
    assert compose(game, id=GUN, count=1, revision=stamp)['ok']
    assert counts(game)['pieces'] == 5 and w.player.money == 0
    assert not compose(game, id=GUN, count=1, revision=catalog(game)['revision'])['ok']


def test_old_save_and_bad_rows_do_not_cross_models_or_create_new_receipts(game):
    w = game.managers['world']
    w.item_manager.gain_items('steel_basic', 13)
    w.item_manager.gain_items(OTHER, 2)
    w.research_manager.blueprints.gain({GUN: 1})
    before = deepcopy(w.save_manager.serialize_world())
    research = before['data']['research']
    del research['blueprints']
    assert w.save_manager.deserialize_world(before) is None
    assert not w.research_manager.blueprints.pieces
    research['blueprints'] = {GUN: True, OTHER: -1, 'equip_unknown': 9999, 'equip_1640': 5}
    assert w.save_manager.deserialize_world(before) is None
    assert w.research_manager.blueprints.pieces == {'equip_1640': 5}
    assert w.item_manager.items == {'steel_basic': 13, OTHER: 2}
    assert compose(game, id='equip_1640', count=1, revision=catalog(game)['revision'])['ok']
    assert not w.research_manager.blueprints.pieces
    assert w.item_manager.items['equip_1640'] == 1
