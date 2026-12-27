# -*- coding: utf-8 -*-
"""调教模式三身份交互框架测试：命令方/执行方/目标方、动态视角命名、主导权反夺、快捷操作与存读档。"""

import random

import pytest

from config.chara_config import PLAYER_ID
from config.initiative_config import (
    LEADER_STEAL_BASE_CHANCE,
    LEADER_STEAL_DIFF_THRESHOLD,
    LEADER_STEAL_MAX_CHANCE,
)
from game_engine.commands._context import CommandContext
from game_engine.data_pipeline.initiative_calc import (
    initiative_leader_steal_proc,
    leader_steal_chance,
)


@pytest.fixture(autouse=True)
def cleanup_train_roles(world):
    """每次测试后清理调教会话和角色临时状态。"""
    yield
    if world.train_manager.train is not None:
        world.train_manager.end_train()
    world.player.cflag['unconscious'] = False
    world.player.reset_body_slots()
    for cid in ('Z23', 'laffey'):
        sg = world.npc_manager.shipgirls.get(cid)
        if sg is not None:
            sg.cflag['unconscious'] = False
            sg.reset_body_slots()


def _start_trio_train(world, leader: str = PLAYER_ID):
    """开启 3 人调教会话（指挥官、Z23、拉菲）。"""
    world.train_manager.new_train(
        [PLAYER_ID, 'Z23', 'laffey'],
        {PLAYER_ID: 100, 'Z23': 40, 'laffey': 20},
        leader=leader,
    )
    return world.train_manager


class TestLeaderAndQuickControls:
    """命令方切换、[⇔] 独占切换、[执行/目标反转]、[让我命令]。"""

    def test_toggle_and_clear_leader(self, world):
        tm = _start_trio_train(world, leader=PLAYER_ID)
        assert tm.train.leader == PLAYER_ID

        # 再次点击当前命令方 -> 清空为顺其自然
        assert tm.toggle_leader(PLAYER_ID) == ''
        assert tm.train.leader == ''

        # 设为 Z23 主导
        assert tm.toggle_leader('Z23') == ''
        assert tm.train.leader == 'Z23'

        # 非参与者返回错误且不改变原命令方
        assert tm.toggle_leader('unknown_ship') != ''
        assert tm.train.leader == 'Z23'

    def test_unconscious_cannot_be_leader_and_auto_clears(self, world):
        tm = _start_trio_train(world, leader='laffey')
        laffey = world.npc_manager.shipgirls['laffey']
        laffey.cflag['unconscious'] = True

        # 同步后自动清空失神命令方
        assert tm.sync_leader() == ''
        assert tm.train.leader == ''

        # 拒绝将失神角色重新设为命令方
        err = tm.toggle_leader('laffey')
        assert err != ''
        assert tm.train.leader == ''

    def test_energy_zero_clears_target_leader(self, world):
        tm = _start_trio_train(world, leader='laffey')
        laffey = world.npc_manager.shipgirls['laffey']
        laffey.set_energy(10)
        ctx = CommandContext(world)
        ctx.consume(energy=50, chara=laffey)

        assert laffey.cflag['unconscious'] is True
        assert tm.train.initiative['laffey'] == 0
        assert tm.train.leader == ''

    def test_sole_actor_and_sole_target(self, world):
        tm = _start_trio_train(world)
        assert tm.train.actors == [PLAYER_ID]
        assert tm.train.targets == ['Z23', 'laffey']

        # [⇔] 设 Z23 为唯一执行方：从 targets 移出，原执行方 player 被清空
        assert tm.set_sole_actor('Z23') == ''
        assert tm.train.actors == ['Z23']
        assert tm.train.targets == ['laffey']

        # [⇔] 设 player 为唯一目标方：原目标方 laffey 被清空
        assert tm.set_sole_target(PLAYER_ID) == ''
        assert tm.train.actors == ['Z23']
        assert tm.train.targets == [PLAYER_ID]

    def test_swap_sides_and_reset_player_command(self, world):
        tm = _start_trio_train(world, leader='Z23')
        tm.set_sole_actor('Z23')
        tm.set_sole_target(PLAYER_ID)

        # 反转两侧
        assert tm.swap_sides() == ''
        assert tm.train.actors == [PLAYER_ID]
        assert tm.train.targets == ['Z23']
        # 反转不改变命令方
        assert tm.train.leader == 'Z23'

        # 让我命令：复位为指挥官命令 + 唯一执行 + 其余全部目标
        assert tm.reset_player_command() == ''
        assert tm.train.leader == PLAYER_ID
        assert tm.train.actors == [PLAYER_ID]
        assert tm.train.targets == ['Z23', 'laffey']


