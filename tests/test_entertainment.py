"""娱乐中心活动和桌游共享时间的回归验证。"""
import json

from game_engine.activities.entertainment import Arcade, Tabletop


def _place(world, node, ids=('Z23', 'javelin', 'laffey', 'ayanami')):
    world.time_manager.hour = 12
    world.time_manager.minute = 0
    world.player.location = {'region': 'entertainment_center', 'node': node}
    world.player.set_stamina(1000)
    world.player.set_energy(1000)
    members = []
    for ship_id in ids:
        sg = world.npc_manager.shipgirls[ship_id]
        sg.schedule['works'] = []
        sg.schedule['activities'] = []
        world.activity_manager.reset_activity(ship_id)
        world.activity_manager.reset_will_activity(ship_id)
        sg.move_steps.clear()
        world.npc_manager.set_loc(ship_id, 'entertainment_center', node)
        sg.set_stamina(1000)
        sg.set_energy(1000)
        sg.set_mood(0)
        members.append(sg)
    return members


def _make_group(world, members):
    am = world.activity_manager
    for sg in members:
        am.add_activity(sg.id, 'tabletop')
    messages = am.activate_activity(members[0].id)
    group = am.activities[members[0].id]
    assert isinstance(group, Tabletop)
    assert messages
    assert set(group.participants) == {sg.id for sg in members}
    assert all(am.activities[sg.id] is group for sg in members)
    return group


def test_arcade_solo_and_join_remaining(world):
    npc, = _place(world, 'arcade', ('Z23',))
    cm, am, player = world.command_manager, world.activity_manager, world.player
    before = dict(player.palam)
    assert 'arcade' in {c['key'] for c in cm.get_act_com()}
    assert cm.do_cmd('arcade')
    assert player.get_stamina() == 970 and player.get_energy() == 940
    assert player.palam != before

    # 舰娘已经独自游戏7分钟，玩家只参与23分钟。
    npc.move_steps.clear()
    am.reset_activity(npc.id)
    am.reset_will_activity(npc.id)
    world.npc_manager.set_loc(npc.id, 'entertainment_center', 'arcade')
    npc.set_stamina(1000)
    npc.set_energy(1000)
    player.set_stamina(1000)
    player.set_energy(1000)
    activity = Arcade('arcade', world.time_manager.get_total_minutes())
    am.activities[npc.id] = activity
    world.advance_time_with_events(7)
    assert npc.get_stamina() == 993 and npc.get_energy() == 986
    assert player.get_stamina() == player.get_energy() == 1000
    assert 'arcade_together' in {c['key'] for c in cm.get_act_com(npc.id)}
    start = world.time_manager.get_total_minutes()
    result = cm.do_cmd('arcade_together', npc.id)
    assert world.time_manager.get_total_minutes() - start == 23
    assert player.get_stamina() == 977 and player.get_energy() == 954
    assert npc.get_stamina() == 970 and npc.get_energy() == 940
    assert activity.success is not None and result
    assert am.activities[npc.id].id == 'free'


def test_tabletop_npc_and_player_join_actual_minutes(world):
    first, second, late = _place(world, 'tabletop', ('Z23', 'javelin', 'laffey'))
    am, cm, player = world.activity_manager, world.command_manager, world.player
    group = _make_group(world, (first, second))
    world.advance_time_with_events(7)
    assert first.get_energy() == second.get_energy() == 993
    assert player.get_energy() == 1000
    am.reset_activity(late.id)
    am.reset_will_activity(late.id)
    late.move_steps.clear()
    world.npc_manager.set_loc(late.id, 'entertainment_center', 'tabletop')
    late.set_energy(1000)
    am.add_activity(late.id, 'tabletop')
    assert am.activate_activity(late.id)
    assert am.activities[late.id] is group
    assert group.member_minutes == {first.id: 7, second.id: 7, late.id: 0}
    assert am.get_description(first) == am.get_description(late)
    start = world.time_manager.get_total_minutes()
    assert 'tabletop' in {c['key'] for c in cm.get_act_com(first.id)}
    assert cm.do_cmd('tabletop', first.id)
    assert world.time_manager.get_total_minutes() - start == 23
    assert group.finished and group.winner_id in {first.id, second.id, late.id, player.id}
    assert group.member_minutes == {first.id: 30, second.id: 30, late.id: 23}
    assert group.shared_minutes == {first.id: 23, second.id: 23, late.id: 23}
    assert player.get_energy() == late.get_energy() == 977
    assert first.get_energy() == second.get_energy() == 970
    assert all(am.activities[sg.id] is not group for sg in (first, second, late))


