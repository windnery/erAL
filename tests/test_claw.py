"""抓娃娃单人与共同抓娃娃回归验证。"""
import json

import pytest


def _place(world):
    """将玩家与 Z23 置于游戏厅并清除测试时段的工作安排。"""
    world.time_manager.hour = 12
    world.time_manager.minute = 0
    world.player.location = {'region': 'entertainment_center', 'node': 'arcade'}
    world.player.set_stamina(1000)
    world.player.set_energy(1000)
    world.player.set_money(100)
    npc = world.npc_manager.shipgirls['Z23']
    npc.schedule['works'] = []
    npc.schedule['activities'] = []
    world.activity_manager.reset_activity(npc.id)
    world.activity_manager.reset_will_activity(npc.id)
    npc.move_steps.clear()
    world.npc_manager.set_loc(npc.id, 'entertainment_center', 'arcade')
    npc.set_stamina(1000)
    npc.set_energy(1000)
    npc.set_mood(0)
    npc.cflag.pop('unconscious', None)
    return npc


def _set_dating(world, npc, *, day=None):
    """设置同室约会标志。"""
    world.player.cflag['dating'] = True
    npc.cflag['dating'] = True
    npc.cflag['dating_following'] = True
    npc.cflag['dating_day'] = world.time_manager.day if day is None else day


def _clear_dating(world, npc):
    """清除约会标志。"""
    world.player.cflag.pop('dating', None)
    npc.cflag.pop('dating', None)
    npc.cflag.pop('dating_following', None)
    npc.cflag.pop('dating_day', None)


def _set_resources(world, npc, money=100, player_energy=50, npc_energy=50):
    world.player.set_money(money)
    world.player.set_energy(player_energy)
    if npc is not None:
        npc.set_energy(npc_energy)


def _plush_counts(world):
    return {pid: info.get('count', 0)
            for pid, info in world.collection.serialize().get('plush', {}).items()}


def _gift_count(world):
    return world.item_manager.items.get('gift_plush', 0)


def _empty_coord(board):
    occupied = {(p['x'], p['y']) for p in board['prizes']}
    for y in range(board['rows']):
        for x in range(board['columns']):
            if (x, y) not in occupied:
                return x, y
    raise AssertionError('棋盘无落空坐标')


def _assert_no_change(world, money, energy, minutes):
    assert world.player.get_money() == money
    assert world.player.get_energy() == energy
    assert world.time_manager.get_total_minutes() == minutes


def test_solo_board_free_and_hit(world):
    npc = _place(world)
    _clear_dating(world, npc)
    _set_resources(world, npc)
    before_minutes = world.time_manager.get_total_minutes()
    before_gift = _gift_count(world)
    before_counts = _plush_counts(world)
    board = world.command_manager.get_claw_board(target_id=None)
    assert isinstance(board, dict)
    assert board['columns'] == 7 and board['rows'] == 3
    assert board['cost'] == 20 and board['minutes'] == board['energy_cost'] == 5
    assert board['target_id'] is None and board['wish'] is None
    assert len(board['prizes']) == 6
    assert len({p['id'] for p in board['prizes']}) == 6
    assert len({p['x'] for p in board['prizes']}) == 6
    assert sorted(p['y'] for p in board['prizes']) == [0, 0, 1, 1, 2, 2]
    # 新鲜查看不扣费、不耗气、不推进时间。
    _assert_no_change(world, 100, 50, before_minutes)
    assert _gift_count(world) == before_gift
    prize = board['prizes'][0]
    result = world.command_manager.do_cmd('claw_machine', {
        'round_id': board['round_id'], 'target_id': None,
        'x': prize['x'], 'y': prize['y']})
    assert result
    assert world.player.get_money() == 80
    assert world.player.get_energy() == 45
    assert world.time_manager.get_total_minutes() == before_minutes + board['minutes']
    assert _gift_count(world) == before_gift + 1
    after_counts = _plush_counts(world)
    assert after_counts.get(prize['id'], 0) == before_counts.get(prize['id'], 0) + 1
    assert world.collection.serialize()['plush'][prize['id']]['first_minute'] == before_minutes + 5


