"""生成只读的角色素材清单，验证既有私聊分支。不会生成台词或更改存档。"""
import argparse
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.dialogue_config import ACTION_CONTRACT
from game_engine.dialogue import get_available_actions, get_scene
from game_engine.managers.private_chats import TOPICS
from world import World


def load(path):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


def inventory():
    """仅在新建的内存世界里切换心情和关系，不把通用回退当作专属素材。"""
    state = random.getstate()
    try:
        random.seed(42)
        world = World()
        data = ROOT / 'data'
        sources = {key: load(data / (key + '_preferences.json')) for key in ('gift', 'activity', 'location')}
        rows = []
        for sid, npc in sorted(world.npc_manager.shipgirls.items()):
            actions = get_available_actions(sid)
            skins = load(data / 'skins' / (npc.name + '.json'))
            missing = [f'{key}/{slot}' for key, skin in skins.items() for slot in ('avatar', 'portrait')
                       if not skin.get(slot) or not (ROOT / skin[slot]).is_file()]
            tests, failures = 0, []
            if 'juus_chat' in actions:
                for relation in (0, 3):
                    for mood in (-1, 0, 1):
                        npc.set_talent('relationship', str(relation))
                        npc.set_mood(mood)
                        for topic in (*TOPICS, 'invite', 'proactive'):
                            tests += 1
                            if not get_scene(npc, 'juus_chat', world.player.name, topic):
                                failures.append([relation, mood, topic])
            rows.append({'id': sid, 'name': npc.name, 'actions': len(actions),
                         'missing_actions': sorted(set(ACTION_CONTRACT) - actions),
                         'skins': len(skins), 'missing_images': missing,
                         'preferences': [key for key, prefs in sources.items() if sid in prefs],
                         'chat_cases': tests, 'chat_misses': failures})
        return {'characters': len(rows), 'contract': len(ACTION_CONTRACT),
                'preferences': {k: len(v) for k, v in sources.items()},
                'chat_cases': sum(r['chat_cases'] for r in rows),
                'chat_misses': sum(len(r['chat_misses']) for r in rows),
                'missing_images': sum(len(r['missing_images']) for r in rows), 'rows': rows}
    finally:
        random.setstate(state)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true', help='按角色输出完整的机器可读清单')
    report = inventory()
    if parser.parse_args().json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        rows = report.pop('rows')
        print(report)
        for row in rows:
            print(row['id'], row['name'], f"{row['actions']}/{report['contract']}",
                  f"皮肤{row['skins']}套 缺图{len(row['missing_images'])} 私聊未命中{len(row['chat_misses'])}",
                  ','.join(row['preferences']) or '未配置偏好')
