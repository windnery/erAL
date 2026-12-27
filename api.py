from threading import RLock

from game_engine.logging_config import (
    clear_runtime_context,
    report_crash,
    report_frontend_error,
    set_runtime_context,
)
from game_engine.models.presentation import serialize_presentation
from game_engine.setting import SettingManager
from world import World


# 只向界面开放有完整前置条件校验的操作，招募、解锁记录和读档内部方法不可绕过结算。
_PUBLIC_OPERATIONS = {
    'world': {'get_state', 'get_map_view', 'get_character_summary', 'get_collections',
              'set_collection_goal', 'is_training'},
    'time_manager': {'get_state', 'get_calendar', 'set_calendar_note'},
    'port_manager': {'get_setup', 'get_state', 'construct', 'claim', 'claim_supply', 'build', 'terminal_workshop'},
    'codex_manager': {'get_state', 'unlock_slot'},
    'research_manager': {'snapshot', 'execute', 'blueprint_catalog', 'gear_roster', 'upgrade_preview'},
    # 获得、扣除材料由结算代码负责，保留原商店、背包及只读查询接口。
    'item_manager': {'get_shop_items', 'get_shop_quote', 'buy_items', 'buy_cart', 'get_state',
                     'use_items', 'has_item', 'get_item_name_by_id'},
    'wardrobe_manager': {'snapshot', 'buy', 'change'},
    'battle_manager': {'snapshot', 'execute', 'commander'},
    'sea_manager': {'snapshot', 'execute', 'save_paused'},
    'save_manager': {'get_save_list', 'save_game', 'load_game'},
}

# 海战暂停时保留存读档、重连和只读状态查询；例如读取聊天记录会标为已读，不能按前缀放行。
_DURING_SORTIE = {
    'world': {'get_state', 'get_character_summary', 'is_training'},
    'setting_manager': {'get_system_settings'},
    'time_manager': {'get_state', 'get_calendar'},
    'port_manager': {'get_state'},
    'item_manager': {'get_state', 'has_item', 'get_item_name_by_id'},
    'research_manager': {'snapshot', 'gear_roster'},
    'battle_manager': {'snapshot', 'commander'},
    'sea_manager': _PUBLIC_OPERATIONS['sea_manager'],
    'save_manager': _PUBLIC_OPERATIONS['save_manager'],
}


class Api:
    # 旧指令仍通过 NpcManager 类读取当前名单，共用锁保证一条指令只接触一个世界。
    _call_lock = RLock()

    def __init__(self):
        world = World()
        world.codex_manager.enable_persistence()
        self._bind(world)

    def _bind(self, world):
        self.managers = {
            'world': world,
            'map_manager': world.map_manager,
            'command_manager': world.command_manager,
            'time_manager': world.time_manager,
            'save_manager': world.save_manager,
            'skin_manager': world.skin_manager,
            'item_manager': world.item_manager,
            'juus_manager': world.juus_manager,
            'train_manager': world.train_manager,
            'event_manager': world.event_manager,
            'setting_manager': SettingManager(world),
            'port_manager': world.port_manager,
            'codex_manager': world.codex_manager,
            'research_manager': world.research_manager,
            'wardrobe_manager': world.wardrobe_manager,
            'battle_manager': world.battle_manager,
            'sea_manager': world.sea_manager,
        }

    def call(self, manager_name: str, func_name: str, *args, **kwargs):
        # 桌面和 Web 请求可由不同线程送达。扣款、入港、读档、切换世界必须逐次完成。
        with self._call_lock:
            world = self.managers.get('world')
            if world is not None:
                world.codex_manager.sync_directory()
                type(world.npc_manager).shipgirls = world.npc_manager.shipgirls
            return self._dispatch(manager_name, func_name, *args, **kwargs)

    def _dispatch(self, manager_name: str, func_name: str, *args, **kwargs):
        """Dispatch a webview call and report backend failures before re-raising."""
        set_runtime_context(
            api_manager=manager_name,
            api_function=func_name,
            api_argument_count=len(args) + len(kwargs),
        )
        try:
            manager = self.managers.get(manager_name)
            if manager is None:
                raise ValueError(f'{manager_name!r} not found')
            if manager_name in _PUBLIC_OPERATIONS and func_name not in _PUBLIC_OPERATIONS[manager_name]:
                raise ValueError(f'{func_name!r} not available on {manager_name!r}')

            # 出击期间仍可查询和存读档。阻止另一窗口更换装备、重复调度、开演习等并发写入。
            sea = self.managers.get('sea_manager')
            if sea and sea.underway and func_name not in _DURING_SORTIE.get(manager_name, ()):
                return {'ok': False, 'message': '舰队正在出击，请先返回海图完成战斗或撤退。'}

            func = getattr(manager, func_name, None)
            if func is None or not callable(func):
                raise ValueError(f'{func_name!r} not found on {manager_name!r}')

            result = func(*args, **kwargs)
            if manager_name == 'setting_manager' and self.managers['world'].port_manager is not self.managers['port_manager']:
                self._bind(self.managers['world'])
            return serialize_presentation(result)
        except Exception as error:
            report_crash(error, source='api.call')
            raise
        finally:
            clear_runtime_context()

    def report_frontend_error(
        self,
        message,
        source='',
        line=None,
        column=None,
        stack='',
    ):
        """Receive an unhandled browser error from the pywebview frontend."""
        return report_frontend_error(
            message,
            source=source,
            line=line,
            column=column,
            stack=stack,
        )
