"""统一活动入口、邀请及在场效果的实际指令回归。"""
import pytest

from game_engine.commands.interact.participation import PAIRED
from game_engine.utils.text_color import c_resource_delta


def _place(world, npc_id, region, node):
    npc = world.npc_manager.shipgirls[npc_id]
    npc.schedule['works'] = []
    npc.schedule['activities'] = []
    world.npc_manager.set_loc(npc_id, region, node)
    npc.set_energy(800)
    npc.set_stamina(800)
    npc.hungry = 300
    return npc


def _prepare(world, region='entertainment_center', node='karaoke', hour=12):
    world.time_manager.hour = hour
    world.time_manager.minute = 0
    npc = _place(world, 'Z23', region, node)
    world.player.location = dict(npc.location)
    world.player.set_stamina(800)
    world.player.set_energy(800)
    return npc


@pytest.mark.parametrize('action,region,node,hour,duration', [
    ('sky_watch', 'park', 'lawn', 12, 15),
    ('sunbathe', 'seaside', 'beach', 12, 20),
    ('stargaze', 'park', 'lakefront', 20, 20),
    ('cinema', 'entertainment_center', 'cinema', 12, 60),
    ('karaoke', 'entertainment_center', 'karaoke', 12, 20),
    ('nature_watch', 'park', 'garden', 12, 15),
    ('sea_watch', 'seaside', 'viewpoint', 12, 30),
    ('workout', 'sports_area', 'gym', 12, 30),
    ('fishing', 'seaside', 'fishing_spot', 12, 30),
    ('arcade', 'entertainment_center', 'arcade', 12, 30),
    ('eat', 'canteen', 'hall', 12, 30),
])
@pytest.mark.parametrize('starting_hunger', [180, 300])
def test_only_one_entry_and_invite_follower(world, action, region, node, hour, duration, starting_hunger):
    npc = _prepare(world, region, node, hour)
    npc.hungry = starting_hunger
    npc.cflag['following'] = True
    manager = world.command_manager
    solo = next(c for c in manager.get_act_com() if c['key'] == action)
    choices = [c for c in world.get_state(npc.id)['act_com'] if c['key'] in {action, PAIRED[action]}]
    assert len(choices) == 1
    cmd = choices[0]
    assert cmd['name'] == solo['name'] and '一起' not in cmd['name']
    assert cmd['needs_target'] and cmd['npc_id'] == npc.id
    assert world.activity_manager.activities[npc.id].id == 'free'
    result = manager.do_cmd(cmd['key'], npc.id)
    assert result and npc.name in ' '.join(result)
    assert world.time_manager.get_total_minutes() == hour * 60 + duration
    assert npc.location == world.player.location and npc.has_follow_assignment()
    if starting_hunger == 300 and action != 'eat':
        # 共同活动的整段时间已经结算，离队路线尚未提前走掉任何一步。
        assert not npc.is_following() and npc.meal_trip == 'meal'
        assert npc.move_steps and any('暂时离队' in line for line in result)
    else:
        assert npc.is_following() and not npc.meal_trip and not npc.move_steps
    assert not world.activity_manager.hosted_guests
    assert world.activity_manager.activities[npc.id].id == 'free'
    assert any(b['kind'] == 'source' and any(npc.name in row for row in b['lines']) for b in result.blocks)
    if action == 'eat':
        assert npc.hungry == world.player.hungry == 0
    elif action == 'workout':
        assert npc.get_stamina() == world.player.get_stamina() == 550
    else:
        assert npc.get_energy() != 800


def test_invite_does_not_take_over_plans_or_fall_back_to_solo(world):
    npc = _prepare(world, 'park', 'lawn')
    cm = world.command_manager
    assert any(c['name'] == '看云' and c['needs_target'] for c in cm.get_act_com(npc.id))
    world.activity_manager.add_activity(npc.id, 'nature_watch')
    assert not any(c['name'].endswith('看云') for c in cm.get_act_com(npc.id))
    assert not cm.do_cmd('sky_watch', npc.id)
    assert world.activity_manager.will_activities[npc.id] == 'nature_watch'
    world.activity_manager.reset_will_activity(npc.id)
    npc.move_steps = [{'region': 'park', 'node': 'garden', 'time': 2}]
    assert not cm.do_cmd('sky_watch_together', npc.id)
    npc.move_steps.clear()
    npc.schedule['activities'] = [{'desc': '值班', 'location': dict(npc.location),
                                   'time': {'start': [12, 5], 'end': [13, 0]}}]
    assert not cm.do_cmd('sky_watch', npc.id)
    assert not cm.do_cmd('sky_watch', 'missing')
    assert world.time_manager.get_total_minutes() == 720
    assert cm.do_cmd('sky_watch')
    assert world.player.get_energy() == 830


