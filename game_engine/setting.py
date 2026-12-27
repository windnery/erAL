"""游戏设置模块：管理开局设置与各项系统配置"""

from __future__ import annotations
import json
from contextlib import suppress
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from game_engine.models.player import Player
    from world import World

# 初始数值常量与上下限范围
STAMINA_MIN: int = 1800
STAMINA_MAX: int = 2500
DEFAULT_STAMINA: int = 2000

ENERGY_MIN: int = 1800
ENERGY_MAX: int = 2500
DEFAULT_ENERGY: int = 2000

DEFAULT_PLAYER_NAME: str = "指挥官"

# 仅开放自动插入的事件。正常道别、节日和合影等主动指令不参与概率调整。
OPTIONAL_EVENTS = {
    'movement_encounter': '移动途中',
    'nature_tip': '移动途中',
    'langley_reading': '移动途中',
    'date_end_kiss': '约会结束',
    'date_end_disappointment_clear': '约会结束',
    'date_end_confess': '约会结束',
}


def _system_defs():
    from game_engine.events import EVENT_REGISTRY

    defaults = {'images': True, 'sound': False, 'volume': 35, 'event_history': False, 'events': True}
    registered = {cls.event_id: cls for group in EVENT_REGISTRY.values() for cls in group}
    rows = []
    for key, group in OPTIONAL_EVENTS.items():
        # 部分事件未注册时，仍可正常进入港区和读档，只隐藏缺少实现的可选项。
        event = registered.get(key)
        if event is None:
            continue
        defaults[key] = True
        defaults[key + '_chance'] = round(event.probability * 100)
        rows.append({'key': key, 'group': group, 'name': event.name})
    return defaults, rows


def _valid_value(value, default):
    return type(value) is type(default) and (isinstance(default, bool) or 0 <= value <= 100)


class SettingManager:
    """设置管理器：负责开局参数配置校验、属性应用及系统配置项管理"""

    def __init__(self, world: World | None = None):
        self.world = world
        if world is not None:
            # 开新局会重建世界和事件管理器，重新应用本机配置。
            self.get_system_settings()

    def _apply_events(self, values):
        self.world.event_manager.probability_overrides = {
            key: values[key + '_chance'] / 100 if values['events'] and values[key] else 0
            for key in OPTIONAL_EVENTS if key in values
        }

    def get_system_settings(self) -> dict:
        """设置由本机的所有存档共用。读取时逐项校验，缺失项沿用原游戏默认值。"""
        defaults, events = _system_defs()
        path = self.world.save_manager.sav_dir / 'settings.json'
        warning = ''
        try:
            saved = json.loads(path.read_text(encoding='utf-8'))
            if not isinstance(saved, dict):
                raise ValueError
        except FileNotFoundError:
            saved = {}
        except (OSError, ValueError):
            saved = {}
            warning = '本机设置读取失败，已暂用默认值。'
        values = defaults.copy()
        for key, default in defaults.items():
            if key not in saved:
                continue
            if _valid_value(saved[key], default):
                values[key] = saved[key]
            else:
                warning = '部分设置无效，已对这些项目使用默认值。'
        self._apply_events(values)
        return {'values': values, 'defaults': defaults, 'events': events, 'warning': warning}

    def save_system_settings(self, values: dict) -> dict:
        """先写入临时文件，成功替换配置后再让当前游戏使用新设置。"""
        defaults, _ = _system_defs()
        if not isinstance(values, dict) or values.keys() != defaults.keys() or any(
                not _valid_value(values[k], default) for k, default in defaults.items()):
            return {'success': False, 'error': '设置项无效，请检查开关和百分比。'}
        directory = self.world.save_manager.sav_dir
        temp = None
        try:
            directory.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile('w', encoding='utf-8', dir=directory, delete=False) as output:
                temp = Path(output.name)
                json.dump(values, output, indent=2)
            temp.replace(directory / 'settings.json')
        except OSError:
            if temp is not None:
                with suppress(OSError):
                    temp.unlink(missing_ok=True)
            return {'success': False, 'error': '设置未保存，请检查存档目录的写入权限。'}
        self._apply_events(values)
        return {'success': True}

    def get_initial_setting_defs(self) -> dict[str, Any]:
        """获取开局可配置项的默认值及上下限范围"""
        return {
            'default_name': DEFAULT_PLAYER_NAME,
            'stamina_min': STAMINA_MIN,
            'stamina_max': STAMINA_MAX,
            'default_stamina': DEFAULT_STAMINA,
            'energy_min': ENERGY_MIN,
            'energy_max': ENERGY_MAX,
            'default_energy': DEFAULT_ENERGY,
        }

    def validate_and_apply_initial_settings(
        self,
        player: Player,
        name: str | None = None,
        max_stamina: int | None = None,
        max_energy: int | None = None,
    ) -> dict[str, Any]:
        """校验并应用玩家开局设置至指定的 Player 实例"""
        # 姓名校验与清洗
        if name is not None and str(name).strip():
            clean_name = str(name).strip()
        else:
            clean_name = DEFAULT_PLAYER_NAME

        # 体力上限校验与区间限制
        try:
            stamina_val = int(max_stamina) if max_stamina is not None else DEFAULT_STAMINA
        except (ValueError, TypeError):
            stamina_val = DEFAULT_STAMINA
        stamina_val = max(STAMINA_MIN, min(STAMINA_MAX, stamina_val))

        # 气力上限校验与区间限制
        try:
            energy_val = int(max_energy) if max_energy is not None else DEFAULT_ENERGY
        except (ValueError, TypeError):
            energy_val = DEFAULT_ENERGY
        energy_val = max(ENERGY_MIN, min(ENERGY_MAX, energy_val))

        # 应用至玩家属性
        player.name = clean_name
        player.base['max_stamina'] = stamina_val
        player.base['stamina'] = stamina_val
        player.base['max_energy'] = energy_val
        player.base['energy'] = energy_val

        return {
            'success': True,
            'name': player.name,
            'max_stamina': stamina_val,
            'max_energy': energy_val,
        }

    def apply_initial_settings(
        self,
        name: str | None = None,
        max_stamina: int | None = None,
        max_energy: int | None = None,
        setup: dict | None = None,
    ) -> dict[str, Any]:
        """通过 API 调用的开局设置入口，直接应用至当前世界的玩家"""
        if self.world is None or getattr(self.world, 'player', None) is None:
            raise ValueError('World 或 Player 尚未初始化，无法应用开局设置')
        if setup is not None:
            started = self.world.port_manager.start_game(setup)
            if not started['success']:
                return started
        return self.validate_and_apply_initial_settings(
            player=self.world.player,
            name=name,
            max_stamina=max_stamina,
            max_energy=max_energy,
        )
