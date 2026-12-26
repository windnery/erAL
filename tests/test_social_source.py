"""确认多人收益只结算同一时段的实际参与者，情境按本人关系独立计算。"""
from importlib import import_module

import pytest

from game_engine.commands._common import new_source
from game_engine.data_pipeline.common_src_modify import command_source
from game_engine.data_pipeline.social_source import with_relationship_source


@pytest.mark.parametrize('relationship,dating,rate', [
    ('0', False, 0), ('1', False, 0), ('2', False, 1), ('3', False, 1), ('4', False, 1),
    ('1', True, 2), ('2', True, 2), ('4', True, 2),
])
def test_relationship_only_supplements_social_commands(player, z23, relationship, dating, rate):
    z23.set_talent('relationship', relationship)
    z23.cflag['dating'] = dating
    raw = new_source({'happiness_source': 100})
    ordinary = command_source(raw.copy(), z23, player, 7)
    shared = command_source(raw.copy(), z23, player, 7, social=True)
    assert ordinary['love_source'] == 0
    assert shared == ordinary | {'love_source': 7 * rate}
    assert with_relationship_source(shared, z23, 7) == shared
    assert with_relationship_source(raw, player, 7) == raw


def test_no_bonus_for_unpleasant_zero_or_already_affectionate_interactions(z23):
    z23.set_talent('relationship', '3')
    z23.cflag['dating'] = True
    for raw, minutes in [
        ({'happiness_source': 18, 'love_source': 3}, 10),
        ({'disgust_source': 7, 'happiness_source': 2}, 5),
        ({'fear_source': 18}, 3), ({}, 10), ({'happiness_source': 20}, 0),
    ]:
        source = new_source(raw)
        assert with_relationship_source(source, z23, minutes) == new_source(raw)


def _participants(world, region, node):
    world.time_manager.hour, world.time_manager.minute = 11, 10
    world.player.location = {'region': region, 'node': node}
    npcs = [world.npc_manager.shipgirls[key] for key in ('Z23', 'javelin', 'laffey', 'ayanami', 'takao')]
    for npc in npcs:
        npc.schedule['works'] = []
        npc.schedule['activities'] = []
        world.npc_manager.set_loc(npc.id, region, node)
        npc.cflag['have_encountered'] = True
        npc.set_talent('relationship', '1')
    for chara in [world.player, *npcs]:
        chara.hungry = 220
        chara.set_stamina(1000)
        chara.set_energy(1000)
    return npcs


def _track_sources(monkeypatch, module):
    """保留原有结算，核对数值转换、关系和结果消息使用的是同一份来源。"""
    command = import_module('game_engine.commands.interact.' + module)
    apply_source, apply_relation = command.source_proc, command.favor_trust_proc
    paid = {}

    def record(source, actor, target, ctx, **kwargs):
        assert target.id not in paid
        paid[target.id] = source
        return apply_source(source, actor, target, ctx, **kwargs)

    def check(source, chara, ctx):
        assert source is paid[chara.id]
        return apply_relation(source, chara, ctx)

    monkeypatch.setattr(command, 'source_proc', record)
    monkeypatch.setattr(command, 'favor_trust_proc', check)
    return paid


@pytest.mark.parametrize('guest_count', [1, 2, 3, 4])
def test_meal_only_counts_actual_guests(world, monkeypatch, guest_count):
    target, *others = _participants(world, 'royal_dorm', 'common_kitchen')
    target.set_talent('relationship', '2')
    guests = [target, *others[:guest_count - 1]]
    dish = 'dish_picnic_box_0'
    world.item_manager.items = {dish: 5}
    cm = world.command_manager
    option = next(row['value'] for row in cm.get_cmd_options('eat_together', target.id) if row['key'] == dish)
    option['guest_ids'] = [guest.id for guest in guests[1:]]
    paid = _track_sources(monkeypatch, 'kitchen')
    # 指令结算会更新参数等级，同一状态下的对照需在执行前取得。
    baseline = command_source(new_source({'happiness_source': 90}), world.player, world.player, 30)
    lines = cm.do_cmd('eat_together', option)
    assert set(paid) == {world.player.id, *(guest.id for guest in guests)}
    assert paid[world.player.id]['happiness_source'] == baseline['happiness_source'] + 30 * (guest_count - 1)
    for chara in [world.player, *guests]:
        source = paid[chara.id]
        assert source['love_source'] == (30 if chara is target else 0)
        assert any(line.startswith(chara.name + ' ') and f"欢乐({source['happiness_source']})" in line
                   for line in lines)


def test_tabletop_arrival_departure_and_observer(world, monkeypatch):
    first, second, early, late, watching = _participants(world, 'entertainment_center', 'tabletop')
    am = world.activity_manager
    monkeypatch.setattr(am, 'roll_activity', lambda sg_id: None)
    monkeypatch.setattr('game_engine.managers.NpcManager.randint', lambda a, b: b)
    for npc in (first, second, early):
        am.add_activity(npc.id, 'tabletop')
    am.activate_activity(first.id)
    group = am.activities[first.id]
    # 第5分钟末迟到者入座，第7分钟早退者离场，第二次推进内只重叠2分钟。
    early.schedule['activities'] = [{
        'desc': '值班', 'location': dict(early.location),
        'time': {'start': [11, 17], 'end': [13, 0]},
    }]
    world.npc_manager.set_loc(late.id, 'entertainment_center', 'lobby')
    am.add_activity(late.id, 'tabletop')
    for npc in (early, late, watching):
        npc.set_talent('relationship', '2')
    paid = _track_sources(monkeypatch, 'tabletop')
    assert world.command_manager.do_cmd('tabletop', first.id)
    assert group.shared_minutes == {first.id: 30, second.id: 30, early.id: 7, late.id: 25}
    assert group.extra_guest_minutes == {
        world.player.id: 62, first.id: 62, second.id: 62, early.id: 16, late.id: 52,
    }
    assert set(paid) == set(group.extra_guest_minutes)
    assert paid[early.id]['love_source'] == 7
    assert paid[late.id]['love_source'] == 25
    assert paid[first.id]['love_source'] == paid[second.id]['love_source'] == 0
    assert watching.id not in paid
