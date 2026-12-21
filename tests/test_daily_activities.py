"""日常活动、固定日程和活动存档恢复的回归测试。"""

import json

import pytest

import game_engine.managers.activity_manager as activity_mod
from game_engine.activities.daily import Read
from game_engine.commands.interact.talk import talk
from game_engine.models.activity_route import plan_activity_route
from game_engine.models.schedule import current_schedule


class TestDailyActivities:
    @pytest.fixture(autouse=True)
    def _setup(self, world):
        self.world = world
        self.nm = world.npc_manager
        self.am = world.activity_manager
        self.z23 = self.nm.shipgirls["Z23"]
        # 隔离单个角色的调度，避免其他角色的随机活动影响断言。
        self.nm.shipgirls = {"Z23": self.z23}
        self.nm.secretary_ship = None
        self.z23.schedule["works"] = []
        # 饭点有食欲，非饭点尚未达到180的用餐阈值。
        self.z23.hungry = 100
        self.world.time_manager.hour = 12
        self.world.time_manager.minute = 0

    def advance(self, minutes):
        self.world.time_manager.advance_time(minutes)
        return self.nm.update_positions(minutes, self.world.map_manager, self.world.player)

    def test_queue_cross_region_move_then_eat_cycle(self):
        """跨区前往窗口，排队后再前往合适的用餐区，同餐次只完成一次。"""
        self.nm.set_loc("Z23", "eagle_union_dorm", "corridor")
        self.z23.set_stamina(500)
        self.z23.set_energy(500)
        self.am.add_activity("Z23", "queue_for_food")
        self.advance(2)
        assert self.z23.location == {"region": "eagle_union_dorm", "node": "corridor"}
        assert self.z23.move_steps[0]["time"] == 4
        self.advance(1)
        assert self.z23.move_steps[0]["time"] == 3
        # 三层窗口均可作为目标，最远的三楼窗口还需经过两个楼梯间。
        self.advance(7)
        assert self.z23.location["region"] == "canteen"
        assert self.z23.location["node"] in {"food_window", "food_window_2", "food_window_3"}
        meal_floor = self.world.map_manager.maps['canteen'][self.z23.location['node']]['floor']
        assert self.am.activities["Z23"].id == "queue_for_food"
        assert self.am.activities["Z23"].duration == 5

        self.advance(5)
        assert self.am.activities["Z23"].id == "free"
        assert self.am.will_activities["Z23"] == "eat"
        # 前往其他楼层可能需要多走几分钟。
        self.advance(5)
        assert self.z23.location["region"] == "canteen"
        assert self.z23.location["node"] in {"hall", "east_dining", "west_dining", "terrace"}
        assert self.world.map_manager.maps['canteen'][self.z23.location['node']]['floor'] == meal_floor
        assert self.am.activities["Z23"].id == "eat"
        # 吃饭时长在区间内随机，断言范围并按实际时长推进。
        duration = self.am.activities["Z23"].duration
        assert 20 <= duration <= 40
        # 餐次按开饭时间记录，随机用餐时长可能恰好跨过饭点结束。
        meal_slot = self.am.meal_slot(self.am.activities["Z23"].start_time)

        self.advance(duration)
        assert self.am.activities["Z23"].id == "free"
        assert self.am.meal_history["Z23"] == meal_slot
        # 吃饭结算后饥饿清零。
        assert self.z23.hungry == 0
        assert self.z23.get_stamina() == 500 + self.z23.get_max_stamina() // 10
        assert self.z23.get_energy() == 500 + self.z23.get_max_energy() // 5

    def test_expired_meal_intent_cancels_route(self):
        self.nm.set_loc("Z23", "eagle_union_dorm", "corridor")
        self.am.add_activity("Z23", "queue_for_food")
        self.advance(2)
        assert self.z23.move_steps
        self.world.time_manager.hour = 13
        self.advance(0)
        assert self.am.will_activities["Z23"] == "free"
        assert self.z23.move_steps == []

    def test_seaside_restaurant_reuses_queue_and_meal(self):
        """在海滨的舰娘可就近排队并用餐，沿用原有活动效果。"""
        self.nm.set_loc(self.z23.id, 'seaside', 'promenade')
        self.z23.set_stamina(500)
        self.z23.set_energy(500)
        self.am.add_activity(self.z23.id, 'queue_for_food')
        self.advance(2)
        assert self.z23.location == {'region': 'seaside', 'node': 'restaurant'}
        assert self.am.activities[self.z23.id].id == 'queue_for_food'
        self.advance(5)
        assert self.am.will_activities[self.z23.id] == 'eat'
        self.advance(1)
        assert self.am.activities[self.z23.id].id == 'eat'
        self.advance(self.am.activities[self.z23.id].duration)
        assert self.z23.hungry == 0
        assert self.z23.get_stamina() == 500 + self.z23.get_max_stamina() // 10

    @pytest.mark.parametrize('already_home', [True, False])
    def test_home_meal_direct_and_restored(self, already_home, monkeypatch):
        """住所用餐不排队，路径目标始终是本人的家，且中途存档可恢复。"""
        monkeypatch.setattr(type(self.nm), 'shipgirls', self.nm.shipgirls)
        home = self.nm.shipgirls_db[self.z23.id]['location']
        self.nm.set_loc(self.z23.id, home['region'], home['node'] if already_home else 'corridor')
        self.z23.set_stamina(500)
        self.z23.set_energy(500)
        self.am.add_activity(self.z23.id, 'home_eat')
        self.advance(5)
        assert self.z23.location == home
        assert self.am.activities[self.z23.id].id == 'home_eat'
        payload = json.loads(json.dumps(self.world.save_manager.serialize_world()))
        assert self.world.save_manager.deserialize_world(payload) is None
        npc = self.nm.shipgirls[self.z23.id]
        meal = self.am.activities[npc.id]
        assert meal.id == 'home_eat'
        self.world.player.location = dict(home)
        assert 'eat_together' in {cmd['key'] for cmd in self.world.command_manager.get_act_com(npc.id)}
        self.advance(meal.duration)
        assert self.am.activities[npc.id].id == 'free'
        assert self.am.meal_history[npc.id] == self.am.meal_slot()
        assert npc.hungry == 0

    def test_meal_history_prevents_repeat_and_next_meal_available(self, monkeypatch):
        self.am.meal_history["Z23"] = self.am.meal_slot()
        captured = {}

        def choose(population, weights):
            captured.update(zip(population, weights))
            return ["free"]

        monkeypatch.setattr(activity_mod, "choices", choose)
        self.am.roll_activity("Z23")
        assert captured["queue_for_food"] == 0
        assert captured["eat"] == 0
        self.world.time_manager.hour = 17
        self.am.roll_activity("Z23")
        assert captured["queue_for_food"] > 0
        assert captured['queue_for_food'] == pytest.approx(2 * captured['home_eat'])
        assert captured['queue_for_food'] + captured['home_eat'] == pytest.approx(self.am.meal_weight(self.z23))

    @pytest.mark.parametrize(
        ("activity_id", "node", "description", "duration"),
        [("read", "reading_room", "看书", 40)],
    )
    def test_library_activity_lifecycle(self, activity_id, node, description, duration):
        self.nm.set_loc("Z23", "office", "desk")
        self.world.player.location = {"region": "library", "node": node}
        self.am.add_activity("Z23", activity_id)
        self.advance(10)
        assert self.z23.location == self.world.player.location
        assert self.am.activities["Z23"].duration == duration
        state = self.world.get_state()
        npc = next(n for n in state["nearby_npcs"] if n["id"] == "Z23")
        assert description in npc["activity_desc"]
        self.advance(duration)
        assert self.am.activities["Z23"].id == "free"

    def test_talk_can_continue_during_reading(self):
        self.nm.set_loc("Z23", "library", "reading_room")
        self.world.player.location = dict(self.z23.location)
        self.am.add_activity("Z23", "read")
        self.advance(1)
        talk(self.world, "Z23")
        assert self.am.activities["Z23"].id == "read"
        assert self.am.activities["Z23"].duration < 40

    def test_fixed_schedule_supersedes_work_and_free_activity(self):
        self.nm.set_loc("Z23", "library", "reading_room")
        self.am.add_activity("Z23", "read")
        self.advance(1)
        self.z23.schedule["works"] = [{
            "desc": "工作", "location": {"region": "office", "node": "desk"},
            "time": {"start": [12, 0], "end": [14, 0]},
        }]
        self.z23.schedule["activities"] = [{
            "desc": "参加会议", "location": {"region": "canteen", "node": "private_room"},
            "time": {"start": [12, 0], "end": [13, 0]},
        }]
        self.advance(0)
        assert self.am.scheduled["Z23"].kind == "activity"
        assert self.am.activities["Z23"].id == "free"
        assert self.z23.location == {"region": "canteen", "node": "private_room"}
        assert "参加会议" in self.am.get_description(self.z23)

        self.world.time_manager.hour = 13
        self.advance(0)
        assert self.am.scheduled["Z23"].kind == "work"
        assert self.z23.is_working()
        self.world.time_manager.hour = 14
        self.advance(0)
        assert "Z23" not in self.am.scheduled
        assert not self.z23.is_working()

    def test_sleep_priority_over_other_schedules(self):
        home = self.nm.shipgirls_db["Z23"]["location"]
        self.z23.schedule["activities"] = [{
            "desc": "夜间活动", "location": {"region": "library", "node": "reading_room"},
            "time": {"start": [22, 0], "end": [2, 0]},
        }]
        self.z23.schedule["sleep"] = {"start": [23, 0], "end": [7, 0]}
        assert current_schedule(self.z23, home, 22, 0).kind == "activity"
        assert current_schedule(self.z23, home, 23, 0).kind == "sleep"
        assert current_schedule(self.z23, home, 1, 0).kind == "sleep"
        assert current_schedule(self.z23, home, 7, 0) is None

    def test_library_visit_cooldown(self, monkeypatch):
        self.nm.set_loc("Z23", "library", "reading_room")
        self.am.add_activity("Z23", "read")
        self.advance(1)
        self.advance(40)
        captured = {}

        def choose(population, weights):
            captured.update(zip(population, weights))
            return ["free"]

        monkeypatch.setattr(activity_mod, "choices", choose)
        self.am.roll_activity("Z23")
        assert captured["read"] == 0 and "study" not in captured
        self.world.time_manager.advance_time(self.am.LIBRARY_REVISIT_MINUTES)
        self.am.roll_activity("Z23")
        assert captured["read"] > 0 and "study" not in captured


