import json
import random
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from config.abl_config import EXP2ABL, PRACTICE_MINUTES_PER_EXP
from config.time_config import FOLLOW_MINUTES
from game_engine.logging_config import get_app_root

if TYPE_CHECKING:
    from game_engine.models.character import Character
    from world import World

SAVE_VERSION = 3
SLOT_COUNT = 10
MAX_SLOTS = 10


def _load_memo(world):
    """恢复期间这些资料只读。重建道路时另建整张矩阵，调度观察者则始终属于当前客户端。"""
    shared = (
        world.map_manager._dist, world.map_manager._nxt, world.npc_manager.shipgirls_db,
        world.item_manager.items_db, world.skin_manager.skin_db, world.port_manager.catalog,
        world.research_manager.projects, world.research_manager.products,
        world.time_manager.step_observer, world.activity_manager.roll_observer,
        world.npc_manager._room_observer,
    )
    return {id(value): value for value in shared if value is not None}


def _load_draft(world):
    """隔离本次恢复。名单会从存档重建，跳过旧舰娘、旧会话及本机图鉴的锁和磁盘路径。"""
    memo = _load_memo(world)
    # 港区会用旧名单的编号判断是否需要拆掉原来的科研舰宿舍。
    memo[id(world.npc_manager.shipgirls)] = dict.fromkeys(world.npc_manager.shipgirls)
    for old in (world.codex_manager, world.npc_manager.secretary_ship, world.train_manager.train,
                world.command_manager.claw_round, world.command_manager.challenge_round,
                world.battle_manager.battle, world.sea_manager.sortie):
        if old is not None:
            memo[id(old)] = None
    draft = deepcopy(world, memo)
    draft.codex_manager = type(world.codex_manager)(draft)
    return draft


def _adopt_draft(world, draft):
    """所有可能失败的恢复与复制先完成。前端、指令和调度持有的管理器引用继续有效。"""
    pairs = [(world, draft)]
    for name, owner in vars(world).items():
        if name in ('save_manager', 'codex_manager'):
            continue
        if name.endswith('_manager') or name in ('player', 'collection', 'errands', 'home_life'):
            pairs.append((owner, getattr(draft, name)))
    memo = _load_memo(draft)
    memo[id(draft.save_manager)] = world.save_manager
    memo[id(draft.codex_manager)] = world.codex_manager
    memo.update({id(new): old for old, new in pairs})
    # 新名单中的对象只存角色数据，秘书舰、活动参与者等必须继续引用同一个人。
    memo.update({id(ship): ship for ship in draft.npc_manager.shipgirls.values()})
    states = deepcopy([vars(new) for _, new in pairs], memo)
    originals = [(owner, vars(owner)) for owner, _ in pairs]
    try:
        for (owner, _), state in zip(originals, states):
            owner.__dict__ = state
    except Exception:
        # 管理器将来若增加赋值检查，切换一半失败也要把前面换过的对象一起恢复。
        for owner, original in originals:
            object.__setattr__(owner, '__dict__', original)
        raise


def _require_fields(record, expected, *keys):
    """只检查恢复时直接读取的字段。旧档缺少的可选项仍由各自模块补齐。"""
    if not isinstance(record, dict):
        raise ValueError('存档记录格式无效')
    for key in keys:
        value = record[key]
        if not isinstance(value, expected) or (expected is int and isinstance(value, bool)):
            raise ValueError(f'字段 {key} 格式无效')


