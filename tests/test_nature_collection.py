"""自然图鉴数据与发现回归测试。"""

import copy
import random
from types import SimpleNamespace

import game_engine.activities.nature as nature_module
from game_engine.models.nature import (
    NATURE,
    NATURE_SPOTS,
    available_species,
    roll_sightings,
)


def _in_interval(hours, hour):
    start, end = hours
    if start == end:
        return False
    return start <= hour < end if start < end else hour >= start or hour < end


def _patch_seed(monkeypatch):
    monkeypatch.setattr(
        nature_module,
        "random",
        SimpleNamespace(Random=random.Random, getrandbits=lambda bits: 42),
    )


def _set_player(world, npc, region, node, hour, minute=0):
    world.npc_manager.set_loc(npc.id, region, node)
    world.player.location = dict(npc.location)
    world.time_manager.hour = hour
    world.time_manager.minute = minute
    world.player.set_energy(500)


def test_nature_data():
    """校验全部物种的地点、类别及跨午夜时段。"""
    assert len(NATURE) == 12
    categories = {}
    for species_id, info in NATURE.items():
        assert isinstance(species_id, str) and species_id
        assert info.get("name")
        category = info.get("category")
        assert category
        categories[category] = categories.get(category, 0) + 1
        spots = info.get("spots")
        assert isinstance(spots, list) and spots
        assert all(spot in NATURE_SPOTS for spot in spots)
        hours = info.get("hours")
        assert isinstance(hours, list) and len(hours) == 2
        assert all(isinstance(h, int) and 0 <= h <= 23 for h in hours)
        assert hours[0] != hours[1]
        assert isinstance(info.get("weight"), int) and info["weight"] > 0
    assert set(categories) == {"鸟类", "昆虫", "花卉"}
    assert all(count == 4 for count in categories.values())
    for spot in NATURE_SPOTS:
        assert available_species(spot, 12), spot
    # 夜晚与跨午夜
    assert "firefly" in available_species("lakefront", 23)
    assert "evening_primrose" in available_species("garden", 23)
    assert "firefly" in available_species("lawn", 0)
    assert "evening_primrose" in available_species("lawn", 0)
    assert available_species("beach", 23) == []
    # 逐时逐地点核对左闭右开
    for species_id, info in NATURE.items():
        for spot in NATURE_SPOTS:
            for hour in range(24):
                assert (species_id in available_species(spot, hour)) == (
                    spot in info["spots"] and _in_interval(info["hours"], hour)
                ), (species_id, spot, hour)
    assert available_species("unknown", 12) == []
    assert roll_sightings("unknown", 0, 10, 1) == []


