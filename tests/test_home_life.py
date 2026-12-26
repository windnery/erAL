"""居家指令在真实地点、库存、日程、时钟和存档下的回归。"""
import json

import pytest

from game_engine.models.home_life import BIRDS, GARDEN, LIVING_ROOM, ROOMS, Plant, place
from game_engine.models.port_calendar import daily_weather
from world import World


def arrive(world, room, npc=None):
    region, node = room.split('/')
    assert node in world.map_manager.maps[region]
    world.player.location = {'region': region, 'node': node}
    if npc:
        world.npc_manager.set_loc(npc.id, region, node)


def row(world, key, action, npc=None):
    options = world.command_manager.get_cmd_options(key, npc.id if npc else None)
    return next(option for option in options if option['key'] == action)


def play(world, key, action, npc=None):
    choice = row(world, key, action, npc)
    assert not choice['disabled'], choice
    start = world.time_manager.get_total_minutes()
    result = world.command_manager.do_cmd(key, choice['value'])
    assert result and world.time_manager.get_total_minutes() == start + choice['time']
    return result


def restore(world, old=False):
    data = json.loads(json.dumps(world.save_manager.serialize_world()))
    if old:
        data['data'].pop('home_life')
    other = World()
    assert other.save_manager.deserialize_world(data) is None
    return other


def test_shop_umbrella_and_seeds_need_real_seller(world):
    manager = world.item_manager
    world.player.set_money(128)
    arrive(world, 'shop_street/shop')
    assert not manager.buy_items('umbrella')[0]
    seller = world.npc_manager.shipgirls['shiranui']
    work = next(w for w in seller.schedule['works'] if w['location'] == world.player.location)
    world.time_manager.hour, world.time_manager.minute = work['time']['start']
    world.npc_manager.update_positions(0, world.map_manager, world.player)
    assert manager.buy_items('umbrella')[0] and world.player.get_money() == 8
    assert manager.buy_items('vegetable_seed')[0] and not world.player.get_money()
    for item in ('umbrella', 'vegetable_seed'):
        assert not manager.use_items(item)[0] and manager.items[item] == 1
    assert manager.items_db['umbrella']['is_consumable'] is False


def test_room_dirt_nap_and_clean(world):
    assert all(place(sg['location']) in ROOMS for sg in world.npc_manager.shipgirls_db.values())
    arrive(world, 'home/bedroom')
    world.time_manager.day, world.time_manager.hour = 2, 12
    assert world.home_life.dirt('home/bedroom', 2160) == 60
    player = world.player
    player.set_stamina(800)
    world.command_manager.do_cmd('nap')
    assert player.get_stamina() == 800 + player.get_max_stamina() // 4 * 90 // 100
    play(world, 'clean_room', 'sweep')
    assert row(world, 'clean_room', 'sweep')['disabled']
    world.time_manager.advance_time(world.command_manager.get_cmd_cooldown_remaining('nap'))
    player.set_stamina(800)
    world.command_manager.do_cmd('nap')
    assert player.get_stamina() == 800 + player.get_max_stamina() // 4


def test_cooperative_clean_uses_remaining_time_and_only_one_mood(world, monkeypatch):
    sg = world.npc_manager.shipgirls['kent']
    room = place(sg.location)
    arrive(world, room)
    world.time_manager.day, world.time_manager.hour = 2, 10
    manager = world.activity_manager
    assert manager.activity_weights(sg.id)['clean_room'] > 1
    manager.add_activity(sg.id, 'clean_room')
    manager.activate_activity(sg.id)
    world.time_manager.advance_simulation(7)
    assert manager.activities[sg.id].duration == 13
    assert not world.command_manager.get_cmd_options('clean_room')
    calls = []
    monkeypatch.setattr('game_engine.activities.home_life.apply_activity_completion_mood', lambda c: calls.append(c.id))
    monkeypatch.setattr('game_engine.commands.interact.kitchen.apply_activity_completion_mood', lambda c: calls.append(c.id))
    before = sg.get_stamina()
    play(world, 'clean_room_together', 'sweep', sg)
    assert world.player.get_stamina() == world.player.get_max_stamina() - 26
    assert sg.get_stamina() == before - 26 and calls.count(sg.id) == 1
    assert manager.activities[sg.id].id == 'free'
    assert world.home_life.dirt(room, world.time_manager.get_total_minutes()) == 0


