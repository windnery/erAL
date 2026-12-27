from typing import TYPE_CHECKING, Any

from data.data_loader import load_items
from game_engine.items import effect
from game_engine.models.cooking import DISHES, QUALITY_NAMES
from game_engine.models.player import Player
from game_engine.models.presentation import MessageResult
from game_engine.models.shop_stock import ShopStock, add_faction_bundles, apply_shop_offers

if TYPE_CHECKING:
    from game_engine.managers.NpcManager import NpcManager


class ItemManager:
    """道具管理器"""
    def __init__(self, player: Player, npc_manager: 'NpcManager|None'=None):
        # 玩家
        self.player = player
        # 舰娘管理器：按 id 解析「对选中目标使用」的目标
        self.npc_manager = npc_manager
        # 道具数据库
        self.items_db: dict[str, dict[str, Any]] = load_items()
        # 同名、同品质的菜品按份叠放在原背包中，存档只保存物品编号和数量。
        for item_id, (recipe, quality) in DISHES.items():
            extra = '便当也可带到公园草坪、凉亭、湖畔和海滨沙滩、观景台。' if recipe.portable else ''
            self.items_db[item_id] = {
                'name': f'{recipe.name}·{QUALITY_NAMES[quality]}',
                'is_consumable': True, 'is_usable': False, 'prepared_meal': True, 'price': 0,
                'desc': f'在用餐地点通过「吃饭」享用或分享，每人一份。{extra}',
            }
        # 玩家的道具
        self.items: dict[str, int] = {}
        self.shop_stock = ShopStock()

    def get_state(self):
        """返回道具管理器状态（仅包含持有数量 > 0 的道具）"""
        return {
            item_id: {
                'name': self.items_db[item_id]['name'],
                'num': count,
                'desc': self.items_db[item_id]['desc'],
                'is_consumable': self.items_db[item_id]['is_consumable'],
                'is_usable': self.items_db[item_id]['is_usable'],
                'price': self.items_db[item_id]['price'],
                **({'is_tech_box': True} if self.items_db[item_id].get('is_tech_box') else {}),
                **({'is_gear': True} if self.items_db[item_id].get('is_gear') else {}),
            } for item_id, count in self.items.items() if count > 0
        }

    def gain_items(self, item_id: str, num: int=1):
        """获得道具"""
        self.items[item_id] = self.items.get(item_id, 0) + num

    def take_items(self, needed: dict[str, int]) -> bool:
        """统一校验后再扣除，材料或份数不足时保留全部库存。"""
        if not needed or any(
            type(count) is not int or count <= 0 or self.items.get(item_id, 0) < count
            for item_id, count in needed.items()
        ):
            return False
        for item_id, count in needed.items():
            self.items[item_id] -= count
            if not self.items[item_id]:
                del self.items[item_id]
        return True

    def use_items(self, item_id: str, num: int=1, target_id: str|None=None):
        """使用道具：返回 (是否成功, MessageResult)
        仅供特定指令消耗的道具不能直接使用。
        is_consumable=True 使用时消耗。
        target_id 为舰娘 id 时对舰娘使用，否则默认对自己（玩家）使用。
        成功时消息分为两类：narrative 为初始使用文本，item 为道具效果输出。
        """
        mes_lst: list[str] = []
        if type(num) is not int or num <= 0:
            return False, ['无效道具或数量']
        info = self.items_db[item_id]
        if info.get('research_only'):
            return False, ['请在科研区使用研究材料']
        if info.get('home_supply'):
            return False, ['折叠伞在出行时自动生效' if item_id == 'umbrella' else '请通过对应的生活指令使用材料']
        if info.get('kitchen_supply'):
            return False, ['请通过做饭或泡茶使用食材']
        if info.get('prepared_meal'):
            return False, ['请通过吃饭指令享用料理']
        if info.get('gift', False):
            return False, ['请通过送礼指令赠送礼物']
        if info.get('is_consumable', False) and self.items.get(item_id, 0) < num:
            return False, [f'{info["name"]} 数量不足']

        if target_id is not None:
            target = self.npc_manager.shipgirls.get(target_id) if self.npc_manager else None
            if target is None:
                return False, [f'目标不存在（{target_id}）']
        else:
            target = self.player
        if info.get('is_consumable', False):
            self.items[item_id] = self.items.get(item_id, 0) - num
            mes_lst.append(f'使用了 {info["name"]} x{num}')
        # 道具效果消息单独归类为 item
        effect_messages: list[str] = []
        effect_func = getattr(effect, item_id, None)
        if effect_func:
            for _ in range(num if info.get('is_consumable') else 1):
                effect_messages.extend(effect_func(target))

        return True, MessageResult([('narrative', mes_lst), ('item', effect_messages)], separate=False)

    def buy_items(self, item_id: str, num: int=1, offer_day: int | str | None = None):
        """按成交时的店铺、日期、售价及库存复核，不足时不扣款。"""
        if not isinstance(item_id, str):
            return False, '商品或购买数量无效'
        available = self.get_shop_items()
        info = available.get(item_id, {})
        if offer_day is not None and (type(offer_day) not in (int, str) or offer_day != info.get('offer_day')):
            return False, '货架已更新，请重新确认价格'
        return self._checkout({item_id: num}, available)

    def get_shop_quote(self):
        """同一货架的多个窗口共享一次成交机会，单纯查看不会作废其他窗口的报价。"""
        location = self.player.location
        version = f"{self.shop_stock.quote_id}/{location['region']}/{location['node']}"
        return {'items': self.get_shop_items(), 'version': version}

    def buy_cart(self, counts: dict[str, int], offer_until: int | None, version: str | None = None):
        """按当前货架整车核价，过期时不成交，避免分次请求跨过换价时刻。"""
        if not isinstance(counts, dict) or not counts:
            return False, '商品或购买数量无效'
        quote = self.get_shop_quote()
        available = quote['items']
        current = next(iter(available.values()), {}).get('offer_until')
        if (version != quote['version'] or (offer_until is not None and type(offer_until) is not int)
                or offer_until != current):
            return False, '货架已更新，请重新确认价格'
        return self._checkout(counts, available)

    def _checkout(self, counts, available):
        total_price = 0
        for item_id, num in counts.items():
            info = available.get(item_id)
            if not info or type(num) is not int or num <= 0:
                return False, '商品或购买数量无效'
            if info.get('unavailable'):
                return False, info['unavailable']
            if 'stock' in info and num > info['stock']:
                return False, f"库存不足，今日还剩{info['stock']}份"
            total_price += info['price'] * num
        if self.player.get_money() < total_price:
            return False, f'资金不足：需要 {total_price}，当前 {self.player.money}'

        self.player.set_money(self.player.get_money() - total_price)
        for item_id, num in counts.items():
            info = available[item_id]
            if 'stock' in info:
                self.shop_stock.record(item_id, num, self.npc_manager.world.time_manager.day)
            for product, count in info.get('bundle', {item_id: 1}).items():
                self.gain_items(product, count * num)
        self.shop_stock.renew_quote()
        return True, '购买成功！'

    def has_item(self, item_id: str):
        """检查是否拥有指定道具"""
        return self.items.get(item_id, 0) > 0

    def get_shop_items(self):
        """按当前店铺筛选商品，综合商店保留原有道具。"""
        location = self.player.location
        shop = location['node'] if location['region'] == 'shop_street' else None
        seller = self.npc_manager.shipgirls.get('shiranui') if self.npc_manager else None
        supermarket_open = shop == 'shop' and (
            (self.npc_manager is not None and seller is None)
            or (seller is not None and seller.location == location and seller.is_working())
        )
        available = {}
        for item_id, info in self.items_db.items():
            if info.get('research_only'):
                # 只有现役专属改造道具能在超市上架，结账时也要重新核对对应港区和宿舍。
                faction = info.get('retrofit_faction')
                if not faction or not supermarket_open or not self.npc_manager.world.port_manager.is_open(faction):
                    continue
            if info.get('prepared_meal') or (
                not supermarket_open and (info.get('kitchen_supply') or info.get('home_supply'))
            ):
                continue
            if shop in ('gift_shop', 'flower_shop'):
                if info.get('shop') != shop:
                    continue
            elif info.get('gift'):
                continue
            # 不依赖 HTTP 接口序列化后字典键的顺序，普通和精选材料始终相邻。
            offer = self.shop_stock.offer(item_id, self.npc_manager.world) if info.get('home_supply') else {}
            available[item_id] = {**info, **offer, 'owned': self.items.get(item_id, 0), 'order': len(available)}
        if supermarket_open:
            add_faction_bundles(available, self.npc_manager.world.port_manager)
            apply_shop_offers(available, self.npc_manager.world.time_manager)
        return available

    def get_item_name_by_id(self, item_id: str):
        """根据道具ID获取道具名称"""
        return self.items_db[item_id]['name']
