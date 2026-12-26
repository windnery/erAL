"""桌游室、游戏厅和户外短时挑战的资格、操作及一次性结算。"""
from functools import partial

from game_engine.commands._commands import register_cmd
from game_engine.commands._common import favor_trust_proc, global_can, new_source, source_proc
from game_engine.commands._context import CommandContext
from game_engine.commands.interact.participation import available_companion
from game_engine.data_pipeline.common_src_modify import command_source
from game_engine.data_pipeline.mood.mood_calc import apply_activity_completion_mood
from game_engine.models.challenges import CHALLENGES, OUTDOOR_GAMES, ChallengeRound


def _ready(chara, spec):
    return chara.get_energy() > spec.energy and (
        not spec.stamina or chara.get_stamina() >= 100 + spec.stamina)


def _can(key, world, npc=None):
    spec = CHALLENGES[key]
    player, clock = world.player, world.time_manager
    location = (player.location['region'], player.location['node'])
    if world.is_training() or location not in spec.places or not _ready(player, spec):
        return False
    if key in OUTDOOR_GAMES and (clock.weather == '雷雨' or not 6 <= clock.hour < 19):
        return False
    return npc is None or (
        key in OUTDOOR_GAMES and global_can(player, npc) and _ready(npc, spec)
        and npc.id not in world.activity_manager.scheduled
        and available_companion(world, npc, spec.minutes)
    )


def _view(world, game, npc):
    return game.view(world.collection.best_score(game.key), npc.name if npc else '')


def open_challenge(world, command, target_id):
    if not isinstance(command, str):
        return None
    key = command.removesuffix('_together')
    together = key != command
    if key not in CHALLENGES or together != (target_id is not None):
        return None
    npc = world.npc_manager.shipgirls.get(target_id) if isinstance(target_id, str) else None
    if (together and npc is None) or not _can(key, world, npc):
        return None
    clock, manager = world.time_manager, world.command_manager
    game = manager.challenge_round
    if (not game or game.key != key or game.target_id != target_id
            or game.start != clock.get_total_minutes() or game.location != world.player.location):
        game = ChallengeRound(key, clock.get_total_minutes(), world.player.location, target_id)
        manager.challenge_round = game
    return _view(world, game, npc)


def _play(key, together, world, option=None):
    manager = world.command_manager
    game = manager.challenge_round
    if (not game or not isinstance(option, dict) or game.key != key
            or option.get('token') != game.token or option.get('target_id') != game.target_id
            or together != (game.target_id is not None)
            or world.time_manager.get_total_minutes() != game.start or world.player.location != game.location):
        return []
    npc = world.npc_manager.shipgirls.get(game.target_id)
    if (together and npc is None) or not _can(key, world, npc):
        return []
    if not game.play(option.get('action'), option.get('value')):
        return []
    if not game.outcome:
        return _view(world, game, npc)
    # 先摘除已结束的临时回合，避免重复提交或推进时间时重入。
    manager.challenge_round = None
    return _settle(world, game, npc)


def _settle(world, game, npc):
    spec = CHALLENGES[game.key]
    started = world.time_manager.get_total_minutes()
    venue = world.map_manager.get_current_loc(world.player)
    ctx = CommandContext(world)
    player = world.player
    people = [player, npc] if npc else [player]
    for chara in people:
        ctx.consume(spec.stamina, spec.energy, chara)
    with world.activity_manager.host(*([npc.id] if npc else [])):
        ctx.advance_time(spec.minutes)
    if game.outcome == '中止':
        ctx.say(f'中止了{spec.name}，本局不计成绩。')
        return ctx.result()

    ctx.say(*game.history)
    unit = '点' if game.key == 'card_game' else '分'
    other = f'，{npc.name} {game.opponent_score} 分' if npc else ''
    ctx.say(f'{spec.name}　{player.name} {game.score} {unit}{other}。本局{game.outcome}。')
    won = game.outcome in ('获胜', '过关')
    best = world.collection.record_challenge(game.key, game.score, won, world.time_manager.get_total_minutes())
    who = f'与{npc.name} · ' if npc else ''
    note = ' · 个人最好成绩' if best else ''
    world.time_manager.journal.record(started, f'action:{game.key}', venue,
                                      f'{who}{spec.name} · {game.score}{unit} · {game.outcome}{note}')
    if best:
        ctx.say('刷新了个人最好成绩！可在「收藏」的「挑战纪录」中回顾。')
    baseline = {'happiness_source': 2 * spec.minutes, 'achievement_source': spec.minutes}
    for chara in people:
        score = game.score if chara is player else game.opponent_score
        victory = won if chara is player else game.outcome == '落败'
        base = baseline.copy()
        base['achievement_source'] += (20 * score // spec.max_score) + (10 if victory else 0)
        if npc:
            base['happiness_source'] += spec.minutes
        source = command_source(new_source(base), chara, player, spec.minutes, social=npc is not None,
                                baseline=baseline)
        ctx.say_source(source, chara.name)
        source_proc(source, chara, chara, ctx, apply_mood=False)
        if chara is npc:
            favor_trust_proc(source, npc, ctx)
            apply_activity_completion_mood(npc)
    return ctx.result()


# 保留原桌游和街机活动，同一项户外挑战根据当前目标切换个人或双人入口。
for _key, _spec in CHALLENGES.items():
    register_cmd(_key, _spec.name, '日常', can=partial(_can, _key), needs_target=False,
                 frontend=True)(partial(_play, _key, False))
    if _key in OUTDOOR_GAMES:
        register_cmd(_key + '_together', _spec.name, '日常', can=partial(_can, _key),
                     frontend=True)(partial(_play, _key, True))
