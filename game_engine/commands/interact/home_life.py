"""生活指令共用全屏选项、库存复核、真实参与时间和结算。"""
from dataclasses import dataclass, field

from config.map_config import CAN_READ_LOC
from game_engine.activities.home_life import HomeTask, occupant
from game_engine.commands._commands import register_cmd
from game_engine.commands._common import global_can
from game_engine.commands._context import CommandContext
from game_engine.commands.interact.activity_together import _joinable
from game_engine.commands.interact.gifts import get_preference
from game_engine.commands.interact.kitchen import settle_source, recover_meal
from game_engine.commands.interact.participation import available_companion
from game_engine.data_pipeline.exp_calc import exp_calc
from game_engine.models.home_life import (
    BIRD_ACTIONS, BIRDS, CROPS, FURNITURE, GARDEN, GENRES, LIVING_ROOM, PLOTS, ROOMS, Plant, place,
)
from game_engine.models.schedule import first_schedule_offset
from game_engine.utils.text_color import c_resource_delta


PAIRS = {'clean_room': '打扫房间', 'garden': '园艺', 'animal_care': '动物角', 'reading': '选书阅读'}
HOME_MENUS = {**PAIRS, **{k + '_together': v for k, v in PAIRS.items()},
              'care_guest': '照料', 'handcraft': '手作与布置'}
# 成品、标准制作时间、消耗材料。家具完工后直接放置，避免重复扣除。
RECIPES = {
    'gift_bouquet': (25, {'gift_rose': 2, 'craft_kit': 1}),
    'tea_milk': (10, {'tea_black': 1, 'seasoning': 1}),
    'care_kit': (20, {'craft_kit': 1}),
    'shelf': (60, {'craft_kit': 3}),
    'bedding': (60, {'craft_kit': 4}),
}
CARE = {'water': ('递水', 5, 3), 'company': ('陪她休息', 15, 8), 'kit': ('使用护理包', 10, 15)}
BOOKS = {'novel': '放松心情', 'navigation': '累计读满120分钟获得1点工作经验',
         'magazine': '短时阅读，恢复少量气力', 'romance': '品读《霸道指挥官爱上我》'}


@dataclass
class Choice:
    key: str
    name: str
    minutes: int
    materials: dict = field(default_factory=dict)
    reason: str = ''


def _needs_care(world, npc):
    return (not world.command_manager.is_cmd_cooling_down('care_guest', npc)
            and (npc.is_resting() or npc.get_stamina() * 4 <= npc.get_max_stamina()
                 or npc.get_energy() * 4 <= npc.get_max_energy())
            and (npc.get_stamina() < npc.get_max_stamina() or npc.get_energy() < npc.get_max_energy()))


def _here(world, key, npc):
    loc, home = world.player.location, world.home_life
    room = place(loc)
    if world.is_training() or world.player.is_energy_empty() or room in home.busy:
        return False
    if key == 'clean_room':
        return room in ROOMS
    if key == 'garden':
        return room in PLOTS
    if key == 'animal_care':
        return room == BIRDS
    if key == 'handcraft':
        return room == LIVING_ROOM
    if key == 'reading':
        return ((room == LIVING_ROOM and 'shelf' in home.furniture)
                or (loc['node'] in CAN_READ_LOC.get(loc['region'], ()) and 7 <= world.time_manager.hour < 22))
    return key == 'care_guest' and npc and _needs_care(world, npc)


def _can(world, command, npc):
    key = command.removesuffix('_together')
    if (command.endswith('_together') or key == 'care_guest') != (npc is not None):
        return False
    if not _here(world, key, npc):
        return False
    if npc and (not global_can(world.player, npc) or npc.location != world.player.location
                or npc.cflag.get('unconscious') or npc.move_steps or npc.meal_trip
                or (npc.location['region'] == 'home' and not world.npc_manager.can_access_player_home(npc))):
        return False
    if key in ('clean_room', 'garden', 'animal_care'):
        active = occupant(world, key, place(world.player.location))
        if active:
            return npc is not None and npc.id == active and _joinable(world, npc, key)
    if key == 'care_guest' and npc.is_resting():
        return (not npc.is_working() and world.activity_manager.activities[npc.id].id == 'free'
                and world.activity_manager.will_activities[npc.id] == 'free')
    return npc is None or available_companion(world, npc, 1)


