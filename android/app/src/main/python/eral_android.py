"""Android Python 桥接模块，使用同一套游戏 API 处理原生客户端请求。"""

from __future__ import annotations

import json
from pathlib import Path

from api import Api
from game_engine.logging_config import configure_logging


class AndroidGame:
    """Android 端游戏入口：持有 Api 实例，接收 JSON 字符串请求并返回 JSON 字符串。"""

    def __init__(self, files_dir: str):
        # 日志与存档都落在应用私有目录内。
        base = Path(files_dir)
        configure_logging(log_dir=base / 'logs')
        self.api = Api()
        # 存档目录改到应用私有目录，避免写入桌面开发路径。
        self.api.managers['save_manager'].sav_dir = base / 'sav'

    def request(self, payload: str) -> str:
        """处理一次来自原生客户端的请求。

        payload 为 JSON 对象字符串：
        - kind 缺省为 "call"，字段：manager、func、args（默认 []）。
        - kind == "report_error"，字段：message、source、line、column、stack。
        返回 {"success": true, "result": ...} 或 {"success": false, "error": "..."}。
        """
        try:
            data = json.loads(payload)
            if not isinstance(data, dict):
                raise ValueError('payload 必须是 JSON 对象')

            kind = data.get('kind', 'call')
            if kind == 'call':
                result = self.api.call(
                    data['manager'],
                    data['func'],
                    *data.get('args', []),
                )
            elif kind == 'report_error':
                result = self.api.report_frontend_error(
                    data.get('message', ''),
                    source=data.get('source', ''),
                    line=data.get('line'),
                    column=data.get('column'),
                    stack=data.get('stack', ''),
                )
            else:
                raise ValueError(f'未知请求类型：{kind!r}')

            return json.dumps({'success': True, 'result': result}, ensure_ascii=False)
        except Exception as error:
            return json.dumps({'success': False, 'error': str(error)}, ensure_ascii=False)
