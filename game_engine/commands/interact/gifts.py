"""送礼指令：在商业街礼物店购买礼物并赠送给同室舰娘。

偏好数据来自 data/gift_preferences.json，结构为 {角色id: {商品id: 'like'|'dislike'}}，
未列出的组合视为 neutral（无特别反应）。
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from game_engine.commands._commands import register_cmd
from game_engine.commands._common import favor_trust_proc, new_source, say_chara_line, source_proc
from game_engine.commands._context import CommandContext
from game_engine.data_pipeline.common_src_modify import command_source
from game_engine.managers.MapManager import MapManager
from game_engine.models.schedule import first_schedule_offset
from game_engine.utils.text_color import c_dialogue
from data.data_loader import DATA_DIR

if TYPE_CHECKING:
    from game_engine.models.shipgirl import ShipGirl
    from world import World


# 加载礼物偏好表：{角色id: {商品id: 'like'|'dislike'}}，未列出即 neutral
with open(DATA_DIR / 'gift_preferences.json', encoding='utf-8') as _f:
    GIFT_PREFERENCES: dict[str, dict[str, str]] = json.load(_f)

# 偏好只决定原始来源，实际数值受角色状态和关系修正。
GIFT_SOURCES = {
    'like': {'happiness_source': 600, 'love_source': 600, 'achievement_source': 360},
    'neutral': {'happiness_source': 210, 'love_source': 160},
    'dislike': {'disgust_source': 90, 'depression_source': 45},
}


def get_preference(npc_id: str, item_id: str) -> str:
    """查询角色对礼物的偏好；未配置的组合一律视为 neutral。"""
    return GIFT_PREFERENCES.get(npc_id, {}).get(item_id, 'neutral')


def can_open_gift_store(world: World) -> bool:
    """仅商业街的礼物店/花店可进入礼物购买界面。"""
    location = world.player.location
    return location['region'] == 'shop_street' and location['node'] in ('gift_shop', 'flower_shop')


@register_cmd('gift_store', '购买礼物', '日常', can=can_open_gift_store, needs_target=False, frontend=True)
def gift_store(world: World, option=None):
    """礼物店前端入口，购买复用道具商店，赠送使用独立指令。"""
    return []


def _owned_gift_items(world: World) -> list[str]:
    """返回玩家当前持有且标记为礼物的物品 id 列表。"""
    items_db = world.item_manager.items_db
    return [item_id for item_id, count in world.item_manager.items.items()
            if count > 0 and items_db.get(item_id, {}).get('gift') is True]


def can_give_gift(world: World, npc: ShipGirl | None) -> bool:
    """判断能否向该舰娘送礼：同室、已遇见、状态正常、当天未送过且持有礼物。"""
    if npc is None or not MapManager.is_same_loc(world.player, npc):
        return False
    if not npc.cflag.get('have_encountered', False):
        return False
    # 睡觉/工作/昏迷/休息中的舰娘不接受打扰
    if npc.is_sleeping() or npc.is_working() or npc.cflag.get('unconscious', False) or npc.is_resting():
        return False
    # 送礼耗时1分钟，避开这段时间内的固定日程。
    now = world.time_manager.get_total_minutes()
    home = world.npc_manager.shipgirls_db[npc.id]['location']
    if first_schedule_offset(npc, home, now, 1) is not None:
        return False
    # 每名舰娘每天只能收一次礼
    if npc.is_cmd_cooling_down('give_gift', now):
        return False
    # 玩家至少要有一件可送的礼物
    return bool(_owned_gift_items(world))


def get_gift_options(world: World, npc: ShipGirl | None = None) -> list[dict]:
    """返回合格状态下玩家持有的全部礼物选项。"""
    if npc is None or not can_give_gift(world, npc):
        return []
    items_db = world.item_manager.items_db
    options = []
    for item_id in _owned_gift_items(world):
        count = world.item_manager.items[item_id]
        name = f"{items_db[item_id].get('name', item_id)}（持有{count}）"
        options.append({
            'key': item_id,
            'name': name,
            'time': 1,
            'value': {'target_id': npc.id, 'item_id': item_id},
        })
    options.append({'key': 'return', 'name': '返回'})
    return options


@register_cmd('give_gift', '送礼', '日常', can=can_give_gift, cooldown=0)
def give_gift(world: World, option=None):
    """向选中的同室舰娘赠送一件礼物，严格校验后才扣除物品并设置当日冷却。"""
    if not isinstance(option, dict):
        return []
    target_id, item_id = option.get('target_id'), option.get('item_id')
    if not isinstance(target_id, str) or not isinstance(item_id, str):
        return []
    npc = world.npc_manager.shipgirls.get(target_id)
    # 重新执行完整校验，防止选项过期或状态中途变化导致错扣
    if not can_give_gift(world, npc):
        return []
    if world.item_manager.items_db.get(item_id, {}).get('gift') is not True:
        return []
    if world.item_manager.items.get(item_id, 0) <= 0:
        return []

    ctx = CommandContext(world)
    player = world.player

    # 扣除一件礼物（校验通过后才动库存）
    world.item_manager.items[item_id] -= 1
    if world.item_manager.items[item_id] <= 0:
        del world.item_manager.items[item_id]

    now = world.time_manager.get_total_minutes()
    item_name = world.item_manager.items_db[item_id].get('name', item_id)
    ctx.say(f'{player.name}将{item_name}送给了{npc.name}。')

    # 展示、参数与关系共用同一份修正结果，送礼不另行判定心情。
    preference = get_preference(npc.id, item_id)
    # 喜欢的礼物保留相对普通礼物的额外收益；不喜欢的礼物仍只有原有负面影响。
    baseline = GIFT_SOURCES['neutral'] if preference == 'like' else None
    source = command_source(new_source(GIFT_SOURCES[preference]), npc, player, 1,
                            social=True, baseline=baseline)
    ctx.say_source(source, npc.name)
    source_proc(source, player, npc, ctx, apply_mood=False)
    favor_trust_proc(source, npc, ctx)

    # 角色口上：优先取 give_gift 配置台词，无配置时回退到简洁自然的通用对白
    said = say_chara_line(npc, ctx, 'give_gift', outcome=preference)
    if not said:
        fallback_lines = {
            'like': f'哇，是{item_name}！谢谢你，我真的很喜欢！',
            'dislike': f'……{item_name}吗？谢谢你的心意，不过我不太用得上。',
            'neutral': f'谢谢你，{item_name}我会好好收下的。',
        }
        ctx.say(c_dialogue(f'「{fallback_lines[preference]}」', npc.color))

    # 送礼当天不再接受第二次：冷却到次日零点
    npc.set_cmd_cooldown('give_gift', (now // 1440 + 1) * 1440)

    ctx.advance_time(1)
    return ctx.result()
