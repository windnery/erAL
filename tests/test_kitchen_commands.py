"""备菜、协助、茶会与成品聚餐通过实际指令和库存结算。"""
import json
import re
from copy import deepcopy
from dataclasses import replace

import pytest

from game_engine.models.cooking import RECIPES
from game_engine.models.refreshment import PRODUCTS
from game_engine.utils.text_color import c_resource_delta


def _place(world, region='royal_dorm', node='common_kitchen'):
    world.time_manager.hour, world.time_manager.minute = 11, 10
    world.player.location = {'region': region, 'node': node}
    guests = [world.npc_manager.shipgirls[key] for key in ('Z23', 'javelin', 'takao')]
    for npc in guests:
        world.npc_manager.set_loc(npc.id, region, node)
        npc.cflag['have_encountered'] = True
        if region == 'home':
            npc.cflag['following'] = True
    for chara in [world.player, *guests]:
        chara.hungry = 220
        chara.set_stamina(500)
        chara.set_energy(500)
    return guests


def _choice(world, command, key, target=None):
    options = world.command_manager.get_cmd_options(command, target)
    return next(row for row in options if row['key'] == key)


def _state(world):
    return (world.time_manager.get_total_minutes(), world.item_manager.items.copy(), world.player.get_money(),
            [(c.get_stamina(), c.get_energy(), c.hungry, c.exp.copy(), c.palam.copy())
             for c in (world.player, world.npc_manager.shipgirls['Z23'])])


def _schedule_soon(npc):
    npc.schedule['activities'] = [{
        'time': {'start': [11, 30], 'end': [12, 0]},
        'location': {'region': 'office', 'node': 'desk'}, 'desc': '值班',
    }]


def _happiness(result, chara):
    lines = next(block['lines'] for block in result.blocks if block['kind'] == 'source')
    row = next(line for line in lines if line.startswith(chara.name + ' '))
    return int(re.search(r'欢乐\((\d+)\)', row).group(1)), chara.palam['kindness_palam']


def test_dish_quality_preserved_for_every_diner(world):
    target, other, _ = _place(world)
    world.player.abl['talk_abl'] = 4
    saved = json.dumps(world.save_manager.serialize_world())
    scores = []
    for quality in range(3):
        assert world.save_manager.deserialize_world(json.loads(saved)) is None
        dish = f'dish_picnic_box_{quality}'
        world.item_manager.items = {dish: 3}
        order = _choice(world, 'eat_together', dish, target.id)['value']
        order['guest_ids'] = [other.id]
        result = world.command_manager.do_cmd('eat_together', order)
        people = (world.player, world.npc_manager.shipgirls[target.id], world.npc_manager.shipgirls[other.id])
        scores.append([_happiness(result, chara) for chara in people])
    for basic, good, best in zip(*scores):
        assert basic[0] < good[0] < best[0]
        assert basic[1] < good[1] < best[1]


def test_tea_preference_keeps_personal_bonus_after_floor(world, monkeypatch):
    from game_engine.commands.interact.kitchen import TEAS

    _, npc, _ = _place(world)
    world.player.abl['talk_abl'] = 4
    world.item_manager.items = {'tea_black': 2}
    saved = json.dumps(world.save_manager.serialize_world())
    tea = TEAS['tea_black']
    assert npc.id in tea.preferred_ids
    scores = []
    for product in (replace(tea, preferred_ids=()), tea):
        assert world.save_manager.deserialize_world(json.loads(saved)) is None
        monkeypatch.setitem(TEAS, 'tea_black', product)
        order = _choice(world, 'brew_tea_together', 'tea_black', npc.id)['value']
        result = world.command_manager.do_cmd('brew_tea_together', order)
        scores.append((_happiness(result, world.player), _happiness(result, world.npc_manager.shipgirls[npc.id])))
    assert scores[0][0] == scores[1][0]
    assert all(a < b for a, b in zip(scores[0][1], scores[1][1]))