def test_dry_plant_roundtrip_and_real_inventory(world):
    arrive(world, LIVING_ROOM)
    world.item_manager.gain_items('vegetable_seed')
    world.item_manager.gain_items('fertilizer')
    play(world, 'garden', 'vegetable_seed')
    world.time_manager.advance_time(24 * 60)
    assert world.home_life.plant_at(LIVING_ROOM, world.time_manager.get_total_minutes()).growth == 0
    play(world, 'garden', 'water')
    assert row(world, 'garden', 'water')['disabled']
    play(world, 'garden', 'fertilize')
    assert row(world, 'garden', 'fertilize')['disabled']
    other = restore(world)
    assert other.home_life.serialize() == world.home_life.serialize()
    other.time_manager.advance_time(709)
    assert all(r['key'] != 'harvest' for r in other.command_manager.get_cmd_options('garden'))
    other.time_manager.advance_time(1)
    option = row(other, 'garden', 'harvest')['value']
    play(other, 'garden', 'harvest')
    assert other.item_manager.items == {'vegetable': 4}
    assert not other.command_manager.do_cmd('garden', option)
    assert other.item_manager.items == {'vegetable': 4}


def test_public_rain_and_rose_harvest(world, z23):
    arrive(world, GARDEN, z23)
    manager = world.command_manager
    assert 'garden_together' in [cmd['key'] for cmd in manager.get_act_com(z23.id)]
    world.item_manager.gain_items('rose_seedling')
    value = row(world, 'garden_together', 'rose_seedling', z23)['value']
    assert not manager.do_cmd('garden_together', {**value, 'materials': {}})
    assert world.item_manager.has_item('rose_seedling')
    play(world, 'garden_together', 'rose_seedling', z23)
    assert z23.favor > 0 and z23.get_stamina() == z23.get_max_stamina() - 10
    assert world.time_manager.minute == 10
    assert daily_weather(2)[:2] == ('雨', '雨')
    world.time_manager.day, world.time_manager.hour, world.time_manager.minute = 3, 0, 0
    assert world.home_life.plant_at(GARDEN, 2880).growth == 1440
    play(world, 'garden', 'harvest')
    assert world.item_manager.items == {'gift_rose': 1}


def test_garden_autonomy_interruption_and_real_join(world):
    sg = world.npc_manager.shipgirls['cleveland']
    world.home_life.plants[GARDEN] = Plant('vegetable_seed', 420)
    manager = world.activity_manager
    assert manager.activity_weights(sg.id)['garden'] > 0
    assert manager.activity_weights('Z23')['garden'] == 0
    manager.add_activity(sg.id, 'garden')
    manager.activate_activity(sg.id)
    assert manager.activities[sg.id].id == 'free'
    arrive(world, GARDEN, sg)
    manager.add_activity(sg.id, 'garden')
    manager.activate_activity(sg.id)
    world.time_manager.advance_simulation(3)
    manager.reset_activity(sg.id)
    assert world.home_life.plants[GARDEN].wet_until == 0
    manager.add_activity(sg.id, 'garden')
    manager.activate_activity(sg.id)
    world.time_manager.advance_simulation(4)
    play(world, 'garden_together', 'water', sg)
    assert world.home_life.plants[GARDEN].wet_until == 433 + 720
    assert manager.activity_weights(sg.id)['garden'] == 0
    assert world.player.get_stamina() == world.player.get_max_stamina() - 6


def test_garden_does_not_charge_after_schedule_or_target_changed(world, z23):
    arrive(world, GARDEN, z23)
    world.item_manager.gain_items('vegetable_seed')
    value = row(world, 'garden_together', 'vegetable_seed', z23)['value']
    z23.move_steps = [{'region': 'park', 'node': 'lawn', 'time': 2}]
    assert not world.command_manager.do_cmd('garden_together', value)
    z23.move_steps = []
    world.time_manager.hour, world.time_manager.minute = 22, 55
    assert row(world, 'garden_together', 'vegetable_seed', z23)['disabled']
    assert world.item_manager.has_item('vegetable_seed')
    assert not world.home_life.plants


