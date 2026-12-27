"""初始秘书舰首次睁眼新手引导事件。脚本存于 data/orientation/<角色编号>.json。"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

from config.time_config import SECRETARY_FOLLOWING_END_TIME
from data.data_loader import DATA_DIR
from game_engine.commands._context import CommandContext
from game_engine.dialogue._resolver import render_line
from game_engine.events._base import BaseEvent, ChoiceOption, register_event
from game_engine.events._enums import EventTrigger
from game_engine.events.visits import _line, _lines, _text, _unique_fields
from game_engine.models.schedule import sleep_window_end
from game_engine.utils.text_color import c_loc, c_notice

if TYPE_CHECKING:
    from world import World


ORIENTATION_DIR = DATA_DIR / 'orientation'
FIELDS = {'title', 'opening', 'juus_greeting', 'prompt', 'choices'}


def validate_orientation(data):
    """校验初始秘书舰引导脚本字段、对白引号、占位符与选项结构。"""
    if not isinstance(data, dict):
        raise ValueError('引导事件须是一个对象')
    unknown = data.keys() - FIELDS
    if unknown:
        raise ValueError('未识别的引导字段：' + '、'.join(sorted(unknown)))
    _text(data.get('title'), 'title', plain=True)
    _lines(data.get('opening'), 'opening')
    if 'juus_greeting' in data:
        _text(data.get('juus_greeting'), 'juus_greeting')
    if 'choices' in data or 'prompt' in data:
        _text(data.get('prompt'), 'prompt')
        options = data.get('choices')
        if not isinstance(options, list) or not options:
            raise ValueError('请提供选项列表，或一起省略 prompt 和 choices')
        keys = set()
        for i, row in enumerate(options, 1):
            if not isinstance(row, dict) or row.keys() != {'key', 'text', 'lines'}:
                raise ValueError(f'选项 {i} 须有且仅有 key、text、lines')
            key = row['key']
            if not isinstance(key, str) or not re.fullmatch('[a-z0-9_]+', key) or key in keys:
                raise ValueError(f'选项 {i} 的 key 须为不重复的小写字母、数字或下划线')
            keys.add(key)
            _text(row['text'], f'选项 {i} text', plain=True)
            _lines(row['lines'], f'选项 {i} lines')


def orientation_type(actor: str, story: dict):
    """为指定初始秘书舰生成专属的首日睁眼新手引导事件类。"""
    validate_orientation(story)

    class StarterOrientationEvent(BaseEvent):
        trigger = EventTrigger.DAY_START
        event_id = f'orientation_{actor}'
        name = story['title']
        greeting_template = story.get('juus_greeting')
        target_chara_id = actor
        priority = 100
        exclusive = True
        once = True

        def can_trigger(self, world, ctx, target=None, **kwargs):
            return target is not None and not world.event_manager.pending_choice

        def execute(self, world, ctx, target=None, **kwargs):
            ctx.say(c_loc(f'【{self.name}】'))
            ctx.say(*(_line(line, world, target) for line in story['opening']))
            # 空行切分出清晰的系统提示与下一步指引页，保留完整实操信息。
            ctx.say(
                '',
                c_notice(f'已与 {target.name} 互加啾信好友，通讯录与私聊已解锁。'),
                f'到港指引 · {target.name}的交接清单',
                '下一步：使用「移动」熟悉住宅，穿过玄关前往总部，在「指挥室」办公桌处理今日工作。',
                '也可打开「指挥终端」里的「啾信」，点击秘书舰私聊中的「指挥室」直接出发。',
                '前往船坞广场可以造船；需要远程办理时，到茗的超市委托开发应用。',
            )
            greeting = story.get('juus_greeting')
            if greeting:
                rendered = render_line(greeting, target, world.player.name)
                world.juus_manager.private_chats.send_office_guide(target.id, rendered)
            if 'choices' in story:
                world.event_manager.set_pending_choice(
                    self.event_id,
                    _line(story['prompt'], world, target),
                    [ChoiceOption(row['key'], row['text']) for row in story['choices']],
                    target.id,
                )
            return True

        def on_choice(self, world, ctx, option_key, target=None, **kwargs):
            for row in story.get('choices', ()):
                if row['key'] == option_key and target is not None:
                    ctx.say(*(_line(line, world, target) for line in row['lines']))
                    return True
            return False

    return StarterOrientationEvent


def load_orientations(folder):
    """扫描目录并加载全部初始秘书舰引导事件，坏稿仅跳过并记录位置。"""
    events, errors = {}, []
    if not folder.exists():
        return events, errors
    for path in sorted(folder.glob('*.json')):
        actor = path.stem
        try:
            if not re.fullmatch('[a-zA-Z0-9_]+', actor):
                raise ValueError('请检查角色文件名')
            story = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=_unique_fields)
            cls = orientation_type(actor, story)
            if cls.event_id in events:
                raise ValueError(f'事件编号重复 {cls.event_id}')
            events[cls.event_id] = cls
        except (OSError, ValueError) as exc:
            errors.append(f'{path.relative_to(folder.parent.parent)}：{exc}')
    return events, errors


def _prepare_secretary_for_wakeup(world: World, secretary):
    """确保前来叫醒指挥官的初始秘书舰处于清醒、同室并已建立相识与好友关系。"""
    now = world.time_manager.get_total_minutes()
    if secretary.is_sleeping():
        end = sleep_window_end(secretary, now)
        if end is not None:
            secretary.awake_until = end
        secretary.cflag['sleeping'] = False
        scheduled = world.activity_manager.scheduled.get(secretary.id)
        if scheduled is not None and scheduled.kind == 'sleep':
            world.activity_manager.scheduled.pop(secretary.id, None)

    world.activity_manager.reset_activity(secretary.id)
    world.activity_manager.reset_will_activity(secretary.id)
    secretary.move_steps = []

    loc = world.player.location
    world.npc_manager.set_loc(secretary.id, loc['region'], loc['node'])
    secretary_end_time = (world.time_manager.day - 1) * 24 * 60 + SECRETARY_FOLLOWING_END_TIME
    if (
        secretary is world.npc_manager.secretary_ship
        and not secretary.is_resting()
        and now < secretary_end_time
    ):
        secretary.cflag['secretary_ship_following'] = True

    secretary.cflag['have_encountered'] = True
    world.codex_manager.encounter(secretary.id)


def run_orientation(world: World):
    """首次睁眼触发初始秘书舰专属新手引导；无专属脚本时回退为交接清单。"""
    starter_id = world.port_manager.initial_secretary
    secretary = world.npc_manager.shipgirls.get(starter_id) if starter_id else None
    if secretary is None:
        return []

    _prepare_secretary_for_wakeup(world, secretary)
    ctx = CommandContext(world)
    played = world.event_manager.trigger(EventTrigger.DAY_START, ctx, target=secretary)
    if played:
        return ctx.result(split_narrative=True)

    return [
        f'到港指引 · {secretary.name}的交接清单',
        '打开「指挥终端」里的「啾信」，在晨报查看天气和今日工作。',
        '选择「移动」熟悉住宅。穿过玄关前往总部，在指挥室办公桌处理工作。',
        '前往船坞广场可以造船。需要远程办理时，到茗的超市委托开发应用。',
    ]


ORIENTATIONS, ORIENTATION_ERRORS = load_orientations(ORIENTATION_DIR)
for _event_class in ORIENTATIONS.values():
    register_event(_event_class)
