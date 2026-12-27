"""新增性骚扰指令（掀起裙子、贴耳调戏、搂腰摩挲、趁睡恶作剧）回归测试。"""
from __future__ import annotations

from config.mood_config import MOOD_BAD
from game_engine.activities.daily import Nap
from game_engine.commands.interact import sleep_tease as sleep_tease_mod
from world import World


def _place_with_z23(world: World, *, hour: int = 13, minute: int = 0):
    world.time_manager.day = 1
    world.time_manager.hour = hour
    world.time_manager.minute = minute
    z23 = world.npc_manager.shipgirls['Z23']
    loc = dict(world.player.location)
    world.npc_manager.set_loc(z23.id, loc['region'], loc['node'])
    z23.cflag['sleeping'] = False
    z23.cflag['working'] = False
    z23.cflag['unconscious'] = False
    world.activity_manager.reset_activity(z23.id)
    return z23


def test_low_favor_harassment_tab_is_not_empty():
    world = World()
    z23 = _place_with_z23(world)
    z23.favor = 0
    z23.set_talent('relationship', '0')

    harass = {cmd['key'] for cmd in world.command_manager.get_act_com(z23.id) if cmd['cat'] == '性骚扰'}
    assert 'lift_skirt' in harass
    assert 'whisper_tease' in harass
    assert 'waist_caress' not in harass  # 需好感 >= 100 或友好以上

    z23.favor = 120
    harass_mid = {cmd['key'] for cmd in world.command_manager.get_act_com(z23.id) if cmd['cat'] == '性骚扰'}
    assert 'waist_caress' in harass_mid


def test_lift_skirt_respects_pants_and_low_favor_backlash():
    world = World()
    z23 = _place_with_z23(world)
    z23.favor = 50
    z23.set_talent('relationship', '0')

    # 穿牛仔裤时不可掀裙子
    world.wardrobe_manager.owned['blue_jeans'] = 1
    world.wardrobe_manager.worn[z23.id] = {'bottom': 'blue_jeans'}
    assert 'lift_skirt' not in [c['key'] for c in world.command_manager.get_act_com(z23.id)]

    # 脱下裤装后可掀裙子，低好感会扣体力并令目标生气
    world.wardrobe_manager.worn.pop(z23.id, None)
    p_sta_before = world.player.get_stamina()
    before_total = world.time_manager.get_total_minutes()

    res = world.command_manager.do_cmd('lift_skirt', z23.id)
    assert res
    assert world.time_manager.get_total_minutes() == before_total + 3
    assert world.player.get_stamina() <= p_sta_before - 40
    assert z23.get_mood() == MOOD_BAD


def test_whisper_tease_and_waist_caress_execute():
    world = World()
    z23 = _place_with_z23(world)
    z23.favor = 200
    z23.set_talent('relationship', '1')

    t0 = world.time_manager.get_total_minutes()
    res1 = world.command_manager.do_cmd('whisper_tease', z23.id)
    assert res1
    assert world.time_manager.get_total_minutes() == t0 + 3

    res2 = world.command_manager.do_cmd('waist_caress', z23.id)
    assert res2
    assert world.time_manager.get_total_minutes() == t0 + 7


def test_sleep_tease_stealth_and_caught_branches(monkeypatch):
    world = World()
    world.time_manager.day = 1
    world.time_manager.hour = 23
    world.time_manager.minute = 30
    z23 = world.npc_manager.shipgirls['Z23']
    home = world.npc_manager.shipgirls_db['Z23']['location']
    world.npc_manager.update_positions(0, world.map_manager, world.player)
    world.player.location = dict(home)
    z23.home_access_granted = True
    assert z23.is_sleeping()

    # 有清醒旁观者在场时不可趁睡恶作剧
    javelin = world.npc_manager.shipgirls['javelin']
    world.npc_manager.set_loc(javelin.id, home['region'], home['node'])
    javelin.cflag['sleeping'] = False
    assert 'sleep_tease' not in [c['key'] for c in world.command_manager.get_act_com(z23.id)]

    # 移走旁观者后可用
    world.npc_manager.set_loc(javelin.id, 'home', 'living_room')
    assert 'sleep_tease' in [c['key'] for c in world.command_manager.get_act_com(z23.id)]

    # 分支 1：未惊醒（潜行成功）
    monkeypatch.setattr(sleep_tease_mod, 'random', lambda: 0.99)
    res_stealth = world.command_manager.do_cmd('sleep_tease', z23.id)
    assert res_stealth
    assert z23.is_sleeping()
    assert z23.awake_until is None

    # 分支 2：惊醒且关系陌生 -> 唤醒并生气
    z23.set_talent('relationship', '0')
    monkeypatch.setattr(sleep_tease_mod, 'random', lambda: 0.0)
    res_caught = world.command_manager.do_cmd('sleep_tease', z23.id)
    assert res_caught
    assert not z23.is_sleeping()
    assert z23.awake_until is not None
    assert z23.get_mood() == MOOD_BAD


def test_sleep_tease_available_during_nap():
    world = World()
    z23 = _place_with_z23(world, hour=13, minute=0)
    # 清空其他同室角色确保无旁观者
    for sg in world.npc_manager.get_all_npcs():
        if sg.id != z23.id and sg.location == world.player.location:
            world.npc_manager.set_loc(sg.id, 'park', 'lawn')
    world.activity_manager.activities[z23.id] = Nap('nap', world.time_manager.get_total_minutes())
    assert 'sleep_tease' in [c['key'] for c in world.command_manager.get_act_com(z23.id)]
