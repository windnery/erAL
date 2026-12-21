"""统一活动时长分段结算，验证中途参与、舍入、饥饿及存档。"""
import json

from game_engine.utils.text_color import c_resource_delta
import pytest

from game_engine.activities.daily import Eat, Read, Snack
from game_engine.activities.leisure import SeaWatch
from game_engine.activities.relax import Relax
from game_engine.managers import ACTIVITY_REGISTRY
from game_engine.models.refreshment import PRODUCTS


def _setup(world, region, node):
    npc = world.npc_manager.shipgirls['Z23']
    world.time_manager.hour = 12
    world.time_manager.minute = 0
    npc.schedule['works'] = []
    npc.schedule['activities'] = []
    world.npc_manager.set_loc(npc.id, region, node)
    world.player.location = dict(npc.location)
    for chara in (world.player, npc):
        chara.base['max_stamina'] = 2001
        chara.base['max_energy'] = 2001
        chara.set_stamina(500)
        chara.set_energy(500)
        chara.hungry = 300
    return npc


def _start(world, npc, activity, duration):
    activity.duration = activity.total_duration = duration
    activity.on_start(npc)
    world.activity_manager.activities[npc.id] = activity


def test_meal_join_23_minutes_and_independent_effects(world):
    npc = _setup(world, 'canteen', 'hall')
    player = world.player
    meal = Eat('eat', 720)
    _start(world, npc, meal, 30)
    world.advance_time_with_events(7)
    assert meal.duration == 23
    assert npc.get_stamina() == 500 + 200 * 7 // 30
    assert npc.get_energy() == 500 + 400 * 7 // 30
    assert npc.hungry == 300 + 7 - 330 * 7 // 30
    assert player.get_stamina() == player.get_energy() == 500
    player.hungry = 300
    start = world.time_manager.get_total_minutes()
    result = world.command_manager.do_cmd('eat_together', npc.id)
    assert world.time_manager.get_total_minutes() - start == 23
    assert player.get_stamina() == 500 + 200 * 23 // 30
    assert player.get_energy() == 500 + 400 * 23 // 30
    assert npc.get_stamina() == 700 and npc.get_energy() == 900
    assert npc.hungry == 0
    assert player.hungry == 70
    assert any(c_resource_delta('体力', 153) in line for line in result)
    assert world.activity_manager.activities[npc.id].id == 'free'


def test_reading_join_uses_all_remaining_time(world):
    npc = _setup(world, 'library', 'reading_room')
    player = world.player
    activity = Read('read', 720)
    _start(world, npc, activity, 40)
    world.advance_time_with_events(7)
    start = world.time_manager.get_total_minutes()
    result = world.command_manager.do_cmd('read_together', npc.id)
    assert result
    assert world.time_manager.get_total_minutes() - start == 33
    assert player.get_energy() == 467
    assert world.activity_manager.activities[npc.id].id == 'free'


def test_watch_join_uses_own_elapsed_for_rounding(world):
    npc = _setup(world, 'seaside', 'beach')
    player = world.player
    activity = SeaWatch('sea_watch', 720)
    _start(world, npc, activity, 30)
    world.advance_time_with_events(7)
    assert npc.get_energy() == 523
    result = world.command_manager.do_cmd('sea_watch_together', npc.id)
    assert result
    assert player.get_energy() == 500 + 100 * 23 // 30
    assert npc.get_energy() == 600


def test_relaxation_uses_remaining_time_and_prorates_cost(world):
    npc = _setup(world, 'library', 'reading_room')
    player = world.player
    activity = Relax('relax', 720)
    _start(world, npc, activity, 60)
    world.advance_time_with_events(7)
    assert npc.get_stamina() == 500 + 2001 * 3 * 7 // 1000
    assert npc.get_energy() == 500 + 2001 * 5 * 7 // 1000
    start = world.time_manager.get_total_minutes()
    result = world.command_manager.do_cmd('relax_together', npc.id)
    assert result
    assert world.time_manager.get_total_minutes() - start == 53
    cost = (10 * 53 + 29) // 30
    assert player.get_stamina() == 500 + 2001 * 3 * 53 // 1000
    assert player.get_energy() == 500 + 2001 * 5 * 53 // 1000 - cost
    assert npc.get_stamina() == 500 + 2001 * 3 * 60 // 1000
    assert npc.get_energy() == 500 + 2001 * 5 * 60 // 1000 - cost
    assert world.activity_manager.activities[npc.id].id == 'free'


