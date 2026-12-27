"""同一角色、同一时长下核对实际交谈与其他指令的来源及展示。"""
from collections import defaultdict

import pytest

from config.attr_defs import ATTR_DEFS
from config.source_config import POSITIVE_SRC
from data.time.time_data import COMMAND_TIME_DATA
from game_engine.commands import _common
from game_engine.commands._common import new_source, source_proc
from game_engine.commands._context import CommandContext
from game_engine.data_pipeline.common_src_modify import (
    apply_talk_floor, command_source, common_src_modify, talk_source,
)
from game_engine.managers.TrainManager import Train


def _total(source):
    return sum(max(0, source.get(key, 0)) for key in POSITIVE_SRC)


def _source_lines(result):
    return next(block['lines'] for block in result.blocks if block['kind'] == 'source')


@pytest.mark.parametrize('level,relationship,dating,minutes', [
    (0, '0', False, 1), (2, '1', False, 7), (3, '2', True, 23), (6, '3', False, 90),
])
def test_same_time_same_character_talk_comparison(world, z23, level, relationship, dating, minutes):
    player = world.player
    player.abl['talk_abl'] = level
    z23.abl['intimacy_abl'] = level
    z23.set_talent('relationship', relationship)
    z23.cflag['dating'] = dating
    z23.set_mood(level - 2)
    z23.favor = level * 100
    z23.base['emotion'] = level * 125
    z23.mark['disappointment_mark'] = level // 3
    z23.palam_lv['kindness_palam'] = level
    base = new_source({'happiness_source': 30, 'achievement_source': 10, 'disgust_source': 27})
    raw = common_src_modify(base.copy(), z23)
    before = (z23.talk_fatigue, player.exp.copy(), world.time_manager.get_total_minutes())
    final = command_source(base.copy(), z23, player, minutes)
    duration = COMMAND_TIME_DATA['talk']
    required = (_total(talk_source(player, z23)) * minutes + duration - 1) // duration
    assert _total(final) == max(_total(raw), required)
    assert {k for k, v in final.items() if v} == {k for k, v in raw.items() if v}
    assert final['disgust_source'] == raw['disgust_source']
    assert before == (z23.talk_fatigue, player.exp, world.time_manager.get_total_minutes())


def test_floor_preserves_penalties_no_time_and_high_values(player, z23):
    for source, minutes in [
        ({'disgust_source': 3}, 30), ({}, 30), ({'achievement_source': 1}, 0),
        ({'happiness_source': 50000}, 1),
    ]:
        assert apply_talk_floor(source.copy(), z23, player, minutes) == source
    low = {'happiness_source': 3, 'achievement_source': 1, 'fear_source': 10}
    adjusted = apply_talk_floor(low, player, player, 30)
    assert adjusted == {'happiness_source': 360, 'achievement_source': 120, 'fear_source': 10}


def test_reference_and_actual_talk_use_identical_values(world, z23_nearby, monkeypatch):
    npc = z23_nearby
    # 固定自然状态，只比较真实会话指令和不带副作用的参照计算。
    monkeypatch.setattr(world, 'advance_time_with_events', lambda minutes: [])
    ref = talk_source(world.player, npc)
    assert _total(ref) > 0
    result = world.command_manager.do_cmd('talk', npc.id)
    line, = _source_lines(result)
    for k, v in ref.items():
        if v:
            assert f"{ATTR_DEFS['source'][k]['name']}({v})" in line


def test_solo_activity_uses_real_duration_and_one_character_heading(world):
    world.player.location = {'region': 'home', 'node': 'bathroom'}
    before = world.time_manager.get_total_minutes()
    base = _total(talk_source(world.player, world.player))
    result = world.command_manager.do_cmd('bathe')
    minutes = world.time_manager.get_total_minutes() - before
    assert minutes > 0
    assert f"欢乐({base * minutes // COMMAND_TIME_DATA['talk']})" in _source_lines(result)[0]
    lines = next(b['lines'] for b in result.blocks if b['kind'] == 'palam')
    assert lines.count(world.player.name) == 1
    assert len([line for line in lines if ' = ' in line]) >= 2


