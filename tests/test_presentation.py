"""MessageResult / serialize_presentation / CommandContext 展示分区回归测试。"""

from __future__ import annotations

from game_engine.commands._context import CommandContext
from game_engine.models.presentation import MessageResult, serialize_presentation


# ---------- (1) MessageResult：有序分区、空分区跳过、内部空行与扁平列表兼容 ----------


def test_message_result_blocks_order_and_flat_list():
    """分区按传入顺序排列，扁平文本列表与分区内容一致。"""
    result = MessageResult([
        ('narrative', ['第一行', '第二行']),
        ('work', ['工作完成']),
    ])

    # 分区顺序保持输入顺序
    assert [b['kind'] for b in result.blocks] == ['narrative', 'work']
    # 分区内消息顺序不变
    assert result.blocks[0]['lines'] == ['第一行', '第二行']
    # 默认 separate=True：分区之间插入空行
    assert list(result) == ['第一行', '第二行', '', '工作完成']


def test_message_result_skips_empty_section_and_keeps_internal_blank():
    """无内容分区被跳过；分区内部的空行保留。"""
    result = MessageResult([
        ('narrative', []),                      # 完全为空：跳过
        ('source', ['']),                       # 只有空行：视为无内容，跳过
        ('work', ['开始工作', '', '结束工作']),  # 内部空行保留
    ])

    assert [b['kind'] for b in result.blocks] == ['work']
    assert result.blocks[0]['lines'] == ['开始工作', '', '结束工作']


def test_message_result_separate_false_no_blank_between():
    """separate=False 时分区之间不插入空行，兼容旧调用方。"""
    result = MessageResult(
        [('a', ['一']), ('b', ['二'])],
        separate=False,
    )
    assert list(result) == ['一', '二']


# ---------- (2) serialize_presentation：嵌套 dict/tuple 转换，普通值原样返回 ----------


def test_serialize_presentation_nested_structures():
    """嵌套的 dict / list / tuple 中的 MessageResult 都会被转换为 payload。"""
    msg = MessageResult([('narrative', ['你好'])])
    value = {
        'inner': {'msg': msg},
        'items': [msg],
        'pair': (msg, 'plain'),
    }

    payload = serialize_presentation(value)

    assert payload['inner']['msg'] == {'blocks': msg.blocks}
    assert payload['items'][0] == {'blocks': msg.blocks}
    assert payload['pair'][0] == {'blocks': msg.blocks}


def test_serialize_presentation_plain_values_unchanged():
    """普通标量与容器原样返回。"""
    assert serialize_presentation(42) == 42
    assert serialize_presentation('文本') == '文本'
    assert serialize_presentation(None) is None
    assert serialize_presentation([1, '二', True]) == [1, '二', True]


# ---------- (3) CommandContext：result() 分区顺序与上下文消息归属 ----------


def test_command_context_result_ordering(world):
    """say / say_block / say_exp / advance_time 的消息落入正确分区且顺序稳定。"""
    ctx = CommandContext(world)

    # 叙事消息进入 narrative 分区
    ctx.say('你环顾四周。')
    # palam 分区：先一条指令消息，随后跟一条上下文行（应留在 palam 内）
    ctx.say_block('palam', '状态发生变化', '此处触发的角色口上。')
    # 经验消息进入 exp 分区
    ctx.say_exp('调教+12 (测试娘)')
    # source 为空时不应出现在结果里
    # 推进时间：time 分区记录度过时长
    ctx.advance_time(30)

    result = ctx.result()
    kinds = [b['kind'] for b in result.blocks]

    # narrative 在最前，time 在最后（无消耗、无 NPC 事件时）
    assert kinds[0] == 'narrative'
    assert kinds[-1] == 'time'
    # palam 在 exp 之前（遵循 BLOCK_ORDER）
    assert kinds.index('palam') < kinds.index('exp')
    # 空的 source 分区被跳过
    assert 'source' not in kinds

    # 上下文行保留在 palam 分区内，而不是溢出到其他分区
    palam_block = next(b for b in result.blocks if b['kind'] == 'palam')
    assert palam_block['lines'] == ['状态发生变化', '此处触发的角色口上。']
    # time 分区内容正确
    time_block = next(b for b in result.blocks if b['kind'] == 'time')
    assert time_block['lines'] == ['度过了30分钟']


# ---------- (4) Api：work 指令返回结构化 payload ----------


def test_api_work_command_returns_structured_payload():
    """执行 work 指令后返回带 blocks 的结构化数据，且各分区语义正确。"""
    from api import Api

    api = Api()
    world = api.managers['world']
    # 将玩家置于办公桌前以满足 work 指令的前置条件
    player = world.player
    player.location = {'region': 'office', 'node': 'desk'}
    # 保证存在待处理的工作量，避免随机工作量影响断言
    world.work_manager.works = 1000

    payload = api.call('command_manager', 'do_cmd', 'work', None)

    blocks = payload['blocks']
    kinds = [b['kind'] for b in blocks]

    # 工作指令应产生叙事、体力消耗、工作与经验分区，且时间分区在最后
    assert 'narrative' in kinds
    assert 'stamina' in kinds
    assert 'work' in kinds
    assert 'exp' in kinds
    assert kinds[-1] == 'time'

    # 各分区内容非空且不依赖具体随机数值
    narrative = next(b for b in blocks if b['kind'] == 'narrative')
    assert any(narrative['lines'])
    stamina_block = next(b for b in blocks if b['kind'] == 'stamina')
    assert any('体力' in line for line in stamina_block['lines'])


def test_day_settlement_preserves_distinct_sections(world):
    world.work_manager.works = 10
    world.work_manager.works_done = 20
    result = world.settle_day(sleep=True)

    kinds = [block['kind'] for block in result.blocks]
    assert kinds[:3] == ['narrative', 'stamina', 'finance']
    assert kinds[-1] == 'settlement'
    assert any('金钱奖励' in line for line in result)
    assert any('未完成的工作' in line for line in result)


def test_item_effect_payload_is_nested():
    from api import Api

    api = Api()
    item_manager = api.managers['item_manager']
    item_id = next(key for key, item in item_manager.items_db.items() if item['is_usable'])
    item_manager.gain_items(item_id)
    success, result = api.call('item_manager', 'use_items', item_id)

    assert success is True
    assert [block['kind'] for block in result['blocks']] == ['narrative', 'item']


def test_event_choice_returns_same_presentation_format(monkeypatch):
    from api import Api
    from game_engine.events._base import BaseEvent, ChoiceOption, EVENT_REGISTRY
    from game_engine.events._enums import EventTrigger

    class DisplayEvent(BaseEvent):
        event_id = 'test_presentation'

        def on_choice(self, world, ctx, option_key, target=None, **kwargs):
            ctx.say('事件经过')
            ctx.say_block('favor', '关系变化', '此处触发的口上')
            return True

    monkeypatch.setitem(EVENT_REGISTRY, EventTrigger.DATE_END, [DisplayEvent])
    api = Api()
    api.managers['event_manager'].set_pending_choice(
        'test_presentation', '事件选择', [ChoiceOption('confirm', '确认')],
    )
    payload = api.call('event_manager', 'choose_option', 'confirm')

    assert payload == {'blocks': [
        {'kind': 'narrative', 'lines': ['事件经过']},
        {'kind': 'favor', 'lines': ['关系变化', '此处触发的口上']},
    ]}
