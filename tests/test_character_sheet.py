"""角色页读取真实模板、等级和库存，不改变游戏结算。"""
import json
from copy import deepcopy

from api import Api
from config.abl_config import EXP2ABL
from data.data_loader import DATA_DIR
from game_engine.ship_gear import GEAR
from tools.build_ship_panels import build


def attributes(state):
    return {row['name']: row for row in state['attributes']}


def test_panel_templates_match_all_ship_and_retrofit_variants():
    templates = json.loads((DATA_DIR / 'research/ship_panels.json').read_text(encoding='utf-8'))
    assert templates == build()
    assert templates.keys() == GEAR['ships'].keys()
    for key, variants in templates.items():
        assert variants.keys() == GEAR['ships'][key].keys()
        for panel in variants.values():
            assert type(panel['oil']) is int and panel['oil'] > 0
            assert len(panel['base']) == 12
            assert panel['base'].keys() == panel['growth'].keys()
            assert not panel.get('refit', {}).keys() - panel['base'].keys()


def test_gear_and_levels_refresh_reference_without_affecting_life_stats(world, z23):
    lab = world.research_manager
    world.player.money = 10000
    assert attributes(lab.snapshot('Z23'))['耐久']['estimate'] == 851
    assert lab.execute('train', {'id': 'Z23', 'count': 10})['ok']
    state = lab.snapshot('Z23')
    assert state['level'] == 11
    stats = attributes(state)
    assert stats['耐久']['gained'] == 97
    assert stats['炮击']['estimate'] == 58.09
    world.item_manager.gain_items('equip_11040')
    original = deepcopy(z23.base)
    payload = {'id': 'Z23', 'slot': 0, 'item': 'equip_11040', 'expected': None}
    result = lab.execute('change_gear', payload)
    assert result['ok']
    gun = attributes(result['state'])['炮击']
    assert gun['gear'] == 12 and gun['estimate'] == 70.09
    assert world.get_character_summary('Z23')['equipment'] == ['76mm火炮T3']
    result = lab.execute('change_gear', dict(payload, item=None, expected='equip_11040'))
    assert result['ok'] and attributes(result['state']) == stats
    assert z23.base == original


def test_retrofit_uses_dedicated_profile_and_bonus_only_once(world, tmp_path):
    world.save_manager.sav_dir = tmp_path
    world.player.money = 10000
    world.port_manager.cubes = 6
    lab = world.research_manager
    world.item_manager.gain_items('gold_bulin', 3)
    for step in (1, 2):
        assert lab.execute('retrofit', {'id': 'fusou', 'step': step})['ok']
        assert attributes(lab.snapshot('fusou'))['炮击']['estimate'] == 184
    assert lab.execute('retrofit', {'id': 'fusou', 'step': 3})['ok']
    state = lab.snapshot('fusou')
    assert state['type'] == '航战'
    assert world.battle_manager.sortie_quote(['Z23', 'fusou'])['cost'] == 9 + 13
    stats = attributes(state)
    assert stats['炮击']['base'] == 152 and stats['炮击']['estimate'] == 202
    assert stats['航空']['base'] == 72 and stats['航空']['estimate'] == 117
    world.save_manager.save_game(1)
    assert world.save_manager.load_game(1) is None
    assert attributes(lab.snapshot('fusou')) == stats


def test_summary_skills_costume_and_gear_are_independent(world, z23, tmp_path):
    world.save_manager.sav_dir = tmp_path
    bridge = Api.__new__(Api)
    bridge._bind(world)
    assert bridge.call('world', 'get_character_summary', 'missing') is None
    assert bridge.call('world', 'get_character_summary', []) is None
    world.player.location = {'region': 'shop_street', 'node': 'clothing_shop'}
    world.player.money = 500
    assert bridge.call('wardrobe_manager', 'buy', 'white_tee', 1)['success']
    before = bridge.call('world', 'get_character_summary', z23.id)
    assert before['slot_count'] == 5 and not before['clothes']
    assert bridge.call('wardrobe_manager', 'change', z23.id, 'white_tee', True)['success']
    z23.abl.update(fishing_abl=2, singing_abl=6)
    z23.exp.update(fishing_exp=18, singing_exp=520)
    z23.practice_minutes['fishing'] = 6
    original = world.save_manager.serialize_world()['data']
    data = bridge.call('world', 'get_character_summary', z23.id)
    assert data['clothes'] == ['纯白短袖']
    assert data['skin'] == before['skin'] and data['equipment'] == before['equipment']
    skills = {s['name']: s for s in data['skills']}
    assert len(skills) == len(EXP2ABL)
    assert skills['钓鱼']['minutes'] == 6 and skills['钓鱼']['per_exp'] == 10
    assert skills['钓鱼']['next'] == 20 and skills['钓鱼']['exp'] == 18
    assert skills['歌唱']['next'] is None and skills['歌唱']['level'] == 6
    assert world.save_manager.serialize_world()['data'] == original