def test_last_minute_still_has_a_share_after_rounding(world, z23):
    world.time_manager.hour = 12
    world.npc_manager.set_loc(z23.id, 'entertainment_center', 'cinema')
    world.player.location = dict(z23.location)
    world.activity_manager.add_activity(z23.id, 'cinema')
    world.activity_manager.activate_activity(z23.id)
    world.advance_time_with_events(59)
    z23.set_mood(-2)
    before = world.time_manager.get_total_minutes()
    result = world.command_manager.do_cmd('cinema_together', z23.id)
    assert world.time_manager.get_total_minutes() == before + 1
    assert any(line.startswith(z23.name + ' ') for line in _source_lines(result))


def test_source_rounded_to_zero_uses_only_original_weights(player, z23):
    result = apply_talk_floor({}, z23, player, 1, raw={'happiness_source': 2, 'love_source': 2})
    assert _total(result) == (_total(talk_source(player, z23)) + 4) // 5
    assert abs(result['love_source'] - result['happiness_source']) <= 1
    assert apply_talk_floor({}, z23, player, 1, raw={'disgust_source': 1}) == {}


def test_palam_groups_by_id_and_stops_at_result_events(world, z23):
    ctx = CommandContext(world)
    player = world.player
    player.name = z23.name
    ctx.say_palam(player, [player.name, '亲密 0 + 1 = 1'])
    ctx.say_palam(z23, [z23.name, '顺从 0 + 3 = 3'])
    ctx.say_palam(player, [player.name, '亲密 1 + 1 = 2'])
    ctx.say_block('palam', '结果事件', '「对白」')
    ctx.say_palam(player, [player.name, '亲密 2 + 1 = 3'])
    assert ctx.messages == [
        player.name, '亲密 0 + 1 = 1', '亲密 1 + 1 = 2', z23.name, '顺从 0 + 3 = 3',
        '结果事件', '「对白」', player.name, '亲密 2 + 1 = 3',
    ]
    assert list(ctx.result()) == ctx.messages


def test_source_proc_merges_display_without_changing_values(world, z23):
    ctx = CommandContext(world)
    player = world.player
    saved = defaultdict(int)
    for _ in range(2):
        src = new_source({'happiness_source': 200})
        _, _, deltas = _common.palam_calc(src, player, z23, dry_run=True)
        for (kind, key), delta in deltas.items():
            saved[kind, key] += delta
        source_proc(src, player, z23, ctx, apply_mood=False)
    for (kind, key), delta in saved.items():
        assert (player if kind == 'source' else z23).palam[key] == delta
    assert ctx.blocks['palam'].count(player.name) == ctx.blocks['palam'].count(z23.name) == 1


@pytest.mark.parametrize('values', [(1, 2, 1), (2, -2, 2)])
def test_shared_turn_floor_applies_once_and_matches_summary(world, z23, monkeypatch, values):
    ctx = CommandContext(world)
    player = world.player
    ctx.elapsed_minutes = 5
    world.train_manager.train = Train(player.location, player)
    other = world.npc_manager.shipgirls['javelin']
    received = []
    monkeypatch.setattr(_common, 'source_proc_batch', lambda pairs, *a, **kw: received.extend(pairs))
    _common.process_train_turn(world, ctx, [
        (new_source({'happiness_source': n}), actor, z23)
        for actor, n in zip((player, other, player), values)
    ])
    total = _total(talk_source(player, z23))
    assert len(received) == 2
    if values[1] < 0:
        assert received[1][0]['happiness_source'] == values[1]
    assert sum(src['happiness_source'] for src, _, _ in received) == total
    assert ctx.blocks['source'] == [f'{z23.name} 欢乐({total})']
