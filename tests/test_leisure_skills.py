"""歌唱与钓鱼的按人计时、日终成长及能力加成。"""
import json
from types import SimpleNamespace

import pytest

from game_engine.commands._context import CommandContext
from game_engine.data_pipeline.practice import practice


_activities = pytest.mark.parametrize('cmd,skill,region,node,minutes', [
    ('karaoke', 'singing', 'entertainment_center', 'karaoke', 20),
    ('fishing', 'fishing', 'seaside', 'fishing_spot', 30),
])


def _place(world, region, node):
    world.time_manager.hour = 12
    world.time_manager.minute = 0
    npc = world.npc_manager.shipgirls['Z23']
    world.npc_manager.set_loc(npc.id, region, node)
    world.player.location = dict(npc.location)
    npc.schedule['works'] = []
    npc.schedule['activities'] = []
    npc.hungry = 0
    npc.cflag['have_encountered'] = True
    return npc


def _snapshot(world):
    return json.loads(json.dumps(world.save_manager.serialize_world()))


@_activities
def test_join_after_restore_and_settle_day(world, cmd, skill, region, node, minutes):
    """先独自练习 7 分钟，读档后共同完成，余数可跨日凑满下一点。"""
    npc = _place(world, region, node)
    world.activity_manager.add_activity(npc.id, cmd)
    world.activity_manager.activate_activity(npc.id)
    world.advance_time_with_events(7)
    assert npc.practice_minutes[skill] == 7
    assert npc.exp[skill + '_exp'] == 0
    assert world.save_manager.deserialize_world(_snapshot(world)) is None
    npc = world.npc_manager.shipgirls[npc.id]
    assert world.command_manager.do_cmd(cmd + '_together', npc.id)
    assert world.player.practice_minutes[skill] == 3
    assert npc.practice_minutes[skill] == 0
    assert npc.exp[skill + '_exp'] == minutes // 10
    assert world.player.exp[skill + '_exp'] == (minutes - 7) // 10
    assert world.player.abl[skill + '_abl'] == npc.abl[skill + '_abl'] == 0
    world.settle_day(sleep=True)
    assert world.player.abl[skill + '_abl'] == npc.abl[skill + '_abl'] == 1
    assert world.save_manager.deserialize_world(_snapshot(world)) is None
    assert world.player.abl[skill + '_abl'] == 1
    assert world.player.practice_minutes[skill] == 3
    assert practice(world.player, skill, 7)[0] == 1
    assert world.player.exp[skill + '_exp'] == minutes // 10


@_activities
def test_schedule_interrupt_only_counts_time_spent(world, cmd, skill, region, node, minutes):
    npc = _place(world, region, node)
    world.activity_manager.add_activity(npc.id, cmd)
    world.activity_manager.activate_activity(npc.id)
    npc.schedule['activities'] = [{
        'desc': '固定日程', 'location': dict(npc.location),
        'time': {'start': [12, 13], 'end': [13, 0]},
    }]
    assert not world.command_manager.do_cmd(cmd + '_together', npc.id)
    world.advance_time_with_events(minutes)
    assert (npc.exp[skill + '_exp'], npc.practice_minutes[skill]) == (1, 3)
    assert world.player.exp[skill + '_exp'] == 0
    assert not world.player.practice_minutes


@_activities
@pytest.mark.parametrize('together', [False, True])
def test_personal_bonus_after_command_modifiers(world, monkeypatch, cmd, skill, region, node, minutes, together):
    """同一存档和渔获下对比各级收益。旁听者的能力不应影响所听到的歌。"""
    npc = _place(world, region, node)
    snapshot = _snapshot(world)
    monkeypatch.setattr('game_engine.managers.NpcManager.randint', lambda a, b: b)
    monkeypatch.setattr(world.activity_manager, 'roll_activity', lambda sg_id: None)
    for module in ('game_engine.activities', 'game_engine.commands.interact'):
        monkeypatch.setattr(module + '.fishing.random', SimpleNamespace(getrandbits=lambda bits: 42))
    for module in ('fishing', 'outing'):
        monkeypatch.setattr('game_engine.activities.' + module + '.apply_activity_completion_mood', lambda sg: None)
    records = []
    original = CommandContext.say_source

    def observe(ctx, source, prefix=''):
        records.append((prefix, source.copy()))
        original(ctx, source, prefix)

    monkeypatch.setattr(CommandContext, 'say_source', observe)

    def run(player_level, npc_level):
        assert world.save_manager.deserialize_world(json.loads(json.dumps(snapshot))) is None
        companion = world.npc_manager.shipgirls[npc.id]
        companion.set_abl(skill + '_abl', npc_level)
        world.player.set_abl(skill + '_abl', player_level)
        records.clear()
        if together:
            result = world.command_manager.do_cmd(cmd + '_together', npc.id)
        else:
            result = world.command_manager.do_cmd(cmd)
        assert result
        assert world.player.exp[skill + '_exp'] == minutes // 10
        assert companion.exp[skill + '_exp'] == (minutes // 10 if together else 0)
        assert any(('歌唱经验' if cmd == 'karaoke' else '钓鱼经验') + f'+{minutes // 10}' in line
                   for line in result)
        return {name: next(source for who, source in records if who.startswith(name))
                for name in [world.player.name, npc.name] if name == world.player.name or together or cmd == 'karaoke'}

    base = run(0, 0)
    trained = run(2, 6)
    for name, source in base.items():
        percent = 10 if name == world.player.name else (30 if together else 0)
        assert source['happiness_source'] > 0
        for key, value in source.items():
            bonus = value * percent // 100 if key in ('happiness_source', 'achievement_source') else 0
            assert trained[name][key] == value + bonus


def test_old_save_ignores_unavailable_or_invalid_progress(world):
    snapshot = _snapshot(world)
    for state in (snapshot['data']['player'], *snapshot['data']['shipgirls'].values()):
        del state['practice_minutes']
        for skill in ('singing', 'fishing'):
            del state['abl'][skill + '_abl']
            del state['exp'][skill + '_exp']
    snapshot['data']['shipgirls']['Z23']['practice_minutes'] = {'singing': True, 'fishing': 10}
    world.player.practice_minutes['fishing'] = 5
    assert world.save_manager.deserialize_world(snapshot) is None
    for chara in (world.player, *world.npc_manager.get_all_npcs()):
        assert chara.practice_minutes == {}
        for skill in ('singing', 'fishing'):
            assert chara.abl[skill + '_abl'] == chara.exp[skill + '_exp'] == 0
    world.player.exp.update(singing_exp=500, fishing_exp=4)
    world.settle_day(sleep=True)
    assert world.player.abl['singing_abl'] == 6
    assert world.player.abl['fishing_abl'] == 2
