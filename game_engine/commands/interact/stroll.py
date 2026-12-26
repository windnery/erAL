"""在公共步道上逐段散步，选项只提交路线，不信任前端的耗时和地点。"""
from contextlib import nullcontext

from game_engine.commands._commands import register_cmd
from game_engine.commands._common import favor_trust_proc, global_can, new_source, source_proc
from game_engine.commands._context import CommandContext
from game_engine.commands.interact.participation import available_companion
from game_engine.data_pipeline.common_src_modify import command_source
from game_engine.managers.MapManager import OPEN_NODES


def _paths(nodes, allowed, path):
    # 每条路线最多走三段，不重复绕圈。
    if len(path) > 1:
        yield path
    if len(path) == 4:
        return
    for node in nodes[path[-1]]['links']:
        if node in allowed and node not in path:
            yield from _paths(nodes, allowed, [*path, node])


def _routes(world, npc=None):
    player, clock, maps = world.player, world.time_manager, world.map_manager
    region, start = player.location['region'], player.location['node']
    allowed = OPEN_NODES.get(region, ())
    if (start not in allowed or world.is_training() or clock.weather == '雷雨'
            or player.get_stamina() <= 100 or player.is_energy_empty()):
        return
    if npc and (not global_can(player, npc) or npc.is_energy_empty() or npc.get_stamina() <= 100
                or npc.id in world.activity_manager.scheduled):
        return
    now = clock.get_total_minutes()
    umbrella = world.item_manager.has_item('umbrella')
    for path in _paths(maps.maps[region], allowed, [start]):
        steps, duration = [], 0
        for a, b in zip(path, path[1:]):
            segment = maps.find_path(region, a, region, b, umbrella=umbrella, start_minute=now + duration)
            if len(segment) != 1:
                break
            steps.append(segment[0])
            duration += segment[0]['time']
        else:
            if npc and not available_companion(world, npc, duration):
                continue
            names = ' → '.join(maps.get_node_name(region, n) for n in path)
            value = {'path': path, 'region': region, 'start': now, 'minutes': duration}
            if npc:
                value['target_id'] = npc.id
            yield {'key': '/'.join(path), 'name': f'{names}　{duration}分钟', 'value': value}, steps


def stroll_options(world, command, target_id):
    npc = None
    if command == 'stroll_together':
        if not isinstance(target_id, str) or not (npc := world.npc_manager.shipgirls.get(target_id)):
            return []
    choices = [opt for opt, _ in _routes(world, npc)]
    return choices + [{'key': 'return', 'name': '返回'}] if choices else []


def _can(world, npc=None):
    return next(_routes(world, npc), None) is not None


@register_cmd('stroll', '散步', '日常', can=_can, needs_target=False)
def stroll(world, option):
    return _walk(world, option, None)


@register_cmd('stroll_together', '一起散步', '日常', can=_can)
def together(world, option):
    if not isinstance(option, dict) or not isinstance(option.get('target_id'), str):
        return ''
    npc = world.npc_manager.shipgirls.get(option['target_id'])
    return _walk(world, option, npc) if npc else ''


def _walk(world, option, npc):
    for route, steps in _routes(world, npc):
        if option == route['value']:
            break
    else:
        return ''
    ctx = CommandContext(world)
    player = world.player
    ctx.say((f'和{npc.name}一起' if npc else '独自') + '散步。', route['name'])
    with world.activity_manager.host(npc.id) if npc else nullcontext():
        for step in steps:
            player.location.update(region=step['region'], node=step['node'])
            if npc:
                world.npc_manager.set_loc(npc.id, step['region'], step['node'])
            ctx.advance_time(step['time'])
            world.time_manager.journal.visit(world)
    minutes = ctx.elapsed_minutes
    for actor in ([player, npc] if npc else [player]):
        raw = {'happiness_source': minutes * 2}
        if actor is npc:
            raw['love_source'] = minutes * 2
        source = command_source(new_source(raw), actor, player, minutes, social=actor is npc)
        ctx.say_source(source, actor.name)
        source_proc(source, actor, actor, ctx, apply_mood=False)
        if actor is npc:
            favor_trust_proc(source, actor, ctx)
    return ctx.result()