class TestPerspectiveAndDynamicNaming:
    """顶部行动关系句与 4 视角动态指令命名。"""

    def test_four_perspectives_and_special_commands(self, world):
        tm = world.train_manager
        tm.new_train([PLAYER_ID, 'Z23'], {PLAYER_ID: 100, 'Z23': 50}, leader=PLAYER_ID)

        # 1. 主动正常视角：指挥官执行 + 指挥官命令
        assert tm.get_perspective() == 'normal'
        assert tm.format_command_name('caress', '爱抚', '爱抚') == '爱抚'
        assert tm.format_command_name('common_position', '正常位', '性交') == '正常位'
        assert '「指挥官」对「Z23」' in tm.get_action_prompt()
        assert '命令方：指挥官' in tm.get_action_prompt()

        # 2. 被强迫执行：指挥官执行 + Z23 命令
        tm.set_leader('Z23')
        assert tm.get_perspective() == 'forced_actor'
        assert tm.format_command_name('caress', '爱抚', '爱抚') == '被迫爱抚'
        assert tm.format_command_name('common_position', '正常位', '性交') == '被迫正常位'
        assert tm.format_command_name('end_train', '结束调教', '特殊') == '结束调教'
        assert '遵照「Z23」的命令' in tm.get_action_prompt()

        # 3. 玩家在目标方 + 玩家主导：让对方执行
        tm.swap_sides()  # actors=['Z23'], targets=['player']
        tm.set_leader(PLAYER_ID)
        assert tm.get_perspective() == 'force_target'
        assert tm.format_command_name('caress', '爱抚', '爱抚') == '让对方爱抚'
        assert tm.format_command_name('common_position', '正常位', '性交') == '让对方正常位'
        assert tm.get_action_prompt() == '「指挥官」命令「Z23」对自己——'

        # 4. 玩家在目标方 + 对方主导或顺其自然：被动承受
        tm.set_leader('Z23')
        assert tm.get_perspective() == 'passive'
        assert tm.format_command_name('caress', '爱抚', '爱抚') == '被爱抚'
        assert tm.format_command_name('common_position', '正常位', '性交') == '被正常位插入'
        assert tm.format_command_name('do_nothing', '什么都不做', '特殊') == '什么都不做'

        tm.set_leader('')
        assert tm.get_perspective() == 'passive'
        assert '顺其自然' in tm.get_action_prompt()

    def test_third_party_and_multi_actor_target_labels(self, world):
        tm = _start_trio_train(world, leader=PLAYER_ID)

        # 单执行多目标：同时爱抚
        assert tm.format_command_name('caress', '爱抚', '爱抚') == '同时爱抚'

        # 多执行单目标：一起爱抚
        tm.toggle_actor('Z23')  # actors=['player', 'Z23'], targets=['laffey']
        assert tm.format_command_name('caress', '爱抚', '爱抚') == '一起爱抚'

        # 第三方发令：指挥官命令 Z23 对拉菲
        tm.set_sole_actor('Z23')
        tm.set_sole_target('laffey')
        assert tm.get_perspective() == 'normal'
        assert tm.format_command_name('caress', '爱抚', '爱抚') == '爱抚'
        assert tm.get_action_prompt() == '遵照「指挥官」的命令，「Z23」对「拉菲」——'

    def test_empty_side_prompts(self, world):
        tm = _start_trio_train(world)
        tm.toggle_actor(PLAYER_ID)
        assert tm.get_action_prompt() == '请先在下方选择执行方'
        tm.toggle_target('Z23')
        tm.toggle_target('laffey')
        assert tm.get_action_prompt() == '请先在下方选择执行方与目标方'


