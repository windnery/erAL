"""垂钓回归测试：单人、两人加入、存档与图鉴。"""
import json
import re
from types import SimpleNamespace

import pytest

import game_engine.commands.interact.fishing as fishing_cmd
from game_engine.activities.fishing import Fishing
from game_engine.models.fishing import FISH, fish_hint, roll_catches



@pytest.fixture(autouse=True)
def _fixed_fishing_seed(monkeypatch):
    """固定玩家垂钓随机种子，默认 42。"""
    monkeypatch.setattr(
        fishing_cmd,
        'random',
        SimpleNamespace(getrandbits=lambda _bits: 42),
    )


def _setup(world, region='seaside', node='fishing_spot'):
    """重置玩家与 Z23 至 12:00，清空固定日程并将玩家移到指定地点。"""
    world.player.set_stamina(500)
    world.player.set_energy(500)
    npc = world.npc_manager.shipgirls['Z23']
    npc.set_stamina(500)
    npc.set_energy(500)
    world.time_manager.hour = 12
    world.time_manager.minute = 0
    npc.schedule['works'] = []
    npc.schedule['activities'] = []
    world.player.location = {'region': region, 'node': node}


@pytest.mark.parametrize('region,node', [('seaside', 'fishing_spot'), ('harbor', 'pier')])
def test_single_fishing_costs_and_time(world, region, node):
    """两个钓点均可垂钓，消耗 30 分钟、30 体力、45 气力。"""
    _setup(world, region, node)
    assert world.command_manager.do_cmd('fishing')
    assert world.time_manager.get_total_minutes() == 750
    assert world.player.get_stamina() == 470
    assert world.player.get_energy() == 455


def test_fishing_rejected_elsewhere_and_low_energy(world):
    """非钓点及气力不足时拒绝垂钓。"""
    _setup(world)
    world.player.location = {'region': 'canteen', 'node': 'hall'}
    assert not world.command_manager.do_cmd('fishing')
    assert world.time_manager.get_total_minutes() == 720
    world.player.location = {'region': 'seaside', 'node': 'fishing_spot'}
    world.player.set_energy(45)
    assert not world.command_manager.do_cmd('fishing')
    assert world.time_manager.get_total_minutes() == 720


def test_buy_light_rod_and_auto_no_consume(world):
    """先验证普通竿，再购买轻量海竿；自动使用且不消耗。"""
    _setup(world)
    assert '普通竿' in ' '.join(world.command_manager.do_cmd('fishing'))
    world.player.location = {'region': 'shop_street', 'node': 'shop'}
    world.player.set_money(1000)
    success, message = world.item_manager.buy_items('fishing_rod', 1)
    assert success
    assert isinstance(message, str)
    assert world.player.get_money() == 740
    world.player.location = {'region': 'seaside', 'node': 'fishing_spot'}
    assert '轻量海竿' in ' '.join(world.command_manager.do_cmd('fishing'))
    assert '轻量海竿' in ' '.join(world.command_manager.do_cmd('fishing'))


def test_seed_zero_no_catch_and_collection_unlit(world):
    """种子 0 应空手，图鉴未点亮。"""
    fishing_cmd.random.getrandbits = lambda bits: 0
    _setup(world)
    result = world.command_manager.do_cmd('fishing')
    assert result
    assert '首次收录' not in ' '.join(result)
    assert world.collection.serialize() == {'fish': {}, 'plush': {}}
    entries = world.get_collections()['fish']
    assert entries
    assert all(entry['count'] == 0 for entry in entries)
    assert all(entry['name'] == '???' for entry in entries)


def test_fish_bonus_keeps_base_happiness_after_floor(world):
    """同一开局分别空手、钓到一条和多条，收获增加达成，不挤掉原有欢乐。"""
    _setup(world)
    world.player.abl['talk_abl'] = 4
    saved = json.dumps(world.save_manager.serialize_world())
    results = []
    for seed in (0, 9, 42):
        assert world.save_manager.deserialize_world(json.loads(saved)) is None
        fishing_cmd.random.getrandbits = lambda bits: seed
        result = world.command_manager.do_cmd('fishing')
        line, = next(b['lines'] for b in result.blocks if b['kind'] == 'source')
        scores = {name: int(value) for name, value in re.findall(r'(欢乐|达成)\((\d+)\)', line)}
        catches = sum(row['count'] for row in world.collection.serialize()['fish'].values())
        assert scores.get('达成', 0) == 25 * catches
        results.append((catches, scores['欢乐'], world.player.palam['kindness_palam']))
    assert results[0][0] == 0 < results[1][0] < results[2][0]
    assert results[0][1:] == results[1][1:] == results[2][1:]


def _expected_fish(start, minutes):
    expected = {}
    for offset, fish_id, size in roll_catches('fishing_spot', start, minutes, 42):
        entry = expected.setdefault(fish_id, {
            'count': 0, 'first_minute': start + offset, 'max_cm': 0, 'first_spot': 'fishing_spot',
        })
        entry['count'] += 1
        entry['max_cm'] = max(entry['max_cm'], size)
    return expected


def test_seed_42_collection(world):
    """种子 42 应与 roll_catches 的累计、首次与最大长度一致。"""
    _setup(world)
    result = world.command_manager.do_cmd('fishing')
    assert result
    expected = _expected_fish(720, 30)
    assert world.collection.serialize() == {'fish': expected, 'plush': {}}
    assert ' '.join(result).count('首次收录') == len(expected)
    entries = {entry['id']: entry for entry in world.get_collections()['fish']}
    for fish_id, exp in expected.items():
        entry = entries[fish_id]
        assert entry['name'] == FISH[fish_id]['name']
        assert entry['hint'] == fish_hint(fish_id)
        assert entry['count'] == exp['count']
        assert entry['first_minute'] == exp['first_minute']
        assert entry['max_cm'] == exp['max_cm']
        assert entry['first_spot'] == 'fishing_spot'