def test_tend_birds_carries_partial_autonomous_visit_across_save(world):
    sg = world.npc_manager.shipgirls['yorktown']
    arrive(world, BIRDS, sg)
    manager = world.activity_manager
    assert manager.activity_weights(sg.id)['animal_care'] > 0
    manager.add_activity(sg.id, 'animal_care')
    manager.activate_activity(sg.id)
    world.time_manager.advance_simulation(6)
    world = restore(world)
    sg = world.npc_manager.shipgirls['yorktown']
    assert world.activity_manager.activities[sg.id].duration == 9
    play(world, 'animal_care_together', 'feed', sg)
    assert world.home_life.bird_minutes == 15 and not world.item_manager.items
    assert row(world, 'animal_care', 'feed')['disabled']
    play(world, 'animal_care', 'tidy')
    play(world, 'animal_care', 'play')
    assert world.home_life.bird_minutes == 45
    world.item_manager.gain_items('bird_feed')
    world.time_manager.day, world.time_manager.hour = 4, 10
    play(world, 'animal_care', 'feed')
    assert not world.item_manager.items and world.home_life.bird_minutes == 60


@pytest.mark.parametrize('action,percent', [('water', 3), ('company', 8), ('kit', 15)])
def test_care_resting_requires_colocation_and_recovers_once(world, z23, action, percent):
    z23.set_stamina(0)
    world.npc_exhausted(z23)
    assert not world.command_manager.get_cmd_options('care_guest', z23.id)
    arrive(world, place(z23.location))
    if action == 'kit':
        assert row(world, 'care_guest', action, z23)['disabled']
        world.item_manager.gain_items('care_kit')
    before = world.time_manager.get_total_minutes()
    play(world, 'care_guest', action, z23)
    elapsed = world.time_manager.get_total_minutes() - before
    assert z23.get_stamina() == z23.get_max_stamina() // 100 * elapsed + z23.get_max_stamina() * percent // 100
    assert z23.is_resting() and z23.favor > 0 and z23.trust > 0
    assert not world.item_manager.items
    assert not world.command_manager.get_cmd_options('care_guest', z23.id)


def test_craft_and_furniture_reading_and_old_save(world):
    arrive(world, LIVING_ROOM)
    assert not world.command_manager.get_cmd_options('reading')
    world.item_manager.gain_items('craft_kit', 8)
    play(world, 'handcraft', 'shelf')
    assert row(world, 'handcraft', 'shelf')['disabled']
    play(world, 'handcraft', 'bedding')
    assert world.home_life.craft_level == 1
    assert row(world, 'handcraft', 'care_kit')['time'] == 18
    play(world, 'handcraft', 'care_kit')
    assert world.item_manager.items == {'care_kit': 1}
    before = world.player.get_exp('work_exp')
    for _ in range(4):
        play(world, 'reading', 'navigation')
    assert world.player.get_exp('work_exp') == before + 1
    assert world.home_life.rest_percent({'region': 'home', 'node': 'bedroom'}, 750) == 110
    other = restore(world)
    assert other.home_life.serialize() == world.home_life.serialize()
    old = restore(other, old=True)
    assert old.home_life.furniture == set() and not old.home_life.read_minutes
    assert old.home_life.dirt(LIVING_ROOM, old.time_manager.get_total_minutes()) == 0


def test_invalid_bird_record_resets_activity_but_keeps_other_state(world):
    sg = world.npc_manager.shipgirls['yorktown']
    arrive(world, BIRDS, sg)
    world.activity_manager.add_activity(sg.id, 'animal_care')
    world.activity_manager.activate_activity(sg.id)
    data = world.save_manager.serialize_world()
    data['data']['activities'][sg.id]['bird_action'] = ['feed']
    data['data']['home_life']['plants'] = {GARDEN: {'seed': ['bad']}}
    other = World()
    assert other.save_manager.deserialize_world(data) is None
    assert other.activity_manager.activities[sg.id].id == 'free'
    assert place(other.npc_manager.shipgirls[sg.id].location) == BIRDS
    assert not other.home_life.plants


def test_joint_reading_works_for_idle_only_and_respects_library_hours(world, z23):
    arrive(world, 'library/reading_room', z23)
    play(world, 'reading_together', 'romance', z23)
    assert z23.favor > 0 and world.home_life.read_minutes == {'romance': 30}
    world.activity_manager.add_activity(z23.id, 'read')
    world.activity_manager.activate_activity(z23.id)
    assert not world.command_manager.get_cmd_options('reading_together', z23.id)
    assert 'read_together' in [cmd['key'] for cmd in world.command_manager.get_act_com(z23.id)]
    world.time_manager.hour, world.time_manager.minute = 21, 45
    assert row(world, 'reading', 'navigation')['disabled']
    assert not row(world, 'reading', 'magazine')['disabled']
