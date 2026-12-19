# -*- coding: utf-8 -*-
"""活动效果与食堂闲聊群组测试：覆盖共享实例、存档往返和数值结算。"""
import json
import pytest

import game_engine.managers.activity_manager as activity_mod
from game_engine.activities.daily import CanteenChat, Eat, Nap, Snack, Exercise, Read, Study


def _set_all_loc(world, ids):
    """把指定舰娘放到食堂大厅，并同步玩家位置。"""
    world.time_manager.hour = 12
    world.time_manager.minute = 0
    for sg_id in ids:
        world.npc_manager.set_loc(sg_id, "canteen", "hall")
    world.player.location["region"] = "canteen"
    world.player.location["node"] = "hall"


def _mood_delta(sg, before):
    """返回心情实际变化量。"""
    return sg.get_mood() - before


# ---------------------------------------------------------------------------
# 测试1：二人成组、第三人加入、共享实例与结算
# ---------------------------------------------------------------------------

def test_chat_group_join_and_shared_instance(world, monkeypatch):
    nm = world.npc_manager
    am = world.activity_manager
    player = world.player
    # 初始只有 Z23 在食堂大厅，拉菲、标枪仍在各自宿舍。
    _set_all_loc(world, ["Z23"])

    z23 = nm.shipgirls["Z23"]
    laffey = nm.shipgirls["laffey"]
    javelin = nm.shipgirls["javelin"]
    # 所有参与者心情归零，便于后续精确断言变化量。
    for sg in (z23, laffey, javelin):
        sg.set_mood(0)

    # 单独一人：候选闲聊并激活，没有伙伴时不产生任何效果文案。
    am.add_activity("Z23", "canteen_chat")
    assert am.activate_activity("Z23") == []
    assert not isinstance(am.activities["Z23"], CanteenChat)

    # 把拉菲移到大厅并让她吃饭：忙碌角色不算聊天伙伴。
    nm.set_loc("laffey", "canteen", "hall")
    now = am.time_manager.get_total_minutes()
    laffey_eat = Eat("eat", now)
    laffey_eat.duration = 60
    am.activities["laffey"] = laffey_eat
    am.add_activity("Z23", "canteen_chat")
    assert am.activate_activity("Z23") == []
    assert am.activities["laffey"] is laffey_eat

    # 拉菲恢复空闲后，二人组建立并共享同一个 CanteenChat 实例。
    am.reset_activity("laffey")
    am.add_activity("Z23", "canteen_chat")
    messages = am.activate_activity("Z23")
    assert messages == ["Z23正在和拉菲聊天"]

    group = am.activities["Z23"]
    assert isinstance(group, CanteenChat)
    assert am.activities["laffey"] is group
    assert set(group.participants) == {"Z23", "laffey"}
    assert group.location == ("canteen", "hall")

    # 推进5分钟后剩余时长为10。
    am.tick_all(player, 5)
    assert group.duration == 10

    # 第三人标枪移到大厅并加入已有群组，文案与成员列表正确。
    nm.set_loc("javelin", "canteen", "hall")
    am.add_activity("javelin", "canteen_chat")
    messages = am.activate_activity("javelin")
    assert messages == ["标枪加入了Z23等人的聊天话题"]
    assert am.activities["javelin"] is group
    assert set(group.participants) == {"Z23", "laffey", "javelin"}
    # 新成员加入不重置剩余时长。
    assert group.duration == 10
    assert am.get_description(z23) == "Z23、拉菲、标枪正围在一起聊天"

    # 三人分别命中心情增加、不变和减少，验证各自独立判定一次。
    moods_before = {sg.id: sg.get_mood() for sg in (z23, laffey, javelin)}
    rolls = iter([0.49, 0.5, 0.8])
    monkeypatch.setattr('game_engine.activities.daily.random.random', lambda: next(rolls))
    messages = am.tick_all(player, 10)
    assert any('结束了聊天' in message for message in messages)
    assert all('心情' not in message for message in messages)

    assert group.duration == 0
    for sg, delta in zip((z23, laffey, javelin), (1, 0, -1)):
        assert am.activities[sg.id].id == "free"
        # 共享群聊结束文案不含心情数值，但各成员独立结算心情变化。
        assert _mood_delta(sg, moods_before[sg.id]) == delta


# ---------------------------------------------------------------------------
# 测试2：成员离场、组解散与不合格角色排除
# ---------------------------------------------------------------------------

