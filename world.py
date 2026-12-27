from config.attr_defs import ATTR_DEFS
from config.mood_config import MOOD_GOOD
from config.cflag_config import NOT_MAPPING
from config.palam_config import PALAM_LV
from game_engine.activities.outing_conditions import outing_notice
from game_engine.commands.interact.participation import participation_hint
from game_engine.data_pipeline.abl.abl_lv_check import abl_lv_process
from game_engine.data_pipeline.juel.juel_calc import juel_calc
from game_engine.data_pipeline.mood.mood_calc import roll_daily_mood
from game_engine.data_pipeline.talent.talent_check import talent_check
from game_engine.managers.activity_manager import ActivityManager
from game_engine.managers.CommandManager import CommandManager
from game_engine.managers.EventManager import EventManager
from game_engine.managers.ItemManager import ItemManager
from game_engine.managers.JuusManager import JuusManager
from game_engine.managers.MapManager import MapManager
from game_engine.managers.MovementManager import MovementManager
from game_engine.managers.NpcManager import NpcManager
from game_engine.managers.PortManager import PortManager
from game_engine.managers.CodexManager import CodexManager
from game_engine.managers.ResearchManager import ResearchManager
from game_engine.managers.WardrobeManager import WardrobeManager
from game_engine.managers.BattleManager import BattleManager
from game_engine.managers.SeaManager import SeaManager
from game_engine.managers.SaveManager import SaveManager
from game_engine.managers.SkinManager import SkinManager
from game_engine.managers.TimeManager import TimeManager
from game_engine.managers.TrainManager import TrainManager
from game_engine.managers.WorkManager import WorkManager
from game_engine.models.player import Player
from game_engine.models.collection import Collection
from game_engine.commands.interact.errands import Errands
from game_engine.models.home_life import HomeLife
from game_engine.models.presentation import MessageResult
from game_engine.character_sheet import character_summary
from game_engine.utils.text_color import c_resource_delta


