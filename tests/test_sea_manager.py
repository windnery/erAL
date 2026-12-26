"""由真实开局走到出击、研发、护航、占岛、收油和月结，全程使用临时存档。"""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

import pytest

from api import Api
from config.sea_config import MATERIALS
from game_engine.models.port_calendar import port_date
from game_engine.models.sea_chart import ORDER
from world import World


TEAM = ['Z23', 'enterprise', 'yorktown', 'cleveland', 'portland', 'nevada']


def start(api, *, new=False, ids=TEAM):
    setup = {'mode': 'new' if new else 'veteran', 'faction': '铁血', 'ship_ids': list(ids)}
    assert api.call('setting_manager', 'apply_initial_settings', '海域测试', 2000, 2000, setup)['success']


@pytest.fixture
def game(tmp_path):
    api = Api.__new__(Api)
    world = World([])
    world.save_manager.sav_dir = tmp_path
    api._bind(world)
    start(api)
    return api


def view(api, key='1-1', ids=TEAM):
    return api.call('sea_manager', 'snapshot', key, ids)


def send(api, action, key='1-1', ids=TEAM, *, valid=True, **extra):
    state = view(api, key, ids)
    args = {'stage_id': key, 'ids': ids, 'cost': state.get('quote', {}).get('cost'),
            'revision': state['revision'], **extra}
    result = api.call('sea_manager', 'execute', action, args)
    assert result['ok'] is valid, (action, result['message'])
    return result['state']


def clear(api, key='1-1'):
    send(api, 'explore', key)
    send(api, 'start', key)
    assert send(api, 'simulate', key)['battle']['result'] == '胜利'
    return send(api, 'leave', key)


def sweep(api, key='1-1'):
    assert send(api, 'sweep', key)['battle']['result'] == '胜利'
    return send(api, 'leave', key)


def safe(api):
    clear(api)
    sweep(api)
    return sweep(api)


def well(api):
    safe(api)
    send(api, 'occupy')
    return send(api, 'build')


def test_chart_locks_real_fleet_and_old_open_window(game):
    state = view(game)
    assert len(state['zones']) == 24 and [z['id'] for z in state['zones'] if z['open']] == ['1-1']
    assert all(not z['known'] and 'boss' not in z and not z['island'] for z in state['zones'])
    assert not state['contracts'] and not state['monthly']
    for action in ('start', 'sweep', 'occupy', 'build', 'collect', 'escort', 'rescue'):
        send(game, action, valid=False)
    send(game, 'explore', '1-2', valid=False)
    send(game, 'explore', '6-4', valid=False)
    assert view(game) == state
    send(game, 'explore')
    opened = view(game)
    assert opened['stage']['danger'] == 100 and opened['now'] == state['now'] + 15
    for action in ('explore', 'sweep', 'escort', 'occupy', 'build'):
        send(game, action, valid=False)
    for ids in ([], ['drill_前排', 'enterprise'], ['Z23', 'Z23', 'enterprise'], ['enterprise'], [{}], 'Z23'):
        for action in ('formation', 'start'):
            send(game, action, ids=ids, valid=False)
    for args in ({'cost': 0}, {'cost': True}, {'revision': False}, {'revision': state['revision']}):
        send(game, 'start', valid=False, **args)
    assert view(game) == opened
    # 另一窗口换装或编队后，旧出击确认不能沿用。
    world = game.managers['world']
    world.item_manager.gain_items('equip_11040')
    assert game.call('research_manager', 'execute', 'change_gear',
                     {'id': 'Z23', 'slot': 0, 'expected': None, 'item': 'equip_11040'})['ok']
    send(game, 'start', valid=False, revision=opened['revision'])
    send(game, 'formation', ids=TEAM[:2])
    assert game.call('battle_manager', 'snapshot')['formation'] == TEAM[:2]
    assert world.player.oil == 6000
    start(game, new=True, ids=[])
    assert game.managers['sea_manager'] is world.sea_manager
    fresh = game.call('sea_manager', 'snapshot')
    assert {s['id'] for s in fresh['roster']} == {'akashi'}
    assert fresh['missing_rows'] == {'前排': ['驱逐', '轻巡', '重巡', '超巡']} and fresh['tickets'] == 20
    assert not fresh['quote']['ok'] and not fresh['stage']['known']
    send(game, 'explore', valid=False, revision=state['revision'])