def test_cooking_together_preserves_cooperation_bonus(world):
    target, *_ = _place(world)
    recipe = RECIPES['rice_box']
    world.item_manager.items = dict(recipe.ingredients)
    saved = json.dumps(world.save_manager.serialize_world())
    solo = world.command_manager.do_cmd('cook', _choice(world, 'cook', recipe.id)['value'])
    solo_score = _happiness(solo, world.player)
    assert world.save_manager.deserialize_world(json.loads(saved)) is None
    order = _choice(world, 'cook_together', recipe.id, target.id)['value']
    joint = world.command_manager.do_cmd('cook_together', order)
    joint_score = _happiness(joint, world.player)
    assert joint_score[0] == solo_score[0] + recipe.minutes
    assert joint_score[1] > solo_score[1]


@pytest.mark.parametrize('recipe_id', RECIPES)
def test_cook_actual_materials_time_costs_and_level(world, recipe_id):
    _place(world, 'home', 'kitchen')
    recipe = RECIPES[recipe_id]
    world.item_manager.items = dict(recipe.ingredients)
    menu = _choice(world, 'cook', recipe_id)
    assert menu['value']['materials'] == recipe.ingredients
    assert c_resource_delta('体力', -recipe.stamina_cost) in menu['detail'][0]
    before = world.time_manager.get_total_minutes()
    result = world.command_manager.do_cmd('cook', menu['value'])
    assert result
    assert world.time_manager.get_total_minutes() - before == recipe.minutes
    assert world.item_manager.items == {f'dish_{recipe_id}_0': recipe.servings}
    assert world.player.get_stamina() == 500 - recipe.stamina_cost
    assert world.player.get_energy() == 500 - recipe.energy_cost
    assert world.player.get_exp('cooking_exp') == 1
    assert any('达成(' in line for line in result)
    assert any('料理经验+1' in line for line in result)
    world.settle_day(sleep=True)
    assert world.player.get_abl('cooking_abl') == 1


def test_cook_companion_shares_cost_and_learns_once(world, monkeypatch):
    npc, *_ = _place(world)
    calls = []
    monkeypatch.setattr('game_engine.commands.interact.kitchen.apply_activity_completion_mood',
                        lambda guest: calls.append(guest.id))
    npc.set_abl('cooking_abl', 1)
    world.item_manager.items = {'rice': 2, 'vegetable': 2}
    cm = world.command_manager
    rows = [row for row in cm.get_act_com(npc.id) if row['name'] == '做饭']
    assert len(rows) == 1 and rows[0]['key'] == 'cook_together'
    value = _choice(world, 'cook_together', 'rice_box', npc.id)['value']
    assert value['dish_id'] == 'dish_rice_box_1'
    result = cm.do_cmd('cook_together', value)
    assert any('美味' in line for line in result)
    assert calls == [npc.id] and npc.location == world.player.location
    assert world.item_manager.items == {'rice': 1, 'vegetable': 1, 'dish_rice_box_1': 2}
    assert world.player.get_stamina() + npc.get_stamina() == 1000 - 18
    assert world.player.get_energy() + npc.get_energy() == 1000 - 25
    assert world.player.get_exp('cooking_exp') == npc.get_exp('cooking_exp') == 1
    assert not world.activity_manager.hosted_guests


def test_stale_ingredient_selection_never_substitutes_pricier_stock(world):
    _place(world)
    manager = world.item_manager
    manager.items = {'rice': 1, 'rice_fine': 1, 'vegetable': 1, 'vegetable_fine': 1}
    plain = _choice(world, 'cook', 'rice_box')['value']
    fine = _choice(world, 'cook', 'rice_box_fine')['value']
    assert fine['dish_id'] == 'dish_rice_box_2'
    manager.take_items({'rice': 1})
    before = _state(world)
    assert not world.command_manager.do_cmd('cook', plain)
    assert not world.command_manager.do_cmd('cook', {**fine, 'materials': {}})
    assert _state(world) == before
    assert world.command_manager.do_cmd('cook', fine)
    assert manager.items == {'vegetable': 1, 'dish_rice_box_2': 2}


def test_kitchen_menu_cannot_override_resources_location_or_schedule(world):
    npc, *_ = _place(world)
    world.item_manager.items = dict(RECIPES['picnic_box'].ingredients)
    cm = world.command_manager
    value = _choice(world, 'cook_together', 'picnic_box', npc.id)['value']
    _schedule_soon(npc)
    assert _choice(world, 'cook_together', 'picnic_box', npc.id)['disabled']
    assert not _choice(world, 'cook_together', 'rice_box', npc.id)['disabled']
    before = _state(world)
    assert not cm.do_cmd('cook_together', value)
    assert not cm.do_cmd('cook', value)
    assert not cm.do_cmd('cook_together', npc.id)
    assert _state(world) == before
    solo = _choice(world, 'cook', 'picnic_box')['value']
    world.player.set_stamina(30)
    assert not cm.do_cmd('cook', solo)
    world.player.set_stamina(500)
    world.player.location['node'] = 'common_hall'
    assert not cm.get_cmd_options('cook')
    assert not cm.do_cmd('cook', solo)
    assert _state(world) == before


