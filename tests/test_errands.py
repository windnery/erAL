"""核对实际一起活动的对象、地点、有效期和完成次数。"""
import json


def offer(world, npc):
    world.time_manager.hour = 12
    world.player.location.update(region='park', node='pavilion')
    world.npc_manager.set_loc(npc.id, 'park', 'pavilion')
    cm = world.command_manager
    assert not cm.get_cmd_options('errands')
    npc.cflag['have_encountered'] = True
    options = cm.get_cmd_options('errands')
    assert '21时' in options[0]['name']
    return cm, options[0]['value']


def test_return_drop_and_revalidate(world, z23):
    cm, request = offer(world, z23)
    assert not cm.do_cmd('errands', 'return')
    assert not cm.do_cmd('errands', dict(request, minutes=0))
    assert not world.errands.active
    z23.cflag['sleeping'] = True
    assert not cm.do_cmd('errands', request)
    z23.cflag['sleeping'] = False
    assert cm.do_cmd('errands', request)
    world.player.location.update(region='park', node='lawn')
    assert cm.do_cmd('errands', cm.get_cmd_options('errands')[0]['value'])
    assert world.errands.dump() == {'active': None, 'completed': 0}
    assert (world.time_manager.hour, world.time_manager.minute) == (12, 0)


def test_real_completion_survives_save_and_is_once_daily(world, z23):
    cm, request = offer(world, z23)
    funds = world.player.money
    assert cm.do_cmd('errands', request)
    saved = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(saved) is None
    result = cm.do_cmd('instrument', z23.id)
    assert sum('完成求助' in line for line in result) == 1
    assert world.errands.completed == 1
    assert not cm.get_cmd_options('errands')
    assert not cm.do_cmd('errands', request)
    assert world.player.money == funds and not world.work_manager.works_done
    assert '完成求助' in world.time_manager.get_calendar()['journal'][-1]
    del saved['data']['errands']
    assert world.save_manager.deserialize_world(saved) is None
    assert not world.errands.completed and not world.errands.active


def test_wrong_venue_and_expiry_never_award(world, z23):
    cm, request = offer(world, z23)
    assert cm.do_cmd('errands', request)
    world.player.location.update(region='royal_dorm', node='common_hall')
    world.npc_manager.set_loc(z23.id, 'royal_dorm', 'common_hall')
    assert cm.do_cmd('instrument_together', z23.id)
    assert not world.errands.completed
    world.time_manager.hour = 21
    assert not cm.get_cmd_options('errands')
    world.time_manager.day += 1
    assert not world.errands.current(world.time_manager.day)
    assert not world.errands.completed