def test_fish_sizes_hint_and_cross_midnight():
    """捕获尺寸应在范围内，时段判定应按 start_time + offset（offset 从 1 开始）含跨午夜。"""
    assert fish_hint('__unknown__') == '未知鱼种'
    known = next(iter(FISH))
    assert '未知鱼种' not in fish_hint(known)
    found = set()
    for start_time in (340, 460, 660, 720, 840, 1070, 1190, 1420):
        for spot in ('fishing_spot', 'pier'):
            for seed in range(25):
                for offset, fish_id, size in roll_catches(spot, start_time, 30, seed):
                    found.add(fish_id)
                    assert spot in FISH[fish_id]['spots']
                    assert FISH[fish_id]['min_cm'] <= size <= FISH[fish_id]['max_cm']
                    hour = ((start_time + offset) % 1440) // 60
                    start_hour, end_hour = FISH[fish_id]['hours']
                    if start_hour < end_hour:
                        assert start_hour <= hour < end_hour
                    elif start_hour > end_hour:
                        assert hour >= start_hour or hour < end_hour
                    else:
                        pytest.fail(f'鱼种 {fish_id} 时段为空')
    assert found == set(FISH)


def test_fishing_together_after_save(world):
    """存档重载后加入剩余垂钓：前 7 分钟唯一收获，后 23 分钟为空。"""
    _setup(world)
    npc = world.npc_manager.shipgirls['Z23']
    world.npc_manager.set_loc(npc.id, 'seaside', 'fishing_spot')
    activity = Fishing('fishing', 720)
    activity.seed = 9
    activity.duration = activity.total_duration = 30
    activity.on_start(npc)
    world.activity_manager.activities[npc.id] = activity
    assert len(activity.catches_between('fishing_spot', 0, 7)) == 1
    assert len(activity.catches_between('fishing_spot', 7, 23)) == 0
    world.advance_time_with_events(7)
    assert world.player.get_stamina() == 500
    assert world.player.get_energy() == 500
    assert world.collection.serialize() == {'fish': {}, 'plush': {}}
    npc = world.npc_manager.shipgirls['Z23']
    assert npc.get_stamina() == 493
    assert npc.get_energy() == 490

    snapshot = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(snapshot) is None
    npc = world.npc_manager.shipgirls['Z23']
    assert npc.get_stamina() == 493
    assert npc.get_energy() == 490
    activity = world.activity_manager.activities[npc.id]
    assert activity.seed == 9
    assert world.time_manager.get_total_minutes() == 727

    result = world.command_manager.do_cmd('fishing_together', npc.id)
    assert result and f'{npc.name} 结束了垂钓（空手）' not in ' '.join(result)
    assert world.time_manager.get_total_minutes() == 750
    assert world.player.get_stamina() == 477
    assert world.player.get_energy() == 466
    assert npc.get_stamina() == 470
    assert npc.get_energy() == 455

    expected = _expected_fish(727, 23)
    assert world.collection.serialize() == {'fish': expected, 'plush': {}}
    assert world.activity_manager.activities[npc.id].id == 'free'


def test_fishing_interrupted_by_schedule(world):
    """日程开始时应截断垂钓，12:07 时体力 493、气力 490，且禁止玩家加入。"""
    _setup(world)
    npc = world.npc_manager.shipgirls['Z23']
    world.npc_manager.set_loc(npc.id, 'seaside', 'fishing_spot')
    activity = Fishing('fishing', 720)
    activity.duration = activity.total_duration = 30
    activity.on_start(npc)
    world.activity_manager.activities[npc.id] = activity
    npc.schedule['activities'] = [{
        'desc': '固定日程',
        'location': dict(npc.location),
        'time': {'start': [12, 7], 'end': [13, 0]},
    }]
    assert not world.command_manager.do_cmd('fishing_together', npc.id)
    world.advance_time_with_events(7)
    assert world.time_manager.get_total_minutes() == 727
    assert npc.get_stamina() == 493
    assert npc.get_energy() == 490
    current = world.activity_manager.activities.get(npc.id)
    assert current is None or current.id != 'fishing'
    assert not world.command_manager.do_cmd('fishing_together', npc.id)
    assert world.time_manager.get_total_minutes() == 727
    assert world.player.get_stamina() == 500
    assert world.player.get_energy() == 500


def test_collection_restore_and_old_save(world):
    _setup(world)
    assert world.command_manager.do_cmd('fishing')
    assert world.collection.record_plush('rabbit', 750)
    assert not world.collection.record_plush('rabbit', 760)
    old = world.get_collections()
    saved = json.loads(json.dumps(world.save_manager.serialize_world()))
    saved['data']['collection']['fish']['shark'] = {'count': 100}
    saved['data']['collection']['fish']['snapper'] = {'first_minute': 724, 'max_cm': 30,
                                               'first_spot': 'fishing_spot', 'count': 1}
    saved['data']['collection']['plush']['cat'] = {'first_minute': -1, 'count': True}
    world.collection.record_plush('penguin', 770)
    assert world.save_manager.deserialize_world(saved) is None
    assert world.get_collections() == old
    del saved['data']['collection']
    assert world.save_manager.deserialize_world(saved) is None
    assert world.collection.serialize() == {'fish': {}, 'plush': {}}