def test_roll_coverage_uniqueness_and_prefix():
    seen = set()
    for species_id, info in NATURE.items():
        spot = info["spots"][0]
        hour = info["hours"][0]
        for seed in range(500):
            result = roll_sightings(spot, hour * 60 - 1, 1, seed)
            if any(sid == species_id for _, sid in result):
                seen.add(species_id)
                break
        assert species_id in seen
    assert seen == set(NATURE)
    for seed in range(50):
        for spot in NATURE_SPOTS:
            result = roll_sightings(spot, seed * 37, 15, seed)
            ids = [sid for _, sid in result]
            assert len(ids) == len(set(ids))
            for offset, sid in result:
                assert 1 <= offset <= 15
                hour = ((seed * 37 + offset) // 60) % 24
                assert sid in available_species(spot, hour)
            for cut in range(16):
                assert roll_sightings(spot, seed * 37, cut, seed) == [
                    item for item in result if item[0] <= cut
                ]


def test_player_solo_nature(world, monkeypatch):
    npc = world.npc_manager.shipgirls["Z23"]
    _set_player(world, npc, "park", "garden", 12)
    state = world.collection.get_state()["nature"]
    assert all(item["count"] == 0 for item in state)
    assert all(item["name"] == "???" for item in state)
    assert all(item["category"] and item["hint"] for item in state)
    expected = roll_sightings("garden", 720, 15, 42)
    _patch_seed(monkeypatch)
    world.command_manager.do_cmd("nature_watch")
    state = world.collection.get_state()["nature"]
    by_id = {item["id"]: item for item in state}
    assert expected
    for offset, sid in expected:
        item = by_id[sid]
        assert item["count"] == 1
        assert item["first_minute"] == 720 + offset
        assert item["first_spot"] == "garden"
    assert all(
        item["count"] == 0 for item in state if item["id"] not in {sid for _, sid in expected}
    )
    before = {item["id"]: item for item in state}
    second_expected = roll_sightings("garden", 735, 15, 42)
    _set_player(world, npc, "park", "garden", 12, 15)
    _patch_seed(monkeypatch)
    world.command_manager.do_cmd("nature_watch")
    after = {item["id"]: item for item in world.collection.get_state()["nature"]}
    for sid, item in before.items():
        if item["count"]:
            assert after[sid]["first_minute"] == item["first_minute"]
            assert after[sid]["first_spot"] == item["first_spot"]
    for _, sid in second_expected:
        assert after[sid]["count"] == before[sid]["count"] + 1
    # 不可观察时返回空字符串
    _set_player(world, npc, "seaside", "beach", 0)
    assert not world.command_manager.do_cmd("nature_watch")


def test_npc_nature_and_together(world, monkeypatch):
    npc = world.npc_manager.shipgirls["Z23"]
    npc.schedule["works"] = []
    npc.schedule["activities"] = []
    world.player.set_energy(500)
    world.npc_manager.set_loc(npc.id, "park", "garden")
    world.player.location = dict(npc.location)
    world.time_manager.hour = 12
    world.time_manager.minute = 0
    world.activity_manager.will_activities[npc.id] = "nature_watch"
    world.activity_manager.activate_activity(npc.id)
    activity = world.activity_manager.activities[npc.id]
    assert activity.total_duration == 15
    world.advance_time_with_events(7)
    assert all(item["count"] == 0 for item in world.collection.get_state()["nature"])
    activity = world.activity_manager.activities[npc.id]
    first_ids = {sid for _, sid in activity.sightings_between(npc, 0, 7)}
    eighth = activity.sightings_between(npc, 7, 8)
    assert first_ids.isdisjoint({sid for _, sid in eighth})
    snapshot = copy.deepcopy(world.save_manager.serialize_world())
    assert world.save_manager.deserialize_world(snapshot) is None
    npc = world.npc_manager.shipgirls["Z23"]
    activity = world.activity_manager.activities[npc.id]
    assert activity.sightings_between(npc, 7, 8) == eighth
    join_start = world.time_manager.get_total_minutes()
    _patch_seed(monkeypatch)
    world.command_manager.do_cmd("nature_watch_together", npc.id)
    expected = roll_sightings("garden", join_start, 8, 42)
    state = world.collection.get_state()["nature"]
    by_id = {item["id"]: item for item in state}
    assert {sid for _, sid in expected} == {item["id"] for item in state if item["count"]}
    for offset, sid in expected:
        assert by_id[sid]["count"] == 1
        assert by_id[sid]["first_minute"] == join_start + offset
        assert by_id[sid]["first_spot"] == "garden"


def test_collection_load_compat(world):
    assert world.collection.record_nature("egret", 720, "lakefront") is True
    snapshot = copy.deepcopy(world.save_manager.serialize_world())
    assert snapshot["data"]["collection"]["nature"]["egret"]["count"] == 1
    corrupted = copy.deepcopy(snapshot)
    corrupted["data"]["collection"]["nature"] = {
        "egret": {"count": 1, "first_minute": 720, "first_spot": "lakefront"},
        "sparrow": {"count": -1, "first_minute": 720, "first_spot": "garden"},
        "gull": {"count": True, "first_minute": 720, "first_spot": "beach"},
        "swallow": {"count": 1, "first_minute": 720, "first_spot": "unknown"},
        "unknown_species": {"count": 1, "first_minute": 720, "first_spot": "garden"},
    }
    assert world.save_manager.deserialize_world(corrupted) is None
    nature = world.get_collections()["nature"]
    by_id = {item["id"]: item for item in nature}
    assert by_id["egret"]["count"] == 1
    assert all(item["count"] == 0 for item in nature if item["id"] != "egret")
    old = copy.deepcopy(snapshot)
    del old["data"]["collection"]["nature"]
    assert world.save_manager.deserialize_world(old) is None
    assert all(item["count"] == 0 for item in world.get_collections()["nature"])