class World:
    def __init__(self, roster=None):
        self.player = Player()
        self.collection = Collection()
        self.errands = Errands()
        self.home_life = HomeLife()
        self.map_manager = MapManager()
        self.npc_manager = NpcManager(self, roster)
        self.work_manager = WorkManager()
        self.time_manager = TimeManager(self.player, self.npc_manager, self.map_manager)
        self.map_manager.clock = self.time_manager
        self.command_manager = CommandManager(self)
        self.event_manager = EventManager(self)
        self.skin_manager = SkinManager(self.npc_manager)
        self.item_manager = ItemManager(self.player, self.npc_manager)
        self.juus_manager = JuusManager(self)
        self.train_manager = TrainManager(self.npc_manager)
        self.movement_manager = MovementManager(self)
        self.activity_manager = ActivityManager(self.time_manager, self.npc_manager)
        # 缓冲菜单状态：游戏开始/每天日终后为 True，点“睁开眼睛”后为 False
        self.menu_active = True
        self.save_manager = SaveManager(self)
        # 日常/调教模式
        self.train_mode = False
        self.port_manager = PortManager(self)
        self.port_manager.refresh_offices()
        self.codex_manager = CodexManager(self)
        self.research_manager = ResearchManager(self)
        self.wardrobe_manager = WardrobeManager(self)
        self.battle_manager = BattleManager(self)
        self.sea_manager = SeaManager(self)
        self.time_manager.on_day_change = self.sea_manager.on_day_change

    def get_collections(self):
        """返回收藏状态"""
        return self.collection.get_state(self.time_manager.season)

    def set_collection_goal(self, kind: str, item_id: str) -> bool:
        """设置收藏页的自选目标，不推进游戏时间。"""
        return self.collection.set_goal(kind, item_id)

    def get_character_summary(self, ship_id: str):
        """按需获取角色总览和技能页的最新内容。"""
        return character_summary(self, ship_id)

    def get_state(self, selected_npc_id: str | None = None):
        """一次性返回前端需要的全部状态"""
        r, n = self.player.location['region'], self.player.location['node']
        nearby = []
        for sg in self.npc_manager.get_npcs_at(r, n):
            st = sg.get_state()
            # 当前穿戴皮肤的图片路径（下轮更换皮肤后即时生效）
            st['avatar'] = self.skin_manager.get_ship_skin_paths(sg.id)['avatar']
            st['portrait'] = self.skin_manager.get_ship_skin_paths(sg.id)['portrait']
            st['activity_desc'] = self.activity_manager.get_description(sg)
            st['social'] = self.npc_manager.social.view(sg)
            st['participation'] = participation_hint(self, sg)
            if sg.cflag.get('following') and sg.follow_until is not None:
                st['follow_remaining'] = max(0, sg.follow_until - self.time_manager.get_total_minutes())
            nearby.append(st)
        return {
            'player': self.player.get_state(),
            'location': self.map_manager.get_current_loc(self.player),
            'office_duty': self.port_manager.office_duty(),
            'terminal_apps': list(self.port_manager.terminal_apps),
            'act_com': self.command_manager.get_act_com(selected_npc_id),
            'outing_notice': outing_notice(self.player, self.time_manager),
            'ex_com': self.command_manager.get_ex_com(),
            'menu_com': self.command_manager.get_menu_com(),
            'menu_active': self.menu_active,
            'sea_underway': self.sea_manager.underway,
            'time': self.time_manager.get_state(),
            'nearby_npcs': nearby,
            'cflag_defs': ATTR_DEFS.get('cflag', {}),
            'palam_defs': {k: v['name'] for k, v in ATTR_DEFS.get('palam', {}).items()},
            'abl_defs': ATTR_DEFS.get('abl', {}),
            'exp_defs': ATTR_DEFS.get('exp', {}),
            'palam_lv_map': {str(k): v for k, v in PALAM_LV.items()},
            'train_mode': self.train_mode,
            'train_com': self.train_manager.get_train_commands(),
            'train_participants': self._get_train_participants(),
            'train_action_prompt': self.train_manager.get_action_prompt() if self.train_mode else '',
            'train_leader': self.train_manager.train.leader if (self.train_mode and self.train_manager.train) else '',
            'continuous_commands': self.train_manager.get_continuous_state() if self.train_mode else [],
            'pending_choice': {
                'event_id': self.event_manager.pending_choice.event_id,
                'title': self.event_manager.pending_choice.title,
                'options': [
                    {'key': o.key, 'text': o.text, 'desc': o.desc}
                    for o in self.event_manager.pending_choice.options
                ]
            } if self.event_manager.pending_choice else None,
        }

    def _get_train_participants(self):
        """调教会话参与者信息（非训练态返回空列表）"""
        train = self.train_manager.train
        if not train:
            return []
        self.train_manager.sync_leader()
        participants = []
        for chara_id in train.participants:
            is_player = chara_id == self.player.id
            if is_player:
                chara = self.player
                avatar = None
            else:
                chara = self.npc_manager.get_npc_by_id(chara_id)
                avatar = self.skin_manager.get_ship_skin_paths(chara_id)['avatar']
            participants.append({
                'id': chara_id,
                'name': chara.name,
                'avatar': avatar,
                'is_player': is_player,
                'initiative': train.initiative.get(chara_id, 0),
                'is_actor': chara_id in train.actors,
                'is_target': chara_id in train.targets,
                'is_leader': chara_id == train.leader,
                'unconscious': bool(chara.cflag.get('unconscious', False)),
            })
        return participants

    def advance_time_with_events(self, minutes: int, player_move: bool = False) -> list[str]:
        """舰娘随港区分段调度，玩家按整条指令处理一次疲倦和耗尽。"""
        events = self.time_manager.advance_time_with_events(minutes, player_move)
        self._drain_tired(self.player, minutes)
        if self.player.get_stamina() == 0:
            events.extend(self.settle_day(exhaustion=True))
        return events

    def get_map_view(self, region_id: str | None = None) -> dict:
        """获取区域地图视图（前端地图面板用）

        region_id 为空时默认当前玩家所在区域；查看当前区域时附带 current_node 高亮信息。
        额外附带：nodes（浏览区域全部节点详情）、nearby_npcs（始终为玩家当前实际房间内的舰娘）、
        current_location_name（玩家实际当前节点名称）。
        """
        if region_id is None or region_id not in self.map_manager.regions:
            region_id = self.player.location['region']
        view = self.map_manager.get_map_view(region_id)
        view['office_duty'] = self.port_manager.office_duty()
        if region_id.endswith('_dorm'):
            view['has_dorm'] = self.port_manager.has_dorm(region_id)
        view['current_region'] = self.player.location['region']
        if region_id == self.player.location['region']:
            view['current_node'] = self.player.location['node']

        # 玩家实际所在位置（与浏览区域无关，用于计算通行耗时）
        cur_region = self.player.location['region']
        cur_node = self.player.location['node']

        # 浏览区域全部节点详情：名称/links/楼层/通行耗时/是否被锁住所
        nodes: dict[str, dict] = {}
        for node_id, node_data in self.map_manager.maps.get(region_id, {}).items():
            nodes[node_id] = {
                'name': node_data['name'],
                'links': node_data.get('links', {}),
                # JSON 对象键顺序可能随客户端桥接方式改变，保留原始邻接顺序。
                'link_order': list(node_data.get('links', {})),
                'floor': node_data.get('floor'),
                'time': self.map_manager.get_travel_time(cur_region, cur_node, region_id, node_id,
                                                         umbrella=self.item_manager.has_item('umbrella')),
                'locked': bool(self.npc_manager.locked_home_owner(self.player, region_id, node_id)),
            }
            # 依据房主的当前舰种绘制宿舍分页。改造后房间编号、门禁和在途路线保持不变。
            if region_id.endswith('_dorm'):
                owner_id = self.npc_manager.home_owners.get((region_id, node_id))
                if owner_id:
                    nodes[node_id]['ship_type'] = self.research_manager.effective_ship_type(owner_id)
        view['nodes'] = nodes

        # 附近舰娘头像：仅玩家当前真实房间内，按 get_npcs_at 顺序；查看其他区域时不泄露其他房间舰娘
        nearby_npcs = []
        for sg in self.npc_manager.get_npcs_at(cur_region, cur_node):
            nearby_npcs.append({
                'id': sg.id,
                'name': sg.name,
                'avatar': self.skin_manager.get_ship_skin_paths(sg.id)['avatar'],
            })
        view['nearby_npcs'] = nearby_npcs

        # 玩家实际当前节点名称
        view['current_location_name'] = self.map_manager.get_node_name(cur_region, cur_node)
        return view

    # ==================== 疲倦/休息 ====================
    TIRED_THRESHOLD_MINUTES = 15 * 60  # 距起床15小时进入疲倦
    REST_RECOVER_RATE = 0.01  # 休息中每分钟恢复1%

    def _wake_minute_of(self, chara) -> int:
        """角色的起床时刻（分钟数 0-1439）"""
        if isinstance(chara, Player):
            wt = chara.wake_time
        else:
            wt = {'hour': chara.schedule['sleep']['end'][0],
                  'minute': chara.schedule['sleep']['end'][1]}
        return wt['hour'] * 60 + wt['minute']

    def _update_tired_flag(self, chara):
        """按当前时间重算疲倦标志"""
        if chara.cflag.get('sleeping'):
            chara.cflag['tired'] = False
            return
        now = self.time_manager.hour * 60 + self.time_manager.minute
        elapsed = (now - self._wake_minute_of(chara)) % (24 * 60)
        chara.cflag['tired'] = elapsed >= self.TIRED_THRESHOLD_MINUTES

    def player_fatigue_cost(self, start: int, minutes: int) -> int:
        """只计算行动与每个疲倦时段重叠的分钟。凌晨跨过起床点也应结算前一晚。"""
        if self.player.cflag.get('sleeping') or self.player.cflag.get('resting'):
            return 0
        wake = self._wake_minute_of(self.player)

        def elapsed(at):
            days, since_wake = divmod(at - wake, 1440)
            return days * (1440 - self.TIRED_THRESHOLD_MINUTES) + max(0, since_wake - self.TIRED_THRESHOLD_MINUTES)

        divisor = 2 if self.player.cflag.get('caffeine') else 1
        return elapsed(start + minutes) // divisor - elapsed(start) // divisor

    def _drain_tired(self, chara, minutes: int):
        """疲倦时每分钟消耗一点体力和气力，睡眠或休养时豁免。"""
        self._update_tired_flag(chara)
        if chara is self.player:
            drain = self.player_fatigue_cost(self.time_manager.get_total_minutes() - minutes, minutes)
        elif not chara.cflag.get('tired') or chara.cflag.get('resting'):
            return
        elif chara.cflag.get('caffeine'):
            # 舰娘按时间差计算，避免每个奇数分段都少扣半点。
            end = self.time_manager.get_total_minutes()
            drain = end // 2 - (end - minutes) // 2
        else:
            drain = minutes
        chara.set_stamina(chara.get_stamina() - drain)
        chara.set_energy(chara.get_energy() - drain)

    def settle_npc_conditions(self, minutes: int) -> list[str]:
        """每段结束就让已经恢复的舰娘解除休养，体力耗尽的舰娘及时回家。"""
        self._rest_recover(minutes)
        pages = []
        for sg in self.npc_manager.get_all_npcs():
            self._drain_tired(sg, minutes)
            if sg.get_stamina() == 0 and not sg.is_resting() and not sg.is_sleeping():
                pages.extend(self.npc_exhausted(sg))
        return pages

    def npc_exhausted(self, sg):
        """舰娘体力归零的统一处理：
        调教中→强制结束调教；随后回家进入休息中"""
        pages = []
        if self.train_mode and self.train_manager.train and sg.id in self.train_manager.train.participants:
            pages.append(f'{sg.name}体力耗尽，无法继续……')
            self.train_manager.end_train()
            pages.append('本次调教被迫结束……')
        if self.juus_manager.contact_calls.is_reserved(sg.id):
            pages.append(f'{sg.name}的赴约已取消（体力耗尽）。')
        pages.append(f'{sg.name}回家休息了')
        self._start_rest(sg)
        return pages

    def _start_rest(self, sg):
        """舰娘进入休息中：回家，等待体力气力恢复"""
        # 疲倦扣减发生在移动之后，赶路和已到达的约定都要在回家时立即解除。
        self.juus_manager.cancel_call(sg.id)
        self.npc_manager.follower_meals.cancel(sg, interrupt=True)
        self.activity_manager.work_meals.pop(sg.id, None)
        sleep_loc = self.npc_manager.shipgirls_db[sg.id]['location']
        self.npc_manager.set_loc(sg.id, sleep_loc['region'], sleep_loc['node'])
        sg.cflag['resting'] = True
        for cflag in NOT_MAPPING['resting']:
            # 清除与resting冲突的cflag
            sg.cflag[cflag] = False

    def _rest_recover(self, minutes: int):
        """休息中的舰娘每分钟恢复1%体力和气力，双满后解除"""
        for sg in self.npc_manager.get_all_npcs():
            if not sg.cflag.get('resting') or sg.cflag.get('sleeping'):
                continue
            sta = max(1, int(sg.base['max_stamina'] * self.REST_RECOVER_RATE)) * minutes
            ene = max(1, int(sg.base['max_energy'] * self.REST_RECOVER_RATE)) * minutes
            sg.set_stamina(sg.get_stamina() + sta)
            sg.set_energy(sg.get_energy() + ene)
            if (sg.get_stamina() >= sg.base['max_stamina']
                    and sg.get_energy() >= sg.base['max_energy']):
                sg.cflag['resting'] = False

    def change_stamina(self, delta: int):
        """包装一层改变体力的方法
        返回字符串（耗尽时直接把结算拼进来，不破坏调用处的拼接逻辑）"""
        exhaustion = not self.player.set_stamina(self.player.get_stamina() + delta)
        if exhaustion:
            pages = self.settle_day(exhaustion=True)
            return '\n'.join(pages)
        return ''
    
    def change_energy(self, delta: int):
        """包装一层改变气力的方法"""
        self.player.set_energy(self.player.get_energy() + delta)
        return ''

    def change_vitality(self, delta: int):
        """包装一层改变气力的方法"""
        self.player.set_vitality(self.player.get_vitality() + delta)
        return ''

    def is_training(self):
        """是否是调教模式"""
        return self.train_mode

    def settle_day(self, sleep: bool = False, exhaustion: bool = False):
        """日终结算 
        sleep: 是否是睡觉结算
        exhaustion: 是否是体力耗尽结算
        返回: MessageResult（按叙事/体力/财务/能力/天赋/结算分组，separate=False 保持旧版扁平列表语义）"""

        # 分类收集消息，保持原有顺序与文案不变
        narrative = []    # 叙事：睡觉准备或昏倒开场
        stamina = []      # 体力：睡眠/强制休息恢复行
        finance = []      # 财务：工作奖励与扣款
        ability = []      # 能力：abl升级消息
        talent = []       # 天赋：talent_check消息
        settlement = []   # 结算：新一天工作量提示

        # 体力和气力恢复
        settled_day = self.time_manager.day
        if sleep:
            sleep_minutes = self.time_manager.get_sleep_time()
            self.juus_manager.contact_calls.clear()

            # 睡觉解除咖啡因效果（舰娘走调度时 cflag_clear_except 自动清除）
            self.player.cflag['caffeine'] = False

            # 体力和气力恢复，按8小时为满值恢复
            current_vitality = self.player.get_vitality()
            # 睡眠时长对应的原始恢复值（体力/气力），显示时直接使用而非实际差值
            stamina_gain = self.player.base['max_stamina'] * sleep_minutes // 480
            energy_gain = self.player.base['max_energy'] * sleep_minutes // 480
            self.change_stamina(stamina_gain)
            self.change_energy(energy_gain)
            self.change_vitality(self.player.base.get('max_vitality', 2000) * sleep_minutes // 480)
            for npc in self.npc_manager.get_all_npcs():
                npc.set_stamina(npc.get_stamina() + npc.base['max_stamina'] * sleep_minutes // 480)
                npc.set_energy(npc.get_energy() + npc.base['max_energy'] * sleep_minutes // 480)
            narrative.append(f'{self.player.name}准备睡觉……')
            stamina.append(
                f'睡了一觉（{sleep_minutes // 60}时{sleep_minutes % 60}分）\n'
                + '　'.join((
                    c_resource_delta('体力', stamina_gain),
                    c_resource_delta('气力', energy_gain),
                    c_resource_delta('精力', self.player.get_vitality() - current_vitality),
                ))
            )

            # 舰娘回家睡觉
            for sg_id in self.npc_manager.shipgirls:
                sg = self.npc_manager.shipgirls[sg_id]
                # 睡眠时间计入自然饥饿结算；同时保底早晨起床时饥饿至少300（旧版规则）
                sg.hunger_natural_change(sleep_minutes)
                sg.hungry = max(sg.hungry, 300)
                if sg.meal_trip:
                    sg.meal_trip = None
                    for key in ('following', 'secretary_ship_following', 'dating_following'):
                        sg.cflag[key] = False
                self.activity_manager.work_meals.pop(sg_id, None)
                sleep_loc = self.npc_manager.shipgirls_db[sg_id]['location']
                self.npc_manager.set_loc(sg_id, sleep_loc['region'], sleep_loc['node'])
                sg.awake_until = None
                self.activity_manager.reset_activity(sg_id)
                self.activity_manager.reset_will_activity(sg_id)

            self.time_manager.to_next_day()  # 推进到第二天
            # 指挥官早晨起床时饥饿保底300，与舰娘起床规则一致
            self.player.hungry = max(self.player.hungry, 300)
            # 更新舰娘到新时间的位置（起床后的调度）
            # 睡觉结算推进量大，但自由行动概率不需要动（睡觉时段所有人回家/睡觉）
            self.npc_manager.update_positions(0, self.map_manager, self.player)

        elif exhaustion:
            # 体力耗尽结算，推进到体力和气力恢复到最大值的时间
            narrative.append(f'{self.player.name}因为体力耗尽昏了过去……')
            exhaustion_minutes = self.time_manager.get_exhaustion_time()
            self.change_stamina(self.player.base['max_stamina'])
            self.change_energy(self.player.base['max_energy'])
            self.change_vitality(self.player.base.get('max_vitality', 2000))
            for npc in self.npc_manager.get_all_npcs():
                npc.set_stamina(npc.base['max_stamina'])
                npc.set_energy(npc.base['max_energy'])

            stamina.append('强制休息了一段时间，恢复了全部体力与气力')
            # 体力耗尽也可能推进到深夜/次日，统一走调度，处理约会超时与舰娘回位
            self.time_manager.advance_simulation(exhaustion_minutes)

        # 重置当日已约会的状态
        for npc in self.npc_manager.get_all_npcs():
            if npc.cflag.get('dating_day', None) is not None and npc.cflag['dating_day'] < self.time_manager.day:
                npc.cflag['have_dated_today'] = False

        # 根据工作量结算金钱
        if self.work_manager.works_done > 0:
            self.player.set_money(self.player.money + self.work_manager.works_done)  # 奖励完成的工作量的钱
            finance.append(f'今日完成了{self.work_manager.works_done}工作量，获得{self.work_manager.works_done}金钱奖励')

        # 检查工作量是否完成
        if self.work_manager.works > 0:
            # 有未完成的工作会扣钱
            self.player.set_money(self.player.money - self.work_manager.works)  # 扣除工作量的钱
            finance.append(f'由于未完成的工作，被罚了{self.work_manager.works}金钱')

        # 将palam转化为juel
        juel_calc(self.player)
        for npc in self.npc_manager.get_all_npcs():
            juel_calc(npc)
        # 清空当日palam
        self.player.clear_palam()
        for npc in self.npc_manager.get_all_npcs():
            npc.clear_palam()

        # 检查abl升级
        ability.extend(abl_lv_process(self.player, ATTR_DEFS))
        for npc in self.npc_manager.get_all_npcs():
            ability.extend(abl_lv_process(npc, ATTR_DEFS))

        # 检查talent
        for npc in self.npc_manager.get_all_npcs():
            if npc.mood_counted_day < settled_day:
                npc.mood_counted_day = settled_day
                if npc.get_mood() >= MOOD_GOOD:
                    npc.good_mood_days += 1
            old_relation = npc.get_talent_value('relationship')
            talent.extend(talent_check(self, npc))
            if npc.get_talent_value('relationship') > old_relation:
                relation = npc.get_talent_name('relationship')
                self.time_manager.journal.record(self.time_manager.get_total_minutes(),
                                                f'relation:{npc.id}:{relation}', '日终结算',
                                                f'与{npc.name}的关系变为{relation}', once=True)
            if npc.has_talent('lover') and not npc.home_access_granted:
                npc.home_access_granted = True
                talent.append(f'作为{npc.name}的恋人，现在可以自由进入她的家了！')
            # 在这里重置每个舰娘的情绪、理性和新一天的心情 避免额外一次全遍历
            npc.reset_emotion()
            npc.reset_rationality()
            npc.set_mood(roll_daily_mood())
        self.activity_manager.last_activities.clear()
        talent.extend(talent_check(self, self.player))

        # 生成新的一天的工作量
        self.work_manager.set_works()
        self.work_manager.works_done = 0  # 重置已完成工作量
        settlement.append(f'又有了新的工作……今天的工作量是{self.work_manager.works}')

        # 刷新每日明石皮肤商店在售列表
        self.skin_manager.refresh_daily_shop()

        # 新的一天开始：回到缓冲菜单
        self.menu_active = True

        # 时间已大幅推进：重算疲倦标志；体力已满的休息中舰娘解除休息
        for chara in [self.player, *self.npc_manager.get_all_npcs()]:
            self._update_tired_flag(chara)
        self._rest_recover(0)

        # 清理已过期的指令冷却
        now_minutes = self.time_manager.get_total_minutes()
        self.player.clear_expired_cooldowns(now_minutes)
        for npc in self.npc_manager.get_all_npcs():
            npc.clear_expired_cooldowns(now_minutes)

        return MessageResult([
            ('narrative', narrative),
            ('stamina', stamina),
            ('finance', finance),
            ('ability', ability),
            ('talent', talent),
            ('settlement', settlement),
        ], separate=False)

