from __future__ import annotations
from typing import TYPE_CHECKING

from game_engine.commands._commands import (
    REGISTER_CMD,
    REGISTER_CAN,
    REGISTER_CMD_NAME,
    REGISTER_CAT,
    REGISTER_NEEDS_TARGET,
    REGISTER_FRONTEND,
    REGISTER_MODE,
    REGISTER_COOLDOWN,
)
from game_engine.logging_config import set_runtime_context
from game_engine.models.presentation import MessageResult
from game_engine.models.social_scene import interaction_scene, may_interact
from game_engine.commands.interact.participation import PAIRED, SOLO_KEY, can_invite, current_join, invited_activity

# 以下操作在目标未醒来或处于独处活动时仍允许通过外层过滤，再由各指令的 can 细判资格。
PASSIVE_ACTIONS = frozenset({'show_chara_info', 'cancel_follow', 'wake_up', 'sleep_tease'})

if TYPE_CHECKING:
    from world import World
    from game_engine.models.character import Character



class CommandManager:
    def __init__(self, world: World):
        self.world = world
        self.claw_round = None
        self.challenge_round = None

    def open_challenge(self, command: str, target_id=None):
        """获取短时挑战的规则与操作界面，尚未开局时不消耗资源。"""
        from game_engine.commands.interact.challenges import open_challenge
        return open_challenge(self.world, command, target_id)

    def get_claw_board(self, target_id=None):
        """获取抓娃娃临时棋盘。"""
        from game_engine.commands.interact.claw import open_board
        return open_board(self.world, target_id)

    def get_cmd_cooldown_remaining(self, command: str, chara: Character | None = None) -> int:
        """获取指令剩余冷却时间（分钟），0 表示无冷却或冷却已结束"""
        target = chara if chara is not None else self.world.player
        current_time = self.world.time_manager.get_total_minutes()
        return target.get_cmd_cooldown_remaining(command, current_time)

    def is_cmd_cooling_down(self, command: str, chara: Character | None = None) -> bool:
        """判断指令是否处于冷却中"""
        target = chara if chara is not None else self.world.player
        current_time = self.world.time_manager.get_total_minutes()
        return target.is_cmd_cooling_down(command, current_time)

    def apply_cmd_cooldown(self, command: str, chara: Character | None = None):
        """记录指令冷却到期时间"""
        cd = REGISTER_COOLDOWN.get(command, 0)
        if cd > 0:
            target = chara if chara is not None else self.world.player
            current_time = self.world.time_manager.get_total_minutes()
            target.set_cmd_cooldown(command, current_time + cd)

    def get_act_com(self, selected_npc_id: str | None = None):
        """选中同室对象后原位切换共同指令，避免把失效的邀请悄悄当作独自执行。"""
        local = self._get_location_commands()
        npc = self.world.npc_manager.shipgirls.get(selected_npc_id) if isinstance(selected_npc_id, str) else None
        if npc is None or npc.location != self.world.player.location:
            return local
        targeted = {cmd['key']: cmd for cmd in self._get_npc_commands(npc.id)}
        commands = []
        for cmd in local:
            key = cmd['key']
            if key not in PAIRED:
                commands.append(cmd)
            elif PAIRED[key] in targeted:
                commands.append(targeted.pop(PAIRED[key]))
            elif key in ('karaoke', 'instrument'):
                # 听众不必空闲，即使对方不能合唱也可以唱给全室听。
                commands.append(cmd)
        # 剩余时间足够而整轮资源不足、或已过开放时段时，仍可中途加入。
        return commands + list(targeted.values())

    def get_ex_com(self):
        """获取通用指令(系统指令)"""
        ex_com = self._get_system_commands()
        return ex_com

    def get_menu_com(self):
        """获取缓冲菜单指令"""
        return [{'key': k, 'name': REGISTER_CMD_NAME[k], 'cat': '菜单'}
                for k in REGISTER_CMD if REGISTER_CAT.get(k) == '菜单']

    def get_cmd_options(self, command: str, target_id: str | None = None):
        if REGISTER_NEEDS_TARGET.get(command) and isinstance(target_id, str) and command not in PASSIVE_ACTIONS:
            npc = self.world.npc_manager.shipgirls.get(target_id)
            if npc is None or not may_interact(self.world, npc):
                return []
        from game_engine.commands.interact.home_life import HOME_MENUS, home_options
        from game_engine.commands.interact.shopping import SHOP_MENUS, shopping_options
        if command in SHOP_MENUS:
            return shopping_options(self.world, command, target_id)
        if command in HOME_MENUS:
            return home_options(self.world, command, target_id)
        if command == 'invite_follow':
            from game_engine.commands.interact.invite_follow import follow_options
            return follow_options(self.world, target_id)
        # 根据指令名 返回这个指令所需的选项列表
        if command == 'errands':
            return self.world.errands.options(self.world)
        if command in ('stroll', 'stroll_together'):
            from game_engine.commands.interact.stroll import stroll_options
            return stroll_options(self.world, command, target_id)
        if command in ('cook', 'cook_together', 'brew_tea', 'brew_tea_together'):
            from game_engine.commands.interact.kitchen import kitchen_options
            return kitchen_options(self.world, command, target_id)
        if command in ('eat', 'eat_together'):
            from game_engine.commands.interact.prepared_meals import meal_options
            return meal_options(self.world, command, target_id)
        if command == 'tabletop':
            from game_engine.commands.interact.tabletop import tabletop_options
            return tabletop_options(self.world, target_id)
        if command == 'give_gift':
            from game_engine.commands.interact.gifts import get_gift_options
            npc = self.world.npc_manager.shipgirls.get(target_id) if isinstance(target_id, str) else None
            return get_gift_options(self.world, npc) if npc is not None else []
        elif command == 'buy_refreshment':
            # 购买餐饮：全局资格校验后返回菜单选项
            from game_engine.commands.interact.refreshment import can_buy, get_refreshment_options
            if not can_buy(self.world):
                return []
            return get_refreshment_options(self.world)
        elif command == 'treat_refreshment':
            # 请客餐饮：必须携带有效目标 id，且目标存在、满足请客资格（含同室校验）
            from game_engine.commands.interact.refreshment import can_treat, get_refreshment_options
            if not isinstance(target_id, str) or not target_id:
                return []
            npc = self.world.npc_manager.get_npcs_at(
                self.world.player.location['region'],
                self.world.player.location['node'])
            target = next((n for n in npc if n.id == target_id), None)
            if target is None or not can_treat(self.world, target):
                return []
            return get_refreshment_options(self.world, target)
        elif command == 'move':
            player = self.world.player
            region = player.location['region']
            options = self.world.map_manager.get_available_nodes(region, player.location['node'])
            for option in options:
                if option['key'] == 'return':
                    continue
                option['time'] = self.world.map_manager.get_travel_time(
                    region, player.location['node'], region, option['key'],
                    umbrella=self.world.item_manager.has_item('umbrella'))
                if self.world.npc_manager.locked_home_owner(player, region, option['key']):
                    option['name'] += '（已锁门）'
            return options
        elif command == 'leave':
            maps, loc = self.world.map_manager, self.world.player.location
            options = maps.get_available_regions(loc['region'])
            umbrella = self.world.item_manager.has_item('umbrella')
            for option in options:
                if option['key'] == 'return':
                    continue
                dest = option['key']
                option['time'] = maps.get_travel_time(
                    loc['region'], loc['node'], dest, maps.regions[dest]['entry_node'], umbrella=umbrella)
                option['origin'] = loc['region']
                option['origin_name'] = maps.get_region_name(loc['region'])
                # 直达入口仍须从真实起点步行到房间，雨雪时按每段出发时间计算。
                shortcut = {'shop_street': 'shop', 'harbor': 'berths'}.get(dest)
                if dest.endswith('_dorm'):
                    option['has_dorm'] = self.world.port_manager.has_dorm(dest)
                    shortcut = 'faction_office'
                if shortcut in maps.maps[dest]:
                    option['shortcut_times'] = {shortcut: maps.get_travel_time(
                        loc['region'], loc['node'], dest, shortcut, umbrella=umbrella)}
            return options
        elif command == 'set_wake_up_time':
            # 预设起床时间档位
            return [{'key': '6', 'name': '6:00', 'value': {'hour': 6, 'minute': 0}},
                    {'key': '7', 'name': '7:00', 'value': {'hour': 7, 'minute': 0}},
                    {'key': '8', 'name': '8:00', 'value': {'hour': 8, 'minute': 0}},
                    {'key': '9', 'name': '9:00', 'value': {'hour': 9, 'minute': 0}}]
        elif command == 'set_secretary_ship':
            # 全部舰娘
            current_sec_id = self.world.npc_manager.secretary_ship.id if self.world.npc_manager.secretary_ship else None
            options = []
            for sg in self.world.npc_manager.get_all_npcs():
                avatar_path = ''
                if hasattr(self.world, 'skin_manager') and self.world.skin_manager:
                    avatar_path = self.world.skin_manager.get_ship_skin_paths(sg.id).get('avatar', '')
                if not avatar_path:
                    avatar_path = f"assets/avatars/{sg.name}/{sg.id}_default.webp"
                options.append({
                    'key': sg.id,
                    'name': sg.name,
                    'id': sg.id,
                    'ship_type': str(sg.talent.get('ship_type', '0')),
                    'alignment': str(sg.talent.get('alignment', '0')),
                    'avatar': avatar_path,
                    'is_current': sg.id == current_sec_id,
                    'value': {'shipgirl_id': sg.id}
                })
            return options
        elif command in ('save', 'load'):
            slots = self.world.save_manager.get_save_list()
            options = []
            for s in slots:
                if s['has_save']:
                    time_info = f" [{s['saved_at']}]" if s.get('saved_at') else ""
                    name = (f'槽位{s["slot"]}：第{s["day"]}天 '
                            f'{str(s["hour"]).zfill(2)}:{str(s["minute"]).zfill(2)} {s["player_name"]}{time_info}')
                else:
                    name = f'槽位{s["slot"]}：空'
                options.append({
                    'key': str(s['slot']),
                    'name': name,
                    'has_save': s['has_save']
                })
            return options
        else:
            return []

    def do_cmd(self, command: str, option: str | dict | None = None):
        """共同指令完成并解除托管后，再让刚达到阈值的同行者安排用餐。"""
        before = self.world.time_manager.get_total_minutes()
        loc = self.world.player.location
        start_location = loc['region'], loc['node']
        if command in PAIRED and isinstance(option, str):
            command = PAIRED[command]
        journal = self.world.time_manager.journal
        entry = journal.before_command(self.world, command, option)
        sid = option.get('target_id') if isinstance(option, dict) else option
        target = (self.world.npc_manager.shipgirls.get(sid) if isinstance(sid, str)
                  and REGISTER_NEEDS_TARGET.get(command) and not REGISTER_MODE.get(command) else None)
        with interaction_scene(self.world, target):
            result = self._execute(command, option)
        if result:
            journal.after_command(self.world, command, entry)
        if (not isinstance(result, MessageResult) or self.world.time_manager.get_total_minutes() <= before
                or command in ('load', 'sleep') or self.world.is_training()):
            return result
        messages = self.world.errands.settle(self.world, command, option, before, start_location)
        nm = self.world.npc_manager
        for npc in nm.get_all_npcs():
            if npc.is_hungry() and npc.is_following():
                messages.extend(nm.follower_meals.advance(npc, 0))
        if not messages:
            return result
        sections = [(b['kind'], b['lines']) for b in result.blocks]
        for index, (kind, lines) in enumerate(sections):
            if kind == 'npc_events':
                sections[index] = (kind, [*lines, *messages])
                break
            if kind == 'time':
                sections.insert(index, ('npc_events', messages))
                break
        else:
            sections.append(('npc_events', messages))
        return MessageResult(sections)

    def _execute(self, command: str, option: str | dict | None = None):
        # 仅保留最近一次尝试执行的指令，便于异常时诊断。
        set_runtime_context(
            action='command',
            command=command,
            target_id=option,
            location=dict(self.world.player.location),
        )
        # 执行指令
        func = REGISTER_CMD.get(command)
        if not func:
            return ''

        # 调教指令：单参数约定 func(world)，目标从会话解析
        if REGISTER_MODE.get(command):
            can = REGISTER_CAN.get(command)
            if can and not can(self.world):
                return ''
            is_continuous = isinstance(option, dict) and bool(option.get('continuous'))
            if is_continuous and self.world.train_manager.has_continuous_cmd(command):
                return ['该指令已经在持续执行中']
            self.world.is_current_cmd_continuous = is_continuous
            try:
                result = func(self.world)
            finally:
                self.world.is_current_cmd_continuous = False
            return result

        can = REGISTER_CAN.get(command)
        is_target_command = REGISTER_NEEDS_TARGET.get(command, True)
        is_system_command = REGISTER_CAT.get(command) == '系统'

        target_chara = self.world.player
        npc = None
        if is_target_command:
            if option is None:
                return ''
            # 带商品或小游戏操作的选项从字典中提取目标，统一校验资格。
            target_id = option
            joining = isinstance(option, dict) and 'join_activity' in option
            if isinstance(option, dict) and (joining or command in ('invite_follow', 'window_shop_together', 'feed_snack', 'care_guest',
                           'clean_room_together', 'garden_together', 'animal_care_together',
                           'reading_together', 'stroll_together', 'treat_refreshment', 'give_gift', 'claw_together', 'cook_together',
                           'brew_tea_together', 'eat_together', 'tabletop', 'ring_toss_together',
                           'stone_stack_together')):
                target_id = option.get('target_id')
            if not isinstance(target_id, str) or not target_id:
                return ''
            try:
                npc = self.world.npc_manager.get_npc_by_id(target_id)
                target_chara = npc
                if command not in PASSIVE_ACTIONS and not may_interact(self.world, npc):
                    return ''
            except KeyError:
                return ''
            if joining:
                if (option != current_join(self.world, npc, command)
                        or npc.location != self.world.player.location or not can(self.world, npc)):
                    return ''
                option = npc.id
                if command == 'clean_room_together':
                    option = next((row['value'] for row in self.get_cmd_options(command, npc.id)
                                   if row.get('value', {}).get('joining') and not row.get('disabled')), None)
                    if not option:
                        return ''

        # 冷却判定：如果处于冷却中，直接拒绝执行
        if self.is_cmd_cooling_down(command, target_chara):
            return ''

        # 已选成品时由用餐校验统一检查全部参加者，不能先启动一轮普通用餐。
        if command in ('eat', 'eat_together') and isinstance(option, dict):
            from game_engine.commands.interact.prepared_meals import serve_dish
            return serve_dish(self.world, option, npc)

        if can and not is_system_command:
            if is_target_command:
                nearby_npcs = self.world.npc_manager.get_npcs_at(
                    self.world.player.location['region'],
                    self.world.player.location['node'])
                if npc not in nearby_npcs:
                    return ''
                if not can(self.world, npc):
                    solo = SOLO_KEY.get(command)
                    if not solo or not can_invite(self.world, npc, solo):
                        return ''
                    if solo == 'eat':
                        from game_engine.commands.daily import regular_meal_location
                        if not regular_meal_location(self.world):
                            return ''
                    with invited_activity(self.world, npc, solo):
                        return func(self.world, option)
            elif not can(self.world):
                return ''

        result = func(self.world, option)
        # 执行成功后自动记录冷却时间
        if REGISTER_COOLDOWN.get(command, 0) > 0:
            self.apply_cmd_cooldown(command, target_chara)
        return result

    def _get_system_commands(self):
        # 系统类指令：从注册表反查 cat='系统' 的指令
        sys_com = [{'key': k, 'name': REGISTER_CMD_NAME[k], 'cat': REGISTER_CAT[k],
                    'frontend': REGISTER_FRONTEND.get(k, False)}
                   for k in REGISTER_CMD if REGISTER_CAT.get(k) == '系统']
        counts = {'chat': self.world.juus_manager.private_chats.unread_count(),
                  **self.world.juus_manager.social.unread()}
        unread = sum(counts.values())
        for cmd in sys_com:
            if cmd['key'] == 'juus':
                cmd['unread'] = counts
                if unread:
                    cmd['name'] += f' [{unread}条未读]'
                break
        return sys_com

    def _get_location_commands(self):
        """按地点提供指令，轮换节目只预告内容。"""
        from game_engine.activities.outing import OUTINGS

        commands = []
        for key in REGISTER_CMD:
            if REGISTER_CAT.get(key) in ('系统', '菜单'):
                continue
            if REGISTER_MODE.get(key):
                continue
            if REGISTER_NEEDS_TARGET.get(key, True):
                continue
            if self.is_cmd_cooling_down(key, self.world.player):
                continue

            can = REGISTER_CAN.get(key)
            if can and not can(self.world):
                continue
            name = REGISTER_CMD_NAME[key]
            if key == 'bathe':
                from game_engine.commands.interact.bathing import bath_label
                name = bath_label(self.world)
            elif key == 'join_gathering':
                from game_engine.activities.gathering import MEETINGS
                name = '参加' + MEETINGS[self.world.player.location['region']][1]
            elif key in ('cinema', 'karaoke', 'instrument'):
                program = OUTINGS[key](key, self.world.time_manager.get_total_minutes())
                name += program.detail()
            commands.append({
                'key': key,
                'name': name,
                'needs_target': False,
                'cat': REGISTER_CAT[key],
                'frontend': REGISTER_FRONTEND.get(key, False),
            })
        return commands

    def _get_npc_commands(self, selected_npc_id: str | None = None):
        # Only generate NPC commands for the selected NPC.
        if selected_npc_id is None:
            return []

        npcs = self.world.npc_manager.get_npcs_at(
            self.world.player.location['region'],
            self.world.player.location['node'])
        npc = next((npc for npc in npcs if npc.id == selected_npc_id), None)
        if npc is None:
            return []

        available = may_interact(self.world, npc)
        commands = []
        for key in REGISTER_CMD:
            if not available and key not in PASSIVE_ACTIONS:
                continue
            if REGISTER_CAT.get(key) == '系统':
                continue
            if REGISTER_MODE.get(key):
                continue
            if not REGISTER_NEEDS_TARGET.get(key, True):
                continue
            if self.is_cmd_cooling_down(key, npc):
                continue

            can = REGISTER_CAN.get(key)
            solo = SOLO_KEY.get(key)
            joining = not can or can(self.world, npc)
            if not joining and not (solo and can_invite(self.world, npc, solo)):
                continue
            join = current_join(self.world, npc, key) if joining else None
            if join and key == 'clean_room_together' and not any(
                    row.get('value', {}).get('joining') and not row.get('disabled')
                    for row in self.get_cmd_options(key, npc.id)):
                continue
            name = REGISTER_CMD_NAME[solo or key]
            if solo in ('cinema', 'karaoke', 'instrument'):
                from game_engine.activities.outing import OUTINGS
                program = (self.world.activity_manager.activities[npc.id] if joining
                           else OUTINGS[solo](solo, self.world.time_manager.get_total_minutes()))
                name += program.detail()
            commands.append({
                'key': key,
                'name': name,
                'needs_target': True,
                'npc_id': npc.id,
                **({'join': join} if join else {}),
                'cat': REGISTER_CAT[key],
                'frontend': REGISTER_FRONTEND.get(key, False),
            })
        return commands