def test_early_stages_unlock_routes_without_farming_gear_lab_materials(game):
    world = game.managers['world']
    products = game.call('research_manager', 'snapshot')['items']
    assert all('2-4、3-4' in products[k]['sea_source'] for k in MATERIALS[:3])
    assert all('4-4、5-4、6-4' in products[k]['sea_source'] for k in MATERIALS[3:])
    assert 'sea_source' not in products['gold_bulin']
    first = clear(game)
    assert first['stage']['danger'] == 60 and first['monthly'] == 36
    assert first['zones'][1]['open'] and not first['zones'][2]['open']
    assert [c['money'] for c in first['contracts']] == [71, 159, 330]
    send(game, 'occupy', valid=False)
    assert sweep(game)['stage']['danger'] == 30
    cleaned = sweep(game)
    assert cleaned['monthly'] == 60 and cleaned['stage']['danger'] == 0
    assert [c['money'] for c in cleaned['contracts']] == [81, 181, 375]
    assert all(k not in world.item_manager.get_shop_items() for k in (*MATERIALS, 'gold_bulin'))
    bag = world.item_manager
    assert not cleaned['designs'] and not any(r['count'] for r in cleaned['drops'])
    assert not any(bag.items.get(k, 0) for k in MATERIALS)
    bag.gain_items('equip_11040')
    assert not game.call('research_manager', 'execute', 'craft', {'id': 'equip_11060'})['ok']
    assert bag.items['equip_11040'] == 1 and not bag.has_item('gold_bulin')
    assert all(not bag.has_item(k) for k in MATERIALS)
    for key in ORDER[1:5]:
        clear(game, key)
    assert sum(world.research_manager.blueprints.pieces.values()) == 6
    assert not any(bag.items.get(k, 0) for k in MATERIALS)
    assert not bag.has_item('gold_bulin') and not view(game, '2-1')['stage']['island']
    assert sweep(game)['stage']['danger'] == 0
    assert not bag.has_item('steel_basic')


def test_saved_supplies_still_fund_two_stage_research_and_change_actual_fleet(game):
    """之前已拿到的库存可以继续研发、换装和接单，不强制转为图纸或清空。"""
    def research(action, key, **args):
        return game.call('research_manager', 'execute', action, {'id': key, **args})['ok']

    def gunnery():
        return next(c['current'] for c in view(game)['contracts'] if c['stat'] == 'firepower')

    bag = game.managers['world'].item_manager
    assert not bag.items
    safe(game)
    for key, amount in zip(MATERIALS, (12, 9, 9, 30, 15, 15)):
        bag.gain_items(key, amount)
    game.call('save_manager', 'save_game', 1)
    assert game.call('save_manager', 'load_game', 1) is None
    before = gunnery()
    assert research('craft', 'equip_95460')
    assert research('change_gear', 'Z23', slot=0, item='equip_95460', expected=None)
    assert gunnery() == before + 12
    assert [bag.items[k] for k in MATERIALS[3:]] == [30, 15, 15]
    # 已穿戴的前置装备不能直接消耗，失败时不扣任一原料。
    inventory = dict(bag.items)
    assert not research('craft', 'equip_95580') and bag.items == inventory
    assert research('change_gear', 'Z23', slot=0, item=None, expected='equip_95460')
    assert research('craft', 'equip_95580')
    assert research('change_gear', 'Z23', slot=0, item='equip_95580', expected=None)
    assert gunnery() == before + 25
    assert [bag.items.get(k, 0) for k in MATERIALS[3:]] == [12, 0, 0]
    assert view(game)['money'] == 1050 and not bag.has_item('gold_bulin')
    assert send(game, 'escort', contract='medium')['money'] == 1231