def test_chat_group_leave_and_exclusions(world):
    nm = world.npc_manager
    am = world.activity_manager
    player = world.player
    # 初始只有 Z23 和拉菲在食堂大厅，标枪仍在宿舍。
    _set_all_loc(world, ["Z23", "laffey"])


    z23 = nm.shipgirls["Z23"]
    laffey = nm.shipgirls["laffey"]
    javelin = nm.shipgirls["javelin"]
    for sg in (z23, laffey, javelin):
        sg.set_mood(0)

    # 建立二人组后，再把标枪移到大厅加入，凑成三人组。
    am.add_activity("Z23", "canteen_chat")
    assert am.activate_activity("Z23") == ["Z23正在和拉菲聊天"]
    nm.set_loc("javelin", "canteen", "hall")
    am.add_activity("javelin", "canteen_chat")
    assert am.activate_activity("javelin") == ["标枪加入了Z23等人的聊天话题"]
    group = am.activities["Z23"]
    assert set(group.participants) == {"Z23", "laffey", "javelin"}

    # 标枪离场：tick 时先剔除失效成员，剩余两人正常推进。

    nm.set_loc("javelin", "library", "reading_room")
    am.tick_all(player, 5)
    assert group.duration == 10
    assert set(group.participants) == {"Z23", "laffey"}

    # 拉菲离场后不足两人，组解散，全员回到自由活动且不结算心情。
    moods_before = {sg.id: sg.get_mood() for sg in (z23, laffey)}
    nm.set_loc("laffey", "home", "living_room")
    am.tick_all(player, 0)

    assert am.activities["Z23"].id == "free"
    assert am.activities["laffey"].id == "free"
    assert am.activities["javelin"].id == "free"
    for sg in (z23, laffey):
        assert _mood_delta(sg, moods_before[sg.id]) == 0

    # 排除规则：正在休息、工作中、在途移动的角色都不能成为伙伴。
    am.ex_init()
    _set_all_loc(world, ["Z23", "laffey", "javelin"])
    z23.cflag["resting"] = True
    laffey.cflag["working"] = True
    javelin.move_steps = [{"region": "canteen", "node": "food_window", "time": 1}]

    assert not am.can_chat(z23)
    assert not am.can_chat(laffey)
    assert not am.can_chat(javelin)
    javelin.move_steps = []
    javelin.cflag["unconscious"] = True
    assert not am.can_chat(javelin)
    z23.cflag["resting"] = False
    assert not am.can_chat(z23)


# ---------------------------------------------------------------------------
# 测试3：群组存档往返与旧记录兼容
# ---------------------------------------------------------------------------

def test_chat_group_save_roundtrip(world):
    nm = world.npc_manager
    am = world.activity_manager
    # 初始只有 Z23 和拉菲在食堂大厅，标枪仍在宿舍。
    _set_all_loc(world, ["Z23", "laffey"])

    z23 = nm.shipgirls["Z23"]
    laffey = nm.shipgirls["laffey"]
    javelin = nm.shipgirls["javelin"]
    for sg in (z23, laffey, javelin):
        sg.set_mood(0)

    # 建立二人组后，再把标枪移到大厅加入，凑成三人组。
    am.add_activity("Z23", "canteen_chat")
    assert am.activate_activity("Z23") == ["Z23正在和拉菲聊天"]
    nm.set_loc("javelin", "canteen", "hall")
    am.add_activity("javelin", "canteen_chat")
    assert am.activate_activity("javelin") == ["标枪加入了Z23等人的聊天话题"]
    javelin.hungry = 200

    # 群组扣5分钟，剩余时长应为10。
    am.tick_all(world.player, 5)
    group = am.activities["Z23"]
    assert group.duration == 10

    # JSON 往返后读档：共享实例、剩余时长、三名成员和饥饿度全部恢复。
    payload = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(payload) is None

    # 读档后角色实例可能重建，通过 shipgirls 重新获取。
    z23 = nm.shipgirls["Z23"]
    laffey = nm.shipgirls["laffey"]
    javelin = nm.shipgirls["javelin"]

    assert isinstance(am.activities["Z23"], CanteenChat)
    assert am.activities["laffey"] is am.activities["Z23"]
    assert am.activities["javelin"] is am.activities["Z23"]
    group = am.activities["Z23"]
    assert set(group.participants) == {"Z23", "laffey", "javelin"}
    assert group.duration == 10
    assert am.get_description(z23) == "Z23、拉菲、标枪正围在一起聊天"
    assert nm.shipgirls["javelin"].hungry == 200
    assert am.last_activities["javelin"] == "canteen_chat"

    # 删除共享字段模拟旧版单人闲聊记录：读档后全部回到自由活动。
    payload = json.loads(json.dumps(world.save_manager.serialize_world()))
    for entry in payload["data"]["activities"].values():
        entry.pop("chat_members", None)
        entry.pop("chat_location", None)
    assert world.save_manager.deserialize_world(payload) is None

    for sg_id in ("Z23", "laffey", "javelin"):
        assert am.activities[sg_id].id == "free"

    # 删除一名舰娘的饥饿字段：读取时按默认值0处理。
    nm.shipgirls["Z23"].hungry = 150
    payload = json.loads(json.dumps(world.save_manager.serialize_world()))
    del payload["data"]["shipgirls"]["Z23"]["hungry"]
    assert world.save_manager.deserialize_world(payload) is None
    assert nm.shipgirls["Z23"].hungry == 0


