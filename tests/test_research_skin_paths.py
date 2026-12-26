"""图鉴只展示已实装的舰娘，科研头像和立绘可以分别覆盖。"""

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
    bundled = json.loads((ROOT / 'data/research_art.json').read_text(encoding='utf-8'))
    assert set(rows) == {row['id'] for row in research_projects()}
    assert {row['name'] for uid, row in rows.items() if uid not in bundled} == {'邓肯', '高梁', '马克斯·殷麦曼'}
    assert len(bundled) == reference['counts']['bundled_avatars'] == reference['counts']['bundled_portraits'] == 32
    assert (ROOT / 'frontend' / PLACEHOLDER).is_file()
    assert len({row['site_id'] for row in rows.values()}) == len(rows)
    for uid, row in rows.items():
        assert row['directory_url'] == f"https://azurlane.mrlar.dev/db/ships/id/{row['site_id']}"
        assert all(skin['catalog_url'] in (None, row['directory_url'] + '?skin=' + str(skin['id']))
                   for skin in row['skins'])
        paths = world.skin_manager.get_ship_skin_paths(uid)
        for kind in ('avatar', 'portrait'):
            source = ROOT / row['local_' + kind]
            fallback = PLACEHOLDER
            if uid in bundled:
                fallback = bundled[uid][kind]
                art = row['eraalk'][kind]
                assert art['file'] == 'frontend/' + fallback
                assert (ROOT / art['file']).is_file()
                stem = f"{row['eraalk']['number']:04d}" if kind == 'avatar' else row['eraalk']['image_name']
                assert Path(art['member']).stem == stem
            else:
                assert row['eraalk']['missing']
            expected = source.relative_to(ROOT / 'frontend').as_posix() if source.is_file() else fallback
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

    # 同一艘船可以独立换头像或立绘，另一张依然使用包内原图。
    manifest = ROOT / 'data/research_art.json'
    module.DATA_DIR.mkdir()
    (module.DATA_DIR / manifest.name).write_bytes(manifest.read_bytes())
    bundled = json.loads(manifest.read_text(encoding='utf-8'))[uid]
    assert SkinManager(world.npc_manager).get_ship_skin_paths(uid) == {
        'avatar': avatar.as_posix(), 'portrait': bundled['portrait']}
    target.unlink()
    portrait = Path('assets/portraits', project['name'], uid + '_default.webp')
    target = tmp_path / 'frontend' / portrait
    target.parent.mkdir(parents=True)
    target.touch()
    assert SkinManager(world.npc_manager).get_ship_skin_paths(uid) == {
        'avatar': bundled['avatar'], 'portrait': portrait.as_posix()}


def test_reading_grayscale_gallery_does_not_unlock_or_award_points(world):
    codex = world.codex_manager
    initial = codex.get_state()
    assert len(initial['ships']) == len({row['id'] for row in initial['ships']}) == 149
    assert not any(row['unlocked'] for row in initial['ships'])
    assert all(row['avatar'] for row in initial['ships'])
    assert codex.get_state() == initial and codex.points == 0
    assert codex.encounter('Z23')
    after = codex.get_state()
    assert [row['id'] for row in after['ships'] if row['unlocked']] == ['Z23']
    assert [row['avatar'] for row in after['ships']] == [row['avatar'] for row in initial['ships']]
    assert not codex.encounter('Z23')
    assert codex.get_state() == after and codex.points == 1