def _garden(world, room, now):
    plant = world.home_life.plant_at(room, now)
    menu = PLOTS[room]
    if plant is None:
        for seed, (name, required, product, amount) in CROPS.items():
            yield Choice(seed, f'{menu} · 种植{name}　生长{required // 60}小时，产出{amount}份', 15, {seed: 1})
        return
    name, required, product, amount = CROPS[plant.seed]
    label = f'{menu} · {name}　生长{plant.growth}/{required}分钟'
    if plant.mature:
        yield Choice('harvest', f'{label}　采收{amount + int(plant.fertilized)}份', 10)
        return
    rain = room == GARDEN and world.time_manager.weather in ('雨', '雷雨')
    wet = plant.wet_until - now
    reason = '雨水自动浇灌' if rain else (f'还可保湿{wet}分钟' if wet > 0 else '')
    yield Choice('water', f'{label}　浇水保湿12小时', 10, reason=reason)
    yield Choice('fertilize', '施肥　成熟后多收1份', 10, {'fertilizer': 1}, '已施肥' if plant.fertilized else '')


def _choices(world, key, room, now):
    home = world.home_life
    if key == 'garden':
        yield from _garden(world, room, now)
    elif key == 'clean_room':
        dirt = home.dirt(room, now)
        note = '　小睡恢复减少10%' if dirt >= 60 else ''
        yield Choice('sweep', f'打扫房间　整洁度{100 - dirt}/100{note}', 20, reason='已经很干净' if not dirt else '')
    elif key == 'animal_care':
        for action, name in BIRD_ACTIONS.items():
            reason = '今日已完成' if home.bird_visits.get(action) == now // 1440 else ''
            yield Choice(action, f'{name}　动物角累计照料{home.bird_minutes}分钟', 15,
                         {'bird_feed': 1} if action == 'feed' else {}, reason)
    elif key == 'care_guest':
        for action, (name, minutes, percent) in CARE.items():
            yield Choice(action, f'{name}　恢复{percent}%体力和气力', minutes, {'care_kit': 1} if action == 'kit' else {})
    elif key == 'handcraft':
        for result, (base, materials) in RECIPES.items():
            name = FURNITURE.get(result) or world.item_manager.get_item_name_by_id(result)
            detail = {'shelf': '　客厅可选书阅读', 'bedding': '　卧室小睡恢复增加10%'}.get(result, '')
            reason = '已布置' if result in home.furniture else ''
            minutes = (base * (10 - home.craft_level) + 9) // 10
            yield Choice(result, f'{name}{detail}　手作Lv.{home.craft_level}', minutes, materials, reason)
    elif key == 'reading':
        for action, name in GENRES.items():
            total = home.read_minutes.get(action, 0)
            yield Choice(action, f'{name}　{BOOKS[action]}　已读{total}分钟', 15 if action == 'magazine' else 30)


def _cost(key, action, minutes):
    if key == 'reading':
        return (minutes, 0) if action == 'magazine' else (0, minutes)
    return (2 if key == 'clean_room' else 1) * minutes, minutes


def _timing(world, npc, key, minutes, joining):
    if not npc:
        return True
    if not joining and not (key == 'care_guest' and npc.is_resting()):
        return available_companion(world, npc, minutes)
    home = world.npc_manager.shipgirls_db[npc.id]['location']
    return first_schedule_offset(npc, home, world.time_manager.get_total_minutes(), minutes) is None


