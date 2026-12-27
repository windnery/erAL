"""啾信私聊及主动消息的真实时间、日程与存档回归验证。"""
import json

from game_engine.activities.daily import Read
from game_engine.dialogue import get_scene


def _place(world, npc_id='Z23', node='reading_room'):
    world.time_manager.hour, world.time_manager.minute = 12, 0
    npc = world.npc_manager.shipgirls[npc_id]
    npc.schedule['works'] = []
    npc.schedule['activities'] = []
    npc.cflag['have_encountered'] = True
    world.npc_manager.set_loc(npc.id, 'library', node)
    world.activity_manager.reset_activity(npc.id)
    world.activity_manager.reset_will_activity(npc.id)
    world.player.location = {'region': 'library', 'node': 'stacks'}
    return npc


def test_private_chat_reads_activity_and_does_not_advance_time(world):
    npc = _place(world)
    manager = world.juus_manager
    activity = Read('read', world.time_manager.get_total_minutes())
    world.activity_manager.activities[npc.id] = activity
    before = npc.get_mood(), npc.favor, npc.trust, dict(npc.location)
    duration = activity.duration
    assert manager.send_chat_message(npc.id, 'status')['success']
    assert world.time_manager.minute == 0
    assert world.activity_manager.activities[npc.id] is activity
    assert activity.duration == duration
    assert (npc.get_mood(), npc.favor, npc.trust, npc.location) == before
    thread = manager.get_chat_thread(npc.id, False)
    assert [m['sender'] for m in thread['messages']] == ['player', 'npc']
    assert '阅览室' in thread['messages'][1]['text']
    assert '看书' in thread['messages'][1]['text']
    assert '{status}' not in thread['messages'][1]['text']
    assert manager.private_chats.unread_count(npc.id) == 1
    assert any('1条未读' in cmd['name'] for cmd in world.command_manager.get_ex_com() if cmd['key'] == 'juus')
    phone = next(cmd for cmd in world.command_manager.get_ex_com() if cmd['key'] == 'juus')
    assert phone['unread'] == {'chat': 1, 'group': 0, 'moments': 0, 'briefing': 0}
    assert manager.get_chat_thread(npc.id)['messages']
    assert manager.private_chats.unread_count() == 0
    assert next(cmd for cmd in world.command_manager.get_ex_com() if cmd['key'] == 'juus')['unread']['chat'] == 0


def test_message_cooldown_is_per_contact_and_validates_topics(world):
    first = _place(world, 'javelin')
    second = _place(world, 'Z23')
    manager = world.juus_manager
    assert not manager.send_chat_message('not-a-character', 'greet')['success']
    assert not manager.send_chat_message('laffey', 'greet')['success']
    assert not manager.send_chat_message(first.id, 'invalid')['success']
    assert manager.send_chat_message(first.id, 'greet')['success']
    assert not manager.send_chat_message(first.id, 'chat')['success']
    assert manager.send_chat_message(second.id, 'chat')['success']
    world.time_manager.advance_time(15)
    assert manager.send_chat_message(first.id, 'chat')['success']
    assert len(manager.get_chat_thread(first.id)['messages']) == 4


def test_generic_chat_replies_answer_the_player_and_use_natural_status(world, monkeypatch):
    npc = _place(world, 'arizona')
    manager = world.juus_manager
    for variant, expected in enumerate(('今天过得还不错', '还好')):
        monkeypatch.setattr(manager.private_chats.rng, 'choice', lambda choices: choices[variant])
        assert manager.send_chat_message(npc.id, 'greet')['success']
        messages = manager.get_chat_thread(npc.id)['messages']
        assert messages[-2]['text'] == '你好，今天过得怎么样？'
        assert expected in messages[-1]['text']
        assert '？' not in messages[-1]['text']
        world.time_manager.advance_time(15)
    assert manager.send_chat_message(npc.id, 'status')['success']
    reply = manager.get_chat_thread(npc.id)['messages'][-1]['text']
    assert '阅览室' in reply and '自由活动' not in reply