def test_normal_wins_compose_a_gun_and_equip_it_without_research_supplies(game):
    """从新局空背包出发，三胜 1-4 合成驱逐主炮，实装后护航读取新属性。"""
    world = game.managers['world']
    for key in ORDER[:3]:
        clear(game, key)
    assert not world.item_manager.items and not world.research_manager.blueprints.pieces
    assert not view(game, '1-4')['designs']
    preview = send(game, 'explore', '1-4')
    target = 'equip_21340'
    assert preview['design_target'] == target
    assert {row['id'] for row in preview['designs']} >= {target, 'equip_41040'}
    for bad in ('equip_1740', 'steel_basic', True, None, [], {}):
        send(game, 'start', '1-4', valid=False, design_target=bad)
        assert view(game, '1-4') == preview
    send(game, 'start', '1-4')
    assert send(game, 'simulate', '1-4')['battle']['result'] == '胜利'
    send(game, 'leave', '1-4')
    sweep(game, '1-4')
    after = sweep(game, '1-4')
    assert after['stage']['danger'] == 0
    assert sum(row['pieces'] for row in after['designs']) == 9
    assert not world.item_manager.items
    value = next(c['current'] for c in after['contracts'] if c['stat'] == 'firepower')
    catalog = game.call('research_manager', 'blueprint_catalog')
    count = next(row['pieces'] for row in catalog['items'] if row['id'] == target)
    assert count >= 6
    made = game.call('research_manager', 'execute', 'compose',
                     {'id': target, 'count': 1, 'revision': catalog['revision']})
    assert made['ok'] and world.item_manager.items == {target: 1}
    assert world.research_manager.blueprints.pieces[target] == count - 5
    assert game.call('research_manager', 'execute', 'change_gear',
                     {'id': 'Z23', 'slot': 0, 'item': target, 'expected': None})['ok']
    current = view(game, '1-4')
    assert current['money'] == after['money'] - 60 and current['now'] == after['now']
    assert next(c['current'] for c in current['contracts'] if c['stat'] == 'firepower') == value + 12
    assert not world.item_manager.items


def test_target_and_draw_sequence_survive_reload_sweep_and_retreat(game):
    world = game.managers['world']
    for key in ORDER[:4]:
        clear(game, key)
    target, stage = 'equip_41040', '1-4'
    before = dict(world.research_manager.blueprints.pieces)
    game.call('save_manager', 'save_game', 1)
    send(game, 'start', stage, design_target=target)
    send(game, 'tick', stage)
    game.call('save_manager', 'save_game', 2)
    send(game, 'leave', stage)
    assert world.research_manager.blueprints.pieces == before
    assert game.call('save_manager', 'load_game', 2) is None
    assert send(game, 'simulate', stage)['battle']['result'] == '胜利'
    assert send(game, 'leave', stage)['design_target'] == target
    expected = dict(world.research_manager.blueprints.pieces)
    assert expected[target] >= before.get(target, 0) + 2
    assert sum(expected.values()) == sum(before.values()) + 3
    assert game.call('save_manager', 'load_game', 1) is None
    assert send(game, 'sweep', stage, design_target=target)['battle']['result'] == '胜利'
    assert send(game, 'leave', stage)['design_target'] == target
    assert world.research_manager.blueprints.pieces == expected


