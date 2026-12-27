"""通过啾信接口检查晨报、群聊、朋友圈和存档，测试只使用内存世界。"""
import json

from game_engine.activities.daily import Read


def _meet(world, sid='Z23'):
    world.time_manager.hour, world.time_manager.minute = 12, 0
    sg = world.npc_manager.shipgirls[sid]
    sg.schedule['works'] = []
    sg.schedule['activities'] = []
    sg.cflag['have_encountered'] = True
    world.npc_manager.set_loc(sid, 'library', 'reading_room')
    world.player.location = {'region': 'library', 'node': 'stacks'}
    return sg


def _read(world, sg):
    activity = Read('read', world.time_manager.get_total_minutes())
    world.activity_manager.activities[sg.id] = activity
    return activity


def test_secretary_briefing_uses_real_calendar_once_per_day(world, z23):
    manager, commands, tm = world.juus_manager, world.command_manager, world.time_manager
    commands.do_cmd('open_your_eyes')
    assert not manager.get_social_feed('briefing')['items']
    assert tm.set_calendar_note(tm.day, '到图书馆 <借书>')
    before = tm.get_total_minutes()
    commands.do_cmd('set_secretary_ship', {'shipgirl_id': z23.id})
    commands.do_cmd('open_your_eyes')
    commands.do_cmd('open_your_eyes')
    assert not z23.cflag.get('have_encountered') and tm.get_total_minutes() == before
    assert manager.get_social_unread() == {'briefing': 1, 'group': 0, 'moments': 0}
    assert any('1条未读' in cmd['name'] for cmd in commands.get_ex_com() if cmd['key'] == 'juus')
    phone = next(cmd for cmd in commands.get_ex_com() if cmd['key'] == 'juus')
    assert phone['unread'] == {'chat': 0, 'briefing': 1, 'group': 0, 'moments': 0}
    report, = manager.get_social_feed('briefing')['items']
    assert z23.name in report['text'] and '到图书馆 <借书>' in report['text']
    assert tm.get_state()['calendar']['date'] in report['text']
    assert f'今日剩余工作量 {world.work_manager.works}' in report['text']
    calendar = tm.get_calendar()
    assert all(shift in report['text'] for shift in calendar['schedule'])
    assert all(p['weather'] in report['text'] for p in calendar['forecast'][0]['periods'])
    assert not manager.get_social_unread()['briefing']
    tm.advance_time(1440)
    commands.do_cmd('open_your_eyes')
    today = manager.get_social_feed('briefing')['items']
    assert len(today) == 2 and '借书' not in today[-1]['text']


def test_group_status_only_known_available_members_and_no_time_cost(world):
    manager = world.juus_manager
    assert not manager.send_social_action('group', 'send', '测试')
    npc = _meet(world)
    busy = _meet(world, 'javelin')
    busy.schedule['activities'] = [{
        'desc': '值班', 'location': dict(busy.location),
        'time': {'start': [12, 0], 'end': [12, 20]},
    }]
    reading = _read(world, npc)
    before = reading.duration, npc.favor, npc.trust, npc.get_mood(), dict(npc.location)
    assert manager.send_social_action('group', 'send', '  我在图书馆  ')
    assert manager.send_social_action('group', 'status')
    assert not manager.send_social_action('group', 'status')
    assert manager.get_social_unread()['group'] == 1
    group = manager.get_social_feed('group')
    assert set(group['members']) == {npc.name, busy.name}
    assert group['cooldown'] == 15 and group['items'][0]['text'] == '我在图书馆'
    assert [m['sender'] for m in group['items']] == ['@player', '@player', npc.id]
    assert '阅览室' in group['items'][-1]['text'] and '看书' in group['items'][-1]['text']
    assert world.time_manager.get_total_minutes() == 720
    assert before == (reading.duration, npc.favor, npc.trust, npc.get_mood(), npc.location)
    assert world.activity_manager.activities[npc.id] is reading
    world.time_manager.advance_time(15)
    assert manager.send_social_action('group', 'status')


