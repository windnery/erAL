"""饮品、日终素质、连续指令和离线测算的边界。"""
import json
import random

from config.chara_config import PLAYER_ID
from game_engine.data_pipeline.talent.talent2src import talent2src
from game_engine.commands._common import new_source
from tools.economy_sandbox import simulate


def test_drinks_each_apply_and_show_original_recovery(world, player):
    items = world.item_manager
    items.gain_items('caffe', 2)
    player.set_energy(player.get_max_energy() - 610)
    ok, result = items.use_items('caffe', 2)
    assert ok and not items.has_item('caffe')
    assert player.get_energy() == player.get_max_energy()
    assert sum('+600' in line for line in result) == 2


def test_mood_day_threshold_and_removed_traits(world, z23):
    z23.set_talent('morose', '1')
    z23.abl['intimacy_abl'] = 6
    z23.mark['pleasure_mark'] = 1
    for day, mood in enumerate([1, 0, 2, 1], start=1):
        world.time_manager.day = day
        z23.set_mood(mood)
        world.settle_day()
        assert z23.has_talent('morose') == (day < 4)
        assert ('阴郁的' in z23.get_talent_list()) == (day < 4)
    world.settle_day()
    assert z23.good_mood_days == 3
    assert z23.has_talent('relationship')
    saved = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert not world.save_manager.deserialize_world(saved)
    sg = world.npc_manager.shipgirls[z23.id]
    assert sg.good_mood_days == 3
    sg.set_talent('morose', '0')
    a, b = new_source({'happiness_source': 100}), new_source({'happiness_source': 100})
    talent2src(sg, a)
    sg.talent.pop('morose')
    talent2src(sg, b)
    assert a == b


def test_daily_relation_gets_one_entry(world, z23):
    z23.favor = z23.trust = 10000
    z23.abl['intimacy_abl'] = 8
    world.settle_day()
    world.settle_day()
    records = world.time_manager.get_calendar()['journal']
    assert len([r for r in records if '与Z23的关系变为' in r]) == 1


def test_session_participants_and_stale_roles(world, z23_nearby, monkeypatch):
    from game_engine.commands._commands import REGISTER_CONTINUOUS
    monkeypatch.setitem(REGISTER_CONTINUOUS, 'do_nothing', True)
    mgr = world.train_manager
    npc = z23_nearby.id
    mgr.new_train([PLAYER_ID, npc, npc], {PLAYER_ID: 100, npc: 10})
    assert mgr.train.targets == [npc]
    assert not mgr.add_continuous_cmd('do_nothing', [PLAYER_ID, PLAYER_ID], [npc])
    assert not mgr.add_continuous_cmd('do_nothing', [npc], [PLAYER_ID])
    assert not mgr.add_continuous_cmd('not_an_action', [PLAYER_ID], [npc])
    assert mgr.add_continuous_cmd('do_nothing', [PLAYER_ID], [npc])
    mgr.toggle_actor(npc)
    assert not mgr.train.continuous_commands
    mgr.toggle_target(PLAYER_ID)
    assert mgr.add_continuous_cmd('do_nothing', [npc], [PLAYER_ID])
    mgr.end_train()
    assert not world.is_training()


def test_proposals_cannot_change_game_randomness_or_salary(world):
    initial = (world.player.money, world.work_manager.works, world.work_manager.works_done)
    rng = random.getstate()
    baseline, pair, stipend, extra, away = simulate(days=80).values()
    assert random.getstate() == rng
    assert (world.player.money, world.work_manager.works, world.work_manager.works_done) == initial
    assert baseline['工作小时'] > pair['工作小时'] == stipend['工作小时']
    assert baseline['完工率百分比'] > extra['完工率百分比']
    assert round(away['净收入'] - baseline['净收入']) == 80
