"""验证 6 位初始秘书舰的首次睁眼专属新手引导口上、啾信好友与存档兼容。"""

import pytest

from game_engine.events.orientation import ORIENTATION_DIR, ORIENTATIONS, load_orientations, validate_orientation
from game_engine.managers.PortManager import STARTERS
from game_engine.models.presentation import MessageResult
from tools.check_dialogue_coverage import check_orientation_files


@pytest.mark.parametrize('faction,uid', STARTERS.items())
def test_starter_first_open_your_eyes_triggers_exclusive_orientation(world, tmp_path, faction, uid):
    world.save_manager.sav_dir = tmp_path
    port = world.port_manager
    assert port.start_game({'mode': 'new', 'faction': faction, 'secretary_id': uid, 'ship_ids': []})['success']

    sec = world.npc_manager.shipgirls[uid]
    assert not sec.cflag.get('have_encountered')
    assert not world.juus_manager.get_contacts_list()

    result = world.command_manager.do_cmd('open_your_eyes')
    assert isinstance(result, MessageResult)
    assert len(result.blocks) >= 4
    text = '\n'.join(result)
    assert '到港指引' in text and '指挥室' in text and '啾信' in text
    assert f'已与 {sec.name} 互加啾信好友' in text
    assert f'[[c:{sec.color}]]「' in text
    assert not port.orientation_pending

    # 叫醒后即使原本 08:00 起床（标枪、绫波），07:00 也已清醒并在玩家身边。
    assert not sec.is_sleeping()
    assert sec.location == world.player.location
    assert sec.cflag['have_encountered'] is True
    assert uid in world.codex_manager.ships

    # 啾信通讯录、晨报与首条好友私聊均已就绪。
    contacts = [row['id'] for row in world.juus_manager.get_contacts_list()]
    assert uid in contacts
    assert world.juus_manager.private_chats.unread_count(uid) == 1
    assert world.juus_manager.get_social_unread()['briefing'] == 1

    # 待选互动分支在存读档后保留，选择后正常输出对应口上并清空待选项。
    pending = world.event_manager.pending_choice
    assert pending is not None and pending.event_id == f'orientation_{uid}'
    assert len(pending.options) >= 2
    world.save_manager.save_game(1)
    assert world.save_manager.load_game(1) is None
    assert world.event_manager.pending_choice is not None
    assert world.event_manager.pending_choice.event_id == f'orientation_{uid}'

    first_key = pending.options[0].key
    reply = world.event_manager.choose_option(first_key)
    assert isinstance(reply, MessageResult) and reply.blocks
    assert f'[[c:{sec.color}]]「' in '\n'.join(reply)
    assert world.event_manager.pending_choice is None
    assert world.event_manager.has_triggered(f'orientation_{uid}', uid)

    # 再次睁眼不会重复触发引导。
    assert world.command_manager.do_cmd('open_your_eyes') == []


@pytest.mark.parametrize('faction,uid', STARTERS.items())
def test_office_guide_trip(world, tmp_path, faction, uid):
    world.save_manager.sav_dir = tmp_path
    assert world.port_manager.start_game({'mode': 'new', 'faction': faction, 'secretary_id': uid, 'ship_ids': []})['success']
    world.command_manager.do_cmd('open_your_eyes')
    manager = world.juus_manager
    greeting = manager.get_chat_thread(uid)['messages'][0]
    assert greeting['office_route']['disabled']
    assert not manager.follow_office_guide(uid, greeting['id'])['success']
    world.event_manager.choose_option(world.event_manager.pending_choice.options[0].key)
    world.save_manager.save_game(1)
    assert world.save_manager.load_game(1) is None
    manager = world.juus_manager
    chats = manager.private_chats
    assert chats.threads[uid][0].pop('guide') == 'office'
    # 无标记的旧档也能识别原始问候，普通私聊不因出现同一地点名而获得指令。
    chats._append(uid, 'npc', '指挥室')
    before = world.time_manager.get_total_minutes()
    first, other = manager.get_chat_thread(uid)['messages'][:2]
    assert 'office_route' not in other
    assert not manager.follow_office_guide(uid, other['id'])['success']
    assert not manager.follow_office_guide(uid, -1)['success']
    loc = world.player.location
    minutes = world.map_manager.get_travel_time(loc['region'], loc['node'], 'office', 'desk')
    assert str(minutes) in first['office_route']['label']
    assert world.time_manager.get_total_minutes() == before
    world.event_manager.probability_overrides['movement_encounter'] = 0
    assert manager.follow_office_guide(uid, first['id'])['success']
    assert world.player.location == {'region': 'office', 'node': 'desk'}
    assert manager.get_chat_thread(uid)['messages'][0]['office_route']['disabled']
    assert not manager.follow_office_guide(uid, first['id'])['success']
    assert world.time_manager.get_total_minutes() == before + minutes


def test_orientation_files_complete_and_valid():
    assert not check_orientation_files()
    events, errors = load_orientations(ORIENTATION_DIR)
    assert not errors
    assert {cls.target_chara_id for cls in events.values()} == set(STARTERS.values())
    assert len(ORIENTATIONS) == len(STARTERS)
    with pytest.raises(ValueError):
        validate_orientation({'title': '缺少开场'})
