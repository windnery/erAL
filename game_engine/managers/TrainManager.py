from __future__ import annotations
from typing import TYPE_CHECKING

from game_engine.commands._common import get_entity_by_id, get_name_by_id
from config.chara_config import PLAYER_ID
from game_engine.commands._commands import (
    REGISTER_CMD,
    REGISTER_CAN,
    REGISTER_CMD_NAME,
    REGISTER_CAT,
    REGISTER_MODE,
    REGISTER_CONTINUOUS,
    REGISTER_CONTINUOUS_TEXT,
    REGISTER_ACTOR_SLOTS,
    REGISTER_TARGET_SLOTS,
)
from game_engine.models.continuous_command import ContinuousCommand
from game_engine.models.player import Player

if TYPE_CHECKING:
    from game_engine.managers.NpcManager import NpcManager
    from world import World


class Train:
    def __init__(self, location: dict[str, str], player: Player):
        self.location = location
        self.player = player
        self.actors: list[str] = []  # 调教者（执行方）
        self.targets: list[str] = []  # 被调教者（目标方）
        self.participants: list[str] = []  # 会话名册（固定，与两侧列表独立）
        self.initiative: dict[str, int] = {}  # 主导权
        self.leader: str = ''  # 命令方 / 主导权所有者（空字符串表示顺其自然）
        self.continuous_commands: list[ContinuousCommand] = []  # 持续中的指令


# 部分名词性或特殊语义指令的视角名称覆盖表（未列出指令走通用前缀规则）
COMMAND_PERSPECTIVE_NAMES: dict[str, dict[str, str]] = {
    'common_position': {
        'forced_actor': '被迫正常位',
        'force_target': '让对方正常位',
        'passive': '被正常位插入',
    },
}


