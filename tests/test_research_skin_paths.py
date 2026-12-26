"""科研舰缺图时使用本地舰锚，用户可分别放入默认头像和立绘。"""

import importlib
import json
from pathlib import Path

from game_engine.managers.SkinManager import SkinManager
from game_engine.research_ships import research_projects


ROOT = Path(__file__).resolve().parents[1]
PLACEHOLDER = 'assets/ship_placeholder.svg'


def test_research_reference_and_display_paths(world):
    reference = json.loads((ROOT / 'reference/azurlane/skin_gaps.json').read_text(encoding='utf-8'))
    rows = {row['eral_id']: row for row in reference['ships']}
    assert set(rows) == {row['id'] for row in research_projects()}
    assert (ROOT / 'frontend' / PLACEHOLDER).is_file()
    assert len({row['site_id'] for row in rows.values()}) == len(rows)
    for uid, row in rows.items():
        assert row['directory_url'] == f"https://azurlane.mrlar.dev/db/ships/id/{row['site_id']}"
        assert all(skin['catalog_url'] in (None, row['directory_url'] + '?skin=' + str(skin['id']))
                   for skin in row['skins'])
        paths = world.skin_manager.get_ship_skin_paths(uid)
        for kind in ('avatar', 'portrait'):
            source = ROOT / row['local_' + kind]
            expected = source.relative_to(ROOT / 'frontend').as_posix() if source.is_file() else PLACEHOLDER
            assert paths[kind] == expected
    assert world.skin_manager.get_ship_skin_paths('crescent_jp')['avatar'].startswith('assets/avatars/新月JP/')


def test_research_art_independent_fallbacks(world, tmp_path, monkeypatch):
    module = importlib.import_module('game_engine.managers.SkinManager')
    monkeypatch.setattr(module, 'DATA_DIR', tmp_path / 'data')
    project = research_projects()[0]
    uid = project['id']
    avatar = Path('assets/avatars', project['name'], uid + '_default.webp')
    assert world.port_manager.recruit(uid)
    manager = SkinManager(world.npc_manager)
    assert manager.get_ship_skin_paths(uid) == {'avatar': PLACEHOLDER, 'portrait': PLACEHOLDER}
    assert manager.get_owned_skins(uid)[0]['is_wearing']
    assert uid + '_default' not in manager.locked_skins
    target = tmp_path / 'frontend' / avatar
    target.parent.mkdir(parents=True)
    target.touch()
    reloaded = SkinManager(world.npc_manager)
    assert reloaded.get_ship_skin_paths(uid) == {'avatar': avatar.as_posix(), 'portrait': PLACEHOLDER}
    assert reloaded.get_owned_skins(uid)[0]['avatar'] == avatar.as_posix()
