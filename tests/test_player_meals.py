"""指挥官用餐资格、时间推进和存档的回归验证。"""

import json

from game_engine.utils.text_color import c_resource_delta
import pytest


def test_solo_meal_requires_hunger_and_location(world):
    player = world.player
    commands = world.command_manager
    keys = lambda: {cmd['key'] for cmd in commands.get_act_com()}
    player.location = {'region': 'home', 'node': 'kitchen'}
    player.hungry = 179
    assert not world.get_state()['player']['can_eat']
    assert 'eat' not in keys()
    assert commands.do_cmd('eat') == ''

    world.advance_time_with_events(1)
    assert world.get_state()['player']['can_eat'] is True
    assert 'hungry' not in world.get_state()['player']
    assert 'eat' in keys()
    for region, node, allowed in [
        ('home', 'living_room', True), ('home', 'bedroom', False),
        ('canteen', 'hall', True), ('canteen', 'terrace', True), ('office', 'desk', False),
        ('canteen', 'east_dining', True), ('canteen', 'west_dining', True),
        ('canteen', 'rest_area', False),
        ('seaside', 'restaurant', True), ('royal_dorm', 'common_kitchen', True),
    ]:
        player.location = {'region': region, 'node': node}
        assert ('eat' in keys()) is allowed

    player.location = {'region': 'home', 'node': 'kitchen'}
    player.set_stamina(player.get_max_stamina())
    player.set_energy(player.get_max_energy() - 10)
    start = world.time_manager.get_total_minutes()
    messages = commands.do_cmd('eat')
    assert any(c_resource_delta('体力', player.get_max_stamina() // 10) in msg
               and c_resource_delta('气力', player.get_max_energy() // 5) in msg for msg in messages)
    assert world.time_manager.get_total_minutes() - start == 30
    assert player.get_stamina() == player.get_max_stamina()
    assert player.get_energy() == player.get_max_energy()
    assert player.hungry == 0
    assert not world.get_state()['player']['can_eat']
    assert commands.do_cmd('eat') == ''


def test_hunger_advances_during_movement_sleep_and_exhaustion(world):
    player, time = world.player, world.time_manager
    player.location = {'region': 'home', 'node': 'living_room'}
    player.hungry = 100
    start = time.get_total_minutes()
    world.movement_manager.start_local_move('kitchen')
    elapsed = time.get_total_minutes() - start
    assert elapsed > 0
    assert player.hungry == 100 + elapsed
    time.hour, time.minute = 6, 59
    player.hungry = 0
    world.settle_day(sleep=True)
    assert player.hungry == 300

    player.hungry = 100
    player.set_stamina(1)
    start = time.get_total_minutes()
    world.settle_day(exhaustion=True)
    elapsed = time.get_total_minutes() - start
    assert elapsed > 0
    assert player.hungry == min(100 + elapsed, 1440)
    time.advance_time(1440)
    assert player.hungry == 1440


@pytest.mark.parametrize('saved_value,expected', [(219, 219), (None, 0), (True, 0), (-5, 0), (2000, 1440)])
def test_player_hunger_save_and_legacy_default(world, saved_value, expected):
    player = world.player
    player.hungry = 219
    snapshot = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert snapshot['data']['player']['hungry'] == 219
    if saved_value is None:
        snapshot['data']['player'].pop('hungry')
    else:
        snapshot['data']['player']['hungry'] = saved_value
    player.hungry = 600
    assert world.save_manager.deserialize_world(snapshot) is None
    assert world.player.hungry == expected
    assert world.player.get_state()['can_eat'] is (expected >= 180)