def test_flagship_supplies_by_departure_day_survive_midnight_and_reload(game):
    world = game.managers['world']
    for key in ORDER[:7]:
        clear(game, key)
    key = '2-4'
    ready = send(game, 'explore', key)
    assert [row['count'] for row in ready['drops']] == [2, 2, 2, 0, 0, 0]
    send(game, 'start', key)
    send(game, 'leave', key)
    assert view(game, key)['drops'] == ready['drops']
    assert not any(k in world.item_manager.items for k in MATERIALS)
    world.time_manager.hour, world.time_manager.minute = 23, 50
    day = world.time_manager.day
    send(game, 'start', key)
    assert world.time_manager.day == day + 1
    game.call('save_manager', 'save_game', 5)
    assert game.call('save_manager', 'load_game', 5) is None
    assert send(game, 'simulate', key)['battle']['result'] == '胜利'
    first = send(game, 'leave', key)
    assert [item['owned'] for item in first['drops']] == [2, 2, 2, 0, 0, 0]
    assert any(f'出发日第 {day} 天 · 首胜' in line for line in first['summary']['lines'])
    assert not first['supplies_claimed']
    assert world.sea_manager.chart.supply_days[key] == day
    second = sweep(game, key)
    assert second['supplies_claimed'] and not any(r['count'] for r in second['drops'])
    assert [item['owned'] for item in second['drops']] == [4, 4, 4, 0, 0, 0]
    game.call('save_manager', 'save_game', 6)
    assert game.call('save_manager', 'load_game', 6) is None
    before = sum(world.research_manager.blueprints.pieces.values())
    third = sweep(game, key)
    assert third['supplies_claimed'] and third['drops'] == second['drops']
    assert sum(world.research_manager.blueprints.pieces.values()) == before + 3
    # 本日已领，再跨夜扫荡。战报显示出发日已领，返航海图仍能预览新一天的份额。
    world.time_manager.hour, world.time_manager.minute = 23, 50
    again = sweep(game, key)
    assert world.time_manager.day == day + 2
    assert f'出发日第 {day + 1} 天 · 本关研发原料已领取。' in again['summary']['lines']
    assert not again['supplies_claimed']
    assert [row['count'] for row in again['drops']] == [2, 2, 2, 0, 0, 0]
    assert [row['owned'] for row in again['drops']] == [4, 4, 4, 0, 0, 0]


def test_wells_use_real_minutes_keep_fraction_stop_at_capacity_and_survive_load(game):
    world = game.managers['world']
    clock = world.time_manager
    safe(game)
    send(game, 'build', valid=False)
    assert send(game, 'occupy')['stage']['island']['status'] == 'occupied'
    send(game, 'occupy', valid=False)
    world.player.set_money(0)
    pre = view(game)
    built = send(game, 'build')
    assert built['rate'] == 6 and built['stored'] == 0 and built['money'] == 0
    assert built['now'] == pre['now'] + 120
    send(game, 'build', valid=False)
    clock.advance_time(19)
    assert view(game)['stored'] == 1
    amount = world.player.oil
    assert send(game, 'collect')['oil'] == amount + 1
    game.call('save_manager', 'save_game', 1)
    clock.advance_time(8000)
    assert game.call('save_manager', 'load_game', 1) is None
    assert view(game)['stored'] == 0
    clock.advance_time(1)
    assert view(game)['stored'] == 1
    result = send(game, 'collect')
    assert result['oil'] == amount + 2
    send(game, 'collect', valid=False)
    clock.advance_time(60 * 100 + 9)
    assert view(game)['stored'] == 144
    assert send(game, 'collect')['oil'] == amount + 146
    clock.advance_time(1)
    assert view(game)['stored'] == 0
    for key in ORDER[1:6]:
        clear(game, key)
    for _ in range(2):
        sweep(game, '2-2')
    send(game, 'occupy', '2-2')
    send(game, 'build', '2-2', valid=False)
    world.player.set_money(200)
    assert send(game, 'build', '2-2')['money'] == 0
    clock.advance_time(60)
    fields = view(game, '2-2')
    assert fields['rate'] == 14 and fields['stage']['island']['stored'] == 8
    assert fields['stored'] == fields['zones'][0]['island']['stored'] + 8
    claim = send(game, 'collect')
    assert claim['oil'] == fields['oil'] + fields['stored'] and claim['stored'] == 0


def test_well_produces_during_forced_rest_after_midnight_completion(game):
    w = game.managers['world']
    safe(game)
    send(game, 'occupy')
    clock = w.time_manager
    clock.day, clock.hour, clock.minute = 31, 22, 0
    w.player.set_stamina(95)
    built = send(game, 'build')
    assert built['last_trade']['money'] == 60
    assert (clock.day, clock.hour, clock.minute) == (32, 10, 0)
    assert built['stored'] == 60 and built['rate'] == 6
    assert send(game, 'collect')['oil'] == built['oil'] + 60
    assert view(game)['stored'] == 0


