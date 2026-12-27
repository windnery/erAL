"""用真实开局、抵达、选择和存档流程验证角色到访事件及供稿检查。"""

import json
import random
from copy import deepcopy
from importlib import import_module
from pathlib import Path

import pytest

from api import Api
from game_engine.events import EVENT_REGISTRY, EventTrigger
from game_engine.events.visits import VISIT_DIR, load_visits, validate_visit, visit_type
from game_engine.utils.text_color import c_dialogue
from tools.check_dialogue_coverage import check_visit_files
from world import World


SHOP = {'region': 'shop_street', 'node': 'shop'}
VISIT = 'visit_akashi_shop_first_visit'
TITLE = '【茗的超市·初次光临】'


@pytest.fixture
def game(tmp_path, monkeypatch):
    """普通铁血开局也有明石，存档、图鉴均与玩家目录隔离。"""
    state = random.getstate()
    random.seed(42)
    monkeypatch.setattr(import_module('game_engine.managers.SaveManager'), 'get_app_root', lambda: tmp_path)
    try:
        world = World([])
        world.codex_manager.enable_persistence()
        api = Api.__new__(Api)
        api._bind(world)
        new = {'mode': 'new', 'faction': '铁血', 'ship_ids': ['Z23']}
        assert api.call('setting_manager', 'apply_initial_settings', '小林', 2000, 2000, new)['success']
        api.call('command_manager', 'do_cmd', 'open_your_eyes')
        yield world, api.call
    finally:
        random.setstate(state)


def _go(call, room):
    return call('command_manager', 'do_cmd', 'move', room)


def _travel(call, room='shop'):
    return call('command_manager', 'do_cmd', 'leave', dict(SHOP, node=room))


def _choose(call, key):
    return call('event_manager', 'choose_option', key)


@pytest.mark.parametrize('branch, pages, detail', [
    ('tour', 2, '不知火'),
    ('gun', 2, '1-4'),
    ('browse', 1, '明天记得带钱包'),
])
def test_visit_real_first_contact_choice_and_reentry(game, branch, pages, detail):
    world, call = game
    clock = world.time_manager
    clock.advance_simulation(150)
    _travel(call, 'street')
    assert not world.event_manager.pending_choice
    before = clock.get_total_minutes()
    intro = _go(call, 'shop')
    assert clock.get_total_minutes() == before + 3
    assert world.player.location == SHOP and world.movement_manager.session is None
    assert intro[intro.index('') + 1].find(TITLE) >= 0
    text = ''.join(intro)
    assert text.count(TITLE) == text.count('第一次遇到明石') == text.count('加入到了通讯录') == 1
    assert '重樱的维修舰' in text and '有想买的东西' not in text and '尽管来找我' not in text
    assert '[[s]]冤大头[[/s]]金主' in text
    owner = world.npc_manager.shipgirls['akashi']
    assert owner.cflag['have_encountered'] and 'akashi' in world.codex_manager.ships
    assert c_dialogue('「欢迎光临——喵？指挥官！」', owner.color) in intro
    assert any(line.startswith('门上的铃铛') and '[[c:' not in line for line in intro)
    assert world.event_manager.has_triggered(VISIT, 'akashi')
    pending = call('world', 'get_state')['pending_choice']
    assert [row['key'] for row in pending['options']] == ['tour', 'gun', 'browse']
    assert _choose(call, 'invalid') == []
    assert call('world', 'get_state')['pending_choice'] == pending

    # 选择时允许更新待选项，时间、钱、背包、关系以及其余状态都不应发生变化。
    original = deepcopy(world.save_manager.serialize_world()['data'])
    outcome = _choose(call, branch)['blocks']
    assert len(outcome) == pages and all(b['kind'] == 'narrative' for b in outcome)
    assert detail in ''.join(line for block in outcome for line in block['lines'])
    original['events']['pending_choice'] = None
    assert world.save_manager.serialize_world()['data'] == original
    assert _choose(call, branch) == []
    _go(call, 'street')
    assert TITLE not in ''.join(_go(call, 'shop'))
    assert not world.event_manager.pending_choice


