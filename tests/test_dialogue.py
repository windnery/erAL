from game_engine.commands._common import say_chara_line
from game_engine.commands._context import CommandContext
from game_engine.dialogue import get_scene
from game_engine.utils.text_color import c_dialogue
from world import World

CORE_DAILY = [
    "talk", "rub_the_head", "work_together", "body_touch", "hug",
    "poke_the_cheek", "pinching_cheeks", "request_a_lap_pillow",
    "rub_the_belly", "rub_the_butt", "invite_date", "end_date",
]

TRAIN_ACTIONS = [
    "kiss", "caress", "breast_caress", "breast_massage", "nipple_caress",
    "nipple_sucking", "finger_insert", "lick_pussy", "lick_ass",
    "ass_caress", "spread_the_ass", "spread_the_labia",
    "common_position", "ejaculation",
]


def _distinct_scenes(world, chara_id, action, rel, dating=False, samples=60, favor=None):
    c = world.npc_manager.shipgirls[chara_id]
    c.cflag["dating"] = dating
    if favor is not None:
        c.favor = favor
    c.set_talent("relationship", str(rel))
    return {tuple(get_scene(c, action)) for _ in range(samples)}


def test_javelin_daily_actions_have_content():
    world = World()
    for rel in (0, 2, 4):
        for action in CORE_DAILY:
            scenes = _distinct_scenes(world, "javelin", action, rel)
            assert len(scenes) >= 1, (action, rel, len(scenes))


def test_javelin_train_actions_have_content():
    world = World()
    for rel in (0, 2, 4):
        for action in TRAIN_ACTIONS:
            scenes = _distinct_scenes(world, "javelin", action, rel, favor=900)
            assert len(scenes) >= 1, (action, rel, len(scenes))


def test_confess_oath_push_down_have_content():
    world = World()
    assert len(_distinct_scenes(world, "javelin", "confess", 2)) >= 1
    assert len(_distinct_scenes(world, "javelin", "oath", 4)) >= 1
    assert len(_distinct_scenes(world, "javelin", "push_down", 2)) >= 1


def test_defloration_repeat_returns_fallback():
    world = World()
    javelin = world.npc_manager.shipgirls["javelin"]
    javelin.set_exp("v_insert_exp", 5)
    assert get_scene(javelin, "defloration") is not None


def test_get_scene_unknown_action_returns_none():
    world = World()
    javelin = world.npc_manager.shipgirls["javelin"]
    assert get_scene(javelin, "no_such_action") is None


def test_get_scene_chara_without_module_returns_none():
    world = World()
    shiranui = world.npc_manager.shipgirls["shiranui"]
    assert get_scene(shiranui, "talk") is None


def test_say_chara_line_colored_and_name_replaced():
    world = World()
    javelin = world.npc_manager.shipgirls["javelin"]
    javelin.set_talent("relationship", "4")
    ctx = CommandContext(world)
    say_chara_line(javelin, ctx, "common_position")
    msgs = ctx.result()
    assert msgs
    assert any("[[c:#DDA0DD]]「" in msg for msg in msgs)
    assert all("{name}" not in msg and "{player_name}" not in msg for msg in msgs)
    assert any("标枪" in msg for msg in msgs)


def test_say_chara_line_only_speech_colored(monkeypatch):
    world = World()
    javelin = world.npc_manager.shipgirls["javelin"]
    import game_engine.dialogue as dialogue

    monkeypatch.setattr(dialogue, "get_scene", lambda *args: [
        "标枪笑着招手。", "「早上好！」", "她跑过来。「一起走吧！」她点点头。「好呀。」",
    ])
    ctx = CommandContext(world)
    say_chara_line(javelin, ctx, "talk")
    assert ctx.result() == [
        "标枪笑着招手。",
        "[[c:#DDA0DD]]「早上好！」[[/c]]",
        "她跑过来。[[c:#DDA0DD]]「一起走吧！」[[/c]]她点点头。[[c:#DDA0DD]]「好呀。」[[/c]]",
    ]


def test_dialogue_color_preserves_other_quotation_and_incomplete_speech():
    text = "她想到了『约定』。「记得吗？她说过『明天见』。」 「还没说完"
    assert c_dialogue(text, "#DDA0DD") == (
        "她想到了『约定』。[[c:#DDA0DD]]「记得吗？她说过『明天见』。」[[/c]] 「还没说完"
    )


def test_first_encounter_only_speech_colored(world, monkeypatch):
    from game_engine.managers import TimeManager as time_module

    javelin = world.npc_manager.shipgirls["javelin"]
    loc = world.player.location
    world.npc_manager.set_loc(javelin.id, loc['region'], loc['node'])
    javelin.cflag['have_encountered'] = False
    monkeypatch.setattr(world.npc_manager, 'update_positions', lambda *args: [])
    monkeypatch.setattr(time_module, 'get_scene', lambda *args: [
        "标枪向你微笑。", "「初次见面！」",
    ])
    messages = world.time_manager.advance_time_with_events(0, player_move=True)
    assert "标枪向你微笑。" in messages
    assert "[[c:#DDA0DD]]「初次见面！」[[/c]]" in messages
    assert "第一次遇到标枪。" in messages
    assert "在目的地遇到了[[c:#DDA0DD]]标枪[[/c]]。" in messages


def test_real_first_encounter_has_context_neutral_narration_and_colored_speech(world, monkeypatch):
    npc = world.npc_manager.shipgirls['enterprise']
    world.player.location = {'region': 'library', 'node': 'reading_room'}
    world.npc_manager.set_loc(npc.id, 'library', 'reading_room')
    npc.cflag['have_encountered'] = False
    monkeypatch.setattr(world.npc_manager, 'update_positions', lambda *args: [])
    messages = world.time_manager.advance_time_with_events(0, player_move=True)
    assert '第一次遇到企业。' in messages
    assert '企业认出指挥官，转向这边，抬手行了个干脆利落的军礼。' in messages
    assert any('[[c:' in text and '初次见面' in text and '企业' in text for text in messages)
    assert not any('港口的晨雾' in text or '泊位走向深处' in text for text in messages)


def test_say_chara_line_silent_when_no_scene():
    world = World()
    javelin = world.npc_manager.shipgirls["javelin"]
    ctx = CommandContext(world)
    say_chara_line(javelin, ctx, "no_such_action")
    assert ctx.result() == []


def test_shipgirl_no_longer_holds_lines():
    world = World()
    npc = world.npc_manager.shipgirls["javelin"]
    assert not hasattr(npc, "lines")
