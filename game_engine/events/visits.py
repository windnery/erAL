"""角色到访事件。每份供稿只描述地点、开场和选项，不执行脚本或修改资源。"""

import json
import re

from data.data_loader import DATA_DIR
from game_engine.dialogue._resolver import render_line
from game_engine.events._base import ChoiceOption, register_event
from game_engine.events._enums import EventTrigger
from game_engine.events.port import Arrival
from game_engine.utils.text_color import c_dialogue, c_loc


VISIT_DIR = DATA_DIR / 'events'
FIELDS = {'title', 'location', 'hours', 'on_duty', 'opening', 'first_meeting', 'prompt', 'choices'}
STRIKE = re.compile(r'~~([^~\n]+)~~')


def _text(value, field, *, plain=False):
    if not isinstance(value, str) or not value.strip() or '\n' in value or '\r' in value:
        raise ValueError(f'{field} 须为一行非空文字')
    if '[[' in value or ']]' in value:
        raise ValueError(f'{field} 请勿手写显示标记')
    if plain and any(c in value for c in ('{', '}', '~~')):
        raise ValueError(f'{field} 请用纯文字')
    rest = value.replace('{name}', '').replace('{chara}', '')
    if '{' in rest or '}' in rest:
        raise ValueError(f'{field} 只支持 {{name}} 和 {{chara}} 占位符')
    if '~~' in STRIKE.sub('', value) or any('「' in s or '」' in s for s in STRIKE.findall(value)):
        raise ValueError(f'{field} 划线须用一对 ~~ 包住文字，不能跨越对白引号')
    if re.search('[「」]', re.sub('「[^「」]+」', '', value)):
        raise ValueError(f'{field} 的「」须在同一行成对使用')


def _lines(lines, field):
    if not isinstance(lines, list) or not lines or not lines[0] or not lines[-1]:
        raise ValueError(f'{field} 须为非空文字列表，首尾不能空行')
    for i, line in enumerate(lines):
        if line == '' and lines[i - 1] != '':
            continue
        _text(line, f'{field} 第 {i + 1} 行')


def _minute(text):
    if not isinstance(text, str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', text):
        raise ValueError('hours 时刻须写成 08:30 这样的 24 小时制')
    return int(text[:2]) * 60 + int(text[3:])


def validate_visit(data):
    """游戏与供稿检查共用同一套规则。返回可交给事件管理器的时间窗。"""
    if not isinstance(data, dict):
        raise ValueError('事件须是一个对象')
    unknown = data.keys() - FIELDS
    if unknown:
        raise ValueError('未识别的到访字段：' + '、'.join(sorted(unknown)))
    _text(data.get('title'), 'title', plain=True)
    location = data.get('location')
    if not isinstance(location, list) or len(location) != 2 or not all(
            isinstance(s, str) and s.strip() for s in location):
        raise ValueError('location 请填区域编号和房间编号')
    if type(data.get('on_duty', False)) is not bool:
        raise ValueError('on_duty 只能为 true 或 false')
    window = None
    if 'hours' in data:
        hours = data['hours']
        if not isinstance(hours, list) or len(hours) != 2:
            raise ValueError('hours 须有起止两个时刻')
        window = tuple(_minute(t) for t in hours)
        if window[0] == window[1]:
            raise ValueError('hours 起止不能相同，不限时请省略该字段')
    _lines(data.get('opening'), 'opening')
    if 'first_meeting' in data:
        _lines(data['first_meeting'], 'first_meeting')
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
    return window


def _line(text, world, target):
    text = STRIKE.sub(r'[[s]]\1[[/s]]', text)
    return c_dialogue(render_line(text, target, world.player.name), target.color)


def visit_type(actor, key, story):
    """每份数据生成一个普通的已命名事件，沿用注册、分支选择和存档历史。"""
    window = validate_visit(story)

    class CharacterVisit(Arrival):
        trigger = EventTrigger.VISIT
        event_id = f'visit_{actor}_{key}'
        name = story['title']
        target_chara_id = actor
        locations = (tuple(story['location']),)
        time_window = window
        daily = False
        once = True
        replaces_intro = 'first_meeting' in story

        def can_trigger(self, world, ctx, target=None, **kwargs):
            return (super().can_trigger(world, ctx) and not world.event_manager.pending_choice
                    and target is not None and target.location == world.player.location
                    and (not story.get('on_duty') or target.is_working()))

        def execute(self, world, ctx, target=None, first=False, **kwargs):
            ctx.say(c_loc(f'【{self.name}】'))
            lines = story['opening']
            if first and self.replaces_intro:
                lines = lines + story['first_meeting']
            ctx.say(*(_line(line, world, target) for line in lines))
            if 'choices' in story:
                world.event_manager.set_pending_choice(
                    self.event_id, _line(story['prompt'], world, target),
                    [ChoiceOption(row['key'], row['text']) for row in story['choices']], target.id)
            return True

        def on_choice(self, world, ctx, option_key, target=None, **kwargs):
            for row in story.get('choices', ()):
                if row['key'] == option_key and target is not None:
                    ctx.say(*(_line(line, world, target) for line in row['lines']))
                    return True
            return False

    return CharacterVisit


def _unique_fields(pairs):
    """拒绝重复的字段，避免写在前面的整段口上被悄悄覆盖。"""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'字段重复：{key}')
        result[key] = value
    return result


def load_visits(folder):
    """坏稿只跳过本文件，保留明确位置供检查工具报错。"""
    events, errors = {}, []
    for path in sorted(folder.rglob('*.json')):
        actor, key = path.parent.name, path.stem
        try:
            if path.parent.parent != folder:
                raise ValueError('每份事件须放在 data/events/角色编号/文件名.json')
            if not re.fullmatch('[a-zA-Z0-9_]+', actor) or not re.fullmatch('[a-z0-9_]+', key):
                raise ValueError('请检查角色目录或事件文件名')
            story = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=_unique_fields)
            cls = visit_type(actor, key, story)
            if cls.event_id in events:
                raise ValueError(f'事件编号重复 {cls.event_id}')
            events[cls.event_id] = cls
        except (OSError, ValueError) as exc:
            errors.append(f'{path.relative_to(folder.parent.parent)}：{exc}')
    return events, errors


def arrival_scene(world, target, first):
    """仅由移动终点的在场检查调用，返回剧情正文及是否接管初遇对白。"""
    session = world.movement_manager.session
    if not session or session.remaining_steps or target.id not in VISIT_ACTORS:
        return [], False
    from game_engine.commands._context import CommandContext
    ctx = CommandContext(world)
    played = world.event_manager.trigger(EventTrigger.VISIT, ctx, target=target, first=first)
    return ctx.messages, bool(played and played[0].replaces_intro)


VISITS, VISIT_ERRORS = load_visits(VISIT_DIR)
VISIT_ACTORS = {cls.target_chara_id for cls in VISITS.values()}
for event_class in VISITS.values():
    register_event(event_class)
