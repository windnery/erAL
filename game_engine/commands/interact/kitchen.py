"""玩家发起的做饭和泡茶，复用同室邀请、库存与统一结算。"""
from game_engine.commands._commands import register_cmd
from game_engine.commands._common import (
    favor_trust_proc,
    global_can,
    new_source,
    source_proc,
)
from game_engine.commands._context import CommandContext
from game_engine.commands.interact.participation import available_companion
from game_engine.data_pipeline.common_src_modify import command_source
from game_engine.data_pipeline.social_source import with_group_source
from game_engine.data_pipeline.exp_calc import exp_calc
from game_engine.data_pipeline.mood.mood_calc import apply_activity_completion_mood
from game_engine.models.cooking import DISHES, RECIPES, dish_quality, plan_ingredients
from game_engine.models.refreshment import PRODUCTS
from game_engine.utils.text_color import c_resource_delta

TEAS = {'tea_black': PRODUCTS['black_tea'], 'tea_milk': PRODUCTS['milk_tea']}
TEA_ROOMS = {('home', 'living_room'), ('royal_dorm', 'common_hall'), ('dragon_empiry_dorm', 'common_hall')}


def _in_kitchen(world):
    loc = world.player.location
    return ((loc['region'], loc['node']) == ('home', 'kitchen')
            or (loc['region'].endswith('_dorm') and loc['node'] == 'common_kitchen'))


def can_cook(world, npc=None):
    return (not world.is_training() and _in_kitchen(world)
            and (npc is None or available_companion(world, npc, min(r.minutes for r in RECIPES.values()))))


def can_brew(world, npc=None):
    loc = world.player.location
    return (not world.is_training() and (_in_kitchen(world) or (loc['region'], loc['node']) in TEA_ROOMS)
            and (npc is None or available_companion(world, npc, min(t.minutes for t in TEAS.values()))))


def _costs(player, recipe, npc):
    """协助者承担约三分之一的消耗，总量不变。"""
    stamina, energy = recipe.stamina_cost, recipe.energy_cost
    if npc is None:
        return [(player, stamina, energy)]
    share_s, share_e = stamina // 3, energy // 3
    return [(player, stamina - share_s, energy - share_e), (npc, share_s, share_e)]


def _material_names(manager, used):
    return '、'.join(f'{manager.get_item_name_by_id(k)}×{n}' for k, n in used.items())


def _recipes(world, npc):
    manager, player = world.item_manager, world.player
    level = player.get_abl('cooking_abl')
    if npc:
        level = max(level, npc.get_abl('cooking_abl')) + 1
    for recipe in RECIPES.values():
        costs = _costs(player, recipe, npc)
        reason = ''
        if npc and not available_companion(world, npc, recipe.minutes):
            reason = f'{npc.name}接下来有安排'
        for chara, stamina, energy in costs:
            # 留出完整制作期间可能发生的疲倦消耗，避免耗尽后仍发放整份成品。
            if min(chara.get_stamina() - stamina, chara.get_energy() - energy) <= recipe.minutes:
                reason = f'{chara.name}需要休息'
                break
        previous = None
        for fine in (False, True):
            items = plan_ingredients(recipe, manager.items, fine)
            if fine and previous == items:
                continue
            previous = items
            label = f'{recipe.name} ×{recipe.servings}'
            value = None
            if items is None:
                reason = '食材不足'
                materials = recipe.ingredients
            else:
                materials = items
                quality = dish_quality(items, level)
                dish_id = f'dish_{recipe.id}_{quality}'
                label = f'{manager.get_item_name_by_id(dish_id)} ×{recipe.servings}'
                value = {'dish_id': dish_id, 'materials': items, 'target_id': npc.id if npc else None}
            label += '　' + _material_names(manager, materials)
            if reason:
                label += f'（{reason}）'
            detail = [f'{chara.name} {c_resource_delta("体力", -stamina)} {c_resource_delta("气力", -energy)}'
                      for chara, stamina, energy in costs]
            yield {'key': recipe.id + ('_fine' if fine else ''), 'name': label, 'time': recipe.minutes,
                   'value': value, 'disabled': bool(reason), 'missing': items is None,
                   'detail': None if reason else detail}


def _teas(world, npc):
    count = 2 if npc else 1
    for key, tea in TEAS.items():
        stock = world.item_manager.items.get(key, 0)
        name = f'{tea.name} ×{count}　{world.item_manager.get_item_name_by_id(key)} 持有{stock}份'
        reason = ''
        if stock < count:
            reason = '原料不足'
        elif npc and not available_companion(world, npc, tea.minutes):
            reason = f'{npc.name}接下来有安排'
        if reason:
            name += f'（{reason}）'
        yield {'key': key, 'name': name, 'time': tea.minutes, 'disabled': bool(reason), 'missing': stock < count,
               'value': {'tea_id': key, 'target_id': npc.id if npc else None}}