# ---------------------------------------------------------------------------
# 测试4：日常活动正常完成时的实际数值结算
# ---------------------------------------------------------------------------

def test_daily_activity_effects_on_complete(world):
    nm = world.npc_manager
    am = world.activity_manager
    _set_all_loc(world, ["Z23", "laffey", "javelin"])

    z23 = nm.shipgirls["Z23"]
    laffey = nm.shipgirls["laffey"]
    javelin = nm.shipgirls["javelin"]
    for sg in (z23, laffey, javelin):
        sg.set_mood(0)

    # 吃饭：饥饿清零、体力/气力按百分比恢复、心情+1。
    z23.hungry = 500
    z23.set_stamina(z23.get_max_stamina() // 2)
    z23.set_energy(z23.get_max_energy() // 4)
    mood_before = z23.get_mood()
    stamina_before = z23.get_stamina()
    energy_before = z23.get_energy()

    eat = Eat("eat", am.time_manager.get_total_minutes())
    first = eat.tick(z23, 5)
    assert '体力+' in first and '气力+' in first
    assert '饥饿' not in first and z23.hungry == 500
    assert z23.get_stamina() > stamina_before
    eat.tick(z23, eat.duration)
    message = eat.on_end(z23)
    assert "结束了吃饭" in message
    # 结束文案不展示心情与饥饿，但实际结算仍包含心情+1。
    assert '心情' not in message and '饥饿' not in message
    assert z23.hungry == 0
    assert z23.get_stamina() - stamina_before == z23.get_max_stamina() * 10 // 100
    assert z23.get_energy() - energy_before == z23.get_max_energy() * 20 // 100
    assert _mood_delta(z23, mood_before) == 1

    # 吃饭恢复量超过上限时按最大值截断，不出现溢出。
    z23.set_stamina(z23.get_max_stamina())
    z23.set_energy(z23.get_max_energy())
    full_meal = Eat("eat", am.time_manager.get_total_minutes())
    # 满值时 tick 仍显示体力/气力的目标恢复量，只是实际数值不溢出。
    msg = full_meal.tick(z23, full_meal.duration)
    assert f'体力+{z23.get_max_stamina() // 10}' in msg
    assert f'气力+{z23.get_max_energy() // 5}' in msg
    full_meal.on_end(z23)
    assert z23.get_stamina() == z23.get_max_stamina()
    assert z23.get_energy() == z23.get_max_energy()

    # 临近上限的分段恢复：显示目标恢复量，实际数值截断到最大值。
    z23.set_stamina(z23.get_max_stamina() - 5)
    z23.set_energy(z23.get_max_energy())
    near_meal = Eat("eat", am.time_manager.get_total_minutes())
    msg = near_meal.tick(z23, near_meal.duration // 2)
    assert f'体力+{z23.get_max_stamina() // 10 * (near_meal.total_duration // 2) // near_meal.total_duration}' in msg
    assert f'气力+{z23.get_max_energy() // 5 * (near_meal.total_duration // 2) // near_meal.total_duration}' in msg
    assert z23.get_stamina() == z23.get_max_stamina()
    assert z23.get_energy() == z23.get_max_energy()

    # 小憩：恢复体力与气力、心情+1。
    laffey.set_stamina(laffey.get_max_stamina() // 2)
    laffey.set_energy(laffey.get_max_energy() // 4)
    mood_before = laffey.get_mood()
    stamina_before = laffey.get_stamina()
    energy_before = laffey.get_energy()
    nap = Nap("nap", am.time_manager.get_total_minutes())
    nap.tick(laffey, nap.duration)
    nap.on_end(laffey)
    assert laffey.get_stamina() - stamina_before == laffey.get_max_stamina() * 10 // 100
    assert laffey.get_energy() - energy_before == laffey.get_max_energy() * 15 // 100
    assert _mood_delta(laffey, mood_before) == 1

    # 零食：饥饿-30（不低于0）、气力+8%、心情+1。
    javelin.hungry = 20
    javelin.set_energy(javelin.get_max_energy() // 4)
    mood_before = javelin.get_mood()
    energy_before = javelin.get_energy()
    snack = Snack("snack", am.time_manager.get_total_minutes())
    snack.tick(javelin, snack.duration)
    snack.on_end(javelin)
    assert javelin.hungry == 0  # 20-30 截断到0而不是负数
    assert javelin.get_energy() - energy_before == javelin.get_max_energy() * 8 // 100
    assert _mood_delta(javelin, mood_before) == 1

    # 锻炼：体力-120、饥饿+30、心情+1。先归零心情，避免之前正餐让心情达上限。
    z23.set_stamina(1000)
    z23.hungry = 100
    z23.set_mood(0)
    mood_before = z23.get_mood()
    exercise = Exercise("exercise", am.time_manager.get_total_minutes())
    exercise.tick(z23, exercise.duration)
    exercise.on_end(z23)
    assert z23.get_stamina() == 880
    assert z23.hungry == 130
    assert _mood_delta(z23, mood_before) == 1

    # 运动不能把体力加上去：低于保护下限100时不增加，且最多扣至100。
    z23.set_stamina(50)
    exercise = Exercise("exercise", am.time_manager.get_total_minutes())
    exercise.tick(z23, exercise.duration)
    exercise.on_end(z23)
    assert z23.get_stamina() == 50

    # 阅读：仅心情+1，其余数值不变。
    laffey.set_mood(0)
    stamina_before = laffey.get_stamina()
    energy_before = laffey.get_energy()
    hungry_before = laffey.hungry
    Read("read", am.time_manager.get_total_minutes()).on_end(laffey)
    assert laffey.get_mood() == 1
    assert laffey.get_stamina() == stamina_before
    assert laffey.get_energy() == energy_before
    assert laffey.hungry == hungry_before

    # 学习：消耗5%最大气力、工作经验+1。
    javelin.set_energy(javelin.get_max_energy())
    exp_before = javelin.get_exp("work_exp")
    energy_before = javelin.get_energy()
    study = Study("study", am.time_manager.get_total_minutes())
    study.tick(javelin, study.duration)
    study.on_end(javelin)
    assert javelin.get_energy() - energy_before == -(javelin.get_max_energy() * 5 // 100)
    assert javelin.get_exp("work_exp") - exp_before == 1

    # 活动不正常完成（被管理器重置）时不结算任何效果。
    z23.hungry = 400
    z23.set_stamina(z23.get_max_stamina() // 2)
    mood_before = z23.get_mood()
    am.activities["Z23"] = Eat("eat", am.time_manager.get_total_minutes())
    am.reset_activity("Z23")
    assert am.activities["Z23"].id == "free"
    assert z23.hungry == 400
    assert z23.get_stamina() == z23.get_max_stamina() // 2
    assert _mood_delta(z23, mood_before) == 0


# ---------------------------------------------------------------------------
# 测试5：餐次权重与饥饿自然增长
# ---------------------------------------------------------------------------

def test_meal_weight_and_hunger_growth(world):
    nm = world.npc_manager
    am = world.activity_manager
    z23 = nm.shipgirls["Z23"]

    # 饥饿度低于60时没有取餐动机。
    z23.hungry = 59
    assert am.meal_weight(z23) == 0.0

    # 设置真实游戏时间为凌晨3:30（TimeManager 没有 set_total_minutes 接口）。
    world.time_manager.hour = 3
    world.time_manager.minute = 30

    # 非饭点且饥饿100：不产生排队权重。
    z23.hungry = 100
    assert am.meal_slot() is None
    assert am.meal_weight(z23) == 0.0

    # 饥饿180以上：即使非饭点也返回正权重。
    z23.hungry = 180
    assert am.meal_weight(z23) > 0
    z23.hungry = 300
    assert am.meal_weight(z23) >= 4.0  # 基础1 + 重度饥饿加权3

    # 饥饿自然增长：逐分钟累加，上限1440。
    laffey = nm.shipgirls["laffey"]
    laffey.hungry = 0
    laffey.hunger_natural_change(50)
    assert laffey.hungry == 50
    laffey.hunger_natural_change(2000)
    assert laffey.hungry == 1440

    # 真实结算一天：标枪先睡觉，睡醒后饥饿度至少达到300。
    javelin = nm.shipgirls["javelin"]
    world.time_manager.hour = 22
    world.time_manager.minute = 0
    javelin.hungry = 0
    javelin.cflag["sleeping"] = True
    assert javelin.is_sleeping()
    # settle_day 内部处理睡眠期间的时间推进与起床饥饿规则。
    world.settle_day(sleep=True)
    assert javelin.hungry >= 300
    assert javelin.is_hungry()


def test_chat_joins_after_time_advance_and_schedule_interrupts(world, monkeypatch):
    """正常时间管线中先推进已有群组，再加入新成员，固定日程可以打断。"""
    nm, am = world.npc_manager, world.activity_manager
    ids = ("Z23", "laffey", "javelin")
    monkeypatch.setattr(nm, "shipgirls", {sg_id: nm.shipgirls[sg_id] for sg_id in ids})
    world.time_manager.hour = 12
    _set_all_loc(world, ["Z23", "laffey"])
    am.add_activity("Z23", "canteen_chat")
    am.add_activity("laffey", "canteen_chat")
    messages = nm.update_positions(0, world.map_manager, world.player)
    assert "Z23正在和拉菲聊天" in messages
    group = am.activities["Z23"]
    assert group.duration == 15

    nm.set_loc("javelin", "canteen", "hall")
    am.add_activity("javelin", "canteen_chat")
    world.time_manager.advance_time(5)
    messages = nm.update_positions(5, world.map_manager, world.player)
    assert "标枪加入了Z23等人的聊天话题" in messages
    assert am.activities["javelin"] is group
    assert group.duration == 10

    nm.shipgirls["Z23"].schedule["activities"] = [{
        "desc": "参加会议", "location": {"region": "office", "node": "desk"},
        "time": {"start": [12, 0], "end": [13, 0]},
    }]
    nm.update_positions(0, world.map_manager, world.player)
    assert am.activities["Z23"].id == "free"
    assert group.participants == ["laffey", "javelin"]
    assert am.get_description(nm.shipgirls["laffey"]) == "拉菲正在和标枪聊天"


def test_simultaneous_chat_candidates_start_one_group(world, monkeypatch):
    """同一轮有三名闲聊候选时，直接以三人群组开始。"""
    nm, am = world.npc_manager, world.activity_manager
    ids = ("Z23", "laffey", "javelin")
    monkeypatch.setattr(nm, "shipgirls", {sg_id: nm.shipgirls[sg_id] for sg_id in ids})
    _set_all_loc(world, ids)
    for sg_id in ids:
        am.add_activity(sg_id, "canteen_chat")
    messages = nm.update_positions(0, world.map_manager, world.player)
    assert messages == ["Z23、拉菲、标枪正围在一起聊天"]
    group = am.activities["Z23"]
    assert all(am.activities[sg_id] is group for sg_id in ids)
    assert group.duration == 15


def test_recent_activity_reduces_repeat_weight(world, monkeypatch):
    """最近执行的同一活动降低权重，基本的饥饿需求仍可正常抽取。"""
    am = world.activity_manager
    sg = world.npc_manager.shipgirls["Z23"]
    world.time_manager.hour = 12
    sg.hungry = 100
    captured = {}

    def choose(population, weights):
        captured.update(zip(population, weights))
        return ["free"]

    monkeypatch.setattr(activity_mod, "choices", choose)
    am.roll_activity(sg.id)
    original = captured.copy()
    am.add_activity(sg.id, "nap")
    am.activate_activity(sg.id)
    am.reset_activity(sg.id)
    am.roll_activity(sg.id)
    assert captured["nap"] == pytest.approx(original["nap"] * 0.2)
    assert captured["queue_for_food"] == original["queue_for_food"]
