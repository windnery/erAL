from __future__ import annotations
import random
from typing import TYPE_CHECKING

from game_engine.dialogue._resolver import match_when
from game_engine.events._base import EVENT_REGISTRY, BaseEvent, PendingChoice, ChoiceOption
from game_engine.events._enums import EventTrigger
from game_engine.models.port_calendar import port_date
from game_engine.models.social_scene import present

if TYPE_CHECKING:
    from world import World
    from game_engine.commands._context import CommandContext
    from game_engine.models.shipgirl import ShipGirl


class EventManager:
    """事件调度管理器：管理事件的匹配、优先级排序、触发与持久化状态"""

    def __init__(self, world: World):
        self.world = world
        self.history: set[str] = set()
        self.last_days: dict[str, int] = {}
        # 本机设置独立于剧情历史，读档时保留；未指定的事件仍用自身概率。
        self.probability_overrides: dict[str, float] = {}
        self.pending_choice: PendingChoice | None = None

    def _make_key(self, event_id: str, target_id: str | None = None) -> str:
        """生成事件历史唯一键"""
        return f"{event_id}:{target_id}" if target_id else event_id

    def has_triggered(self, event_id: str, target_id: str | None = None) -> bool:
        """检查指定事件是否已触发过"""
        return self._make_key(event_id, target_id) in self.history

    def record_event(self, event_id: str, target_id: str | None = None):
        """记录事件已触发"""
        key = self._make_key(event_id, target_id)
        self.history.add(key)
        self.last_days[key] = self.world.time_manager.day

    def happened_today(self, event_id: str, target_id: str | None = None) -> bool:
        return self.last_days.get(self._make_key(event_id, target_id)) == self.world.time_manager.day

    def matches(self, event: BaseEvent, target: ShipGirl | None = None, outcome: str | None = None) -> bool:
        """只核对声明式条件。菜单可重复查询，真实执行时仍要复核并判定概率。"""
        target_id = target.id if target else None
        if event.target_chara_id is not None and event.target_chara_id != target_id:
            return False
        if event.target_when and (not target or not match_when(target, event.target_when, outcome)):
            return False
        if event.once and self.has_triggered(event.event_id, target_id):
            return False
        if event.daily and self.happened_today(event.event_id, target_id):
            return False
        if any(not self.happened_today(key, target_id) for key in event.requires_today):
            return False
        clock = self.world.time_manager
        if event.calendar_dates:
            date = port_date(clock.day)
            if (date.month, date.date) not in event.calendar_dates:
                return False
        if event.locations:
            loc = self.world.player.location
            if (loc['region'], loc['node']) not in event.locations:
                return False
        if event.time_window:
            start, end = event.time_window
            minute = clock.hour * 60 + clock.minute
            if not (start <= minute < end if start <= end else minute >= start or minute < end):
                return False
        if event.present_ids or event.min_present:
            people = {person.id for person in present(self.world)}
            if len(people) < event.min_present or not people.issuperset(event.present_ids):
                return False
        return True

    def set_pending_choice(
        self,
        event_id: str,
        title: str,
        options: list[ChoiceOption],
        target_id: str | None = None,
        extra_data: dict | None = None
    ):
        """挂起一个玩家选择"""
        self.pending_choice = PendingChoice(
            event_id=event_id,
            target_id=target_id,
            title=title,
            options=options,
            extra_data=extra_data or {}
        )

    def choose_option(self, option_key: str) -> list[str]:
        """处理玩家做出的选择并执行对应事件的 on_choice 分支"""
        if not self.pending_choice or not any(o.key == option_key for o in self.pending_choice.options):
            return []

        choice = self.pending_choice
        self.pending_choice = None

        from game_engine.commands._context import CommandContext
        ctx = CommandContext(self.world)
        target = self.world.npc_manager.shipgirls.get(choice.target_id) if choice.target_id else None
        if choice.target_id and target is None:
            return []

        # 查找对应事件并调用 on_choice
        for event_list in EVENT_REGISTRY.values():
            for cls in event_list:
                if cls.event_id == choice.event_id:
                    event = cls()
                    event.on_choice(self.world, ctx, option_key, target=target, **choice.extra_data)
                    return ctx.result(split_narrative=event.trigger in (EventTrigger.MOVE_ENTER, EventTrigger.VISIT, EventTrigger.DAY_START))

        return ctx.result()

    def trigger(
        self,
        trigger: EventTrigger,
        ctx: CommandContext,
        target: ShipGirl | None = None,
        **kwargs
    ) -> list[BaseEvent]:
        """触发指定时机的一组事件

        执行流程：
        1. 筛选匹配当前 trigger 的候选事件；
        2. 过滤专属角色不符或已触发过的单次事件；
        3. 按照 priority 降序排列（同优先级下专属角色事件优先于通用事件）；
        4. 依次执行 can_trigger 判定；
        5. 命中后调用 execute，记录历史；
        6. 若事件标记为 exclusive，则中断后续事件判定直接返回。
        """
        event_classes = EVENT_REGISTRY.get(trigger, [])
        if not event_classes:
            return []

        target_id = target.id if target else None

        # 依次检查前置条件，使不排他的上一步可以在同一触发点解锁下一步。
        candidates = [cls() for cls in event_classes]
        candidates.sort(
            key=lambda e: (e.priority, 1 if e.target_chara_id else 0),
            reverse=True
        )

        triggered_events: list[BaseEvent] = []
        for event in candidates:
            probability = self.probability_overrides.get(event.event_id, event.probability)
            if probability <= 0 or not self.matches(event, target, kwargs.get('outcome')):
                continue
            try:
                can = event.can_trigger(self.world, ctx, target=target, **kwargs)
            except Exception:
                can = False

            if can and (probability >= 1 or random.random() < probability):
                try:
                    success = event.execute(self.world, ctx, target=target, **kwargs)
                except Exception:
                    success = False

                if success:
                    self.record_event(event.event_id, target_id)
                    triggered_events.append(event)
                    if event.exclusive:
                        break

        return triggered_events

    def get_state(self) -> dict:
        """序列化事件管理器状态用于存档"""
        pending_data = None
        if self.pending_choice:
            pending_data = {
                'event_id': self.pending_choice.event_id,
                'target_id': self.pending_choice.target_id,
                'title': self.pending_choice.title,
                'options': [
                    {'key': o.key, 'text': o.text, 'desc': o.desc}
                    for o in self.pending_choice.options
                ],
                'extra_data': self.pending_choice.extra_data,
            }

        return {
            'history': sorted(list(self.history)),
            'last_days': dict(self.last_days),
            'pending_choice': pending_data,
        }

    def load_state(self, state: dict | None):
        """从存档数据还原事件历史与挂起选择"""
        self.last_days.clear()
        if not isinstance(state, dict):
            self.history = set()
            self.pending_choice = None
            return
        history = state.get('history', [])
        self.history = {key for key in history if isinstance(key, str)} if isinstance(history, list) else set()
        dates = state.get('last_days')
        if isinstance(dates, dict):
            self.last_days.update({key: day for key, day in dates.items()
                                   if key in self.history and type(day) is int and 0 < day <= self.world.time_manager.day})
        pending_data = state.get('pending_choice')
        if pending_data:
            self.pending_choice = PendingChoice(
                event_id=pending_data['event_id'],
                target_id=pending_data.get('target_id'),
                title=pending_data.get('title', ''),
                options=[
                    ChoiceOption(key=o['key'], text=o['text'], desc=o.get('desc', ''))
                    for o in pending_data.get('options', [])
                ],
                extra_data=pending_data.get('extra_data', {})
            )
        else:
            self.pending_choice = None