class TestInitiativeLeaderSteal:
    """主导权数值驱动的命令方反夺。"""

    def test_steal_chance_boundaries(self):
        assert leader_steal_chance(100, 100) == 0.0
        assert leader_steal_chance(100, 100 + LEADER_STEAL_DIFF_THRESHOLD) == 0.0
        assert leader_steal_chance(100, 100 + LEADER_STEAL_DIFF_THRESHOLD + 1) >= LEADER_STEAL_BASE_CHANCE
        assert leader_steal_chance(0, 10000) == LEADER_STEAL_MAX_CHANCE

    def test_steal_succeeds_when_ahead_and_roll_hits(self, world):
        tm = _start_trio_train(world, leader=PLAYER_ID)
        tm.train.initiative = {PLAYER_ID: 20, 'Z23': 120, 'laffey': 40}
        chara_map = {
            PLAYER_ID: world.player,
            'Z23': world.npc_manager.shipgirls['Z23'],
            'laffey': world.npc_manager.shipgirls['laffey'],
        }

        # 固定随机源保证命中反夺
        class _FixedZeroRng(random.Random):
            def random(self):
                return 0.0

        mes = initiative_leader_steal_proc(tm.train, chara_map, rng=_FixedZeroRng())
        assert tm.train.leader == 'Z23'
        assert 'Z23' in mes and '夺走了主导权' in mes

    def test_steal_skipped_when_neutral_or_unconscious(self, world):
        tm = _start_trio_train(world, leader='')
        tm.train.initiative = {PLAYER_ID: 0, 'Z23': 200, 'laffey': 0}
        chara_map = {
            PLAYER_ID: world.player,
            'Z23': world.npc_manager.shipgirls['Z23'],
            'laffey': world.npc_manager.shipgirls['laffey'],
        }

        class _FixedZeroRng(random.Random):
            def random(self):
                return 0.0

        # 顺其自然不反夺
        assert initiative_leader_steal_proc(tm.train, chara_map, rng=_FixedZeroRng()) == ''
        assert tm.train.leader == ''

        # 挑战者失神时不反夺
        tm.train.leader = PLAYER_ID
        chara_map['Z23'].cflag['unconscious'] = True
        assert initiative_leader_steal_proc(tm.train, chara_map, rng=_FixedZeroRng()) == ''
        assert tm.train.leader == PLAYER_ID


class TestMultiPairContinuousAndSave:
    """多人持续指令组合判重、精准解绑与三身份状态存读档。"""

    def test_multi_pair_continuous_and_selective_prune(self, world):
        tm = _start_trio_train(world)
        z23 = world.npc_manager.shipgirls['Z23']
        laffey = world.npc_manager.shipgirls['laffey']
        z23.abl['desire_abl'] = 20
        laffey.abl['desire_abl'] = 20

        # 先设定 player -> laffey 并开启持续爱抚
        tm.set_sole_target('laffey')
        cmd1 = tm.add_continuous_cmd('caress', [PLAYER_ID], ['laffey'])
        assert cmd1 is not None
        assert tm.has_continuous_cmd('caress') is True

        # 把 Z23 加入执行方：不解绑原 player -> laffey 的持续指令
        tm.toggle_actor('Z23')
        assert len(tm.train.continuous_commands) == 1
        # 当前组合已变为 [player, Z23] -> [laffey]，与旧组合不同，允许再登记一条（只要槽位够）
        assert tm.has_continuous_cmd('caress') is False
        cmd2 = tm.add_continuous_cmd('caress', [PLAYER_ID, 'Z23'], ['laffey'])
        assert cmd2 is not None
        assert len(tm.train.continuous_commands) == 2

        # 把 Z23 移出执行方：仅解绑涉及 Z23 的 cmd2，保留 cmd1
        tm.toggle_actor('Z23')
        assert [c.id for c in tm.train.continuous_commands] == [cmd1.id]

    def test_state_and_save_roundtrip_with_empty_and_npc_leader(self, world, tmp_path):
        tm = _start_trio_train(world, leader='')
        state = world.get_state()
        assert state['train_leader'] == ''
        assert '顺其自然' in state['train_action_prompt']
        assert all(p['is_leader'] is False for p in state['train_participants'])

        # 顺其自然状态存读档
        world.save_manager.sav_dir = tmp_path
        world.save_manager.save_game(1)

        from world import World
        restored = World()
        restored.save_manager.sav_dir = tmp_path
        assert restored.save_manager.load_game(1) is None
        assert restored.train_manager.train is not None
        assert restored.train_manager.train.leader == ''

        # 舰娘作为命令方状态存读档
        tm.set_leader('Z23')
        state2 = world.get_state()
        assert state2['train_leader'] == 'Z23'
        z23_entry = next(p for p in state2['train_participants'] if p['id'] == 'Z23')
        assert z23_entry['is_leader'] is True

        world.save_manager.save_game(2)
        restored2 = World()
        restored2.save_manager.sav_dir = tmp_path
        assert restored2.save_manager.load_game(2) is None
        assert restored2.train_manager.train.leader == 'Z23'