def test_solo_miss_and_duplicate(world):
    npc = _place(world)
    _clear_dating(world, npc)
    _set_resources(world, npc)
    before_counts = _plush_counts(world)
    board = world.command_manager.get_claw_board(target_id=None)
    assert board
    minutes = board['minutes']
    x, y = _empty_coord(board)
    start = world.time_manager.get_total_minutes()
    assert world.command_manager.do_cmd('claw_machine', {
        'round_id': board['round_id'], 'target_id': None, 'x': x, 'y': y})
    assert world.player.get_money() == 80
    assert world.player.get_energy() == 45
    assert world.time_manager.get_total_minutes() == start + minutes
    assert _plush_counts(world) == before_counts
    # 重复提交不再扣费。
    assert not world.command_manager.do_cmd('claw_machine', {
        'round_id': board['round_id'], 'target_id': None, 'x': x, 'y': y})
    assert world.player.get_money() == 80 and world.player.get_energy() == 45


def test_solo_invalid_and_insufficient(world):
    npc = _place(world)
    _clear_dating(world, npc)
    _set_resources(world, npc, money=100, player_energy=50)
    board = world.command_manager.get_claw_board(target_id=None)
    assert board
    start = world.time_manager.get_total_minutes()
    prize = board['prizes'][0]
    for bad in [(True, prize['y']), (prize['x'], False), (7, 0), (-1, 0), (0, 3), (0, -1)]:
        assert not world.command_manager.do_cmd('claw_machine', {
            'round_id': board['round_id'], 'target_id': None, 'x': bad[0], 'y': bad[1]})
        _assert_no_change(world, 100, 50, start)
    # 目标篡改。
    assert not world.command_manager.do_cmd('claw_machine', {
        'round_id': board['round_id'], 'target_id': 'Z23',
        'x': prize['x'], 'y': prize['y']})
    _assert_no_change(world, 100, 50, start)
    # 余额不足。
    world.player.set_money(19)
    assert not world.command_manager.do_cmd('claw_machine', {
        'round_id': board['round_id'], 'target_id': None,
        'x': prize['x'], 'y': prize['y']})
    assert world.player.get_money() == 19 and world.player.get_energy() == 50


def test_solo_reopen_after_expiry(world):
    npc = _place(world)
    _clear_dating(world, npc)
    _set_resources(world, npc)
    board = world.command_manager.get_claw_board(target_id=None)
    assert board
    world.advance_time_with_events(1)
    prize = board['prizes'][0]
    assert not world.command_manager.do_cmd('claw_machine', {
        'round_id': board['round_id'], 'target_id': None,
        'x': prize['x'], 'y': prize['y']})
    assert world.player.get_money() == 100 and world.player.get_energy() == 50
    new_board = world.command_manager.get_claw_board(target_id=None)
    assert new_board and new_board['round_id'] != board['round_id']
    prize = new_board['prizes'][0]
    assert world.command_manager.do_cmd('claw_machine', {
        'round_id': new_board['round_id'], 'target_id': None,
        'x': prize['x'], 'y': prize['y']})
    assert world.player.get_money() == 80 and world.player.get_energy() == 45


def test_together_hit_wish_and_resources(world, monkeypatch):
    mood = []
    monkeypatch.setattr('game_engine.commands.interact.claw.apply_activity_completion_mood',
                        lambda sg: mood.append(sg.id))
    npc = _place(world)
    _set_dating(world, npc)
    _set_resources(world, npc)
    before_counts = _plush_counts(world)
    board = world.command_manager.get_claw_board(target_id='Z23')
    assert board and board['target_id'] == 'Z23'
    assert board['wish'] is not None
    old_favor, old_trust = npc.favor, npc.trust
    wish_prize = next(p for p in board['prizes'] if p['id'] == board['wish'])
    start = world.time_manager.get_total_minutes()
    result = world.command_manager.do_cmd('claw_together', {
        'round_id': board['round_id'], 'target_id': 'Z23',
        'x': wish_prize['x'], 'y': wish_prize['y']})
    assert result
    assert wish_prize['name'] in ' '.join(result) and '今天想要的玩偶' in ' '.join(result)
    assert mood == [npc.id]
    assert npc.favor >= old_favor + 5 and npc.trust >= old_trust + 2
    assert world.player.get_money() == 80
    assert world.player.get_energy() == 45 and npc.get_energy() == 45
    assert world.time_manager.get_total_minutes() == start + board['minutes']
    assert _plush_counts(world).get(board['wish'], 0) == before_counts.get(board['wish'], 0) + 1