def test_tabletop_member_leaves_at_fixed_schedule(world, monkeypatch):
    first, second, leaving = _place(world, 'tabletop', ('Z23', 'javelin', 'laffey'))
    group = _make_group(world, (first, second, leaving))
    leaving.schedule['activities'] = [{
        'desc': '固定日程', 'location': dict(leaving.location),
        'time': {'start': [12, 10], 'end': [13, 0]},
    }]
    from game_engine.models.shipgirl import ShipGirl
    from game_engine.data_pipeline.mood import mood_calc
    from importlib import import_module
    command = import_module('game_engine.commands.interact.tabletop')
    source_calls = []
    original_source_proc = command.source_proc

    def record_source(source, actor, target, ctx, **kwargs):
        source_calls.append((target.id, source['happiness_source']))
        return original_source_proc(source, actor, target, ctx, **kwargs)

    monkeypatch.setattr(command, 'source_proc', record_source)
    monkeypatch.setattr(command, 'common_src_modify', lambda source, chara: source)
    monkeypatch.setattr(ShipGirl, 'mood_natural_change', lambda self, minutes: None)
    monkeypatch.setattr(mood_calc, 'random', lambda: 0.1)
    assert world.command_manager.do_cmd('tabletop', first.id)
    assert group.finished
    assert group.member_minutes[leaving.id] == 10
    assert group.shared_minutes[leaving.id] == 10
    assert leaving.get_energy() == 990 and leaving.get_mood() == 0
    assert first.get_energy() == second.get_energy() == 970
    assert first.get_mood() == second.get_mood() == 1
    assert world.player.get_energy() == 970
    assert sorted(source_calls) == sorted([
        (world.player.id, 100), (first.id, 100), (second.id, 100), (leaving.id, 33),
    ])


def test_tabletop_candidate_travels_to_room_before_activation(world, monkeypatch):
    first, second = _place(world, 'tabletop', ('Z23', 'javelin'))
    am, nm = world.activity_manager, world.npc_manager
    nm.set_loc(first.id, 'entertainment_center', 'lobby')
    monkeypatch.setattr(am, 'roll_activity', lambda sid: am.add_activity(sid, 'tabletop') if sid == first.id else None)
    monkeypatch.setattr('game_engine.managers.NpcManager.randint', lambda a, b: b)
    world.advance_time_with_events(1)
    assert am.will_activities[first.id] == 'tabletop'
    assert first.location['node'] == 'lobby'
    # 到达目的地后，新组本次不扣除移动之前的时间。
    world.advance_time_with_events(2)
    group = am.activities[first.id]
    assert isinstance(group, Tabletop) and am.activities[second.id] is group
    assert group.duration == 30
    assert group.member_minutes == {first.id: 0, second.id: 0}


def test_tabletop_interruption_retains_only_actual_minutes(world):
    first, second = _place(world, 'tabletop', ('Z23', 'javelin'))
    group = _make_group(world, (first, second))
    second.schedule['activities'] = [{
        'desc': '固定日程', 'location': dict(second.location),
        'time': {'start': [12, 7], 'end': [13, 0]},
    }]
    world.advance_time_with_events(20)
    assert not group.finished
    assert group.member_minutes == {first.id: 7, second.id: 7}
    assert first.get_energy() == second.get_energy() == 993
    assert first.get_mood() == second.get_mood() == 0
    assert world.activity_manager.activities[first.id].id == 'free'


def test_tabletop_save_restore_shared_instance_and_progress(world):
    first, second = _place(world, 'tabletop', ('Z23', 'javelin'))
    group = _make_group(world, (first, second))
    world.advance_time_with_events(7)
    data = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(data) is None
    am = world.activity_manager
    restored = am.activities[first.id]
    assert isinstance(restored, Tabletop) and restored is am.activities[second.id]
    assert restored.duration == 23
    assert restored.member_minutes == {first.id: 7, second.id: 7}
    world.advance_time_with_events(23)
    assert restored.finished
    for sg_id in (first.id, second.id):
        assert world.npc_manager.shipgirls[sg_id].get_energy() == 970
        assert am.activities[sg_id].id == 'free'


def test_tabletop_capacity_and_player_start(world):
    first, second, third, fourth = _place(world, 'tabletop')
    am, cm = world.activity_manager, world.command_manager
    group = _make_group(world, (first, second, third, fourth))
    assert not am.tabletop_groups.can_player_play(first)
    assert not cm.do_cmd('tabletop', first.id)
    for sg in (first, second, third, fourth):
        am.reset_activity(sg.id)
    assert am.tabletop_groups.can_player_play(first)
    assert cm.do_cmd('tabletop', first.id)
    assert first.get_energy() == world.player.get_energy() == 970
    assert am.activities[first.id].id == 'free'
