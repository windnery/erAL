"""工作餐黑盒测试：使用实际 world 推进，不读取存档文件。"""
import json

import game_engine.activities.daily as daily_mod


def _clock(world, hour: int, minute: int) -> None:
    """将世界时钟设置为第一天指定时刻。"""
    world.time_manager.day = 1
    world.time_manager.hour = hour
    world.time_manager.minute = minute


def _reset(world, npc_id: str, hungry: int = 240) -> None:
    """把舰娘设为指定饥饿度，体力和气力均为 500。"""
    sg = world.npc_manager.shipgirls[npc_id]
    sg.hungry = hungry
    sg.set_stamina(500)
    sg.set_energy(500)


def _assert_meal(world, npc_id: str) -> None:
    """确认仍在岗、普通活动为 free 且描述含工作餐且不露饥饿值。"""
    sg = world.npc_manager.shipgirls[npc_id]
    assert sg.is_working()
    assert sg.location == {"region": "shop_street", "node": "shop"}
    assert world.activity_manager.activities[npc_id].id == "free"
    desc = world.activity_manager.get_description(sg)
    assert "工作餐" in desc and "240" not in desc and "饥饿" not in desc


def _assert_cannot_join(world, npc_id: str) -> None:
    """通过 get_act_com 确认玩家不能加入普通进食。"""
    commands = {row['key'] for row in world.command_manager.get_act_com(npc_id)}
    assert f'{npc_id}_shop' in commands
    assert 'eat_together' not in commands
    assert not world.command_manager.do_cmd('eat_together', npc_id)
    if npc_id == 'shiranui':
        assert 'rice' in world.item_manager.get_shop_items()


def _patch_mood(monkeypatch) -> dict[str, int]:
    """拦截心情结算并按舰娘 ID 计数。"""
    counts: dict[str, int] = {}
    original = daily_mod.apply_activity_completion_mood
    def counting(sg):
        counts[sg.id] = counts.get(sg.id, 0) + 1
        return original(sg)
    monkeypatch.setattr(daily_mod, "apply_activity_completion_mood", counting)
    return counts


def test_work_meals_after_save_roundtrip(world, monkeypatch):
    """11:00 开餐，推进 7 分钟后 JSON 往返，再推进 23 分钟吃完。"""
    _clock(world, 11, 0)
    world.player.location = {"region": "shop_street", "node": "shop"}
    for npc_id in ("akashi", "shiranui"):
        _reset(world, npc_id)
    money = world.player.get_money()
    counts = _patch_mood(monkeypatch)
    world.advance_time_with_events(0)
    assert (world.time_manager.hour, world.time_manager.minute) == (11, 0)
    assert world.player.get_money() == money
    for npc_id in ("akashi", "shiranui"):
        _assert_meal(world, npc_id)
        _assert_cannot_join(world, npc_id)
    world.advance_time_with_events(7)
    assert (world.time_manager.hour, world.time_manager.minute) == (11, 7)
    for npc_id in ("akashi", "shiranui"):
        _assert_meal(world, npc_id)
        _assert_cannot_join(world, npc_id)
    data = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(data) is None
    for npc_id in ("akashi", "shiranui"):
        _assert_meal(world, npc_id)
    world.advance_time_with_events(23)
    assert (world.time_manager.hour, world.time_manager.minute) == (11, 30)
    for npc_id, expected in {"akashi": (660, 890), "shiranui": (650, 840)}.items():
        sg = world.npc_manager.shipgirls[npc_id]
        assert (sg.get_stamina(), sg.get_energy()) == expected
        assert sg.hungry == 0 and sg.is_working()
        assert world.activity_manager.activities[npc_id].id == "free"
        assert "工作餐" not in world.activity_manager.get_description(sg)
        assert world.activity_manager.meal_history.get(npc_id) == 1
        assert counts.get(npc_id, 0) == 1
    assert world.player.get_money() == money


def test_crossing_and_no_repeat(world, monkeypatch):
    """跨越 11:00 开餐；吃过后不重复，饥饿未达标不开餐。"""
    _clock(world, 10, 55)
    world.player.location = {"region": "shop_street", "node": "shop"}
    _reset(world, "akashi")
    counts = _patch_mood(monkeypatch)
    world.advance_time_with_events(10)
    assert (world.time_manager.hour, world.time_manager.minute) == (11, 5)
    _assert_meal(world, "akashi")
    world.advance_time_with_events(25)
    assert (world.time_manager.hour, world.time_manager.minute) == (11, 30)
    assert counts.get("akashi", 0) == 1
    _reset(world, "akashi", hungry=300)
    world.advance_time_with_events(1)
    assert "工作餐" not in world.activity_manager.get_description(world.npc_manager.shipgirls["akashi"])


def test_on_duty_starts_at_actual_threshold(world):
    _clock(world, 11, 0)
    _reset(world, "shiranui", hungry=30)
    world.advance_time_with_events(29)
    sg = world.npc_manager.shipgirls["shiranui"]
    assert "工作餐" not in world.activity_manager.get_description(sg)
    world.advance_time_with_events(8)
    _assert_meal(world, sg.id)
    assert "23分钟" in world.activity_manager.get_description(sg)
    assert sg.get_stamina() == 500 + sg.get_max_stamina() // 10 * 7 // 30
    world.advance_time_with_events(33)
    assert sg.hungry == 10


def test_off_work_at_1930(world):
    """19:30 后不再在岗。"""
    _clock(world, 19, 29)
    world.player.location = {"region": "shop_street", "node": "shop"}
    for npc_id in ("akashi", "shiranui"):
        world.npc_manager.shipgirls[npc_id].hungry = 0
    world.advance_time_with_events(0)
    for npc_id in ("akashi", "shiranui"):
        assert world.npc_manager.shipgirls[npc_id].is_working()
    world.advance_time_with_events(1)
    assert (world.time_manager.hour, world.time_manager.minute) == (19, 30)
    for npc_id in ("akashi", "shiranui"):
        assert not world.npc_manager.shipgirls[npc_id].is_working()