def test_existing_contact_pending_and_completed_saves(game):
    world, call = game
    world.time_manager.advance_simulation(150)
    _travel(call, 'street')
    # 走向员工宿舍时在超市中途停下。按真实偶遇流程相识，不依赖她随机选择的早餐地点。
    assert _go(call, 'akashi_quarters') == []
    assert world.event_manager.pending_choice.event_id == 'movement_encounter'
    assert '第一次遇到明石' in str(_choose(call, 'stop'))
    assert world.player.location == SHOP and world.npc_manager.shipgirls['akashi'].cflag['have_encountered']
    assert not world.event_manager.has_triggered(VISIT, 'akashi')
    _go(call, 'street')
    # 已经认识她的旧档没有这场事件的记录，读档后下次正常抵达仍会触发。
    call('save_manager', 'save_game', 1)
    assert call('save_manager', 'load_game', 1) is None
    intro = ''.join(_go(call, 'shop'))
    assert TITLE in intro and '重樱的维修舰' not in intro and '第一次遇到明石' not in intro
    pending = call('world', 'get_state')['pending_choice']
    call('save_manager', 'save_game', 2)
    _choose(call, 'tour')
    assert call('save_manager', 'load_game', 2) is None
    assert call('world', 'get_state')['pending_choice'] == pending
    assert '明天记得带钱包' in str(_choose(call, 'browse'))
    call('save_manager', 'save_game', 3)
    assert call('save_manager', 'load_game', 3) is None
    _go(call, 'street')
    assert TITLE not in ''.join(_go(call, 'shop'))
    assert not world.event_manager.pending_choice


@pytest.mark.parametrize('minute, played', [(509, False), (510, True), (1169, True), (1170, False)])
def test_actual_arrival_hour_and_no_trigger_on_wait(game, minute, played):
    world, call = game
    clock = world.time_manager
    # 客厅经玄关去超市，以实际抵达时间判断。
    travel = world.map_manager.get_travel_time('home', 'living_room', 'shop_street', 'shop')
    assert travel == 14
    if minute <= 510:
        clock.advance_simulation(60)
        while clock.get_total_minutes() < minute - travel:
            clock.advance_simulation(1)
    else:
        clock.advance_simulation(minute - travel - clock.get_total_minutes())
    text = ''.join(_travel(call))
    assert clock.get_total_minutes() == minute
    assert (TITLE in text) is played
    assert world.event_manager.has_triggered(VISIT, 'akashi') is played
    if minute == 509:
        assert TITLE not in ''.join(world.advance_time_with_events(5))
        assert world.npc_manager.shipgirls['akashi'].is_working()
        assert not call('world', 'get_state')['pending_choice']
        _go(call, 'street')
        assert TITLE in ''.join(_go(call, 'shop'))


def test_in_shop_but_not_working_does_not_consume_the_visit(game):
    world, call = game
    world.time_manager.advance_simulation(150)
    owner = world.npc_manager.shipgirls['akashi']
    owner.schedule['works'] = []
    owner.cflag['working'] = False
    world.npc_manager.set_loc('akashi', 'shop_street', 'shop')
    world.player.location = dict(SHOP, node='street')
    intro = ''.join(_go(call, 'shop'))
    assert owner.location == SHOP and not owner.is_working()
    assert '第一次遇到明石' in intro and TITLE not in intro
    assert not world.event_manager.has_triggered(VISIT, 'akashi')