def kitchen_options(world, command, target_id=None):
    """菜单及实际执行共享资格、原料和品质计算，返回时不预扣资源。"""
    if command.endswith('_together') != isinstance(target_id, str):
        return []
    npc = None
    if target_id is not None:
        npc = world.npc_manager.shipgirls.get(target_id) if isinstance(target_id, str) else None
        if npc is None or not global_can(world.player, npc):
            return []
    can, choices = (can_cook, _recipes) if command in ('cook', 'cook_together') else (can_brew, _teas)
    if not can(world, npc):
        return []
    return [*choices(world, npc), {'key': 'return', 'name': '返回'}]


def settle_source(ctx, chara, *, extra_guest_minutes=0, baseline=None, completion_mood=True, **effects):
    """每个参与人独立结算，舰娘关系从同一份来源转换，正常完成只判定一次心情。"""
    player = ctx.world.player
    source = command_source(new_source(effects), chara, player, ctx.elapsed_minutes, social=True, baseline=baseline)
    source = with_group_source(source, extra_guest_minutes)
    ctx.say_source(source, chara.name)
    source_proc(source, player, chara, ctx, apply_mood=False)
    if chara is not player:
        favor_trust_proc(source, chara, ctx)
        if completion_mood:
            apply_activity_completion_mood(chara)


def recover_meal(ctx, chara, stamina, energy):
    """满值也按本轮原始恢复量显示。"""
    chara.set_stamina(chara.get_stamina() + stamina)
    chara.set_energy(chara.get_energy() + energy)
    changes = [c_resource_delta(name, value) for name, value in (('体力', stamina), ('气力', energy)) if value]
    if changes:
        ctx.say_block('stamina', chara.name + ' ' + ' '.join(changes))


def _execute(world, command, option):
    if not isinstance(option, dict):
        return []
    target_id = option.get('target_id')
    # 不允许在预览后改扣另一种品质的材料，数量只采纳重新生成的有效选项。
    choice = next((row for row in kitchen_options(world, command, target_id)
                   if not row.get('disabled') and row.get('value') == option), None)
    if not choice:
        return []
    value = choice['value']
    ctx, manager, player = CommandContext(world), world.item_manager, world.player
    npc = world.npc_manager.shipgirls.get(target_id)
    participants = [player, npc] if npc else [player]
    guest_ids = (npc.id,) if npc else ()
    who = '和'.join(c.name for c in participants)
    if 'dish_id' in value:
        dish_id = value['dish_id']
        recipe = DISHES[dish_id][0]
        if not manager.take_items(value['materials']):
            return []
        ctx.say(f'{who}做好了{manager.get_item_name_by_id(dish_id)}，共{recipe.servings}份。')
        ctx.say_block('work', '消耗了' + _material_names(manager, value['materials']))
        for chara, stamina, energy in _costs(player, recipe, npc):
            ctx.consume(stamina, energy, chara)
        with world.activity_manager.host(*guest_ids):
            ctx.advance_time(recipe.minutes)
        manager.gain_items(dish_id, recipe.servings)
        for chara in participants:
            ctx.say_exp(exp_calc('cooking_exp', chara))
            settle_source(ctx, chara, achievement_source=recipe.minutes * 3,
                          baseline={'achievement_source': recipe.minutes * 3, 'happiness_source': recipe.minutes},
                          happiness_source=recipe.minutes * (2 if npc else 1))
    else:
        tea_id = value['tea_id']
        tea = TEAS[tea_id]
        if not manager.take_items({tea_id: len(participants)}):
            return []
        ctx.say(f'{who}喝了刚泡好的{tea.name}。')
        ctx.say_block('work', f'消耗了{manager.get_item_name_by_id(tea_id)}×{len(participants)}')
        for chara in participants:
            recover_meal(ctx, chara, *tea.resource_totals(chara))
        with world.activity_manager.host(*guest_ids):
            ctx.advance_time(tea.minutes)
        for chara in participants:
            preferred = chara.id in tea.preferred_ids
            if preferred:
                ctx.say(f'{tea.name}很合{chara.name}的口味。')
            settle_source(ctx, chara, baseline={'happiness_source': tea.minutes * 3},
                          happiness_source=tea.minutes * (5 if preferred else 3))
    return ctx.result()


@register_cmd('cook', '做饭', '日常', can=can_cook, needs_target=False)
def cook(world, option=None):
    return _execute(world, 'cook', option)


@register_cmd('cook_together', '做饭', '日常', can=can_cook)
def cook_together(world, option=None):
    return _execute(world, 'cook_together', option)


@register_cmd('brew_tea', '泡茶', '日常', can=can_brew, needs_target=False)
def brew_tea(world, option=None):
    return _execute(world, 'brew_tea', option)


@register_cmd('brew_tea_together', '泡茶', '日常', can=can_brew)
def brew_tea_together(world, option=None):
    return _execute(world, 'brew_tea_together', option)
