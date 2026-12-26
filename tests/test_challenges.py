"""验证挑战的真实菜单入口、服务端判分、一次性结算与收藏存读档。"""
import json

import pytest

from game_engine.models.challenges import CHALLENGES, ChallengeRound, card_points


def place(world, key, npc=None):
    region, node = next(iter(CHALLENGES[key].places))
    world.time_manager.hour, world.time_manager.minute = 12, 0
    world.player.location = {'region': region, 'node': node}
    if npc:
        npc.schedule['works'] = npc.schedule['activities'] = []
        npc.move_steps.clear()
        world.npc_manager.set_loc(npc.id, region, node)
    for chara in [world.player] + ([npc] if npc else []):
        chara.set_stamina(1000)
        chara.set_energy(1000)
    return world.command_manager


def play(cm, key, view, action, value=None, target=None):
    return cm.do_cmd(key, {'action': action, 'token': view['token'], 'target_id': target,
                           'value': value, 'score': 99999})


def test_cards_rules_and_replay(world):
    assert card_points(['A', 'A', '9']) == 21 and card_points(['A', 'K', '6']) == 17
    key = 'card_game'
    cm = place(world, key)
    preview = cm.open_challenge(key)
    assert not preview['hand'] and not preview['dealer']
    game = play(cm, key, preview, 'start')
    assert len(game['hand']) == 2 and len(game['dealer']) == 1 and 'deck' not in game
    assert not play(cm, key, preview, 'stand')
    state = cm.challenge_round
    state.hand, state.dealer, state.deck = ['6', '8'], ['8', '7'], ['5', '3']
    game = play(cm, key, game, 'hit')
    assert game['points'] == 17 and len(game['hand']) == 3
    result = play(cm, key, game, 'stand')
    assert '落败' in ' '.join(result) and state.opponent_score == 20
    assert not play(cm, key, game, 'stand')
    assert world.time_manager.get_total_minutes() == 730 and world.player.get_energy() == 990
    assert world.collection.best_score(key) == 17
    assert any('17点' in row and '个人最好成绩' in row for row in world.time_manager.get_calendar()['journal'])


@pytest.mark.parametrize('hand,dealer,draw,outcome,score', [
    (['9', 'K'], ['9', '9'], '4', '落败', 0),
    (['8', 'Q'], ['A', 'K'], '3', '平局', 21),
    (['9', 'J'], ['9', 'Q'], '2', '获胜', 21),
])
def test_cards_bust_tie_win(hand, dealer, draw, outcome, score):
    game = ChallengeRound('card_game', 0, {}, None)
    game.play('start')
    game.hand, game.dealer, game.deck = hand, dealer, [draw]
    assert game.play('hit')
    assert game.outcome == outcome and game.score == score
    assert not game.play('stand')


def test_arcade_challenge_and_collection_roundtrip(world):
    key = 'signal_game'
    cm = place(world, key)
    assert {'arcade', key, 'claw_machine'} <= {c['key'] for c in cm.get_act_com()}
    assert world.set_collection_goal('records', key)
    view = play(cm, key, cm.open_challenge(key), 'start')
    for steps in (3, 4, 5):
        assert len(view['sequence']) == steps
        assert not play(cm, key, view, 'repeat', [True] * steps)
        assert not play(cm, key, view, 'repeat', [4])
        view = play(cm, key, view, 'repeat', view['sequence'])
    assert '过关' in ' '.join(view)
    assert world.player.get_energy() == 980 and world.player.get_stamina() == 990
    assert world.time_manager.get_total_minutes() == 730
    saved = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(saved) is None
    data = world.get_collections()
    record = next(item for item in data['records'] if item['id'] == key)
    assert record['best'] == 150 and record['wins'] == record['count'] == 1
    assert record['best_minute'] == record['first_minute'] == 730
    assert data['goal'] == {'kind': 'records', 'id': key}
    assert not world.set_collection_goal('fish', key)
    assert world.set_collection_goal('', '')
    assert world.get_collections()['goal'] is None
    assert not world.collection.record_challenge(key, 150, True, 777)
    assert world.collection.serialize()['records'][key]['best_minute'] == 730
    saved['data']['collection']['records'][key]['wins'] = 12
    assert world.save_manager.deserialize_world(saved) is None
    assert world.collection.best_score(key) is None
    saved['data']['collection'] = {'fish': {}, 'plush': {}}
    assert world.save_manager.deserialize_world(saved) is None
    assert world.get_collections()['goal'] is None
    assert world.collection.serialize() == {'fish': {}, 'plush': {}}


@pytest.mark.parametrize('key', ['ring_toss', 'stone_stack'])
@pytest.mark.parametrize('together', [False, True])
def test_outdoor_challenges(world, z23, key, together):
    cm = place(world, key, z23)
    target = z23.id if together else None
    command = key + '_together' if together else key
    assert [c['key'] for c in cm.get_act_com(target) if c['key'].startswith(key)] == [command]
    view = play(cm, command, cm.open_challenge(command, target), 'start', target=target)
    for i in range(5):
        for invalid in (0, True, 10, '1'):
            assert not play(cm, command, view, 'place', invalid, target)
        view = play(cm, command, view, 'place', view['target'] - view['wind'], target)
    assert world.collection.best_score(key) == 50
    assert world.player.get_energy() == 990
    assert world.time_manager.get_total_minutes() == 730
    if together:
        assert z23.get_energy() == 990 and z23.name in ' '.join(view)
        assert z23.id not in world.activity_manager.hosted_guests
    else:
        assert '过关' in ' '.join(view)


def test_outdoor_schedules_stale_and_interrupted(world, z23):
    cm = place(world, 'ring_toss', z23)
    key = 'ring_toss_together'
    preview = cm.open_challenge(key, z23.id)
    z23.schedule['activities'] = [{'time': {'start': [12, 5], 'end': [12, 20]},
                                   'location': dict(z23.location)}]
    assert not cm.open_challenge(key, z23.id)
    assert not play(cm, key, preview, 'start', target=z23.id)
    assert 'ring_toss' not in {c['key'] for c in cm.get_act_com(z23.id)}
    z23.schedule['activities'] = []
    game = play(cm, key, preview, 'start', target=z23.id)
    old = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(old) is None
    assert not play(cm, key, game, 'place', 5, z23.id)
    game = play(cm, 'ring_toss', cm.open_challenge('ring_toss'), 'start')
    world.time_manager.advance_time(1)
    assert not play(cm, 'ring_toss', game, 'place', 1)
    game = play(cm, 'ring_toss', cm.open_challenge('ring_toss'), 'start')
    assert play(cm, 'ring_toss', game, 'quit')
    assert not play(cm, 'ring_toss', game, 'quit')
    assert world.time_manager.get_total_minutes() == 731
    assert world.collection.best_score('ring_toss') is None
    assert 'action:ring_toss' not in world.time_manager.journal.firsts