@pytest.mark.parametrize('region,node', [
    ('canteen', 'hall'), ('park', 'pavilion'),
    ('royal_dorm', 'common_hall'), ('entertainment_center', 'tabletop'),
])
def test_canteen_chat_requires_companion(world, region, node):
    nm, am = world.npc_manager, world.activity_manager
    sg = nm.shipgirls["Z23"]
    nm.set_loc(sg.id, region, node)
    assert not am.can_chat(sg)
    nm.set_loc("laffey", region, node)
    assert am.can_chat(sg)
    am.add_activity(sg.id, "canteen_chat")
    am.activate_activity(sg.id)
    laffey = nm.shipgirls["laffey"]
    # 两人加入同一聊天组，共享同一个活动实例。
    assert am.activities[sg.id] is am.activities[laffey.id]
    assert am.get_description(sg) == f"{sg.name}正在和{laffey.name}聊天"
    nm.set_loc("laffey", "home", "living_room")
    am.tick_all(world.player, 1)
    # 拉菲离开后两人均回到空闲状态。
    assert am.activities[sg.id].id == "free"
    assert am.activities[laffey.id].id == "free"


def test_unreachable_activity_route_returns_none(world, monkeypatch):
    from config import map_config
    from game_engine.activities.daily import Read

    monkeypatch.setattr(map_config, "CAN_READ_LOC", {"library": ["missing"]})
    assert plan_activity_route(world.npc_manager.shipgirls["Z23"], Read, world.map_manager) is None