def test_pending_reply_respects_fixed_schedule(world, monkeypatch):
    # 日程结束这一刻保持空闲，避免随机出行把回复推迟到抵达后。
    monkeypatch.setattr('game_engine.managers.NpcManager.randint', lambda a, b: b)
    npc = _place(world)
    npc.schedule['activities'] = [{
        'desc': '固定活动', 'location': {'region': 'library', 'node': 'study_room'},
        'time': {'start': [12, 0], 'end': [12, 20]},
    }]
    manager = world.juus_manager
    result = manager.send_chat_message(npc.id, 'greet')
    assert result['success'] and result['queued']
    assert len(manager.get_chat_thread(npc.id, False)['messages']) == 1
    assert not manager.send_chat_message(npc.id, 'status')['success']
    world.advance_time_with_events(1)
    assert world.activity_manager.scheduled[npc.id].description == '固定活动'
    assert npc.location['node'] == 'study_room'
    assert manager.get_chat_thread(npc.id, False)['pending']
    world.advance_time_with_events(19)
    thread = manager.get_chat_thread(npc.id, False)
    assert not thread['pending'] and len(thread['messages']) == 2
    assert thread['messages'][-1]['time'] == 740
    assert npc.id not in world.activity_manager.scheduled


def test_message_waits_for_sleeping_contact_and_restores_save(world, monkeypatch):
    # 本例只验证睡眠与存档，醒来后立刻在途的情况单独覆盖。
    monkeypatch.setattr('game_engine.managers.NpcManager.randint', lambda a, b: b)
    npc, other = _place(world, 'laffey'), _place(world, 'Z23')
    manager = world.juus_manager
    assert manager.send_chat_message(other.id, 'greet')['success']
    # 当前睡眠状态即使时间已推进，也要等待正常调度解除后回复。
    npc.cflag['sleeping'] = True
    result = manager.send_chat_message(npc.id, 'greet')
    assert result['success'] and result['queued']
    before = manager.get_chat_thread(other.id, False)
    saved = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(saved) is None
    assert manager.get_chat_thread(npc.id, False)['pending']
    assert manager.get_chat_thread(other.id, False)['messages'] == before['messages']
    assert manager.private_chats.unread_count(other.id) == 1
    world.advance_time_with_events(1)
    assert not manager.get_chat_thread(npc.id, False)['pending']
    old = json.loads(json.dumps(world.save_manager.serialize_world()))
    old['data']['juus'] = {'calls': {}}
    assert world.save_manager.deserialize_world(old) is None
    assert manager.get_chat_thread(other.id)['messages'] == []
    assert manager.private_chats.unread_count() == 0


def test_pending_reply_after_waking_waits_until_arrival(world):
    npc = _place(world, 'laffey')
    manager = world.juus_manager
    npc.cflag['sleeping'] = True
    assert manager.send_chat_message(npc.id, 'greet')['queued']
    home = world.npc_manager.shipgirls_db[npc.id]['location']
    npc.move_steps = world.map_manager.find_path('library', 'reading_room', home['region'], home['node'])
    eta = sum(step['time'] for step in npc.move_steps)
    assert eta > 1
    world.advance_time_with_events(1)
    assert not npc.is_sleeping() and npc.move_steps
    assert manager.get_chat_thread(npc.id, False)['pending']
    world.advance_time_with_events(eta - 1)
    assert npc.location == home and not npc.move_steps
    assert not manager.get_chat_thread(npc.id, False)['pending']


