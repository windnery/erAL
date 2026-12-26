"""坏档必须在改动当前局之前被识别，旧档缺少的可选数据仍按原规则恢复。"""

from copy import deepcopy
import json
import random

from api import Api
from game_engine.managers.NpcManager import NpcManager
from world import World


def test_damaged_slot_does_not_replace_current_world_or_drop_active_session(world, tmp_path):
    saves = world.save_manager
    saves.sav_dir = tmp_path
    world.train_manager.new_train(['player', 'Z23'], {'player': 60, 'Z23': 40}, leader='player')
    saves.save_game(1)
    path = tmp_path / 'slot_1.json'
    saved = json.loads(path.read_text(encoding='utf-8'))
    world.player.set_money(1492)
    world.player.set_oil(132)
    world.time_manager.day = 12
    current = deepcopy(saves.serialize_world())
    ship = world.npc_manager.shipgirls['Z23']
    session = world.train_manager.train

    for section, field in [
        ('work', 'works_done'), ('time', 'minute'), ('player', 'wake_time'), ('player', 'exp'),
        ('shipgirls.Z23', 'trust'), ('shipgirls.Z23', 'cflag'), ('train', 'participants'),
        ('', 'menu_active'), ('', 'secretary_ship_id'),
    ]:
        broken = deepcopy(saved)
        row = broken['data']
        for part in section.split('.') if section else []:
            row = row[part]
        del row[field]
        path.write_text(json.dumps(broken, ensure_ascii=False), encoding='utf-8')
        assert '存档数据损坏' in saves.load_game(1), field
        assert saves.serialize_world() == current, field
        assert world.npc_manager.shipgirls['Z23'] is ship
        assert world.train_manager.train is session


def test_malformed_record_shapes_and_clock_do_not_clear_current_state(world):
    saves = world.save_manager
    original = deepcopy(saves.serialize_world())
    for section, field, value in [
        ('time', 'hour', 24), ('time', 'day', 0), ('time', 'minute', True), ('work', 'works', '10'),
        ('player', 'abl', []), ('player', 'palam', {'bad': None}), ('shipgirls', 'Z23', None),
        ('events', 'pending_choice', {'event_id': 'test', 'options': [{'key': 'accept'}]}),
    ]:
        broken = deepcopy(original)
        broken['data']['player']['money'] = 333
        broken['data'][section][field] = value
        assert '存档数据损坏' in saves.deserialize_world(broken), field
        assert saves.serialize_world() == original, field


def test_malformed_json_root_or_bytes_does_not_hide_other_slots(world, tmp_path):
    saves = world.save_manager
    saves.sav_dir = tmp_path
    saves.save_game(1)
    for raw in (b'null', b'[]', b'\xff\xfe'):
        (tmp_path / 'slot_2.json').write_bytes(raw)
        slots = saves.get_save_list()
        assert slots[0]['has_save'] and not slots[1]['has_save']
        assert saves.load_game(2)


def test_legacy_optional_fields_stay_optional(world):
    saved = deepcopy(world.save_manager.serialize_world())
    saved['version'] = 1
    data = saved['data']
    for field in ('items', 'skins', 'sea', 'battle', 'train', 'research', 'port', 'wardrobe', 'events'):
        del data[field]
    for field in ('cflag', 'body_slots', 'cmd_cooldowns', 'diamonds', 'oil', 'practice_minutes'):
        del data['player'][field]
    del data['player']['base']['vitality']
    del data['player']['base']['max_vitality']
    data['shipgirls']['retired_ship'] = {}
    assert world.save_manager.deserialize_world(saved) is None
    assert world.player.oil == 6000 and world.player.diamonds == 0
    assert not world.sea_manager.chart.danger and not world.sea_manager.underway


def test_broken_optional_state_does_not_rewind_paid_battle(tmp_path):
    """同一窗口先存后出击，读早期、中途、末尾才会失败的坏档，已付款战斗必须原样可用。"""
    world = World([])
    world.save_manager.sav_dir = tmp_path
    api = Api.__new__(Api)
    api._bind(world)
    team = ['Z23', 'enterprise']
    assert api.call('setting_manager', 'apply_initial_settings', '测试港', 2000, 2000,
                    {'mode': 'veteran', 'ship_ids': team})['success']
    api.call('save_manager', 'save_game', 1)
    contents = (tmp_path / 'slot_1.json').read_bytes()

    def send(action, **values):
        state = api.call('sea_manager', 'snapshot', '1-1', team)
        result = api.call('sea_manager', 'execute', action, {
            'stage_id': '1-1', 'revision': state['revision'], 'ids': team,
            'cost': state.get('quote', {}).get('cost'), **values,
        })
        assert result['ok'], result['message']
        return result['state']

    send('explore')
    send('start')
    send('cast', key='reload')
    underway = send('tick')
    current = deepcopy(world.save_manager.serialize_world())
    roster, sortie = world.npc_manager.shipgirls, world.sea_manager.sortie
    stock = world.item_manager.shop_stock
    quote = stock.quote_id
    rng = random.getstate()
    for path, value in [
        ('player.body_slots', None),
        ('shipgirls.Z23.cmd_cooldowns', None),
        ('skins', True),
        ('items', 1),
        ('train', {'location': {}, 'initiative': {}, 'actors': [], 'targets': [], 'participants': [],
                   'leader': 'player', 'continuous_commands': [
                       {'command_key': 'test', 'actor_ids': [], 'target_ids': [], 'actor_slots': None}]}),
    ]:
        broken = json.loads(contents)
        record = broken['data']
        *keys, field = path.split('.')
        for key in keys:
            record = record[key]
        record[field] = value
        (tmp_path / 'slot_2.json').write_text(json.dumps(broken), encoding='utf-8')
        assert api.call('save_manager', 'load_game', 2), path
        assert world.save_manager.serialize_world() == current, path
        assert api.call('sea_manager', 'snapshot') == underway, path
        assert world.sea_manager.sortie is sortie
        assert world.npc_manager.shipgirls is NpcManager.shipgirls is roster
        assert world.item_manager.shop_stock is stock and stock.quote_id == quote
        assert random.getstate() == rng
    assert send('simulate')['battle']['result'] == '胜利'
    assert api.call('save_manager', 'load_game', 1) is None
    assert world.item_manager.shop_stock.quote_id != quote
    assert (tmp_path / 'slot_1.json').read_bytes() == contents
    assert not world.sea_manager.underway and world.player.oil == 6000
    assert world.time_manager.on_day_change.__self__ is world.sea_manager
    assert all(api.managers[name] is getattr(world, name)
               for name in api.managers if name not in ('world', 'setting_manager'))


