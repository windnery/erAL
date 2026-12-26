import json
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from config.abl_config import EXP2ABL, PRACTICE_MINUTES_PER_EXP
from game_engine.logging_config import get_app_root

if TYPE_CHECKING:
    from game_engine.models.character import Character
    from world import World

SAVE_VERSION = 3
SLOT_COUNT = 10
MAX_SLOTS = 10


def _restore_skills(chara: 'Character', state: dict) -> None:
    """旧档中尚未引入的能力和经验从零开始，未满一份的练习分钟单独保留。"""
    chara.abl = state['abl']
    chara.exp = state['exp']
    for exp_key in EXP2ABL:
        chara.exp.setdefault(exp_key, 0)
        chara.abl.setdefault(exp_key.removesuffix('_exp') + '_abl', 0)
    progress = state.get('practice_minutes')
    chara.practice_minutes = {}
    if isinstance(progress, dict):
        for skill in ('singing', 'fishing'):
            minutes = progress.get(skill)
            if type(minutes) is int and 0 <= minutes < PRACTICE_MINUTES_PER_EXP:
                chara.practice_minutes[skill] = minutes


class SaveManager:
    """世界状态存档管理：存 delta（仅运行时字段），静态数据读档时从 data/ 重建"""

    MAX_SLOTS = 10

    def __init__(self, world: 'World', sav_dir: Path | None = None):
        self.world = world
        self.sav_dir = Path(sav_dir) if sav_dir else get_app_root() / 'sav'

    def serialize_world(self) -> dict:
        world = self.world
        player = world.player
        train = world.train_manager.train
        sg_state = {}
        for sg in world.npc_manager.get_all_npcs():
            sg_state[sg.id] = {
                'location': sg.location,
                'base': sg.base,
                'favor': sg.favor,
                'trust': sg.trust,
                'abl': sg.abl,
                'exp': sg.exp,
                'practice_minutes': dict(sg.practice_minutes),
                'juel': sg.juel,
                'palam': sg.palam,
                'cflag': sg.cflag,
                'talent': sg.talent,
                'mark': sg.mark,
                'talk_fatigue': sg.talk_fatigue,
                'is_talk_fatigue': sg.is_talk_fatigue,
                'body_slots': dict(sg.body_slots),
                'cmd_cooldowns': dict(sg.cmd_cooldowns),
                'hungry': sg.hungry,
                'home_access_granted': sg.home_access_granted,
                'good_mood_days': sg.good_mood_days,
                'mood_counted_day': sg.mood_counted_day,
            }
        return {
            'version': SAVE_VERSION,
            'meta': {
                'day': world.time_manager.day,
                'hour': world.time_manager.hour,
                'minute': world.time_manager.minute,
                'player_name': player.name,
            },
            'data': {
                'time': {
                    'day': world.time_manager.day,
                    'hour': world.time_manager.hour,
                    'minute': world.time_manager.minute,
                    'calendar_notes': dict(world.time_manager.calendar_notes),
                    'journal': world.time_manager.journal.serialize(),
                },
                'player': {
                    'location': player.location,
                    'base': player.base,
                    'money': player.money,
                    'diamonds': player.diamonds,
                    'oil': player.oil,
                    'wake_time': player.wake_time,
                    'abl': player.abl,
                    'exp': player.exp,
                    'practice_minutes': dict(player.practice_minutes),
                    'juel': player.juel,
                    'palam': player.palam,
                    'talent': player.talent,
                    'cflag': player.cflag,
                    'body_slots': dict(player.body_slots),
                    'cmd_cooldowns': dict(player.cmd_cooldowns),
                    'hungry': player.hungry,
                },
                'shipgirls': sg_state,
                'port': world.port_manager.save(),
                'research': world.research_manager.save(),
                'wardrobe': world.wardrobe_manager.save(),
                'battle': world.battle_manager.save(),
                'work': {
                    'works': world.work_manager.works,
                    'works_done': world.work_manager.works_done,
                },
                'menu_active': world.menu_active,
                'secretary_ship_id': (
                    world.npc_manager.secretary_ship.id
                    if world.npc_manager.secretary_ship else None
                ),
                # v2 新增：皮肤系统
                'skins': {
                    'unlocked_skins': sorted(world.skin_manager.unlocked_skins),
                    'locked_skins': sorted(world.skin_manager.locked_skins),
                    'today_shop_skins': list(world.skin_manager.today_shop_skins),
                    'ships_wear_skin': dict(world.skin_manager.ships_wear_skin),
                },
                # v2 新增：道具系统
                'items': dict(world.item_manager.items),
                'shop_stock': world.item_manager.shop_stock.serialize(),
                # v3 新增：事件系统
                'events': world.event_manager.get_state(),
                # 啾信系统
                'juus': world.juus_manager.serialize(),
                # 移动系统
                'movement': world.movement_manager.serialize(),
                'activities': world.activity_manager.serialize(),
                'npc_social': world.npc_manager.social.serialize(),
                'collection': world.collection.serialize(),
                'errands': world.errands.dump(),
                'home_life': world.home_life.serialize(),
                'train': None if train is None else {
                    'location': train.location,
                    'actors': list(train.actors),
                    'targets': list(train.targets),
                    'participants': list(train.participants),
                    'initiative': dict(train.initiative),
                    'leader': train.leader,
                    'continuous_commands': [
                        {
                            'id': cmd.id,
                            'command_key': cmd.command_key,
                            'command_name': cmd.command_name,
                            'actor_ids': list(cmd.actor_ids),
                            'target_ids': list(cmd.target_ids),
                            'actor_slots': dict(cmd.actor_slots),
                            'target_slots': dict(cmd.target_slots),
                        }
                        for cmd in train.continuous_commands
                    ],
                },
            },
        }

    def deserialize_world(self, data: dict) -> str | None:
        """把存档数据还原到 world。成功返回 None，失败返回错误信息"""
        try:
            version = data.get('version', 1)
            d = data['data']
            if version > SAVE_VERSION:
                return f'存档版本过新（{version} > {SAVE_VERSION}），请更新游戏'

            # 订单引用已入港角色、未建成宿舍等问题须在清理当前局之前发现。
            port_state = self.world.port_manager.prepare_load(d.get('port'), d['shipgirls'])
            wardrobe_state = self.world.wardrobe_manager.prepare_load(d.get('wardrobe'), d['shipgirls'])

            # 读档可能发生在当前调教过程中，先清理旧会话占用的槽位，避免
            # 当前世界的玩家对象残留旧状态。
            self.world.train_manager.clear_all_continuous_cmds()
            self.world.player.reset_body_slots()
            for sg in self.world.npc_manager.get_all_npcs():
                sg.reset_body_slots()

            tm = d['time']
            self.world.time_manager.day = tm['day']
            self.world.time_manager.hour = tm['hour']
            self.world.time_manager.minute = tm['minute']
            self.world.time_manager.restore_calendar_notes(tm.get('calendar_notes'))
            self.world.time_manager.journal.restore(tm.get('journal'))

            p = d['player']
            metadata = data.get('meta')
            player_name = metadata.get('player_name') if isinstance(metadata, dict) else None
            if isinstance(player_name, str) and player_name:
                self.world.player.name = player_name
            self.world.player.location = p['location']
            player_base = p['base']
            # 旧存档没有精力字段时，按玩家最大精力初始化。
            player_base.setdefault('max_vitality', self.world.player.base.get('max_vitality', 2000))
            player_base.setdefault('vitality', player_base['max_vitality'])
            self.world.player.base = player_base
            self.world.player.money = p['money']
            # 读取旧档时清空上一份存档的钻石余额，保留本档原有资金。
            diamonds = p.get('diamonds', 0)
            self.world.player.set_diamonds(diamonds if type(diamonds) is int else 0)
            # 仅缺少石油字段的旧档使用开局值。余额为零的存档不能借读档补油。
            oil = p.get('oil', self.world.player.STARTING_OIL)
            self.world.player.set_oil(oil if type(oil) is int else 0)
            self.world.player.wake_time = p['wake_time']
            _restore_skills(self.world.player, p)
            self.world.player.juel = p['juel']
            self.world.player.palam = p['palam']
            self.world.player.talent = p['talent']
            self.world.player.cflag = p.get('cflag', self.world.player.cflag)
            self.world.player.body_slots = dict(
                p.get('body_slots', self.world.player.DEFAULT_BODY_SLOTS)
            )
            self.world.player.cmd_cooldowns = dict(p.get('cmd_cooldowns', {}))
            # 旧存档无饥饿度时默认0，有效整数限制在0~1440。
            player_hungry = p.get('hungry', 0)
            if not isinstance(player_hungry, int) or isinstance(player_hungry, bool):
                player_hungry = 0
            self.world.player.hungry = min(max(player_hungry, 0), 1440)

            self.world.port_manager.load(*port_state)
            for sg_id, st in d['shipgirls'].items():
                sg = self.world.npc_manager.shipgirls.get(sg_id)
                if sg is None:
                    continue
                sg.location = st['location']
                sg.base = st['base']
                sg.favor = st['favor']
                sg.trust = st['trust']
                _restore_skills(sg, st)
                sg.juel = st['juel']
                sg.palam = st['palam']
                sg.cflag = st['cflag']
                # 旧版拉菲的午睡被写成工作，删除班次后旧档应立即恢复自由状态。
                if sg.id == 'laffey' and not sg.schedule.get('works'):
                    sg.cflag['working'] = False
                sg.talent = st['talent']
                # 刻印（旧存档无该字段时保持默认0）
                sg.mark = st.get('mark', sg.mark)
                sg.talk_fatigue = st.get('talk_fatigue', 0)
                sg.is_talk_fatigue = st.get('is_talk_fatigue', False)
                # 旧存档无饥饿度时默认0，有效整数限制在0~1440。
                hungry = st.get('hungry', 0)
                if not isinstance(hungry, int) or isinstance(hungry, bool):
                    hungry = 0
                sg.hungry = min(max(hungry, 0), 1440)
                sg.home_access_granted = st.get('home_access_granted') is True
                for field in ('good_mood_days', 'mood_counted_day'):
                    value = st.get(field, 0)
                    setattr(sg, field, value if type(value) is int and 0 <= value <= tm['day'] else 0)
                sg.body_slots = dict(
                    st.get('body_slots', sg.DEFAULT_BODY_SLOTS)
                )
                sg.cmd_cooldowns = dict(st.get('cmd_cooldowns', {}))
                sg.update_palam_level()

            self.world.work_manager.works = d['work']['works']
            self.world.work_manager.works_done = d['work']['works_done']
            self.world.menu_active = d['menu_active']

            sec_id = d['secretary_ship_id']
            self.world.npc_manager.secretary_ship = (
                self.world.npc_manager.shipgirls[sec_id]
                if sec_id and sec_id in self.world.npc_manager.shipgirls else None
            )
            self.world.player.update_palam_level()

            skins = d.get('skins')
            skin_mgr = self.world.skin_manager
            if skins is None:
                # 早期存档没有换装数据，恢复默认外观，不能继承上个槽位解锁的改造皮肤。
                skin_mgr.__init__(self.world.npc_manager)
            else:
                skin_mgr.unlocked_skins = set(skins.get('unlocked_skins', []))
                skin_mgr.locked_skins = set(skins.get('locked_skins', []))
                skin_mgr.ships_wear_skin = dict(skins.get('ships_wear_skin', {}))
                if 'today_shop_skins' in skins:
                    skin_mgr.today_shop_skins = list(skins.get('today_shop_skins', []))
                else:
                    skin_mgr.refresh_daily_shop()

            self.world.item_manager.items = dict(d.get('items') or {})
            self.world.item_manager.shop_stock.deserialize(d.get('shop_stock'), self.world.time_manager.day)

            events = d.get('events')
            self.world.event_manager.load_state(events)

            if hasattr(self.world, 'movement_manager'):
                self.world.movement_manager.deserialize(d.get('movement'))

            self.world.activity_manager.deserialize(d.get('activities'))
            self.world.npc_manager.social.restore(d.get('npc_social'))
            self.world.research_manager.load(d.get('research'))
            self.world.wardrobe_manager.load(wardrobe_state)
            self.world.battle_manager.load(d.get('battle'))

            self.world.collection.deserialize(d.get('collection'))
            self.world.errands.load(d.get('errands'), self.world)
            self.world.home_life.deserialize(d.get('home_life'), self.world.time_manager.get_total_minutes())

            train_state = d.get('train')
            if train_state is None:
                self.world.train_manager.train = None
                self.world.train_mode = False
            else:
                from game_engine.managers.TrainManager import Train

                train = Train(train_state['location'], self.world.player)
                train.actors = list(train_state['actors'])
                train.targets = list(train_state['targets'])
                train.participants = list(train_state['participants'])
                train.initiative = dict(train_state['initiative'])
                train.leader = train_state['leader']
                from game_engine.models.continuous_command import ContinuousCommand
                train.continuous_commands = []
                for cmd_data in train_state.get('continuous_commands', []):
                    cmd = ContinuousCommand(
                        command_key=cmd_data['command_key'],
                        command_name=cmd_data.get('command_name', cmd_data['command_key']),
                        actor_ids=list(cmd_data['actor_ids']),
                        target_ids=list(cmd_data['target_ids']),
                        actor_slots=dict(cmd_data.get('actor_slots', {})),
                        target_slots=dict(cmd_data.get('target_slots', {})),
                    )
                    if cmd_data.get('id'):
                        cmd.id = cmd_data['id']
                    train.continuous_commands.append(cmd)
                self.world.train_manager.train = train
                self.world.train_mode = True

            # 赴约恢复需要已经复原的舰娘路径、活动与会话状态。
            self.world.juus_manager.deserialize(d.get('juus'))
            self.world.command_manager.claw_round = None
            self.world.command_manager.challenge_round = None
            return None
        except (KeyError, TypeError, ValueError) as e:
            return f'存档数据损坏：{e}'

    def _slot_path(self, slot: int) -> Path:
        return self.sav_dir / f'slot_{slot}.json'

    def save_game(self, slot: int) -> dict:
        """保存到槽位，返回 meta（供前端提示）"""
        path = self._slot_path(slot)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = self.serialize_world()
        data['meta']['saved_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        temp_path = path.with_suffix('.tmp')
        try:
            with open(temp_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            temp_path.replace(path)
        finally:
            temp_path.unlink(missing_ok=True)
        return data['meta']

    def load_game(self, slot: int) -> str | None:
        """从槽位读档并还原 world。成功返回 None，失败返回错误信息"""
        path = self._slot_path(slot)
        if not path.exists():
            return '该槽位没有存档'
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            return f'存档读取失败：{e}'
        error = self.deserialize_world(data)
        if error is not None:
            return error
        return None

    def get_save_list(self) -> list[dict]:
        """返回 10 个槽位信息：{slot, has_save, day, hour, minute, player_name, saved_at}"""
        result = []
        for slot in range(1, SLOT_COUNT + 1):
            entry = {'slot': slot, 'has_save': False}
            path = self._slot_path(slot)
            if path.exists():
                try:
                    with open(path, 'r', encoding='utf-8') as f:
                        meta = json.load(f).get('meta', {})
                    entry.update({
                        'has_save': True,
                        'day': meta.get('day'),
                        'hour': meta.get('hour'),
                        'minute': meta.get('minute'),
                        'player_name': meta.get('player_name', ''),
                        'saved_at': meta.get('saved_at', ''),
                    })
                except (json.JSONDecodeError, OSError):
                    entry['has_save'] = False
            result.append(entry)
        return result