def test_canteen_dining_weights_count_present_and_incoming_characters(world, monkeypatch):
    from game_engine.activities.daily import Eat
    from game_engine.models import activity_route

    nm = world.npc_manager
    target = nm.shipgirls['Z23']
    nm.set_loc(target.id, 'canteen', 'food_window_2')
    nm.set_loc('laffey', 'canteen', 'east_dining')
    nm.set_loc('javelin', 'canteen', 'food_window_2')
    nm.shipgirls['javelin'].move_steps = world.map_manager.find_path(
        'canteen', 'food_window_2', 'canteen', 'east_dining',
    )
    world.player.location = {'region': 'canteen', 'node': 'east_dining'}
    assert nm._destination_load('canteen', 'east_dining') == 3
    assert nm._destination_load('canteen', 'west_dining') == 0
    # 让目标舰娘优先计算选址，其他角色之后才推进移动。
    monkeypatch.setattr(nm, 'shipgirls', {
        target.id: target, 'laffey': nm.shipgirls['laffey'], 'javelin': nm.shipgirls['javelin'],
    })
    captured = {}

    def choose(candidates, weights):
        for (_, _, path), weight in zip(candidates, weights):
            captured[path[-1]['node']] = weight
            assert path[-1]['region'] == 'canteen'
        return [max(zip(candidates, weights), key=lambda item: item[1])[0]]

    monkeypatch.setattr(activity_route, 'choices', choose)
    default_path = plan_activity_route(target, Eat, world.map_manager, destination_floor=('canteen', 2))
    assert default_path[-1]['node'] == 'east_dining'
    world.time_manager.hour = 12
    target.schedule['works'] = []
    target.hungry = 300
    world.activity_manager.add_activity(target.id, 'eat')
    nm.update_positions(1, world.map_manager, world.player)
    assert set(captured) == {'east_dining', 'west_dining'}
    assert captured['east_dining'] < captured['west_dining']
    assert target.move_steps[-1]['node'] == 'west_dining'


