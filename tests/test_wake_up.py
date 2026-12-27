"""「叫醒」指令回归测试：覆盖定时睡眠、小憩、日程豁免、边界条件与存读档兼容。"""
from __future__ import annotations

from game_engine.activities.daily import Nap
from game_engine.activities.bathing import PublicBath
from game_engine.models.schedule import current_schedule, first_schedule_offset
from world import World


def _setup_sleeping_z23(world: World, *, day: int = 1, hour: int = 23, minute: int = 30):
    """将时间设到 Z23 的夜间睡眠时段，并把玩家放到同室。"""
    world.time_manager.day = day
    world.time_manager.hour = hour
    world.time_manager.minute = minute
    z23 = world.npc_manager.shipgirls['Z23']
    home = world.npc_manager.shipgirls_db['Z23']['location']
    world.npc_manager.update_positions(0, world.map_manager, world.player)
    world.player.location = dict(home)
    z23.home_access_granted = True
    assert z23.is_sleeping()
    return z23


def test_wake_up_from_scheduled_sleep_and_stay_awake():
    world = World()
    z23 = _setup_sleeping_z23(world)
    z23.set_talent('relationship', '2')

    # 睡觉时仅允许查看信息/叫醒等，普通会话不可见
    before_keys = [cmd['key'] for cmd in world.command_manager.get_act_com(z23.id)]
    assert 'wake_up' in before_keys
    assert 'talk' not in before_keys

    p_sta_before = world.player.get_stamina()
    p_ene_before = world.player.get_energy()
    n_sta_before = z23.get_stamina()
    n_ene_before = z23.get_energy()
    before_total = world.time_manager.get_total_minutes()

    res = world.command_manager.do_cmd('wake_up', z23.id)
    assert res
    assert not z23.is_sleeping()
    assert world.time_manager.get_total_minutes() == before_total + 2
    assert z23.awake_until == before_total + 450  # 23:30 -> 次日 07:00 共 450 分钟
    # 仅消耗少量气力，不消耗体力（注意疲倦时 advance_time 可能额外扣疲倦消耗，故校验至少扣 5 点气力）
    assert world.player.get_energy() <= p_ene_before - 5
    assert z23.get_energy() <= n_ene_before - 5
    assert world.player.get_stamina() <= p_sta_before
    assert z23.get_stamina() <= n_sta_before

    # 醒来后「叫醒」消失，「会话」可用且执行后不会重新睡着
    after_keys = [cmd['key'] for cmd in world.command_manager.get_act_com(z23.id)]
    assert 'wake_up' not in after_keys
    assert 'talk' in after_keys

    talk_res = world.command_manager.do_cmd('talk', z23.id)
    assert talk_res
    assert not z23.is_sleeping()


def test_awake_until_expires_and_resumes_next_night():
    world = World()
    z23 = _setup_sleeping_z23(world, day=1, hour=23, minute=30)
    home = world.npc_manager.shipgirls_db['Z23']['location']

    world.command_manager.do_cmd('wake_up', z23.id)
    assert z23.awake_until is not None

    # 清醒期内（次日 06:30）跳过睡眠日程
    next_morning = 1 * 1440 + 6 * 60 + 30
    assert current_schedule(z23, home, 6, 30, now=next_morning) is None
    assert first_schedule_offset(z23, home, next_morning, 20) is None

    # 到达 07:00 后清醒期自然过期
    world.time_manager.day = 2
    world.time_manager.hour = 7
    world.time_manager.minute = 0
    world.npc_manager.update_positions(0, world.map_manager, world.player)
    assert z23.awake_until is None
    assert not z23.is_sleeping()

    # 次日 23:00 正常恢复入睡
    world.time_manager.hour = 23
    world.time_manager.minute = 0
    world.npc_manager.update_positions(0, world.map_manager, world.player)
    assert z23.is_sleeping()


