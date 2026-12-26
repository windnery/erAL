"""科研区按正式世界和当前舰娘名单执行。存档只写入测试临时目录。"""

from collections import Counter

import pytest

from game_engine.managers.ResearchManager import PHASE_TIME, RETROFITS
from world import World


@pytest.fixture
def world(tmp_path):
    game = World()
    game.save_manager.sav_dir = tmp_path
    return game


def run(game, action, key, **args):
    return game.research_manager.execute(action, {'id': key, **args})['ok']


def test_project_thresholds_parallel_and_claim(world):
    research = world.research_manager
    projects = {row['name']: row for row in research.snapshot()['projects']}
    assert len(projects) == 35
    assert projects['哈尔滨']['minimum'] == 2 and projects['哈尔滨']['high'] == 2
    assert projects['君主']['minimum'] == 6 and projects['君主']['money'] == 12000
    assert projects['腓特烈大帝']['minimum'] == 7 and projects['腓特烈大帝']['money'] == 24000
    assert projects['腓特烈大帝']['cubes'] == 60 and projects['腓特烈大帝']['high'] == 4
    key = projects['海王星']['id']
    assert run(world, 'start', key, stage=1)
    assert not run(world, 'start', projects['君主']['id'], stage=1)
    assert run(world, 'start', projects['哈尔滨']['id'], stage=1)
    time = world.time_manager
    time.day += 10
    royal = [s['id'] for s in research.snapshot()['members'] if s['faction'] == '皇家']
    research.combat_level.update({royal[0]: 101, royal[1]: 100})
    assert not run(world, 'start', key, stage=2)
    world.player.money = 8
    assert run(world, 'train', royal[1], count=1)
    assert run(world, 'start', key, stage=2)
    assert research.jobs[key]['finish'] == time.get_total_minutes() + PHASE_TIME
    time.day += 12
    world.port_manager.cubes = 39
    assert not run(world, 'start', key, stage=3)
    world.port_manager.cubes = 40
    assert run(world, 'start', key, stage=3)
    assert world.port_manager.cubes == 0 and not run(world, 'start', key, stage=3)
    time.day += 10
    world.player.money = 7999
    assert not run(world, 'start', key, stage=4)
    assert world.player.money == 7999
    world.player.money += 1
    assert run(world, 'start', key, stage=4)
    assert world.player.money == 0
    time.day += 9
    assert not run(world, 'collect', key)
    world.save_manager.save_game(1)
    assert world.save_manager.load_game(1) is None
    assert not run(world, 'collect', key)
    time.day += 1
    assert run(world, 'collect', key)
    assert not run(world, 'collect', key)
    assert world.npc_manager.shipgirls[key].combat_level == 1
    assert world.npc_manager.shipgirls[key].effective_rarity == 'PR'
    world.save_manager.save_game(1)
    assert world.save_manager.load_game(1) is None
    assert key in world.npc_manager.shipgirls and key not in research.jobs
    assert run(world, 'start', projects['君主']['id'], stage=1)


def test_training_from_level_one_and_faction_boundaries():
    game = World(['Z23'])
    r = game.research_manager
    assert not run(game, 'train', 'enterprise', count=10)
    assert not run(game, 'train', 'Z23', count=True)
    assert not run(game, 'train', 'Z23', count=10)
    game.player.money = 800
    started = game.time_manager.get_total_minutes()
    for _ in range(4):
        assert run(game, 'train', 'Z23', count=25)
    assert game.time_manager.get_total_minutes() - started == 600
    assert game.player.money == 0 and r.combat_level['Z23'] == 101
    assert game.npc_manager.shipgirls['Z23'].combat_level == 101
    assert not run(game, 'start', 'research_001', stage=1)
    game.port_manager.buildings['铁血'] = set()
    game.player.money = 10000
    assert not run(game, 'buy', 'part_Z23', count=1)
    assert not run(game, 'start', 'research_004', stage=1)
    r.load(None)
    assert r.combat_level == {'Z23': 1}


def test_inventory_and_two_step_research(world):
    world.player.money = 4000
    bag = world.item_manager
    assert not run(world, 'buy', 'equip_11140', count=1)
    assert not run(world, 'buy', 'steel_basic', count=-1)
    assert not run(world, 'buy', 'steel_basic', count=True)
    assert 'steel_basic' not in bag.get_shop_items()
    assert not run(world, 'buy', 'equip_11040', count=1)
    bag.gain_items('equip_11040')
    for key, count in {'steel_basic': 12, 'explosive_basic': 9, 'rubber_natural': 8}.items():
        assert run(world, 'buy', key, count=count)
    stock = dict(bag.items)
    cash = world.player.money
    assert not bag.use_items('steel_basic')[0]
    assert not run(world, 'craft', 'equip_11060')
    assert bag.items == stock and world.player.money == cash
    assert run(world, 'buy', 'rubber_natural', count=1)
    assert run(world, 'craft', 'equip_11060')
    assert bag.items == {'equip_11060': 1}
    assert run(world, 'buy', 'steel_fine', count=18)
    assert run(world, 'buy', 'explosive_b', count=15)
    assert run(world, 'buy', 'rubber_synthetic', count=15)
    assert run(world, 'craft', 'equip_11140')
    assert bag.items == {'equip_11140': 1}
    assert world.player.money == 4000 - 30 * 3 - 48 * 6 - 450
    world.save_manager.save_game(1)
    bag.items.clear()
    assert world.save_manager.load_game(1) is None
    assert bag.get_state()['equip_11140']['num'] == 1