def test_month_boundary_during_battle_sleep_and_multiple_calendar_months(game):
    world = game.managers['world']
    clock = world.time_manager
    send(game, 'explore')
    clock.day, clock.hour, clock.minute = 31, 23, 55
    send(game, 'start')
    send(game, 'simulate')
    after = send(game, 'leave')
    # 上月结束时仍在交战，这次首通不能追溯增加上个月的贸易额。
    assert port_date(clock.day).month == 4 and after['money'] == 1500 and after['last_trade'] is None
    clock.day, clock.hour, clock.minute = 61, 23, 59
    clock.to_next_day()
    assert port_date(clock.day).month == 5
    assert view(game)['money'] == 1536
    assert any('上月贸易结算' in s for s in clock.get_calendar()['journal'])
    game.call('save_manager', 'save_game', 3)
    for _ in range(2):
        assert game.call('save_manager', 'load_game', 3) is None
        assert view(game)['money'] == 1536
    clock.advance_time((31 + 30) * 1440)
    assert view(game)['money'] == 1608 and view(game)['last_trade']['date'] == '1年7月1日'
    # 二月天数不同，且首年从三月开始。
    clock.advance_time(304 * 1440)
    assert view(game)['money'] == 1608 + 10 * 36
    assert view(game)['last_trade']['date'] == '2年5月1日'


def test_escort_requires_only_listed_stat_and_pays_once_per_departure_day(game):
    world = game.managers['world']
    clock = world.time_manager
    clear(game)
    clear(game, '1-2')
    clock.day, clock.hour, clock.minute = 31, 21, 0
    before = view(game, ids=TEAM[:3])
    assert [c['ok'] for c in before['contracts']] == [True, False, True]
    for name in ('medium', 'fake'):
        send(game, 'escort', ids=TEAM[:3], contract=name, valid=False)
    assert view(game, ids=TEAM[:3]) == before
    result = send(game, 'escort', ids=TEAM[:3], contract='long', money=9999, diamonds=9999)
    assert result['money'] == before['money'] + 330 + 72 and result['diamonds'] == 1
    assert result['oil'] == before['oil'] - before['quote']['cost']
    assert result['now'] - before['now'] == 240 and not result['escort_done']
    assert any('+72' in line for line in result['summary']['lines'])
    today = send(game, 'escort', '1-2', contract='short')
    assert today['money'] == result['money'] + 71 and today['escort_done']
    game.call('save_manager', 'save_game', 1)
    assert game.call('save_manager', 'load_game', 1) is None
    send(game, 'escort', contract='long', valid=False)
    assert view(game)['diamonds'] == 1
    clock.advance_time(1440)
    assert send(game, 'escort', contract='medium')['money'] == today['money'] + 159


def test_rapid_duplicate_request_and_battle_exclude_parallel_writes(game):
    w = game.managers['world']
    clear(game)
    s = view(game)
    args = dict(ids=TEAM, stage_id='1-1', cost=s['quote']['cost'], contract='long', revision=s['revision'])
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda _: game.call('sea_manager', 'execute', 'escort', args), range(3)))
    assert sum(r['ok'] for r in results) == 1
    assert w.player.oil == s['oil'] - args['cost']
    assert w.player.money == s['money'] + 330 and w.player.diamonds == 1
    assert w.time_manager.get_total_minutes() == s['now'] + 240
    paid = send(game, 'start')
    for module, fn, args in [
        ('research_manager', 'execute', ('train', {'id': 'Z23', 'count': 1})),
        ('battle_manager', 'execute', ('start', {})),
        ('setting_manager', 'apply_initial_settings', ('另一局', 2000, 2000, {'mode': 'legacy'})),
        ('juus_manager', 'get_chat_thread', ('Z23',)),
    ]:
        assert not game.call(module, fn, *args)['ok']
    assert paid == view(game)
    assert w.npc_manager.shipgirls['Z23'].combat_level == 1
    send(game, 'leave')