def test_wake_up_from_nap_activity():
    world = World()
    # 在住宅内留宿需有门禁权限，否则叫醒期间就会经玄关离家。
    world.npc_manager.set_secretary_ship_proc('Z23', world.player)
    world.time_manager.day = 1
    world.time_manager.hour = 13
    world.time_manager.minute = 0
    z23 = world.npc_manager.shipgirls['Z23']
    loc = dict(world.player.location)
    world.npc_manager.set_loc(z23.id, loc['region'], loc['node'])
    world.activity_manager.activities[z23.id] = Nap('nap', world.time_manager.get_total_minutes())

    keys = [cmd['key'] for cmd in world.command_manager.get_act_com(z23.id)]
    assert 'wake_up' in keys
    assert 'talk' not in keys

    res = world.command_manager.do_cmd('wake_up', z23.id)
    assert res
    assert world.activity_manager.activities[z23.id].id == 'free'
    assert z23.awake_until is None
    after_keys = [cmd['key'] for cmd in world.command_manager.get_act_com(z23.id)]
    assert 'wake_up' not in after_keys
    assert 'talk' in after_keys


def test_wake_up_blocked_when_awake_bathing_unconscious_or_no_energy():
    world = World()
    world.time_manager.day = 1
    world.time_manager.hour = 13
    world.time_manager.minute = 0
    z23 = world.npc_manager.shipgirls['Z23']
    loc = dict(world.player.location)
    world.npc_manager.set_loc(z23.id, loc['region'], loc['node'])

    # 清醒时不可叫醒
    assert 'wake_up' not in [c['key'] for c in world.command_manager.get_act_com(z23.id)]

    # 其他独处活动（洗澡）不可叫醒
    world.activity_manager.activities[z23.id] = PublicBath('public_bath', world.time_manager.get_total_minutes())
    assert 'wake_up' not in [c['key'] for c in world.command_manager.get_act_com(z23.id)]
    world.activity_manager.reset_activity(z23.id)

    # 昏迷状态不可叫醒
    z23.cflag['sleeping'] = True
    z23.cflag['unconscious'] = True
    assert 'wake_up' not in [c['key'] for c in world.command_manager.get_act_com(z23.id)]
    z23.cflag['unconscious'] = False

    # 玩家气力归零不可叫醒
    world.player.set_energy(0)
    assert 'wake_up' not in [c['key'] for c in world.command_manager.get_act_com(z23.id)]


def test_wake_up_relationship_reaction_and_save_load():
    world = World()
    z23 = _setup_sleeping_z23(world, day=1, hour=23, minute=30)
    z23.set_talent('relationship', '0')
    z23.favor = 50
    res = world.command_manager.do_cmd('wake_up', z23.id)
    assert any('不满' in line for line in res)
    saved_awake_until = z23.awake_until
    assert saved_awake_until is not None

    # 存读档应保留 awake_until 且不重新入睡
    snapshot = world.save_manager.serialize_world()
    assert snapshot['data']['shipgirls']['Z23']['awake_until'] == saved_awake_until

    world2 = World()
    err = world2.save_manager.deserialize_world(snapshot)
    assert err is None
    z23_loaded = world2.npc_manager.shipgirls['Z23']
    assert z23_loaded.awake_until == saved_awake_until
    assert not z23_loaded.is_sleeping()
    world2.npc_manager.update_positions(5, world2.map_manager, world2.player)
    assert not z23_loaded.is_sleeping()

    # 旧档缺少 awake_until 字段时兼容读取为 None
    snapshot['data']['shipgirls']['Z23'].pop('awake_until')
    world3 = World()
    err = world3.save_manager.deserialize_world(snapshot)
    assert err is None
    assert world3.npc_manager.shipgirls['Z23'].awake_until is None

    # 睡眠日终结算清空 awake_until
    world2.settle_day(sleep=True)
    assert world2.npc_manager.shipgirls['Z23'].awake_until is None