def home_options(world, command, target_id=None):
    npc = world.npc_manager.shipgirls.get(target_id) if isinstance(target_id, str) else None
    if (target_id is not None and npc is None) or not _can(world, command, npc):
        return []
    key = command.removesuffix('_together')
    room = place(world.player.location)
    now = world.time_manager.get_total_minutes()
    manager = world.item_manager
    activity = world.activity_manager.activities[npc.id] if npc else None
    joining = isinstance(activity, HomeTask)
    choices = _choices(world, key, room, now)
    if joining:
        choices = [Choice(activity.action, '加入' + activity.activity_name, activity.duration)]
    result = []
    for row in choices:
        if npc and not joining and key in ('clean_room', 'garden'):
            row.minutes = (row.minutes * 2 + 2) // 3
        if not joining and room in (GARDEN, BIRDS) and world.time_manager.weather in ('雷雨', '雪'):
            row.reason = '雷雨和降雪期间暂停'
        if not _timing(world, npc, key, row.minutes, joining):
            row.reason = f'{npc.name}接下来有安排'
        if key == 'reading' and room != LIVING_ROOM and now % 1440 + row.minutes > 22 * 60:
            row.reason = '闭馆前时间不足'
        stamina, energy = _cost(key, row.key, row.minutes)
        detail = []
        for chara in [world.player] + ([npc] if npc and not joining and key != 'care_guest' else []):
            if min(chara.get_stamina() - stamina, chara.get_energy() - energy) <= row.minutes:
                row.reason = f'{chara.name}体力或气力不足'
            detail.append(chara.name + ' ' + ' '.join(c_resource_delta(label, -cost)
                          for label, cost in [('体力', stamina), ('气力', energy)] if cost))
        for item, qty in row.materials.items():
            owned = manager.items.get(item, 0)
            row.name += f'　{manager.get_item_name_by_id(item)} {owned}/{qty}'
            if owned < qty and not row.reason:
                row.reason = '材料不足，可在不知火商店采购'
        value = {'action': row.key, 'target_id': target_id, 'room': room, 'start': now,
                 'minutes': row.minutes, 'materials': row.materials, 'joining': joining}
        result.append({'key': row.key, 'name': row.name + (f'（{row.reason}）' if row.reason else ''),
                       'time': row.minutes, 'detail': None if row.reason else detail,
                       'disabled': bool(row.reason), 'value': value})
    return [*result, {'key': 'return', 'name': '返回'}]


def _finish_garden(ctx, action, room, now):
    home = ctx.world.home_life
    if action in CROPS:
        home.plants[room] = Plant(action, now)
        return f'种下了{CROPS[action][0]}，浇水后开始生长。'
    if action == 'water':
        home.water(room, now)
        return '完成了浇水。'
    plant = home.plant_at(room, now)
    if action == 'fertilize':
        plant.fertilized = True
        home.plants[room] = plant
        return '完成了施肥，成熟后多收1份。'
    name, _, item, count = CROPS[plant.seed]
    count += int(plant.fertilized)
    ctx.world.item_manager.gain_items(item, count)
    del home.plants[room]
    return f'采收了{name} ×{count}，已放入背包。'