def test_together_miss_and_tamper(world):
    npc = _place(world)
    _set_dating(world, npc)
    _set_resources(world, npc)
    board = world.command_manager.get_claw_board(target_id='Z23')
    assert board
    x, y = _empty_coord(board)
    start = world.time_manager.get_total_minutes()
    assert not world.command_manager.do_cmd('claw_together', {
        'round_id': board['round_id'], 'target_id': 'javelin', 'x': x, 'y': y})
    _assert_no_change(world, 100, 50, start)
    assert npc.get_energy() == 50
    assert world.command_manager.do_cmd('claw_together', {
        'round_id': board['round_id'], 'target_id': 'Z23', 'x': x, 'y': y})
    assert world.player.get_money() == 80
    assert world.player.get_energy() == 45 and npc.get_energy() == 45


def test_dating_requires_flags_and_not_too_late(world):
    npc = _place(world)
    _clear_dating(world, npc)
    assert world.command_manager.get_claw_board(target_id='Z23') is None
    _set_dating(world, npc)
    assert world.command_manager.get_claw_board(target_id='Z23') is not None
    _clear_dating(world, npc)
    assert world.command_manager.get_claw_board(target_id='Z23') is None
    _set_dating(world, npc)
    world.time_manager.hour = 23
    world.time_manager.minute = 0
    _set_dating(world, npc)
    assert world.command_manager.get_claw_board(target_id='Z23') is None


def test_dating_blocked_by_near_schedule(world):
    npc = _place(world)
    _set_dating(world, npc)
    npc.schedule['activities'] = [{
        'desc': '临近日程', 'location': dict(npc.location),
        'time': {'start': [12, 1], 'end': [13, 0]},
    }]
    assert world.command_manager.get_claw_board(target_id='Z23') is None


def test_save_restore_same_wish_and_old_round_invalid(world):
    npc = _place(world)
    _set_dating(world, npc)
    _set_resources(world, npc)
    board = world.command_manager.get_claw_board(target_id='Z23')
    assert board and board['wish'] is not None
    data = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(data) is None
    npc = world.npc_manager.shipgirls['Z23']
    assert world.command_manager.claw_round is None
    new_board = world.command_manager.get_claw_board(target_id='Z23')
    assert new_board and new_board['wish'] == board['wish']
    prize = board['prizes'][0]
    assert not world.command_manager.do_cmd('claw_together', {
        'round_id': board['round_id'], 'target_id': 'Z23',
        'x': prize['x'], 'y': prize['y']})
    assert world.player.get_money() == 100
    new_prize = new_board['prizes'][0]
    assert world.command_manager.do_cmd('claw_together', {
        'round_id': new_board['round_id'], 'target_id': 'Z23',
        'x': new_prize['x'], 'y': new_prize['y']})


@pytest.mark.parametrize('change', ['leave', 'end_date', 'late', 'stop_following', 'low_energy'])
def test_date_rechecked_at_drop(world, change):
    npc = _place(world)
    _set_dating(world, npc)
    _set_resources(world, npc)
    cm = world.command_manager
    if change == 'late':
        world.time_manager.hour, world.time_manager.minute = 20, 56
        assert cm.get_claw_board(npc.id) is None
        return
    board = cm.get_claw_board(npc.id)
    if change == 'leave':
        world.npc_manager.set_loc(npc.id, 'seaside', 'beach')
    elif change == 'end_date':
        _clear_dating(world, npc)
    elif change == 'stop_following':
        npc.cflag['following'] = True
        npc.cflag['dating_following'] = False
    elif change == 'low_energy':
        npc.set_energy(5)
    assert not cm.do_cmd('claw_together', {
        'target_id': npc.id, 'round_id': board['round_id'], 'x': 1, 'y': 2,
    })
    _assert_no_change(world, 100, 50, 720)
    assert _gift_count(world) == 0
