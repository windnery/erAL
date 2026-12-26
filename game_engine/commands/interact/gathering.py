"""指挥官参加同室正在进行的公开聚会，不得提前发放整场收益。"""
from game_engine.activities.gathering import MEETINGS
from game_engine.commands._commands import register_cmd
from game_engine.commands._common import favor_trust_proc, new_source, source_proc
from game_engine.commands._context import CommandContext
from game_engine.data_pipeline.common_src_modify import command_source
from game_engine.data_pipeline.social_source import with_group_source
from game_engine.utils.text_color import c_resource_delta


def can_join(world):
    return not world.is_training() and bool(world.activity_manager.gatherings.player_round())


@register_cmd('join_gathering', '参加聚会', '日常', can=can_join, needs_target=False)
def join_gathering(world, option=None):
    gatherings = world.activity_manager.gatherings
    remaining = gatherings.player_round()
    if world.is_training() or not remaining:
        return []
    ctx = CommandContext(world)
    player = world.player
    region = player.location['region']
    started = world.time_manager.get_total_minutes()
    venue = world.map_manager.get_current_loc(player)
    ctx.say(f'{player.name}参加了{MEETINGS[region][1]}。')
    with gatherings.attend(region) as (shared, extra):
        ctx.advance_time(remaining)
    guests = '、'.join(f'{world.npc_manager.shipgirls[sid].name} {minutes}分'
                      for sid, minutes in shared.items() if sid != player.id and minutes)
    world.time_manager.journal.record(started, f'gathering:{region}', venue,
                                      f'{MEETINGS[region][1]} · {remaining}分钟 · {guests}')
    for sid, minutes in shared.items():
        person = player if sid == player.id else world.npc_manager.shipgirls[sid]
        if person is player:
            ctx.recover(energy=2 * minutes)
            ctx.say_block('stamina', f'{person.name} {c_resource_delta("气力", 2 * minutes)}')
        source = command_source(new_source({'happiness_source': minutes * 4, 'passivity_source': minutes}),
                                person, player, minutes, social=True)
        source = with_group_source(source, extra[sid])
        ctx.say_source(source, f'{person.name}（{minutes}分钟）')
        source_proc(source, person, person, ctx, apply_mood=False)
        if person is not player:
            favor_trust_proc(source, person, ctx)
    return ctx.result()