def _check_before_load(data, ship_ids):
    """在解除当前会话、改变余额或重建名单前核对本次恢复的必填结构。"""
    _require_fields(data, dict, 'time', 'work', 'player')
    _require_fields(data, bool, 'menu_active')
    _require_fields(data, (str, type(None)), 'secretary_ship_id')
    _require_fields(data['work'], int, 'works', 'works_done')
    _require_fields(data['time'], int, 'day')
    if data['time']['day'] < 1:
        raise ValueError('游戏日期无效')
    player = data['player']
    _require_fields(player, int, 'money')
    for clock in (data['time'], player['wake_time']):
        _require_fields(clock, int, 'hour', 'minute')
        if not 0 <= clock['hour'] < 24 or not 0 <= clock['minute'] < 60:
            raise ValueError('游戏时刻无效')

    # 旧档可能含有现已移除的舰娘，沿用下方恢复逻辑，只核对本次实际载入的角色。
    ships = data['shipgirls']
    for key in [None, *ship_ids]:
        if key is not None and key not in ships:
            continue
        record = player if key is None else ships[key]
        _require_fields(record, dict, 'location', 'base', 'abl', 'exp', 'juel', 'palam', 'talent')
        _require_fields(record['location'], str, 'region', 'node')
        if any(type(v) not in (int, float) for v in record['palam'].values()):
            raise ValueError('角色参数格式无效')
        if key is not None:
            _require_fields(record, dict, 'cflag')
            _require_fields(record, int, 'favor', 'trust')

    # 只有存了待处理事件，恢复时才会直接读取事件编号和选项。
    events = data.get('events')
    choice = events.get('pending_choice') if isinstance(events, dict) else None
    if choice:
        _require_fields(choice, str, 'event_id')
        for option in choice.get('options', []):
            _require_fields(option, str, 'key', 'text')

    train = data.get('train')
    if train is not None:
        _require_fields(train, dict, 'location', 'initiative')
        _require_fields(train, list, 'actors', 'targets', 'participants')
        _require_fields(train, str, 'leader')
        for command in train.get('continuous_commands', []):
            _require_fields(command, str, 'command_key')
            _require_fields(command, list, 'actor_ids', 'target_ids')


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
                'follow_until': sg.follow_until if sg.cflag.get('following') else None,
                'awake_until': sg.awake_until,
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
                'sea': world.sea_manager.save(),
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
        """内存存档可能直接引用局内字典，先复制以免旧档补字段改到原件。"""
        return self._load_isolated(data, copy_input=True)

    def _load_isolated(self, data: dict, *, copy_input: bool) -> str | None:
        """整体恢复成功后才更换当前局状态。失败时保留战斗、会话及尚未提交的报价。"""
        world = self.world
        npc_type = type(world.npc_manager)
        previous, rng = npc_type.shipgirls, random.getstate()
        loaded = False
        try:
            draft = _load_draft(world)
            npc_type.shipgirls = draft.npc_manager.shipgirls
            error = draft.save_manager._restore(deepcopy(data) if copy_input else data)
            if error is not None:
                return error
            _adopt_draft(world, draft)
            loaded = True
            return None
        except Exception as error:
            return f'存档恢复失败：{error}'
        finally:
            # 旧指令按类属性读取当前名单。恢复活动时还可能消耗随机数。
            npc_type.shipgirls = world.npc_manager.shipgirls if loaded else previous
            if not loaded:
                random.setstate(rng)

    def _restore(self, data: dict) -> str | None:
        """只在临时世界中应用存档，保持各模块现有的旧档缺省规则。"""
        try:
            _require_fields(data, dict, 'data')
            version = data.get('version', 1)
            d = data['data']
            if version > SAVE_VERSION:
                return f'存档版本过新（{version} > {SAVE_VERSION}），请更新游戏'

            # 订单引用已入港角色、未建成宿舍等问题须在清理当前局之前发现。
            port_state = self.world.port_manager.prepare_load(d.get('port'), d['shipgirls'])
            wardrobe_state = self.world.wardrobe_manager.prepare_load(d.get('wardrobe'), d['shipgirls'])
            _check_before_load(d, port_state[1])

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
                # 恢复主动叫醒的清醒期，旧档或已过期值按无豁免处理。
                now = self.world.time_manager.get_total_minutes()
                awake_until = st.get('awake_until')
                sg.awake_until = (
                    awake_until if type(awake_until) is int and awake_until > now else None
                )
                # 旧档中未计时的约定沿用原规则，新邀请只恢复原截止时间，绝不因读档续期。
                sg.follow_until = None
                until = st.get('follow_until')
                if sg.cflag.get('following') and until is not None:
                    if type(until) is int and now < until <= now + FOLLOW_MINUTES:
                        sg.follow_until = until
                    else:
                        sg.cflag['following'] = False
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
            if self.world.npc_manager.secretary_ship:
                self.world.npc_manager.assign_secretary_room(sec_id)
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
            # 舰装、在港名单和战术全部恢复后，才能重演未结束的海战。
            self.world.sea_manager.load(d.get('sea'))
            return None
        except (KeyError, TypeError, ValueError) as e:
            return f'存档数据损坏：{e}'

    def _slot_path(self, slot: int) -> Path:
        return self.sav_dir / f'slot_{slot}.json'

    def slot_version(self, slot: int) -> str:
        """标记玩家看到的槽位。空槽与有文件但无法解析的槽位必须区分。"""
        try:
            stat = self._slot_path(slot).stat()
        except FileNotFoundError:
            return ''
        return f'{stat.st_ino}:{stat.st_mtime_ns}:{stat.st_size}'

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
        except (ValueError, OSError, RecursionError) as e:
            return f'存档读取失败：{e}'
        # 刚从文档解析出的数据不共享局内对象，无需再完整复制一份。
        return self._load_isolated(data, copy_input=False)

    def get_save_list(self) -> list[dict]:
        """返回 10 个槽位信息：{slot, has_save, day, hour, minute, player_name, saved_at}"""
        result = []
        for slot in range(1, SLOT_COUNT + 1):
            entry = {'slot': slot, 'has_save': False}
            try:
                entry['version'] = self.slot_version(slot)
            except OSError:
                # 无法确定现有文件状态时，界面不得将它作为空槽覆盖。
                entry['version'] = None
            path = self._slot_path(slot)
            if path.exists():
                try:
                    with open(path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    _require_fields(data, dict, 'data')
                    meta = data.get('meta') if isinstance(data.get('meta'), dict) else {}
                    entry.update({
                        'has_save': True,
                        'day': meta.get('day'),
                        'hour': meta.get('hour'),
                        'minute': meta.get('minute'),
                        'player_name': meta.get('player_name', ''),
                        'saved_at': meta.get('saved_at', ''),
                    })
                except (KeyError, ValueError, OSError, RecursionError):
                    entry['has_save'] = False
            result.append(entry)
        return result