def test_relaxation_recovery_independent_of_tick_size(world):
    npc = _setup(world, 'library', 'reading_room')
    npc.base['max_stamina'] = 1999
    npc.base['max_energy'] = 1999
    activity = Relax('relax', 720)
    _start(world, npc, activity, 60)
    for minutes in (7, 9, 13, 31):
        activity.tick(npc, minutes)
    assert npc.get_stamina() == 500 + 1999 * 3 * 60 // 1000
    assert npc.get_energy() == 500 + 1999 * 5 * 60 // 1000


@pytest.mark.parametrize('activity_id,total,reduction', [
    ('snack', 20, 30),
    ('refreshment_croquette', PRODUCTS['croquette'].minutes, PRODUCTS['croquette'].hunger_reduction),
])
def test_food_effects_progress_and_save(world, activity_id, total, reduction):
    npc = _setup(world, 'shop_street', 'snack_shop')
    activity = ACTIVITY_REGISTRY[activity_id](activity_id, 720)
    _start(world, npc, activity, total)
    am = world.activity_manager
    am.tick_all(world.player, 7)
    assert npc.hungry == 300 - reduction * 7 // total
    snapshot = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(snapshot) is None
    npc = world.npc_manager.shipgirls[npc.id]
    am.tick_all(world.player, total - 7)
    assert npc.hungry == 300 - reduction
    assert am.activities[npc.id].id == 'free'


def test_meal_cannot_join_across_schedule(world):
    npc = _setup(world, 'canteen', 'hall')
    _start(world, npc, Eat('eat', 720), 30)
    npc.schedule['activities'] = [{
        'desc': '固定日程', 'location': dict(npc.location),
        'time': {'start': [12, 20], 'end': [13, 0]},
    }]
    assert 'eat_together' not in {c['key'] for c in world.command_manager.get_act_com(npc.id)}
    assert not world.command_manager.do_cmd('eat_together', npc.id)


def test_meal_progress_before_schedule_interrupt(world):
    npc = _setup(world, 'canteen', 'hall')
    activity = Eat('eat', 720)
    _start(world, npc, activity, 30)
    npc.schedule['activities'] = [{
        'desc': '固定日程', 'location': dict(npc.location),
        'time': {'start': [12, 7], 'end': [13, 0]},
    }]
    world.advance_time_with_events(15)
    assert npc.get_stamina() == 500 + 200 * 7 // 30
    assert npc.get_energy() == 500 + 400 * 7 // 30
    assert npc.hungry == 300 + 15 - 330 * 7 // 30
    assert world.activity_manager.activities[npc.id].id == 'free'


def test_legacy_food_save_recovers_only_unsettled_hunger(world):
    npc = _setup(world, 'canteen', 'hall')
    activity = Eat('eat', 720)
    _start(world, npc, activity, 30)
    world.advance_time_with_events(7)
    snapshot = json.loads(json.dumps(world.save_manager.serialize_world()))
    snapshot['data']['activities'][npc.id].pop('food_hunger')
    # 上一版进行中的用餐还没有减少饥饿，已发放的体力、气力恢复保持原样。
    snapshot['data']['shipgirls'][npc.id]['hungry'] = 307
    assert world.save_manager.deserialize_world(snapshot) is None
    npc = world.npc_manager.shipgirls[npc.id]
    world.advance_time_with_events(23)
    assert npc.hungry == 0
    assert npc.get_stamina() == 700 and npc.get_energy() == 900
    assert world.activity_manager.activities[npc.id].id == 'free'
