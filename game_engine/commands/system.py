from __future__ import annotations
from typing import TYPE_CHECKING

from game_engine.commands._commands import register_cmd
from game_engine.commands._context import CommandContext
from game_engine.utils.text_color import c_resource_delta

if TYPE_CHECKING:
    from world import World



@register_cmd('leave', '离开当前区域', '系统', needs_target=False)
def leave(world: World, option: str | dict):
    """区域名沿用入口路线，地图点选则一直走到指定节点。"""
    if isinstance(option, dict):
        return world.movement_manager.start_move(option.get('region'), option.get('node'))
    if option == 'return':
        # 取消离开
        return None
    return world.movement_manager.start_leave(option)


@register_cmd('move', '移动', '系统', needs_target=False)
def move(world: World, option: str):
    """移动（区域内；通过 MovementManager 逐点步进状态机处理）"""
    if option == 'return':
        # 取消移动
        return None
    return world.movement_manager.start_local_move(option)


@register_cmd('items', '道具', '系统', needs_target=False, frontend=True)
def items(world: World, option: str):
    """道具"""
    return []


@register_cmd('fleet_gear', '舰装管理', '系统', needs_target=False, frontend=True)
def fleet_gear(world: World, option=None):
    """打开全港舰装管理。"""
    return []


@register_cmd('collections', '收藏', '系统', needs_target=False, frontend=True)
def collections(world: World, option: str):
    """收藏"""
    return []


@register_cmd('juus', '指挥终端', '系统', needs_target=False, frontend=True)
def juus(world: World, option: str):
    """打开指挥终端"""
    return []


@register_cmd('call_ship', '呼叫舰娘', '系统', needs_target=False)
def call_ship(world: World, option=None):
    """发起和取消不耗时。仅确认原地等候时才按现有赴约路线推进。"""
    if not isinstance(option, dict) or option.get('destination') != world.player.location:
        return {'success': False, 'message': '约定地点已变化，请重新选择。'}
    calls = world.juus_manager.contact_calls
    uid = option.get('id')
    sg = world.npc_manager.shipgirls.get(uid) if isinstance(uid, str) else None
    if not sg:
        return {'success': False, 'message': '舰娘尚未入港。'}
    action = option.get('action')
    if action == 'call':
        return calls.call_contact(uid, port=True)
    if action == 'cancel':
        return calls.cancel_call(uid)
    minutes = calls.wait_minutes(sg)
    if (action != 'wait' or minutes <= 0 or type(option.get('minutes')) is not int
            or option['minutes'] != minutes):
        return {'success': False, 'message': '赴约状态已变化，请重新确认。'}
    start = world.time_manager.get_total_minutes()
    fatigue = world.player_fatigue_cost(start, minutes)
    ctx = CommandContext(world)
    ctx.say(f'你留在原地等候{sg.name}。')
    ctx.advance_time(minutes)
    if fatigue:
        ctx.say_block('stamina', f'疲倦消耗 {c_resource_delta("体力", -fatigue)} '
                      f'{c_resource_delta("气力", -fatigue)}')
    elapsed = world.time_manager.get_total_minutes() - start
    if elapsed > minutes:
        # 强制休息与工作奖罚已经由日结完成。只按实际经过的时间补充说明。
        ctx.say(f'度过了{elapsed}分钟')
        ctx.say_block('time', f'其中等候 {minutes} 分钟，体力耗尽后另休息 {elapsed - minutes} 分钟。',
                      f'当日工作已结算，当前资金 {world.player.money}。')
    return ctx.result()


@register_cmd('save', '存档', '系统', needs_target=False)
def save(world: World, option=None):
    """存档：option 为槽位 key（'1'~'10'）"""
    if option is None:
        return ['请选择存档槽位']
    slot = int(option)
    meta = world.save_manager.save_game(slot)
    time_info = f" [{meta['saved_at']}]" if meta.get('saved_at') else ""
    return [f'已保存到槽位{slot}（第{meta["day"]}天 {meta["hour"]}:{str(meta["minute"]).zfill(2)}{time_info}）']


@register_cmd('load', '读档', '系统', needs_target=False)
def load(world: World, option=None):
    """读档：option 为槽位 key（'1'/'2'/'3'）"""
    if option is None:
        return ['请选择存档槽位']
    slot = int(option)
    err = world.save_manager.load_game(slot)
    if err:
        return [err]
    return [f'读取了槽位{slot}的存档']