def _complete(ctx, key, option, npc):
    world = ctx.world
    home = world.home_life
    now = world.time_manager.get_total_minutes()
    action, room = option['action'], option['room']
    if key == 'clean_room':
        home.cleaned[room] = now
        return '打扫了房间，整洁度恢复到100。'
    if key == 'garden':
        return _finish_garden(ctx, action, room, now)
    if key == 'animal_care':
        home.visit_birds(action, now, ctx.elapsed_minutes)
        return f'完成了{BIRD_ACTIONS[action]}。动物角已累计照料{home.bird_minutes}分钟。'
    if key == 'handcraft':
        home.craft_minutes += ctx.elapsed_minutes
        ctx.say_block('exp', f'手作累计{home.craft_minutes}分钟　熟练度Lv.{home.craft_level}')
        if action in FURNITURE:
            home.furniture.add(action)
            return f'制作并布置了{FURNITURE[action]}。'
        world.item_manager.gain_items(action)
        return f'制作了{world.item_manager.get_item_name_by_id(action)} ×1。'
    if key == 'care_guest':
        name, _, percent = CARE[action]
        recover_meal(ctx, npc, npc.get_max_stamina() * percent // 100, npc.get_max_energy() * percent // 100)
        if npc.get_stamina() == npc.get_max_stamina() and npc.get_energy() == npc.get_max_energy():
            npc.cflag['resting'] = False
        npc.set_cmd_cooldown('care_guest', now + 60)
        return f'通过「{name}」照料了{npc.name}。'
    before = home.read_minutes.get(action, 0)
    home.read_minutes[action] = after = before + ctx.elapsed_minutes
    if action == 'navigation' and after // 120 > before // 120:
        ctx.say_exp(exp_calc('work_exp', world.player))
    if action == 'magazine':
        for chara in (world.player, npc) if npc else (world.player,):
            recover_meal(ctx, chara, 0, ctx.elapsed_minutes)
    return f'阅读了{GENRES[action]}，累计{after}分钟。'


def _settle(ctx, chara, key, action, joining):
    minutes = ctx.elapsed_minutes
    base = {'happiness_source': minutes * 3, 'achievement_source': minutes * 2}
    effects = base.copy()
    if key == 'reading':
        if action == 'romance':
            effects['love_source'] = minutes * 2
        if action == 'novel':
            effects['happiness_source'] += minutes * 2
        if chara is not ctx.world.player:
            taste = get_preference(chara.id, 'gift_book')
            effects['happiness_source'] += minutes * {'like': 2, 'neutral': 0, 'dislike': -1}[taste]
    elif key == 'care_guest':
        effects['love_source'] = minutes * 4
    elif key == 'animal_care':
        effects['happiness_source'] += minutes * 2
    settle_source(ctx, chara, baseline=base, completion_mood=not joining, **effects)


def _execute(world, command, option):
    if not isinstance(option, dict):
        return []
    # 只消费本次从真实状态重新计算的材料。地点、时间、目标或原活动变化都会使旧菜单失效。
    value = next((row['value'] for row in home_options(world, command, option.get('target_id'))
                  if not row.get('disabled') and row.get('value') == option), None)
    if not value:
        return []
    ctx, manager, home = CommandContext(world), world.item_manager, world.home_life
    key = command.removesuffix('_together')
    npc = world.npc_manager.shipgirls.get(value['target_id'])
    minutes, room = value['minutes'], value['room']
    materials = value['materials']
    if materials:
        if not manager.take_items(materials):
            return []
        ctx.say_block('work', '消耗了' + '、'.join(
            f'{manager.get_item_name_by_id(item)} ×{qty}' for item, qty in materials.items()))
    cost = _cost(key, value['action'], minutes)
    ctx.consume(*cost)
    if npc and not value['joining'] and key != 'care_guest':
        ctx.consume(*cost, npc)
    home.busy.add(room)
    try:
        with world.activity_manager.host(*((npc.id,) if npc else ())):
            ctx.advance_time(minutes)
    finally:
        home.busy.discard(room)
    participants = [world.player, npc] if npc else [world.player]
    who = '和'.join(c.name for c in participants) if key != 'care_guest' else world.player.name
    # 中途加入由原活动在正常完成时更改共享环境，避免重复收获和心情判定。
    if value['joining']:
        ctx.say(f'{who}一起完成了{HOME_MENUS[command]}。')
    else:
        ctx.say(who + _complete(ctx, key, value, npc))
    for chara in participants:
        _settle(ctx, chara, key, value['action'], value['joining'])
    return ctx.result()


def _register(command, name):
    def can(world, npc=None):
        return _can(world, command, npc)

    targeted = command.endswith('_together') or command == 'care_guest'

    @register_cmd(command, name, '日常', can=can, needs_target=targeted)
    def execute(world, option=None):
        return _execute(world, command, option)


for _key, _name in HOME_MENUS.items():
    _register(_key, _name)
