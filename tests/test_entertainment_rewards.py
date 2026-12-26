"""会话收益很高时，桌游和游戏厅的成绩、参与时长与心愿仍须影响实际结算。"""
from importlib import import_module
import json
from types import SimpleNamespace

import pytest

from game_engine.activities import entertainment
from game_engine.commands._common import new_source
from game_engine.commands.interact.tabletop import _tabletop_source
from game_engine.data_pipeline.common_src_modify import common_src_modify


def _check_improvement(low, high, *keys):
    """较高档不允许挤占原有的其他正向收益。"""
    assert all(high[key] >= value for key, value in low.items())
    for key in keys:
        assert high[key] > low[key]


@pytest.mark.parametrize('minutes', [7, 23, 30])
def test_tabletop_early_completion_and_win(player, z23, minutes):
    player.abl['talk_abl'] = 5
    z23.abl['intimacy_abl'] = 3
    z23.set_talent('relationship', '2')
    for chara in (player, z23):
        group = entertainment.Tabletop('tabletop', 0)
        group.extra_guest_minutes[chara.id] = 2 * minutes
        interrupted = _tabletop_source(group, chara, player, minutes)
        group.finished = True
        lost = _tabletop_source(group, chara, player, minutes)
        group.winner_id = chara.id
        won = _tabletop_source(group, chara, player, minutes)
        _check_improvement(interrupted, lost, 'achievement_source', 'happiness_source')
        _check_improvement(lost, won, 'achievement_source')
        assert won['happiness_source'] == lost['happiness_source']
        assert won['love_source'] == (minutes if chara is z23 else 0)

        def adjusted(points):
            return common_src_modify(new_source({
                'achievement_source': points * minutes // 30, 'happiness_source': 100 * minutes // 30,
            }), chara)['achievement_source']

        assert won['achievement_source'] - lost['achievement_source'] == adjusted(120) - adjusted(40)


def _arcade_setup(world, z23, monkeypatch, module):
    """保存同一场景，用真实指令分别执行不同结果，保留原本的参数和关系结算。"""
    player = world.player
    world.time_manager.hour, world.time_manager.minute = 12, 0
    player.location = {'region': 'entertainment_center', 'node': 'arcade'}
    world.npc_manager.set_loc(z23.id, 'entertainment_center', 'arcade')
    player.abl['talk_abl'] = 5
    player.set_money(100)
    z23.abl['intimacy_abl'] = 3
    z23.set_talent('relationship', '2')
    z23.set_mood(0)
    z23.cflag['have_encountered'] = True
    snapshot = json.dumps(world.save_manager.serialize_world())
    received = {}
    original = module.source_proc

    def record(source, actor, target, ctx, **kwargs):
        assert target.id not in received
        received[target.id] = dict(source)
        return original(source, actor, target, ctx, **kwargs)

    monkeypatch.setattr(module, 'source_proc', record)
    monkeypatch.setattr(entertainment, 'apply_activity_completion_mood', lambda _: None)

    def reset():
        received.clear()
        assert world.save_manager.deserialize_world(json.loads(snapshot)) is None
        npc = world.npc_manager.shipgirls['Z23']
        npc.schedule['works'] = []
        npc.schedule['activities'] = []
        return npc

    return received, reset


@pytest.mark.parametrize('together,minutes', [(False, 30), (True, 30), (True, 23)])
def test_arcade_scores_and_late_entry(world, z23, monkeypatch, together, minutes):
    command = import_module('game_engine.commands.interact.arcade')
    paid, reset = _arcade_setup(world, z23, monkeypatch, command)

    def play(roll):
        npc = reset()
        monkeypatch.setattr(command, 'random', SimpleNamespace(random=lambda: roll))
        monkeypatch.setattr(entertainment, 'random', SimpleNamespace(random=lambda: roll))
        start = world.time_manager.get_total_minutes()
        if together:
            activity = entertainment.Arcade('arcade', start - (30 - minutes))
            activity.duration = minutes
            world.activity_manager.activities[npc.id] = activity
            assert world.command_manager.do_cmd('arcade_together', npc.id)
        else:
            assert world.command_manager.do_cmd('arcade')
        assert world.time_manager.get_total_minutes() == start + minutes
        return paid.copy()

    lost, won = play(0.99), play(0.01)
    player_id = world.player.id
    assert set(won) == ({player_id, z23.id} if together else {player_id})
    for sid in won:
        _check_improvement(lost[sid], won[sid], 'achievement_source', 'happiness_source')
    low, high = (50, 150) if together else (30, 100)
    delta = high * minutes // 30 - low * minutes // 30
    assert won[player_id]['achievement_source'] - lost[player_id]['achievement_source'] == delta
    if together:
        assert won[z23.id]['love_source'] == lost[z23.id]['love_source'] == minutes


@pytest.mark.parametrize('together', [False, True])
def test_claw_miss_hit_and_wish(world, z23, monkeypatch, together):
    command = import_module('game_engine.commands.interact.claw')
    paid, reset = _arcade_setup(world, z23, monkeypatch, command)

    def play(result):
        npc = reset()
        if together:
            world.player.cflag['dating'] = True
            npc.cflag.update(dating=True, dating_day=1, dating_following=True)
        cm = world.command_manager
        board = cm.get_claw_board(npc.id if together else None)
        if result == 'miss':
            y = 0
            x = next(i for i in range(board['columns']) if all(p['x'] != i for p in board['prizes']))
        else:
            prize = next(p for p in board['prizes'] if (p['id'] == board['wish']) == (result == 'wish'))
            x, y = prize['x'], prize['y']
        assert cm.do_cmd('claw_together' if together else 'claw_machine', {
            'round_id': board['round_id'], 'target_id': board['target_id'], 'x': x, 'y': y,
        })
        return paid.copy()

    missed, hit = play('miss'), play('hit')
    _check_improvement(missed[world.player.id], hit[world.player.id], 'achievement_source', 'happiness_source')
    if together:
        wished = play('wish')
        assert hit[world.player.id] == wished[world.player.id]
        for low, high in ((missed, hit), (hit, wished)):
            _check_improvement(low[z23.id], high[z23.id], 'achievement_source', 'happiness_source', 'love_source')