@pytest.mark.parametrize('option', ['stop', 'greet_and_continue', 'continue_to_end'])
def test_interrupted_journey_keeps_encounter_and_visit_in_order(game, option, monkeypatch):
    world, call = game
    world.time_manager.advance_simulation(150)
    # 专门把 Z23 留在必经街道上，检查抵达事件不会抢走偶遇选项。
    world.npc_manager.set_loc('Z23', 'shop_street', 'street')
    visitor = world.npc_manager.shipgirls['Z23']
    visitor.schedule['works'] = []
    visitor.schedule['activities'] = []
    monkeypatch.setattr(world.activity_manager, 'roll_activity', lambda sid: None)
    monkeypatch.setattr(import_module('game_engine.managers.NpcManager'), 'randint', lambda lo, hi: hi)
    assert _travel(call) == []
    manager = world.event_manager
    assert manager.pending_choice.event_id == 'movement_encounter'
    assert not manager.has_triggered(VISIT, 'akashi')
    reply = _choose(call, option)
    if option == 'stop':
        assert world.player.location['node'] == 'street' and not manager.pending_choice
        assert TITLE not in str(reply)
        assert TITLE in ''.join(_go(call, 'shop'))
    else:
        assert '来到了' in ''.join(reply['blocks'][0]['lines'])
        assert TITLE in reply['blocks'][-1]['lines'][0]
    assert manager.pending_choice.event_id == VISIT
    assert _choose(call, 'tour')['blocks']


def test_author_template_and_optional_intro(game, monkeypatch):
    world, call = game
    guide = Path(__file__).resolve().parents[1] / 'docs' / 'dialogue_contributing.md'
    template = json.loads(guide.read_text(encoding='utf-8').split('```json', 1)[1].split('```', 1)[0])
    assert validate_visit(template) == (510, 1170)
    story = {'title': '一次到访', 'location': ['shop_street', 'shop'],
             'opening': ['{chara}朝你招了招手。', '', '「{name}，欢迎喵！」']}
    assert validate_visit(dict(story, hours=['22:00', '06:00'])) == (1320, 360)
    monkeypatch.setitem(EVENT_REGISTRY, EventTrigger.VISIT, [visit_type('akashi', 'sample', story)])
    world.time_manager.advance_simulation(150)
    intro = ''.join(_travel(call))
    assert '有想买的东西' in intro or '尽管来找我' in intro
    assert '明石朝你招了招手。' in intro and '「小林，欢迎喵！」' in intro
    assert not world.event_manager.pending_choice
    assert world.event_manager.has_triggered('visit_akashi_sample', 'akashi')


@pytest.mark.parametrize('change', [
    {'wrong_field': True}, {'hours': ['29:00', '12:00']}, {'on_duty': 1},
    {'hours': ['08:30', '08:30']}, {'location': ['shop']}, {'opening': ['']},
    {'opening': ['甲', '', '', '乙']}, {'opening': ['「未收尾']}, {'opening': ['{bad}']},
    {'opening': ['~~写了一半']}, {'opening': ['~~「不能跨引号」~~']},
    {'opening': ['[[c:#abcdef]]自填颜色[[/c]]']}, {'prompt': '没有选项'},
    {'choices': []}, {'choices': [{'key': 'a', 'text': '好', 'lines': ['甲']}] * 2, 'prompt': '选一个'},
])
def test_bad_visit_fields_rejected(change):
    with pytest.raises(ValueError):
        validate_visit({'title': '事件', 'opening': ['开场'], 'location': ['shop_street', 'shop'], **change})


def test_invalid_story_does_not_hide_valid_files_and_checker_reports_paths(tmp_path):
    sample = (VISIT_DIR / 'akashi/shop_first_visit.json').read_text(encoding='utf-8')
    files = {
        'akashi/valid.json': sample,
        'akashi/noroom.json': sample.replace('shop_street', 'unknown_region'),
        'unknown_ship/sample.json': sample,
        'akashi/BadName.json': sample,
        'akashi/broken.json': '{',
        'akashi/duplicate.json': '{"title":"甲","title":"乙"}',
        'misplaced.json': sample,
    }
    for key, text in files.items():
        path = tmp_path / key
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding='utf-8')
    events, errors = load_visits(tmp_path)
    assert 'visit_akashi_valid' in events and len(errors) == 4
    issues = check_visit_files(tmp_path)
    assert len(issues) == 6
    for key in list(files)[1:]:
        assert any(Path(key).name in issue for issue in issues)
    assert not check_visit_files()