def test_failure_in_last_loader_keeps_live_world_and_callbacks(world, tmp_path, monkeypatch):
    """模拟最后一个模块执行完又抛错，验证回退覆盖尚未序列化的临时状态。"""
    saves = world.save_manager
    saves.sav_dir = tmp_path
    world.codex_manager.enable_persistence()
    payload = deepcopy(saves.serialize_world())
    world.player.set_money(1800)
    world.time_manager.step_observer = lambda minutes: None
    observer = world.activity_manager.roll_observer = lambda *args: None
    # 事件概率选项只在启用本机游戏设置的版本中存在。
    has_settings = hasattr(world.event_manager, 'probability_overrides')
    if has_settings:
        world.event_manager.probability_overrides['test'] = 0.25
    world.command_manager.claw_round = {'test': '当前进行中'}
    live = deepcopy(saves.serialize_world())
    before = (world.player, world.npc_manager.shipgirls, world.time_manager.journal,
              world.time_manager.step_observer, world.command_manager.claw_round, world.item_manager.shop_stock)
    rng = random.getstate()
    load = type(world.sea_manager).load

    def fail_late(manager, data):
        load(manager, data)
        random.random()
        raise RuntimeError('模拟最后一步失败')

    with monkeypatch.context() as patch:
        patch.setattr(type(world.sea_manager), 'load', fail_late)
        assert '模拟最后一步失败' in saves.deserialize_world(payload)
    assert saves.serialize_world() == live and random.getstate() == rng
    after = (world.player, world.npc_manager.shipgirls, world.time_manager.journal,
             world.time_manager.step_observer, world.command_manager.claw_round, world.item_manager.shop_stock)
    assert all(old is new for old, new in zip(before, after))
    assert world.npc_manager.shipgirls is NpcManager.shipgirls
    assert saves.deserialize_world(payload) is None
    assert world.time_manager.step_observer is before[3]
    assert world.activity_manager.roll_observer is observer
    if has_settings:
        assert world.event_manager.probability_overrides == {'test': 0.25}
    assert world.command_manager.claw_round is None
    assert world.codex_manager._persistent and saves.sav_dir == tmp_path and not list(tmp_path.iterdir())


def test_loading_earlier_roster_removes_research_room_and_keeps_observers(world, tmp_path):
    """保留旧名单编号供地图对比，外部观察者持有的文件句柄不复制也不执行。"""
    world.save_manager.sav_dir = tmp_path
    previous = deepcopy(world.save_manager.serialize_world())
    assert world.port_manager.recruit('research_001')
    room = world.npc_manager.shipgirls_db['research_001']['location']
    assert room['node'] in world.map_manager.maps[room['region']]
    with (tmp_path / 'observations.txt').open('w', encoding='utf-8') as output:
        callback = output.write
        world.time_manager.step_observer = callback
        world.activity_manager.roll_observer = callback
        assert world.save_manager.deserialize_world(previous) is None
        assert world.time_manager.step_observer is world.activity_manager.roll_observer is callback
        assert output.tell() == 0
    assert 'research_001' not in world.npc_manager.shipgirls
    assert room['node'] not in world.map_manager.maps[room['region']]
    assert world.npc_manager.shipgirls is NpcManager.shipgirls


def test_interrupted_state_switch_restores_preceding_managers(world, monkeypatch):
    """最后一个管理器拒绝接收新状态时，已经切换的对象也应退回原来的状态。"""
    payload = deepcopy(world.save_manager.serialize_world())
    world.time_manager.day = 8
    world.player.set_oil(432)
    world.player.set_money(321)
    before = deepcopy(world.save_manager.serialize_world())
    roster, quote = world.npc_manager.shipgirls, world.item_manager.shop_stock.quote_id
    sea = world.sea_manager
    setter = type(sea).__setattr__

    def reject(manager, key, value):
        if manager is sea and key == '__dict__':
            raise RuntimeError('模拟状态切换失败')
        setter(manager, key, value)

    monkeypatch.setattr(type(sea), '__setattr__', reject)
    assert '模拟状态切换失败' in world.save_manager.deserialize_world(payload)
    assert world.save_manager.serialize_world() == before
    assert world.npc_manager.shipgirls is NpcManager.shipgirls is roster
    assert world.item_manager.shop_stock.quote_id == quote
