"""活动选址使用距离表，保留原有门禁、同区优先与等距配置顺序。"""
from config import map_config
from game_engine.activities.daily import Read
from game_engine.activities.relax import Relax
from game_engine.models.activity_route import plan_activity_route


def test_nearest_rest_avoids_reconstructing_every_other_route(world, monkeypatch):
    maps = world.map_manager
    npc = world.npc_manager.shipgirls['Z23']
    world.npc_manager.set_loc(npc.id, 'library', 'stacks')
    called = []
    original = maps.find_path

    def route(*args):
        called.append(args)
        return original(*args)

    monkeypatch.setattr(maps, 'find_path', route)
    path = plan_activity_route(npc, Relax, maps)
    assert path == [{'region': 'library', 'node': 'reading_room', 'time': 1}]
    assert called == [('library', 'stacks', 'library', 'reading_room')]


def test_locked_destination_or_intermediate_node_can_change_best_path(world, monkeypatch):
    maps = world.map_manager
    npc = world.npc_manager.shipgirls['Z23']
    world.npc_manager.set_loc(npc.id, 'canteen', 'hall')
    monkeypatch.setattr(map_config, 'CAN_READ_LOC', {
        'canteen': ['east_dining', 'food_window', 'west_dining'],
        'library': ['reading_room'],
    })
    locked = set()
    def can_enter(r, n):
        return (r, n) not in locked

    assert plan_activity_route(npc, Read, maps, can_enter)[-1]['node'] == 'food_window'
    locked.add(('canteen', 'food_window'))
    assert plan_activity_route(npc, Read, maps, can_enter)[-1]['node'] == 'east_dining'
    locked.add(('canteen', 'second_floor'))
    assert plan_activity_route(npc, Read, maps, can_enter)[-1]['node'] == 'reading_room'
    locked.add(('library', 'reading_room'))
    assert plan_activity_route(npc, Read, maps, can_enter) is None
