"""演奏与旁听使用同一场次，但只给实际演奏的玩家记练习时间。"""
import json

import pytest


@pytest.mark.parametrize(('region', 'node'), [('park', 'pavilion'), ('royal_dorm', 'common_hall'),
                                              ('entertainment_center', 'karaoke')])
def test_perform_and_collect(world, region, node):
    world.time_manager.hour = 12
    world.player.location.update(region=region, node=node)
    cm = world.command_manager
    assert 'instrument' in world.activity_manager.activity_weights('Z23')
    assert any('木笛' in a['name'] for a in cm.get_act_com() if a['key'] == 'instrument')
    assert world.set_collection_goal('pieces', 'pier')
    assert cm.do_cmd('instrument')
    saved = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert not world.save_manager.deserialize_world(saved)
    state = world.get_collections()
    assert state['goal'] == {'kind': 'pieces', 'id': 'pier'}
    assert state['pieces'][0]['count'] == 1
    assert state['pieces'][0]['minutes'] == state['pieces'][0]['level'] == 20
    assert not any(item['count'] for item in state['pieces'][1:])


@pytest.mark.parametrize('cmd,played', [('instrument_together', 13), ('listen_instrument', 0)])
def test_join_across_hour_after_save(world, z23, cmd, played):
    tm, am = world.time_manager, world.activity_manager
    tm.hour, tm.minute = 12, 55
    world.player.location.update(region='park', node='pavilion')
    world.npc_manager.set_loc(z23.id, 'park', 'pavilion')
    am.will_activities[z23.id] = 'instrument'
    am.activate_activity(z23.id)
    world.advance_time_with_events(7)
    saved = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(saved) is None
    out = world.command_manager.do_cmd(cmd, z23.id)
    assert '木笛' in ' '.join(out)
    assert (tm.hour, tm.minute) == (13, 15)
    assert [p['minutes'] for p in world.get_collections()['pieces']] == [played, 0, 0]
    assert not world.command_manager.do_cmd('listen_instrument', z23.id)


def test_outside_hall_and_invalid_save(world):
    world.player.location.update(region='home', node='bedroom')
    assert not world.command_manager.do_cmd('instrument')
    world.collection.deserialize({'pieces': {'pier': True, 'garden': -1, 'bad': 5}})
    assert world.collection.repertoire.minutes == {}
    world.collection.repertoire.play('pier', 150)
    assert world.get_collections()['pieces'][0]['level'] == 100
    world.collection.deserialize({})
    assert not world.collection.repertoire.minutes