def test_paused_save_checks_both_the_battle_and_the_slot_then_resumes_once(game, tmp_path):
    def save(revision, slot=4, version=''):
        return game.call('sea_manager', 'save_paused', revision, slot, version)

    send(game, 'explore')
    paid = send(game, 'start')
    tick = send(game, 'tick')
    current = tick['revision']
    assert not save(paid['revision'])['ok']
    for invalid in (True, 0, '1', 11):
        assert not save(current, invalid)['ok']
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(r['ok'] for r in pool.map(save, [current, current])) == [False, True]
    slots = game.call('save_manager', 'get_save_list')
    assert slots[3]['version'] and not slots[4]['version']
    (tmp_path / 'slot_5.json').write_text('损坏档', encoding='utf-8')
    assert not save(current, 5)['ok']
    damaged = game.call('save_manager', 'get_save_list')[4]
    assert damaged['version'] and not damaged['has_save']
    assert view(game) == tick
    send(game, 'leave')
    assert not save(current, 4, slots[3]['version'])['ok']
    assert game.call('save_manager', 'load_game', 4) is None
    restored = view(game)
    assert restored['battle'] == tick['battle']
    assert restored['oil'] == paid['oil'] and restored['now'] == paid['now']
    assert save(restored['revision'], 4, slots[3]['version'])['ok']
    assert not save(restored['revision'], 4, slots[3]['version'])['ok']
    assert send(game, 'simulate')['battle']['result'] == '胜利'
    after = send(game, 'leave')
    assert after['stage']['danger'] == 60 and not any(r['owned'] for r in after['drops'])


def test_choice_due_during_sortie_waits_for_return_even_after_load(game, monkeypatch):
    """补给航程跨过 21 点时，港区选择必须等已付费战斗结束才可处理。"""
    from game_engine.events._base import EVENT_REGISTRY
    from game_engine.events._enums import EventTrigger
    from game_engine.events.date.date_end_confess import DateEndConfessEvent

    monkeypatch.setitem(EVENT_REGISTRY, EventTrigger.DATE_END, [DateEndConfessEvent])
    world = game.managers['world']
    send(game, 'explore')
    world.time_manager.hour, world.time_manager.minute = 20, 50
    ship = world.npc_manager.shipgirls['Z23']
    ship.set_talent('relationship', '2')
    ship.set_talent('no_kiss_exp', '1')
    ship.talent.pop('lover', None)
    ship.abl.update(intimacy_abl=10, desire_abl=10, servant_abl=10)
    ship.exp.update(date_exp=100, love_exp=100)
    ship.mark.update(submission_mark=3, pleasure_mark=3, disappointment_mark=0)
    ship.cflag.update(dating=True, dating_day=1, dating_following=True)
    world.player.cflag['dating'] = True
    state = send(game, 'start')
    assert world.event_manager.pending_choice.event_id == 'date_end_confess'
    assert game.call('sea_manager', 'save_paused', state['revision'], 3, '')['ok']
    assert game.call('save_manager', 'load_game', 3) is None
    loaded = game.call('world', 'get_state')
    assert loaded['sea_underway'] and loaded['pending_choice']
    assert not game.call('event_manager', 'choose_option', 'reject')['ok']
    assert send(game, 'simulate')['battle']['result'] == '胜利'
    assert send(game, 'leave')['port_choice']
    assert send(game, 'sweep', valid=False)['oil'] == state['oil']
    assert game.call('event_manager', 'choose_option', 'reject')
    assert not view(game)['port_choice'] and not game.call('world', 'get_state')['pending_choice']


def test_no_clock_inventory_or_payment_shortcut_through_api(game, monkeypatch):
    monkeypatch.setattr('api.report_crash', lambda *a, **kw: None)
    for module, fn in [
        ('time_manager', 'advance_time'), ('world', 'advance_time_with_events'),
        ('item_manager', 'gain_items'), ('sea_manager', 'on_day_change'),
        ('battle_manager', 'charge_sortie_oil'), ('save_manager', 'deserialize_world'),
    ]:
        with pytest.raises(ValueError, match='not available'):
            game.call(module, fn, 100)


