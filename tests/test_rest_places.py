"""休息地点分级恢复测试。

使用真实 World 与游戏接口验证玩家小睡、舰娘小憩和普通放松。
"""

import json

import pytest

from game_engine.activities.daily import Nap
from game_engine.activities.relax import Relax
from game_engine.commands.daily import can_nap
from game_engine.models.rest import (
    classify_rest_location,
    npc_nap_tier,
    player_nap_tier,
)
from world import World


def _fresh_world() -> World:
    """创建全新世界。"""
    return World()


def _set_player_half(world: World) -> None:
    """把玩家体力与气力设为一半，避免恢复溢出影响差值断言。"""
    world.player.cflag.pop("dating", None)
    world.player.set_stamina(world.player.get_max_stamina() // 2)
    world.player.set_energy(world.player.get_max_energy() // 2)


@pytest.mark.parametrize(
    ("region", "node", "tier", "percent"),
    [
        ("home", "bedroom", "bed", 25),
        ("home", "living_room", "sofa", 20),
        ("public_bath", "rest_area", "sofa", 20),
        ("eagle_union_dorm", "lounge", "sofa", 20),
        ("sports_area", "rest_area", "bench", 15),
        ("canteen", "rest_area", "bench", 15),
    ],
)
def test_player_nap_by_location(region, node, tier, percent):
    """玩家在不同设施小睡时恢复比例和动作文案应与档位一致。"""
    world = _fresh_world()
    world.player.location = {"region": region, "node": node}
    _set_player_half(world)
    before_stamina = world.player.get_stamina()
    before_energy = world.player.get_energy()
    expected_stamina = world.player.get_max_stamina() * percent // 100
    expected_energy = world.player.get_max_energy() * percent // 100

    assert can_nap(world) is True
    result = world.command_manager.do_cmd('nap')
    assert world.time_manager.get_total_minutes() == 7 * 60 + 30
    assert not world.command_manager.do_cmd('nap')

    assert world.player.get_stamina() - before_stamina == expected_stamina
    assert world.player.get_energy() - before_energy == expected_energy
    if tier == "bed":
        assert any("床上躺下" in line for line in result)
    elif tier == "sofa":
        assert any("沙发上躺下" in line for line in result)
    else:
        assert any("长椅上坐下" in line for line in result)


def test_player_nap_full_still_shows_raw_recovery():
    """体力与气力已满时，小睡仍应显示原始恢复量。"""
    world = _fresh_world()
    world.player.location = {"region": "home", "node": "living_room"}
    world.player.cflag.pop("dating", None)
    world.player.set_stamina(world.player.get_max_stamina())
    world.player.set_energy(world.player.get_max_energy())
    expected_stamina = world.player.get_max_stamina() * 20 // 100
    expected_energy = world.player.get_max_energy() * 20 // 100

    result = world.command_manager.do_cmd('nap')

    assert world.player.get_stamina() == world.player.get_max_stamina()
    assert world.player.get_energy() == world.player.get_max_energy()
    assert any(f"+{expected_stamina}" in line for line in result)
    assert any(f"+{expected_energy}" in line for line in result)


def test_player_nap_wrong_location():
    """不在 NAP_LOC 中的位置不应判定为可小睡。"""
    world = _fresh_world()
    world.player.location = {"region": "home", "node": "kitchen"}
    assert can_nap(world) is False
    assert not world.command_manager.do_cmd('nap')
    assert classify_rest_location("home", "kitchen") is None


@pytest.mark.parametrize(
    ("region", "node", "tier", "stamina_percent", "energy_percent"),
    [
        ("eagle_union_dorm", "laffey_room", "bed", 10, 15),
        ("eagle_union_dorm", "lounge", "sofa", 8, 12),
        ("public_bath", "rest_area", "sofa", 8, 12),
        ("sports_area", "rest_area", "bench", 6, 9),
        ("canteen", "rest_area", "bench", 6, 9),
    ],
)
def test_npc_nap_totals_by_location(region, node, tier, stamina_percent, energy_percent):
    """舰娘小憩整轮恢复应按实际位置档位计算。"""
    world = _fresh_world()
    sg = next(iter(world.npc_manager.get_all_npcs()))
    sg.location = {"region": region, "node": node}
    activity = Nap("nap", 0)

    assert npc_nap_tier(region, node) == tier
    assert activity.resource_totals(sg) == (
        sg.get_max_stamina() * stamina_percent // 100,
        sg.get_max_energy() * energy_percent // 100,
    )


@pytest.mark.parametrize('region,node,rates', [
    ('ironblood_dorm', 'z23_room', (10, 15)),
    ('public_bath', 'rest_area', (8, 12)),
    ('canteen', 'rest_area', (6, 9)),
])
def test_npc_nap_segmented_tick_after_reload(world, region, node, rates):
    """实际读档以后保留原地点与进度，累计差值等于整轮目标。"""
    world.time_manager.hour = 10
    world.npc_manager.set_loc('Z23', region, node)
    sg = world.npc_manager.shipgirls['Z23']
    sg.set_stamina(200)
    sg.set_energy(200)
    am = world.activity_manager
    am.add_activity(sg.id, 'nap')
    am.activate_activity(sg.id)
    total = am.activities[sg.id].duration
    world.advance_time_with_events(7)
    saved = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(saved) is None
    sg = world.npc_manager.shipgirls['Z23']
    assert am.activities[sg.id].duration == total - 7
    world.advance_time_with_events(total - 7)
    assert sg.get_stamina() == 200 + sg.get_max_stamina() * rates[0] // 100
    assert sg.get_energy() == 200 + sg.get_max_energy() * rates[1] // 100
    assert am.activities[sg.id].id == 'free'


def test_relax_segmented_by_location():
    """普通放松分段累计应等于整轮目标，沙发地点额外 20% 乘区。"""
    world = _fresh_world()
    sg = next(iter(world.npc_manager.get_all_npcs()))
    for region, node, is_sofa in [
        ("home", "living_room", True),
        ("sports_area", "rest_area", False),
        ("home", "kitchen", False),
    ]:
        sg.location = {"region": region, "node": node}
        sg.set_stamina(0)
        sg.set_energy(0)
        activity = Relax("relax", 0)
        activity.duration = 30
        activity.total_duration = 30
        if is_sofa:
            expected_stamina = sg.get_max_stamina() * 36 * 30 // 10000
            expected_energy = sg.get_max_energy() * 60 * 30 // 10000
        else:
            expected_stamina = sg.get_max_stamina() * 3 * 30 // 1000
            expected_energy = sg.get_max_energy() * 5 * 30 // 1000
        activity.tick(sg, 10)
        activity.tick(sg, 20)
        assert sg.get_stamina() == expected_stamina
        assert sg.get_energy() == expected_energy


def test_rest_tier_helpers():
    """集中定义的档位辅助函数应与规格一致。"""
    assert player_nap_tier("home", "bedroom") == "bed"
    assert player_nap_tier("home", "living_room") == "sofa"
    assert player_nap_tier("canteen", "rest_area") == "bench"
    assert npc_nap_tier("home", "kitchen") == "bed"