class TrainManager:
    def __init__(self, npc_manager: NpcManager):
        self.train: Train | None = None  # 表示一整场调教
        self.npc_manager: NpcManager = npc_manager  # npc管理器

    @property
    def world(self) -> World:
        return self.npc_manager.world

    def _get_entity(self, chara_id: str):
        """按 ID 安全获取参与者实体，不存在时返回 None。"""
        if chara_id == PLAYER_ID:
            return self.world.player
        return self.npc_manager.shipgirls.get(chara_id)

    def _is_unconscious(self, chara_id: str) -> bool:
        """判断指定角色是否处于神志不清状态。"""
        entity = self._get_entity(chara_id)
        return bool(entity is not None and entity.cflag.get('unconscious', False))

    def _effective_participants(self) -> list[str]:
        """返回有效参与者列表（兼容部分测试只设置 actors/targets 的构造方式）。"""
        if not self.train:
            return []
        if self.train.participants:
            return self.train.participants
        return list(dict.fromkeys(self.train.actors + self.train.targets))

    def sync_leader(self) -> str:
        """校验并同步当前命令方：若不在名册中或已神志不清，自动清空为顺其自然。"""
        if not self.train or not self.train.leader:
            return ''
        valid_ids = self._effective_participants()
        if self.train.leader not in valid_ids or self._is_unconscious(self.train.leader):
            self.train.leader = ''
        return self.train.leader

    def get_perspective(self) -> str:
        """根据三身份（命令方、执行方、目标方）确定当前调教指令的玩家视角。

        返回值：
        - 'normal'：玩家作为执行方主导（或顺其自然），或玩家未直接处于任一侧（第三方视角）
        - 'forced_actor'：玩家为执行方，但命令方不在执行方中（被目标或第三方命令去执行）
        - 'force_target'：玩家为目标方，且玩家亲自担任命令方（命令执行方对自己动作）
        - 'passive'：玩家为目标方，且由对方主导或顺其自然（被动承受）
        """
        if not self.train or not self.train.actors or not self.train.targets:
            return 'normal'
        leader = self.sync_leader()
        player_is_actor = PLAYER_ID in self.train.actors
        player_is_target = PLAYER_ID in self.train.targets

        if player_is_actor:
            if not leader or leader in self.train.actors:
                return 'normal'
            return 'forced_actor'
        if player_is_target:
            if leader == PLAYER_ID:
                return 'force_target'
            return 'passive'
        return 'normal'

    def format_command_name(self, key: str, base_name: str, cat: str | None = None) -> str:
        """按当前三身份视角和人数格式化调教指令显示名称。"""
        if not self.train or not self.train.actors or not self.train.targets:
            return base_name
        resolved_cat = cat if cat is not None else REGISTER_CAT.get(key)
        if resolved_cat == '特殊':
            return base_name

        perspective = self.get_perspective()
        override = COMMAND_PERSPECTIVE_NAMES.get(key, {}).get(perspective)
        if override:
            return override

        if perspective == 'forced_actor':
            return f'被迫{base_name}'
        if perspective == 'force_target':
            return f'让对方{base_name}'
        if perspective == 'passive':
            return f'被{base_name}'

        # 主动 / 第三方正常视角：根据多人参与情况附加简洁修饰
        act_num = len(self.train.actors)
        tar_num = len(self.train.targets)
        if act_num > 1 and tar_num > 1:
            return f'共同{base_name}'
        if act_num > 1:
            return f'一起{base_name}'
        if tar_num > 1:
            return f'同时{base_name}'
        return base_name

    def get_action_prompt(self) -> str:
        """生成调教指令区顶部的三身份行动关系句。"""
        if not self.train:
            return ''
        leader = self.sync_leader()
        if not self.train.actors and not self.train.targets:
            return '请先在下方选择执行方与目标方'
        if not self.train.actors:
            return '请先在下方选择执行方'
        if not self.train.targets:
            return '请先在下方选择目标方'

        actor_str = '、'.join(get_name_by_id(self.world.player, cid) for cid in self.train.actors)
        target_str = '、'.join(get_name_by_id(self.world.player, cid) for cid in self.train.targets)
        if not leader:
            return f'「{actor_str}」对「{target_str}」——（顺其自然）'

        leader_name = get_name_by_id(self.world.player, leader)
        if leader == PLAYER_ID and self.train.targets == [PLAYER_ID]:
            return f'「{leader_name}」命令「{actor_str}」对自己——'
        if leader in self.train.actors:
            return f'「{actor_str}」对「{target_str}」——（命令方：{leader_name}）'
        return f'遵照「{leader_name}」的命令，「{actor_str}」对「{target_str}」——'

    def get_train_commands(self):
        """返回当前调教会话可用的调教指令列表（仅 train_mode=True 的指令）
        与 _get_location_commands 同约定：can 收 world（单参数）
        """
        if not self.train:
            return []
        self.sync_leader()
        perspective = self.get_perspective()
        commands = []
        for key in REGISTER_CMD:
            if not REGISTER_MODE.get(key):
                continue
            can = REGISTER_CAN.get(key)
            if can and not can(self.world):
                continue
            base_name = REGISTER_CMD_NAME[key]
            cat = REGISTER_CAT[key]
            commands.append({
                'key': key,
                'name': self.format_command_name(key, base_name, cat),
                'base_name': base_name,
                'cat': cat,
                'perspective': perspective,
                'continuous': REGISTER_CONTINUOUS.get(key, False),
                'continuous_active': self.has_continuous_cmd(key),
            })
        return commands

    def has_continuous_cmd(
        self,
        command_key: str,
        actor_ids: list[str] | None = None,
        target_ids: list[str] | None = None,
    ) -> bool:
        """判断当前训练中同一执行方/目标方组合是否已有同类持续指令。"""
        if not self.train:
            return False
        actors = tuple(sorted(self.train.actors if actor_ids is None else actor_ids))
        targets = tuple(sorted(self.train.targets if target_ids is None else target_ids))
        return any(
            cmd.command_key == command_key
            and tuple(sorted(cmd.actor_ids)) == actors
            and tuple(sorted(cmd.target_ids)) == targets
            for cmd in self.train.continuous_commands
        )

    def add_continuous_cmd(self, command_key: str, actor_ids: list[str], target_ids: list[str]) -> ContinuousCommand | None:
        """添加持续性指令并扣减身体槽位"""
        if not self.train:
            return None

        # 同一指令在同一组 (actors, targets) 上只保留一条；多人场景下不同组合允许并存。
        if not REGISTER_CONTINUOUS.get(command_key) or self.has_continuous_cmd(command_key, actor_ids, target_ids):
            return None
        # 同一人不能重复占用槽位，换侧后旧的操作也不能重新登记。
        if (not actor_ids or not target_ids or len(set(actor_ids + target_ids)) != len(actor_ids) + len(target_ids)
                or not set(actor_ids).issubset(self.train.actors)
                or not set(target_ids).issubset(self.train.targets)):
            return None

        command_name = REGISTER_CMD_NAME.get(command_key, command_key)
        actor_slots = REGISTER_ACTOR_SLOTS.get(command_key, {})
        target_slots = REGISTER_TARGET_SLOTS.get(command_key, {})

        # 检查所有调教方槽位
        for aid in actor_ids:
            actor = get_entity_by_id(self.world.player, aid)
            if not actor or not actor.has_body_slots(actor_slots):
                return None

        # 检查所有被调教方槽位
        for tid in target_ids:
            target = get_entity_by_id(self.world.player, tid)
            if not target or not target.has_body_slots(target_slots):
                return None

        # 扣减槽位
        for aid in actor_ids:
            actor = get_entity_by_id(self.world.player, aid)
            if actor:
                actor.consume_body_slots(actor_slots)

        for tid in target_ids:
            target = get_entity_by_id(self.world.player, tid)
            if target:
                target.consume_body_slots(target_slots)

        cmd = ContinuousCommand(
            command_key=command_key,
            command_name=command_name,
            actor_ids=list(actor_ids),
            target_ids=list(target_ids),
            actor_slots=dict(actor_slots),
            target_slots=dict(target_slots),
        )
        self.train.continuous_commands.append(cmd)
        return cmd

    def cancel_continuous_cmd(self, cmd_id: str) -> bool:
        """解除指定的持续性指令并归还身体槽位"""
        if not self.train:
            return False

        cmd = next(
            (c for c in self.train.continuous_commands if c.id == cmd_id), None)
        if not cmd:
            return False

        # 归还调教方槽位
        for aid in cmd.actor_ids:
            actor = get_entity_by_id(self.world.player, aid)
            if actor:
                actor.restore_body_slots(cmd.actor_slots)

        # 归还被调教方槽位
        for tid in cmd.target_ids:
            target = get_entity_by_id(self.world.player, tid)
            if target:
                target.restore_body_slots(cmd.target_slots)

        self.train.continuous_commands.remove(cmd)
        return True

    def clear_all_continuous_cmds(self) -> None:
        """清空所有持续性指令并归还所有槽位"""
        if not self.train:
            return

        for cmd in list(self.train.continuous_commands):
            for aid in cmd.actor_ids:
                actor = get_entity_by_id(self.world.player, aid)
                if actor:
                    actor.restore_body_slots(cmd.actor_slots)
            for tid in cmd.target_ids:
                target = get_entity_by_id(self.world.player, tid)
                if target:
                    target.restore_body_slots(cmd.target_slots)

        self.train.continuous_commands.clear()

    def get_continuous_state(self) -> list[dict]:
        """获取当前持续性指令状态列表供前端渲染"""
        if not self.train:
            return []

        result = []
        for cmd in self.train.continuous_commands:
            actor_names = [get_name_by_id(self.world.player, aid) for aid in cmd.actor_ids]
            target_names = [get_name_by_id(self.world.player, tid) for tid in cmd.target_ids]
            actor_str = "、".join(actor_names)
            target_str = "、".join(target_names)
            template = REGISTER_CONTINUOUS_TEXT.get(cmd.command_key)
            if template:
                text = template.format(actors=actor_str, targets=target_str)
            else:
                target_suffix = f"（目标：{target_str}）" if target_str else ""
                text = f"{actor_str}正在执行{cmd.command_name}{target_suffix}"
            result.append({
                'id': cmd.id,
                'command_key': cmd.command_key,
                'command_name': cmd.command_name,
                'text': text,
            })
        return result

    def new_train(self, participants: list[str], initiative: dict[str, int], leader: str = PLAYER_ID):
        """开始一场调教"""
        # 进入调教模式
        self.world.train_mode = True
        # 初始化一场调教
        region = self.world.player.location['region']
        node = self.world.player.location['node']
        self.train = Train({'region': region, 'node': node}, self.world.player)
        self.train.participants = list(dict.fromkeys(participants))
        # 默认分侧：玩家为调教者，其余为被调教者（之后可经 toggle_actor/toggle_target 动态调整）
        self.train.actors = [p for p in self.train.participants if p == PLAYER_ID]
        self.train.targets = [p for p in self.train.participants if p != PLAYER_ID]
        self.train.initiative = dict(initiative)
        self.train.leader = leader

    def end_train(self):
        """结束一场调教"""
        if not self.train:
            return

        # 清除所有持续性指令并归还槽位
        self.clear_all_continuous_cmds()

        # 解除神志不清状态与重置身体槽位
        for cid in self.train.participants:
            entity = self.world.player if cid == PLAYER_ID else self.npc_manager.shipgirls.get(
                cid)
            if entity is not None:
                entity.cflag['unconscious'] = False
                entity.reset_body_slots()

        self.train = None
        self.world.train_mode = False
        # 调教期间舰娘调度被冻结（忽略睡觉等），结束后按当前时间立即重新调度
        self.npc_manager.update_positions(
            0, self.world.map_manager, self.world.player)

    def _prune_invalid_continuous_cmds(self) -> None:
        """解绑因参与者离侧或换侧而不再匹配的持续指令并归还槽位。"""
        if not self.train:
            return
        actor_set = set(self.train.actors)
        target_set = set(self.train.targets)
        for cmd in list(self.train.continuous_commands):
            if not set(cmd.actor_ids).issubset(actor_set) or not set(cmd.target_ids).issubset(target_set):
                self.cancel_continuous_cmd(cmd.id)

    def _toggle(self, field: str, chara_id: str) -> str:
        """把角色加入/移出某个列表（互斥：加入一侧自动移出另一侧）"""
        if not self.train:
            return '当前没有调教会话'
        if chara_id not in self.train.participants:
            return f'{chara_id}不在本次调教参与者中'
        lists = {'actors': self.train.actors, 'targets': self.train.targets}
        other = {'actors': self.train.targets, 'targets': self.train.actors}
        if chara_id in lists[field]:
            lists[field].remove(chara_id)
        else:
            if chara_id in other[field]:
                other[field].remove(chara_id)
            lists[field].append(chara_id)
        self._prune_invalid_continuous_cmds()
        return ''

    def toggle_actor(self, chara_id: str) -> str:
        """把角色加入/移出调教者列表（互斥）"""
        return self._toggle('actors', chara_id)

    def toggle_target(self, chara_id: str) -> str:
        """把角色加入/移出被调教者列表（互斥）"""
        return self._toggle('targets', chara_id)

    def set_leader(self, chara_id: str) -> str:
        """直接设置命令方（传空字符串表示顺其自然）。"""
        if not self.train:
            return '当前没有调教会话'
        if chara_id == '':
            self.train.leader = ''
            return ''
        if chara_id not in self.train.participants:
            return f'{chara_id}不在本次调教参与者中'
        if self._is_unconscious(chara_id):
            return '该角色已神志不清，无法持有主导权'
        self.train.leader = chara_id
        return ''

    def toggle_leader(self, chara_id: str) -> str:
        """切换命令方：点击当前命令方取消为顺其自然，点击其他清醒角色切换为其主导。"""
        if not self.train:
            return '当前没有调教会话'
        if chara_id not in self.train.participants:
            return f'{chara_id}不在本次调教参与者中'
        if self.train.leader == chara_id:
            self.train.leader = ''
            return ''
        if self._is_unconscious(chara_id):
            return '该角色已神志不清，无法持有主导权'
        self.train.leader = chara_id
        return ''

    def set_sole_actor(self, chara_id: str) -> str:
        """[⇔] 仅将指定角色设为唯一执行方（自动从目标方移出，清空其余执行方）。"""
        if not self.train:
            return '当前没有调教会话'
        if chara_id not in self.train.participants:
            return f'{chara_id}不在本次调教参与者中'
        if chara_id in self.train.targets:
            self.train.targets.remove(chara_id)
        self.train.actors = [chara_id]
        self._prune_invalid_continuous_cmds()
        return ''

    def set_sole_target(self, chara_id: str) -> str:
        """[⇔] 仅将指定角色设为唯一目标方（自动从执行方移出，清空其余目标方）。"""
        if not self.train:
            return '当前没有调教会话'
        if chara_id not in self.train.participants:
            return f'{chara_id}不在本次调教参与者中'
        if chara_id in self.train.actors:
            self.train.actors.remove(chara_id)
        self.train.targets = [chara_id]
        self._prune_invalid_continuous_cmds()
        return ''

    def swap_sides(self) -> str:
        """[执行/目标反转] 互换执行方与目标方名单。"""
        if not self.train:
            return '当前没有调教会话'
        self.train.actors, self.train.targets = list(self.train.targets), list(self.train.actors)
        self._prune_invalid_continuous_cmds()
        return ''

    def reset_player_command(self) -> str:
        """[让我命令] 复位为指挥官主导：玩家担任命令方与唯一执行方，其余参与者为目标方。"""
        if not self.train:
            return '当前没有调教会话'
        if PLAYER_ID in self.train.participants:
            self.train.leader = '' if self._is_unconscious(PLAYER_ID) else PLAYER_ID
            self.train.actors = [PLAYER_ID]
            self.train.targets = [p for p in self.train.participants if p != PLAYER_ID]
        else:
            self.train.leader = ''
        self._prune_invalid_continuous_cmds()
        return ''

    def initiative_cmp(self, chara_id1: str, chara_id2: str):
        """比较两个角色的主导权"""
        if not self.train:
            # 没有调教会话时，默认玩家主导(不过正常流程应该不存在这种情况)
            return True
        return self.train.initiative.get(chara_id1, 0) - self.train.initiative.get(chara_id2, 0) >= 0