def test_normal_scheduling_shares_real_activity_and_peers_react(world, monkeypatch):
    manager = world.juus_manager
    npc = _meet(world)
    peer = _meet(world, 'javelin')
    reading = _read(world, npc)
    monkeypatch.setattr('game_engine.managers.NpcManager.randint', lambda a, b: b)
    monkeypatch.setattr(world.activity_manager, 'roll_activity', lambda *args, **kwargs: None)
    manager.social.tick(0)
    assert not any(manager.get_social_unread().values())
    world.advance_time_with_events(5)
    assert reading.duration == 35
    assert manager.get_social_unread() == {'briefing': 0, 'group': 2, 'moments': 1}
    post, = manager.get_social_feed('moments')['items']
    assert post['sender'] == npc.id and post['likes'] == [peer.name]
    assert '看书' in post['text'] and '35 分钟' in post['text'] and '阅览室' in post['text']
    assert manager.get_social_unread()['group'] == 2
    group = manager.get_social_feed('group')
    assert [m['name'] for m in group['items']] == [npc.name, peer.name]
    world.advance_time_with_events(15)
    assert not any(manager.get_social_unread().values())


def test_no_private_or_sleeping_activity_or_night_broadcast(world):
    npc = _meet(world)
    _read(world, npc)
    manager, tm = world.juus_manager, world.time_manager
    home = world.npc_manager.shipgirls_db[npc.id]['location']
    world.npc_manager.set_loc(npc.id, home['region'], home['node'])
    manager.social.tick(5)
    assert manager.send_social_action('group', 'status')
    group = manager.get_social_feed('group')
    assert group['items'][-1]['text'] == '已收到群内问候。'
    world.npc_manager.set_loc(npc.id, 'library', 'reading_room')
    npc.cflag['sleeping'] = True
    tm.advance_time(20)
    manager.social.tick(5)
    npc.cflag['sleeping'] = False
    tm.hour = 22
    manager.social.tick(5)
    assert not manager.get_social_feed('moments')['items']


def test_player_moments_and_input_guards(world):
    manager = world.juus_manager
    assert manager.get_social_feed(['invalid']) is None
    for mode, action, value in [('unknown', 'send', '测试'), ('briefing', 'send', '测试'),
                                ('moments', 'send', ' '), ('moments', 'send', '字' * 81),
                                ('moments', 'send', {}), ('moments', 'comment', '缺少编号')]:
        assert not manager.send_social_action(mode, action, value)
    assert manager.send_social_action('moments', 'send', '<b>测试</b>')
    post, = manager.get_social_feed('moments')['items']
    assert post['text'] == '<b>测试</b>' and not post['liked']
    assert not manager.send_social_action('moments', 'like', '', True)
    assert not manager.send_social_action('moments', 'like', '', post['id'] + 1)
    assert manager.send_social_action('moments', 'like', '', post['id'])
    assert manager.get_social_feed('moments')['items'][0]['liked']
    assert manager.send_social_action('moments', 'like', '', post['id'])
    for i in range(21):
        assert manager.send_social_action('moments', 'comment', str(i), post['id'])
    saved, = manager.get_social_feed('moments')['items']
    assert not saved['likes'] and len(saved['comments']) == 20
    assert saved['comments'][0]['text'] == '1' and saved['comments'][-1]['text'] == '20'
    for i in range(60):
        assert manager.send_social_action('moments', 'send', str(i))
    assert len(manager.get_social_feed('moments')['items']) == 60
    assert not manager.send_social_action('moments', 'comment', '已过期', post['id'])


def test_social_roundtrip_preserves_unread_cooldown_and_skips_bad_entries(world):
    manager = world.juus_manager
    npc = _meet(world)
    _read(world, npc)
    manager.social.tick(5)
    assert manager.send_social_action('group', 'status')
    post, = manager.get_social_feed('moments')['items']
    assert manager.send_social_action('moments', 'like', '', post['id'])
    assert manager.send_social_action('moments', 'comment', '好书', post['id'])
    saved = json.loads(json.dumps(world.save_manager.serialize_world()))
    feeds = saved['data']['juus']['social']['feeds']
    msg = feeds['moments'][0]
    feeds['moments'].extend([None, msg, dict(msg, id=101, time=99999), dict(msg, id=102, sender='unknown')])
    msg['likes'].extend(['unknown', {}, '@player'])
    msg['comments'].append({'sender': 'unknown', 'text': '无效'})
    assert world.save_manager.deserialize_world(saved) is None
    assert manager.get_social_unread() == {'briefing': 0, 'group': 1, 'moments': 0}
    assert not manager.send_social_action('group', 'status')
    restored, = manager.get_social_feed('moments')['items']
    assert restored['liked'] and restored['likes'] == [world.player.name]
    assert [reply['text'] for reply in restored['comments']] == ['好书']
    del saved['data']['juus']['social']
    assert world.save_manager.deserialize_world(saved) is None
    assert not any(manager.get_social_unread().values())
    assert not manager.get_social_feed('moments')['items']
    assert manager.send_social_action('group', 'status')
