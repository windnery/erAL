"""通过原有吃饭入口独自享用或分享自制料理。"""
from data.time.time_data import COMMAND_TIME_DATA
from game_engine.activities.daily import Eat
from game_engine.commands._context import CommandContext
from game_engine.commands.daily import (
    available_dishes,
    can_eat_player,
    regular_meal_location,
)
from game_engine.commands.interact.kitchen import recover_meal, settle_source
from game_engine.commands.interact.participation import can_invite
from game_engine.models.cooking import DISHES


def meal_options(world, command, target_id):
    """没有自制餐食或正加入已有活动时，保留原本的一键吃饭流程。"""
    together = command == 'eat_together'
    if together != isinstance(target_id, str) or not can_eat_player(world):
        return []
    portions = 2 if together else 1
    dishes = available_dishes(world, portions)
    if not dishes:
        return []
    guests = []
    if together:
        target = world.npc_manager.shipgirls.get(target_id)
        if not target or not can_invite(world, target, 'eat'):
            return []
        # 已选中一人，只在还有多余份数时考虑邀请其他人。
        if max(dishes.values()) > 2:
            loc = world.player.location
            guests = [{'id': npc.id, 'name': npc.name}
                      for npc in world.npc_manager.get_npcs_at(loc['region'], loc['node'])
                      if npc.id != target.id and can_invite(world, npc, 'eat')]
    minutes = COMMAND_TIME_DATA['eat']
    options = []
    if regular_meal_location(world):
        options.append({'key': 'regular', 'name': '日常餐点', 'time': minutes, 'value': target_id})
    for key, count in dishes.items():
        name = world.item_manager.get_item_name_by_id(key)
        options.append({
            'key': key, 'name': f'{name}（持有{count}份）', 'time': minutes,
            'value': {'dish_id': key, 'target_id': target_id, 'guest_ids': []},
            'player_name': world.player.name, 'servings': count, 'guests': guests if count > 2 else [],
        })
    return [*options, {'key': 'return', 'name': '返回'}]


def _participants(world, option, target):
    """按实际同室、用餐动机和日程重新检查每一名客人，失效时整单取消。"""
    ids = option.get('guest_ids')
    if not isinstance(ids, list) or any(not isinstance(item, str) for item in ids):
        return None
    if target is None:
        return [] if not ids and option.get('target_id') is None else None
    ids = [target.id, *ids]
    if len(ids) != len(set(ids)):
        return None
    guests = [world.npc_manager.shipgirls.get(key) for key in ids]
    if any(npc is None or not can_invite(world, npc, 'eat') for npc in guests):
        return None
    return guests


def serve_dish(world, option, target):
    """所有人同时开始同一餐，各扣一份。已开始的个人用餐绝不在这里重新结算。"""
    key = option.get('dish_id')
    if not isinstance(key, str) or key not in DISHES or not can_eat_player(world):
        return []
    guests = _participants(world, option, target)
    if guests is None or key not in available_dishes(world, len(guests) + 1):
        return []
    people = [world.player, *guests]
    if not world.item_manager.take_items({key: len(people)}):
        return []
    manager = world.activity_manager
    recipe, quality = DISHES[key]
    name = world.item_manager.get_item_name_by_id(key)
    ctx = CommandContext(world)
    who = '、'.join(c.name for c in people)
    ctx.say(f'{who}享用了{name}。')
    ctx.say_block('work', f'{name} -{len(people)}份（剩余{world.item_manager.items.get(key, 0)}份）')
    # 在普通正餐的基础上区分便当与热菜。所有人都从开餐时参加完整一餐。
    bonus = (1 if recipe.portable else 3) + 2 * quality
    minutes = COMMAND_TIME_DATA['eat']
    slot = manager.meal_slot()
    for chara in people:
        stamina, energy = Eat.resource_totals(chara)
        recover_meal(ctx, chara, stamina + chara.get_max_stamina() * bonus // 100,
                     energy + chara.get_max_energy() * bonus // 100)
    with manager.host(*(g.id for g in guests)):
        ctx.advance_time(minutes)
    # 开餐前已核实所有人的全程日程，席位固定，只统计实际领取餐食的参与者。
    extra_guest_minutes = max(0, len(people) - 2) * minutes
    world.npc_manager.social.record('eat', {guest.id: minutes for guest in guests})
    for chara in people:
        chara.hungry = 0
        if chara is not world.player:
            if slot is not None:
                manager.meal_history[chara.id] = slot
            manager.last_activities[chara.id] = 'eat'
        # 以同一位用餐者的家常档保底，额外品质不改变原有的共同用餐来源。
        passive = minutes if guests and chara is not world.player else 0
        settle_source(ctx, chara, extra_guest_minutes=extra_guest_minutes,
                      baseline={'happiness_source': 3 * minutes, 'passivity_source': passive},
                      happiness_source=(3 + quality) * minutes, passivity_source=passive)
    return ctx.result()