def test_proactive_invitation_observes_activity_and_expiry(world, monkeypatch):
    npc = _place(world)
    npc.set_talent('relationship', '1')
    manager = world.juus_manager
    chats = manager.private_chats
    activity = Read('read', world.time_manager.get_total_minutes())
    world.activity_manager.activities[npc.id] = activity
    monkeypatch.setattr(chats.rng, 'random', lambda: 0.0)
    monkeypatch.setattr(chats.rng, 'choice', lambda candidates: candidates[0])
    world.advance_time_with_events(5)
    thread = manager.get_chat_thread(npc.id, False)
    message = thread['messages'][-1]
    assert message['sender'] == 'npc' and message['invitation_available']
    assert message['invitation']['activity_id'] == 'read'
    assert world.activity_manager.activities[npc.id] is activity
    assert activity.duration == 35
    before = world.time_manager.get_total_minutes()
    response = manager.navigate_chat_invitation(npc.id, message['id'])
    assert response['success'] and world.player.location == npc.location
    assert world.time_manager.get_total_minutes() - before == 1
    assert world.activity_manager.activities[npc.id] is activity
    world.activity_manager.reset_activity(npc.id)
    assert not manager.get_chat_thread(npc.id, False)['messages'][-1]['invitation_available']
    assert not manager.navigate_chat_invitation(npc.id, message['id'])['success']


def test_proactive_daily_limit_and_busy_contacts(world, monkeypatch):
    ids = ('javelin', 'Z23', 'laffey', 'ayanami', 'enterprise')
    for npc_id in ids:
        npc = _place(world, npc_id)
        npc.set_talent('relationship', '1')
    busy = world.npc_manager.shipgirls['Z23']
    busy.schedule['activities'] = [{
        'desc': '固定活动', 'location': dict(busy.location),
        'time': {'start': [12, 0], 'end': [22, 0]},
    }]
    chats = world.juus_manager.private_chats
    monkeypatch.setattr(chats.rng, 'random', lambda: 0.0)
    monkeypatch.setattr(chats.rng, 'choice', lambda candidates: candidates[0])
    # 仅推进通讯检查时钟，确保人数及冷却规则的测试不受自主移动随机因素影响。
    for _ in range(6):
        world.time_manager.advance_time(60)
        chats.tick(60)
    counts = [len(chats.get_thread(npc_id, False)['messages']) for npc_id in ids]
    assert counts[1] == 0
    assert sum(counts) == 3 and max(counts) == 1


def test_pilot_dialogues_cover_relationship_mood_and_activities(world):
    for npc_id in ('javelin', 'laffey', 'Z23'):
        npc = world.npc_manager.shipgirls[npc_id]
        for rel, mood in ((0, -1), (1, 0), (3, 1)):
            npc.set_talent('relationship', str(rel))
            npc.set_mood(mood)
            for outcome in ('greet', 'status', 'chat', 'proactive', 'invite'):
                scene = get_scene(npc, 'juus_chat', '指挥官', outcome)
                assert scene and all(text.startswith('「') for text in scene)
            for action in ('eat_together', 'read_together', 'sea_watch_together'):
                assert get_scene(npc, action, '指挥官')


def test_new_persona_dialogues_match_live_actions_and_message_topics(world):
    from game_engine.dialogue import get_available_actions

    actions = {'first_encounter', 'talk', 'listen_to_complaints', 'relax_together',
               'eat_together', 'read_together', 'workout_together', 'sea_watch_together',
               'arcade_together', 'tabletop', 'treat_refreshment', 'work_together'}
    for npc_id in ('atlanta', 'cleveland', 'long_island', 'hood', 'akashi', 'hermes'):
        npc = _place(world, npc_id)
        assert actions | {'give_gift', 'juus_chat'} <= get_available_actions(npc_id)
        for rel, mood in ((0, 0), (1, -1), (3, 1)):
            npc.set_talent('relationship', str(rel))
            npc.set_mood(mood)
            for action in actions:
                assert get_scene(npc, action, '指挥官'), (npc_id, action, rel, mood)
            scenes = [get_scene(npc, 'give_gift', '指挥官', outcome)
                      for outcome in ('like', 'neutral', 'dislike')]
            assert all(scenes) and len({tuple(scene) for scene in scenes}) == 3
            for topic in ('greet', 'status', 'chat', 'proactive', 'invite'):
                assert get_scene(npc, 'juus_chat', '指挥官', topic)
        assert world.juus_manager.send_chat_message(npc_id, 'status')['success']
        reply = world.juus_manager.get_chat_thread(npc_id)['messages'][-1]['text']
        assert '阅览室' in reply and '{' not in reply