def test_selected_active_movie_keeps_program_and_remaining_time(world):
    npc = _prepare(world, 'entertainment_center', 'cinema')
    am = world.activity_manager
    am.add_activity(npc.id, 'cinema')
    am.activate_activity(npc.id)
    world.advance_time_with_events(7)
    commands = [c for c in world.get_state(npc.id)['act_com'] if '看电影' in c['name']]
    assert len(commands) == 1 and '53分钟' in commands[0]['name']
    assert world.command_manager.do_cmd(commands[0]['key'], npc.id)
    assert world.time_manager.get_total_minutes() == 780
    assert npc.get_energy() == 880 and world.player.get_energy() == 800 + 80 * 53 // 60


def test_work_and_claw_respect_special_conditions(world):
    npc = _prepare(world, 'office', 'desk')
    cm = world.command_manager
    world.work_manager.works = 500
    assert not any(c['key'] == 'work_together' for c in cm.get_act_com(npc.id))
    world.npc_manager.set_secretary_ship_proc(npc.id, world.player)
    assert [(c['key'], c['name']) for c in cm.get_act_com(npc.id)
            if c['key'] in ('work', 'work_together')] == [('work_together', '工作')]
    world.npc_manager.set_loc(npc.id, 'entertainment_center', 'arcade')
    world.player.location = dict(npc.location)
    npc.cflag.update(dating=True, dating_following=True, dating_day=1)
    world.player.cflag['dating'] = True
    assert [(c['key'], c['name']) for c in cm.get_act_com(npc.id)
            if c['key'] in ('claw_machine', 'claw_together')] == [('claw_together', '抓娃娃')]


@pytest.mark.parametrize('joined', [False, True])
def test_karaoke_accounts_for_each_listener_once(world, monkeypatch, joined):
    from game_engine.commands.interact import outing

    singer = _prepare(world)
    am = world.activity_manager
    # 从准备阶段起固定随机漫游，沿用真实寻路、工作日程和时间调度。
    monkeypatch.setattr('game_engine.managers.NpcManager.randint', lambda a, b: b)
    monkeypatch.setattr(am, 'roll_activity', lambda sg_id: None)
    if joined:
        am.add_activity(singer.id, 'karaoke')
        am.activate_activity(singer.id)
        world.advance_time_with_events(7)
    resident = _place(world, 'javelin', 'entertainment_center', 'karaoke')
    leaving = _place(world, 'ayanami', 'entertainment_center', 'karaoke')
    arriving = _place(world, 'enterprise', 'entertainment_center', 'lobby')
    passer = _place(world, 'atlanta', 'entertainment_center', 'lobby')
    shift = _place(world, 'cleveland', 'entertainment_center', 'karaoke')
    start = world.time_manager.minute
    shift.schedule['works'] = [{'desc': '值班', 'location': {'region': 'office', 'node': 'desk'},
                                'time': {'start': [12, start + 6], 'end': [13, 0]}}]
    def path(start_node, end_node):
        return world.map_manager.find_path('entertainment_center', start_node, 'entertainment_center', end_node)

    leaving.move_steps = path('karaoke', 'lobby')
    arriving.move_steps = path('lobby', 'karaoke')
    passer.move_steps = path('lobby', 'karaoke') + path('karaoke', 'lobby')
    minutes = 13 if joined else 20
    records = []
    settle = outing._settle_source

    def record(ctx, chara, activity, heard, **kwargs):
        records.append((chara.id, heard))
        return settle(ctx, chara, activity, heard, **kwargs)

    monkeypatch.setattr(outing, '_settle_source', record)
    options = [c for c in world.get_state(singer.id if joined else None)['act_com'] if '唱歌' in c['name']]
    assert len(options) == 1 and f'{minutes}分钟' in options[0]['name']
    result = world.command_manager.do_cmd(options[0]['key'], singer.id if joined else None)
    expected = [(world.player.id, minutes), (singer.id, minutes), (resident.id, minutes),
                (leaving.id, 2), (arriving.id, minutes - 2), (passer.id, 2), (shift.id, 6)]
    assert sorted(records) == sorted(expected)
    assert shift.is_working() and shift.location['node'] == 'desk'
    assert resident.get_energy() == 800 and arriving.get_energy() == 800
    assert singer.get_energy() == (772 if joined else 800)
    assert world.time_manager.get_total_minutes() == 740
    assert world.npc_manager._room_observer is None
    assert c_resource_delta('气力', -(28 * minutes // 20)) in ' '.join(result)
    assert any(f'{shift.name}（6分钟）' in line for line in result)