@pytest.mark.parametrize('window,floor,dining_nodes', [
    ('food_window', 1, {'hall'}),
    ('food_window_2', 2, {'east_dining', 'west_dining'}),
    ('food_window_3', 3, {'terrace'}),
])
def test_canteen_meal_stays_on_pickup_floor(world, monkeypatch, window, floor, dining_nodes):
    nm, am = world.npc_manager, world.activity_manager
    sg = nm.shipgirls['Z23']
    monkeypatch.setattr(nm, 'shipgirls', {sg.id: sg})
    world.time_manager.hour = 12
    sg.schedule['works'] = []
    sg.hungry = 300
    nm.set_loc(sg.id, 'canteen', window)
    am.add_activity(sg.id, 'eat')
    assert world.map_manager.maps['canteen'][window]['floor'] == floor
    nm.update_positions(1, world.map_manager, world.player)
    if sg.move_steps:
        assert all(world.map_manager.maps['canteen'][step['node']]['floor'] == floor
                   for step in sg.move_steps)
        nm.update_positions(1, world.map_manager, world.player)
    assert sg.location['node'] in dining_nodes
    assert am.activities[sg.id].id == 'eat'


def test_canteen_pickup_floor_survives_relocation_and_save(world, monkeypatch):
    nm, am = world.npc_manager, world.activity_manager
    npc_id = 'Z23'
    sg = nm.shipgirls[npc_id]
    world.time_manager.hour = 12
    sg.schedule['works'] = []
    sg.hungry = 300
    nm.set_loc(npc_id, 'canteen', 'food_window_2')
    am.add_activity(npc_id, 'queue_for_food')
    am.activate_activity(npc_id)
    am.tick_all(world.player, 5)
    assert am.will_activities[npc_id] == 'eat'
    assert am.pending_meal_floors[npc_id] == 2

    # 模拟固定日程或同行将已取餐但尚未用餐的舰娘移动至其他楼层。
    nm.set_loc(npc_id, 'canteen', 'hall')
    payload = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(payload) is None
    sg = nm.shipgirls[npc_id]
    sg.schedule['works'] = []
    monkeypatch.setattr(nm, 'shipgirls', {npc_id: sg})
    assert am.pending_meal_floors[npc_id] == 2
    nm.update_positions(0, world.map_manager, world.player)
    assert am.activities[npc_id].id == 'free'
    nm.update_positions(3, world.map_manager, world.player)
    assert sg.location['node'] in ('east_dining', 'west_dining')
    assert am.activities[npc_id].id == 'eat'
    assert npc_id not in am.pending_meal_floors