@pytest.mark.parametrize('region,node,tea,product', [
    ('home', 'living_room', 'tea_black', 'black_tea'),
    ('dragon_empiry_dorm', 'common_hall', 'tea_milk', 'milk_tea'),
    ('royal_dorm', 'common_hall', 'tea_black', 'black_tea'),
    ('sakura_dorm', 'common_kitchen', 'tea_milk', 'milk_tea'),
])
def test_tea_treat_uses_real_preferences_and_one_packet_each(world, region, node, tea, product, monkeypatch):
    _, npc, _ = _place(world, region, node)
    world.player.hungry = npc.hungry = 0
    world.player.set_energy(world.player.get_max_energy())
    world.item_manager.items = {tea: 1}
    cm = world.command_manager
    assert _choice(world, 'brew_tea_together', tea, npc.id)['disabled']
    assert not _choice(world, 'brew_tea', tea)['disabled']
    world.item_manager.gain_items(tea)
    calls = []
    monkeypatch.setattr('game_engine.commands.interact.kitchen.apply_activity_completion_mood',
                        lambda guest: calls.append(guest.id))
    value = _choice(world, 'brew_tea_together', tea, npc.id)['value']
    before = world.time_manager.get_total_minutes()
    result = cm.do_cmd('brew_tea_together', value)
    drink = PRODUCTS[product]
    assert world.time_manager.get_total_minutes() - before == drink.minutes
    assert any('合标枪的口味' in line for line in result)
    assert any(c_resource_delta('气力', drink.resource_totals(world.player)[1]) in line for line in result)
    assert npc.get_energy() == 500 + drink.resource_totals(npc)[1]
    assert not world.item_manager.items and calls == [npc.id]


def test_tea_alone_never_consumes_a_guests_portion(world):
    _place(world)
    world.item_manager.items = {'tea_black': 2}
    cm = world.command_manager
    assert cm.do_cmd('brew_tea', _choice(world, 'brew_tea', 'tea_black')['value'])
    assert world.item_manager.items == {'tea_black': 1}
    assert world.player.get_energy() == 500 + PRODUCTS['black_tea'].resource_totals(world.player)[1]


def test_group_meal_after_save_counts_actual_people_once(world, monkeypatch):
    # 同行者全程跟随做饭和移动，空闲的其他人仍可自行安排活动。
    for guest in _place(world):
        guest.cflag['following'] = True
    world.item_manager.items = dict(RECIPES['picnic_box'].ingredients)
    cm = world.command_manager
    assert cm.do_cmd('cook', _choice(world, 'cook', 'picnic_box')['value'])
    data = json.loads(json.dumps(world.save_manager.serialize_world()))
    assert world.save_manager.deserialize_world(data) is None
    for command, destination in [('leave', 'park'), ('move', 'lawn')]:
        cm.do_cmd(command, destination)
        if world.event_manager.pending_choice:
            world.event_manager.choose_option('continue_to_end')
        assert not world.movement_manager.session
    target, extra, other = (world.npc_manager.shipgirls[key] for key in ('Z23', 'javelin', 'takao'))
    assert world.player.location == {'region': 'park', 'node': 'lawn'}
    assert all(g.location == world.player.location for g in (target, extra, other))
    prior = {c.id: (c.get_stamina(), c.get_energy()) for c in (world.player, target, extra, other)}
    dish = 'dish_picnic_box_0'
    option = _choice(world, 'eat_together', dish, target.id)
    assert {g['id'] for g in option['guests']} >= {extra.id, other.id}
    calls = []
    monkeypatch.setattr('game_engine.commands.interact.kitchen.apply_activity_completion_mood',
                        lambda guest: calls.append(guest.id))
    before = world.time_manager.get_total_minutes()
    slot = world.activity_manager.meal_slot()
    result = cm.do_cmd('eat_together', {**option['value'], 'guest_ids': [extra.id]})
    assert world.time_manager.get_total_minutes() - before == 30
    assert world.item_manager.items == {dish: 1}
    assert calls == [target.id, extra.id]
    assert world.activity_manager.meal_history[target.id] == world.activity_manager.meal_history[extra.id] == slot
    assert not world.activity_manager.hosted_guests
    for who in (world.player, target, extra):
        assert who.hungry == 0
        stamina, energy = prior[who.id]
        assert who.get_stamina() == stamina + who.get_max_stamina() // 10 + who.get_max_stamina() // 100
        assert who.get_energy() == energy + who.get_max_energy() // 5 + who.get_max_energy() // 100
        assert any(who.name in line and '欢乐(' in line for line in result)
    assert prior[other.id] == (other.get_stamina(), other.get_energy())
    assert other.hungry > 0
    assert not cm.get_cmd_options('eat') and not cm.do_cmd('eat_together', option['value'])


