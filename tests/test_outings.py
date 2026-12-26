"""外出活动测试：单独执行、中途参与及节目轮播。"""
import json

import pytest


def _reset_resources(world, npc):
    for chara in (world.player, npc):
        chara.set_stamina(500)
        chara.set_energy(500)


def _prepare(world, hour, minute, region, node):
    npc = world.npc_manager.shipgirls['Z23']
    world.time_manager.hour = hour
    world.time_manager.minute = minute
    npc.schedule['works'] = []
    npc.schedule['activities'] = []
    world.npc_manager.set_loc(npc.id, region, node)
    world.player.location = dict(npc.location)
    _reset_resources(world, npc)
    return npc


def _activate(world, npc, key):
    world.activity_manager.will_activities[npc.id] = key
    world.activity_manager.activate_activity(npc.id)


def _trunc_div(n, d):
    return -((-n) // d) if n < 0 else n // d


_outings = pytest.mark.parametrize('key,region,node,hour,duration,stam,energy', [
    ('sky_watch', 'park', 'lawn', 12, 15, 0, 30),
    ('sunbathe', 'seaside', 'beach', 12, 20, 55, 20),
    ('stargaze', 'park', 'lakefront', 20, 20, 0, 45),
    ('cinema', 'entertainment_center', 'cinema', 12, 60, 0, 80),
    ('karaoke', 'entertainment_center', 'karaoke', 12, 20, -12, -28),
    ('nature_watch', 'park', 'garden', 12, 15, -10, -15),
])


@_outings
def test_outing_solo(world, key, region, node, hour, duration, stam, energy):
    """错误地点不可执行，正确地点按完整时长结算。"""
    _prepare(world, hour, 0, 'library', 'reading_room')
    before = world.time_manager.get_total_minutes()
    assert not world.command_manager.do_cmd(key)
    assert world.time_manager.get_total_minutes() == before
    _prepare(world, hour, 0, region, node)
    before = world.time_manager.get_total_minutes()
    assert world.command_manager.do_cmd(key)
    assert world.time_manager.get_total_minutes() - before == duration
    assert world.player.get_stamina() == 500 + stam
    assert world.player.get_energy() == 500 + energy


@_outings
def test_outing_join(world, monkeypatch, key, region, node, hour, duration, stam, energy):
    """NPC 先独自 7 分钟，玩家加入剩余时间并按实际分钟结算。"""
    calls = []
    monkeypatch.setattr('game_engine.activities.outing.apply_activity_completion_mood',
                        lambda sg: calls.append(getattr(sg, 'id', None)))
    npc = _prepare(world, hour, 0, region, node)
    _activate(world, npc, key)
    world.advance_time_with_events(7)
    assert npc.get_stamina() == 500 + _trunc_div(stam * 7, duration)
    assert npc.get_energy() == 500 + _trunc_div(energy * 7, duration)
    calls.clear()
    remaining = duration - 7
    before = world.time_manager.get_total_minutes()
    result = world.command_manager.do_cmd(key + '_together', npc.id)
    assert result
    assert world.time_manager.get_total_minutes() - before == remaining
    assert world.player.get_stamina() == 500 + _trunc_div(stam * remaining, duration)
    assert world.player.get_energy() == 500 + _trunc_div(energy * remaining, duration)
    assert npc.get_stamina() == 500 + stam and npc.get_energy() == 500 + energy
    assert world.activity_manager.activities[npc.id].id == 'free'
    assert calls.count(npc.id) == 1


def test_karaoke_low_energy_and_daytime_stargaze(world):
    """入场气力不足唱歌被拒，白天观星不允许。"""
    npc = _prepare(world, 12, 0, 'entertainment_center', 'karaoke')
    _activate(world, npc, 'karaoke')
    world.player.set_energy(28)
    assert not world.command_manager.do_cmd('karaoke_together', npc.id)
    _prepare(world, 12, 0, 'park', 'lakefront')
    assert not world.command_manager.do_cmd('stargaze')


def test_schedule_blocks_join(world):
    """近期固定日程禁止一起参与。"""
    npc = _prepare(world, 12, 0, 'park', 'lawn')
    _activate(world, npc, 'sky_watch')
    npc.schedule['activities'] = [{
        'desc': '固定日程', 'location': dict(npc.location),
        'time': {'start': [12, 7], 'end': [13, 0]},
    }]
    assert not world.command_manager.do_cmd('sky_watch_together', npc.id)
    assert world.time_manager.get_total_minutes() == 720
    world.advance_time_with_events(15)
    assert npc.get_energy() == 500 + 30 * 7 // 15
    assert world.activity_manager.activities[npc.id].id == 'free'


def test_cinema_rotation_and_karaoke_genre(world):
    """电影按游戏日轮播，唱歌曲风按 20 分钟切换。"""
    _prepare(world, 12, 0, 'entertainment_center', 'cinema')
    preview = next(cmd['name'] for cmd in world.command_manager.get_act_com() if cmd['key'] == 'cinema')
    assert '《荒原来信》' in preview and '分钟' not in preview
    assert '《荒原来信》' in ' '.join(world.command_manager.do_cmd('cinema'))
    world.time_manager.day += 1
    _prepare(world, 12, 0, 'entertainment_center', 'cinema')
    assert '《邻座的闹剧》' in ' '.join(world.command_manager.do_cmd('cinema'))
    _prepare(world, 12, 0, 'entertainment_center', 'karaoke')
    preview = next(cmd['name'] for cmd in world.command_manager.get_act_com() if cmd['key'] == 'karaoke')
    assert '流行' in preview and '分钟' not in preview
    assert '流行' in ' '.join(world.command_manager.do_cmd('karaoke'))
    world.time_manager.minute = 20
    _reset_resources(world, world.npc_manager.shipgirls['Z23'])
    assert '摇滚' in ' '.join(world.command_manager.do_cmd('karaoke'))


def _join_after_save(world, hour, minute, region, node, key, expected):
    """启动活动后存读档，再加入验证节目不变。"""
    _prepare(world, hour, minute, region, node)
    npc = world.npc_manager.shipgirls['Z23']
    _activate(world, npc, key)
    world.advance_time_with_events(7)
    snapshot = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(snapshot) is None
    npc = world.npc_manager.shipgirls['Z23']
    world.npc_manager.set_loc(npc.id, region, node)
    world.player.location = dict(npc.location)
    _reset_resources(world, npc)
    assert expected in ' '.join(world.command_manager.do_cmd(key + '_together', npc.id))


def test_save_keeps_program(world):
    """读档后加入仍为原有节目。"""
    _join_after_save(world, 12, 0, 'entertainment_center', 'cinema', 'cinema', '《荒原来信》')
    _join_after_save(world, 12, 37, 'entertainment_center', 'karaoke', 'karaoke', '摇滚')


def test_sunbathe_full_resources_shows_original_amount(world):
    """恢复封顶时仍展示完整数值，保留属性名的正文颜色。"""
    from game_engine.utils.text_color import c_resource_delta

    _prepare(world, 12, 0, 'park', 'lawn')
    p = world.player
    p.set_stamina(p.base['max_stamina'])
    p.set_energy(p.base['max_energy'])
    text = ' '.join(world.command_manager.do_cmd('sunbathe'))
    assert c_resource_delta('体力', 55) in text
    assert c_resource_delta('气力', 20) in text
    assert (p.get_stamina(), p.get_energy()) == (p.base['max_stamina'], p.base['max_energy'])


def test_sky_watch_routes_spread_between_valid_locations(world, monkeypatch):
    """草坪拥挤时，凉亭和湖畔也参与同区分流。"""
    npc = _prepare(world, 12, 0, 'park', 'garden')
    # 只观察下方给 Z23 指定的观景路线。其他人随机发起的观景会覆盖同一个采样字典。
    monkeypatch.setattr(world.activity_manager, 'roll_activity', lambda sid: None)
    for other in ('javelin', 'laffey', 'ayanami'):
        world.npc_manager.set_loc(other, 'park', 'lawn')
    weights_by_node = {}

    def prefer_lake(paths, weights):
        if paths and isinstance(paths[0], tuple) and isinstance(paths[0][-1], list):
            by_node = {p[-1][-1]['node']: (p, weight) for p, weight in zip(paths, weights)}
            if 'pavilion' in by_node:
                weights_by_node.update({k: value[1] for k, value in by_node.items()})
                return [by_node['lakefront'][0]]
        return [paths[0]]

    monkeypatch.setattr('game_engine.models.activity_route.choices', prefer_lake)
    world.activity_manager.will_activities[npc.id] = 'sky_watch'
    world.advance_time_with_events(10)
    assert set(weights_by_node) == {'pavilion', 'lawn', 'lakefront'}
    assert weights_by_node['pavilion'] > weights_by_node['lawn']
    assert npc.location == {'region': 'park', 'node': 'lakefront'}
    assert world.activity_manager.activities[npc.id].id == 'sky_watch'