def test_canteen_queue_balances_windows_without_changing_selected_region(world, monkeypatch):
    from game_engine.activities.daily import QueueForFood
    from game_engine.models import activity_route

    nm = world.npc_manager
    sg = nm.shipgirls['Z23']
    nm.set_loc(sg.id, 'eagle_union_dorm', 'corridor')
    nm.set_loc('laffey', 'canteen', 'food_window')
    nm.set_loc('javelin', 'canteen', 'hall')
    nm.shipgirls['javelin'].move_steps = [
        {'region': 'canteen', 'node': 'food_window', 'time': 1},
    ]
    world.player.location = {'region': 'canteen', 'node': 'food_window'}
    seen = {}

    def choose(candidates, weights):
        for (_, _, path), weight in zip(candidates, weights):
            assert path[-1]['region'] == 'canteen'
            seen[path[-1]['node']] = weight
        return [max(zip(candidates, weights), key=lambda item: item[1])[0]]

    monkeypatch.setattr(activity_route, 'choices', choose)
    path = plan_activity_route(sg, QueueForFood, world.map_manager, destination_load=nm._destination_load)
    assert set(seen) == {'food_window', 'food_window_2', 'food_window_3'}
    assert seen['food_window'] < seen['food_window_2']
    assert path[-1]['node'] in ('food_window_2', 'food_window_3')

    # 正常 NPC 调度从宿舍出发也应执行相同的分流策略。
    monkeypatch.setattr(nm, 'shipgirls', {
        sg.id: sg, 'laffey': nm.shipgirls['laffey'], 'javelin': nm.shipgirls['javelin'],
    })
    world.time_manager.hour = 12
    sg.schedule['works'] = []
    sg.hungry = 300
    world.activity_manager.add_activity(sg.id, 'queue_for_food')
    seen.clear()
    nm.update_positions(1, world.map_manager, world.player)
    assert set(seen) == {'food_window', 'food_window_2', 'food_window_3'}
    assert sg.move_steps[-1]['node'] in ('food_window_2', 'food_window_3')

    # 海滨仍优先使用当地餐厅，只有一个窗口时无需抽取分流候选。
    seen.clear()
    nm.set_loc(sg.id, 'seaside', 'promenade')
    path = plan_activity_route(sg, QueueForFood, world.map_manager, destination_load=nm._destination_load)
    assert path[-1]['region'] == 'seaside' and path[-1]['node'] == 'restaurant'
    assert not seen


def test_activity_save_roundtrip_and_legacy_load(world):
    nm, am = world.npc_manager, world.activity_manager
    world.time_manager.hour = 12
    nm.set_loc("Z23", "eagle_union_dorm", "corridor")
    am.add_activity("Z23", "queue_for_food")
    nm.shipgirls["Z23"].move_steps = [
        {"region": "canteen", "node": "hall", "time": 3},
        {"region": "canteen", "node": "food_window", "time": 1},
    ]
    am.meal_history["Z23"] = 0

    nm.set_loc("laffey", "library", "reading_room")
    am.activities["laffey"] = Read("read", 700)
    am.activities["laffey"].duration = 17
    am.library_visits["laffey"] = 700

    payload = json.loads(json.dumps(world.save_manager.serialize_world()))
    am.ex_init()
    assert world.save_manager.deserialize_world(payload) is None
    assert am.will_activities["Z23"] == "queue_for_food"
    assert am.pending_meals["Z23"] == am.meal_slot()
    assert nm.shipgirls["Z23"].move_steps[0]["time"] == 3
    assert len(nm.shipgirls["Z23"].move_steps) == 2
    assert am.meal_history["Z23"] == 0
    assert am.activities["laffey"].id == "read"
    assert am.activities["laffey"].duration == 17
    assert am.library_visits["laffey"] == 700

    payload["data"].pop("activities")
    assert world.save_manager.deserialize_world(payload) is None
    assert am.will_activities["Z23"] == "free"
    assert nm.shipgirls["Z23"].move_steps == []
    assert am.activities["laffey"].id == "free"
    assert not am.meal_history and not am.pending_meals and not am.library_visits


def test_sleep_settlement_clears_previous_activities(world):
    nm, am = world.npc_manager, world.activity_manager
    nm.set_loc("Z23", "library", "reading_room")
    am.activities["Z23"] = Read("read", world.time_manager.get_total_minutes())
    am.add_activity("laffey", "read")
    world.time_manager.hour = 22
    world.settle_day(sleep=True)
    assert am.activities["Z23"].id == "free"
    assert am.will_activities["laffey"] == "free"
    assert nm.shipgirls["Z23"].location == nm.shipgirls_db["Z23"]["location"]
