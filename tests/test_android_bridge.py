"""安卓原生桥复用现有游戏 API，并将日志、存档写入应用私有目录。"""

import importlib.util
import json
from pathlib import Path

from game_engine.logging_config import shutdown_logging


def test_android_game_api_and_persistence(tmp_path):
    bridge_path = Path(__file__).resolve().parents[1] / 'android/app/src/main/python/eral_android.py'
    spec = importlib.util.spec_from_file_location('eral_android', bridge_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        game = module.AndroidGame(str(tmp_path))

        def call(manager, func, *args):
            response = json.loads(game.request(json.dumps({
                'manager': manager, 'func': func, 'args': args,
            })))
            assert response['success'], response
            return response['result']

        assert call('setting_manager', 'get_initial_setting_defs')['default_stamina'] == 2000
        assert call('setting_manager', 'apply_initial_settings', '安卓试玩', 2100, 2200)['success']
        call('save_manager', 'save_game', '1')
        assert any((tmp_path / 'sav').glob('*.json'))
        assert call('setting_manager', 'apply_initial_settings', '更改后', 2000, 2000)['success']
        assert call('save_manager', 'load_game', '1') is None
        assert game.api.managers['world'].player.name == '安卓试玩'
        assert not json.loads(game.request('{}'))['success']
        assert not json.loads(game.request('unparseable'))['success']
        assert json.loads(game.request(json.dumps({
            'kind': 'report_error', 'message': '安卓测试异常',
        })))['success']
        assert (tmp_path / 'logs' / 'crash.log').is_file()
    finally:
        shutdown_logging()