def test_retrofit_preserves_identity_and_skin(world):
    assert Counter(i['rarity'] for i in RETROFITS.values()) == {'R': 18, 'SR': 17, 'SSR': 21, 'UR': 4}
    ship = world.npc_manager.shipgirls['fusou']
    ship.favor = 456
    before = ship.location.copy()
    world.player.money = 4800
    world.port_manager.cubes = 6
    assert not run(world, 'buy', 'part_fusou', count=3)
    assert run(world, 'buy', 'gold_bulin', count=3)
    assert run(world, 'retrofit', 'fusou', step=1)
    assert not run(world, 'retrofit', 'fusou', step=1)
    assert run(world, 'retrofit', 'fusou', step=2)
    assert ship.effective_rarity == 'R' and ship.effective_ship_type == '战列'
    assert run(world, 'retrofit', 'fusou', step=3)
    assert not run(world, 'retrofit', 'fusou', step=4)
    assert world.npc_manager.shipgirls['fusou'] is ship
    assert ship.favor == 456 and ship.location == before and ship.rarity == 'R'
    assert ship.effective_rarity == 'SR' and ship.effective_ship_type == '航战'
    assert world.player.money == world.port_manager.cubes == 0
    assert 'fusou_retrofit' in world.skin_manager.unlocked_skins
    assert 'first_retrofit' in world.codex_manager.achievements
    world.save_manager.save_game(1)
    assert world.save_manager.load_game(1) is None
    assert world.npc_manager.shipgirls['fusou'].retrofitted
    world.research_manager.load({})
    assert not world.npc_manager.shipgirls['fusou'].retrofitted
    assert world.npc_manager.shipgirls['fusou'].effective_rarity == 'R'
    assert 'fusou_retrofit' in world.skin_manager.unlocked_skins


SPECIAL_ITEMS = {
    'warspite': '战士的心得', 'san_diego': '闪耀的麦克风',
    'yuudachi': '烤肉味香水', 'eldridge': '电气增幅装置',
}


def test_retrofit_materials_match_shop_and_preview(world):
    lab = world.research_manager
    state = lab.snapshot()
    assert {v['ship']: v['name'] for v in state['items'].values() if v.get('ship')} == SPECIAL_ITEMS
    for step in range(3):
        lab.load({'retrofits': dict.fromkeys(RETROFITS, step)})
        rows = {r['id']: r['refit'] for r in lab.snapshot()['members'] if r['refit']}
        assert rows.keys() == RETROFITS.keys()
        for key, refit in rows.items():
            expected = {'gold_bulin': 1}
            if key in SPECIAL_ITEMS and step == 2:
                expected['part_' + key] = 1
            assert refit['items'] == expected
            assert refit.get('special_item') == SPECIAL_ITEMS.get(key)


@pytest.mark.parametrize('key', SPECIAL_ITEMS)
def test_special_item_only_required_for_final_retrofit(world, key):
    world.player.money = 10000
    world.port_manager.cubes = 15
    assert run(world, 'buy', 'gold_bulin', count=3)
    for step in (1, 2):
        assert run(world, 'retrofit', key, step=step)
    part = 'part_' + key
    product = world.research_manager.snapshot()['items'][part]
    assert product['ship_name'] == world.npc_manager.shipgirls[key].name
    assert product['price'] == 200 and product['name'] == SPECIAL_ITEMS[key]
    # 其他舰娘的专属道具不可替用，篡改预览材料也不能绕过服务端校验。
    wrong_part = 'part_' + next(other for other in SPECIAL_ITEMS if other != key)
    assert run(world, 'buy', wrong_part, count=1)
    assert not run(world, 'retrofit', key, step=3, items={'gold_bulin': 1})
    assert world.item_manager.items == {'gold_bulin': 1, wrong_part: 1}
    assert world.player.money == 3000 and world.port_manager.cubes == 5
    assert world.research_manager.retrofits[key] == 2
    assert run(world, 'buy', part, count=1)
    assert run(world, 'retrofit', key, step=3)
    assert not run(world, 'retrofit', key, step=3)
    assert world.item_manager.items == {wrong_part: 1}
    assert world.player.money == 300 and world.port_manager.cubes == 0
    assert world.research_manager.is_retrofitted(key)


def test_legacy_retrofit_inventory_and_progress(world):
    world.player.money = 3500
    world.port_manager.cubes = 7
    world.item_manager.items = {'part_warspite': 2, 'part_fusou': 3, 'gold_bulin': 2}
    world.research_manager.load({'retrofits': {'warspite': 2, 'fusou': 2}})
    world.save_manager.save_game(1)
    world.item_manager.items.clear()
    assert world.save_manager.load_game(1) is None
    assert '旧版组件' in world.item_manager.get_state()['part_fusou']['desc']
    assert 'part_fusou' not in world.research_manager.snapshot()['items']
    assert world.item_manager.get_state()['part_warspite']['name'] == '战士的心得'
    assert run(world, 'retrofit', 'warspite', step=3)
    assert run(world, 'retrofit', 'fusou', step=3)
    assert world.item_manager.items == {'part_warspite': 1, 'part_fusou': 3}
    assert world.player.money == world.port_manager.cubes == 0
