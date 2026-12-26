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
    for key, count in {'equip_11040': 1, 'steel_basic': 12, 'explosive_basic': 9, 'rubber_natural': 8}.items():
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
    assert world.player.money == 4000 - 100 - 30 * 3 - 48 * 6 - 450
    world.save_manager.save_game(1)
    bag.items.clear()
    assert world.save_manager.load_game(1) is None
    assert bag.get_state()['equip_11140']['num'] == 1


def test_retrofit_preserves_identity_and_skin(world):
    assert Counter(i['rarity'] for i in RETROFITS.values()) == {'R': 18, 'SR': 17, 'SSR': 21, 'UR': 4}
    ship = world.npc_manager.shipgirls['fusou']
    ship.favor = 456
    before = ship.location.copy()
    world.player.money = 5400
    world.port_manager.cubes = 6
    assert run(world, 'buy', 'part_fusou', count=3)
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