@pytest.mark.parametrize('change', ['away', 'full', 'schedule', 'duplicate', 'target', 'quantity',
                                    'busy', 'solo', 'malformed', 'outsider', 'player'])
def test_stale_or_invalid_party_never_charges_anyone(world, change):
    target, other, third = _place(world)
    world.item_manager.items = {'dish_stew_2': 3}
    cm = world.command_manager
    order = deepcopy(_choice(world, 'eat_together', 'dish_stew_2', target.id)['value'])
    order['guest_ids'] = [other.id]
    cmd = 'eat_together'
    if change == 'away':
        world.npc_manager.set_loc(other.id, 'park', 'lawn')
    elif change == 'full':
        other.hungry = 0
    elif change == 'schedule':
        _schedule_soon(other)
    elif change == 'duplicate':
        order['guest_ids'].append(other.id)
    elif change == 'target':
        order['guest_ids'] = [target.id]
    elif change == 'quantity':
        order['guest_ids'].append(third.id)
    elif change == 'busy':
        world.activity_manager.add_activity(other.id, 'read')
    elif change == 'solo':
        cmd = 'eat'
    elif change == 'malformed':
        order['guest_ids'] = [{}]
    elif change == 'outsider':
        order['guest_ids'] = ['missing']
    elif change == 'player':
        world.player.hungry = 179
    before = _state(world)
    assert not cm.do_cmd(cmd, order)
    assert _state(world) == before


def test_outdoor_bento_is_required_and_single_portion_is_solo_only(world):
    target, *_ = _place(world, 'seaside', 'beach')
    cm = world.command_manager
    world.item_manager.items = {'dish_picnic_box_0': 1, 'dish_stew_2': 4}
    assert not cm.do_cmd('eat')
    assert not cm.do_cmd('eat_together', target.id)
    assert not any(row['name'] == '吃饭' for row in cm.get_act_com(target.id))
    options = cm.get_cmd_options('eat')
    assert [o['key'] for o in options] == ['dish_picnic_box_0', 'return']
    assert cm.do_cmd('eat', options[0]['value'])
    assert world.item_manager.items == {'dish_stew_2': 4}
    world.player.hungry = 300
    assert not cm.get_cmd_options('eat')
    assert not any(row['key'] == 'eat' for row in cm.get_act_com())


def test_join_existing_meal_even_with_prepared_food_only_uses_remaining_time(world):
    npc, *_ = _place(world)
    world.item_manager.items = {'dish_stew_1': 4}
    cm, am = world.command_manager, world.activity_manager
    stale = _choice(world, 'eat_together', 'dish_stew_1', npc.id)['value']
    am.add_activity(npc.id, 'eat')
    am.activate_activity(npc.id)
    activity = am.activities[npc.id]
    duration = activity.total_duration
    world.advance_time_with_events(7)
    assert activity.duration == duration - 7
    assert not cm.get_cmd_options('eat_together', npc.id)
    assert not cm.do_cmd('eat_together', stale)
    before = world.time_manager.get_total_minutes()
    assert cm.do_cmd('eat_together', npc.id)
    assert world.time_manager.get_total_minutes() - before == duration - 7
    assert world.item_manager.items == {'dish_stew_1': 4}
    assert npc.hungry == 0
    assert world.player.hungry > 0