def test_zero_oil_newcomer_safety_net_and_old_save_reset(game):
    w = game.managers['world']
    start(game, new=True, ids=['Z23'])
    duo = ['Z23', 'akashi']
    w.player.set_oil(0)
    old = deepcopy(w.save_manager.serialize_world())
    del old['data']['sea']
    news = send(game, 'explore', ids=duo)
    assert news['can_rescue'] and news['quote']['cost'] == 20
    send(game, 'start', ids=duo, valid=False)
    send(game, 'rescue', ids=['Z23'], valid=False)
    assert send(game, 'rescue', ids=duo)['oil'] == 20
    send(game, 'start', ids=duo)
    assert send(game, 'simulate')['battle']['result'] == '胜利'
    after = send(game, 'leave', ids=duo)
    assert not after['can_rescue'] and after['oil'] == 0
    send(game, 'rescue', ids=duo, valid=False)
    w.time_manager.advance_time(1440)
    assert send(game, 'rescue', ids=duo)['oil'] == 20
    assert w.save_manager.deserialize_world(old) is None
    now = view(game, ids=duo)
    assert now['oil'] == 0 and now['monthly'] == 0 and not now['stage']['known']
    assert not now['escort_done'] and not now['last_trade']
    old['data']['sea'] = {'danger': {'1-1': True, '1-2': 0, '6-4': 0},
                          'islands': {'1-1': {'since': -10000}, '6-4': {'since': 0}}}
    assert w.save_manager.deserialize_world(old) is None
    assert view(game)['monthly'] == view(game)['rate'] == 0


@pytest.mark.parametrize('caffeine,expected', [(False, 120), (True, 60)])
def test_late_escort_drains_only_minutes_after_tired_threshold(game, caffeine, expected):
    w = game.managers['world']
    clear(game)
    w.time_manager.hour, w.time_manager.minute = 20, 0
    w.player.cflag['caffeine'] = caffeine
    w.player.set_stamina(150)
    before = view(game)
    assert before['fatigue']['240'] == expected
    result = send(game, 'escort', contract='long')
    assert result['stamina'] == 150 - expected and result['now'] - before['now'] == 240
    assert result['money'] - before['money'] == 330
    assert sum(w.player_fatigue_cost(before['now'] + n, 1) for n in range(240)) == expected
    assert w.player_fatigue_cost(6 * 60 + 30, 120) == (15 if caffeine else 30)


def test_changing_wake_alarm_invalidates_old_escort_without_charging(game):
    w = game.managers['world']
    clear(game)
    w.time_manager.hour, w.time_manager.minute = 20, 0
    w.player.set_stamina(100)
    for hour in (9, 6):
        game.call('command_manager', 'do_cmd', 'set_wake_up_time', {'hour': hour, 'minute': 0})
        if hour == 9:
            before = view(game)
            assert before['fatigue']['240'] == 0
    after = send(game, 'escort', contract='long', revision=before['revision'], valid=False)
    assert after['fatigue']['240'] == 180
    assert all(before[key] == after[key] for key in ('now', 'oil', 'money', 'stamina', 'escort_done'))
    w.player.cflag['caffeine'] = True
    assert view(game)['revision'] != after['revision']


def test_exhaustion_on_long_escort_reports_extra_sleep_and_daily_finances(game):
    w = game.managers['world']
    clear(game)
    w.time_manager.hour, w.time_manager.minute = 20, 0
    w.player.set_stamina(100)
    w.work_manager.works = 1100
    before = view(game)
    after = send(game, 'escort', contract='long')
    assert after['now'] == before['now'] + 840 and after['money'] == 730
    details = ' '.join(after['summary']['lines'])
    assert '600' in details and '-1100' in details and '+330' in details
    assert after['notices']
