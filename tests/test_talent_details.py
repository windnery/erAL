"""用实际角色与定义核对资料页标签、档位简介和存档边界。"""
from typing import get_args

from config.attr_defs import ATTR_DEFS
from config.talent_config import RELATIONSHIP
from game_engine.models.shipgirl import ShipRarity


def test_named_talent_levels_have_descriptions(z23):
    for key, definition in ATTR_DEFS['talent'].items():
        levels = definition.get('value', {'1': definition['name']})
        for value, name in levels.items():
            z23.talent = {key: value}
            entries = z23.get_talent_details()
            if not name:
                assert entries == []
                continue
            assert len(entries) == 1
            entry = entries[0]
            assert entry['id'] == key and entry['name'] == name
            assert entry['category'] == definition['name']
            assert entry['group'] == definition['group']
            assert entry['description'].strip() and '{' not in entry['description']


def test_talent_display_groups(z23):
    groups = {key: definition['group'] for key, definition in ATTR_DEFS['talent'].items()}
    assert set(groups.values()) <= {'profile', 'history', 'mind', 'body', 'combat', 'other'}
    assert {k for k, group in groups.items() if group == 'profile'} == {'alignment', 'ship_type', 'sex'}
    details = {entry['id']: entry['group'] for entry in z23.get_state()['talent_details']}
    assert details['relationship'] == details['no_kiss_exp'] == 'history'
    assert details['courage'] == details['learning_ability'] == 'mind'
    assert details['pain_tolerance'] == details['female_body'] == 'body'


def test_unclassified_talent_still_has_a_label(z23, monkeypatch):
    monkeypatch.delitem(ATTR_DEFS['talent']['courage'], 'group')
    entry = next(t for t in z23.get_talent_details() if t['id'] == 'courage')
    assert entry['group'] == 'other' and entry['name'] == '坚强'


def test_relationship_bars_use_next_stage_without_changing_values(z23):
    z23.favor, z23.trust = RELATIONSHIP['3']['favor'] + 1, -5
    for current, target in [(0, '1'), ('0', '1'), ('1', '2'), (2, '3'), ('3', '3'), ('4', '3')]:
        z23.talent['relationship'] = current
        state = z23.get_state()
        assert state['relationship_reference'] == {
            'name': ATTR_DEFS['talent']['relationship']['value'][target], **RELATIONSHIP[target],
        }
        assert state['favor'] == RELATIONSHIP['3']['favor'] + 1 and state['trust'] == -5
        assert z23.talent['relationship'] == current


def test_missing_or_unknown_relationship_uses_first_reference(z23):
    z23.talent.pop('relationship', None)
    first = {'name': '友好', **RELATIONSHIP['1']}
    assert z23.get_state()['relationship_reference'] == first
    for unknown in [None, '未知', '999']:
        z23.talent['relationship'] = unknown
        assert z23.get_state()['relationship_reference'] == first


def test_ship_armor_comes_from_character_data_even_after_load(world):
    ships = world.npc_manager.shipgirls
    expected = {key: ship.armor_type for key, ship in ships.items()}
    assert set(expected.values()) == {'light', 'medium', 'heavy'}
    assert 'armor_type' not in world.player.get_state()
    assert expected['wichita'] == 'light' and expected['prinz_eugen'] == 'medium'
    assert expected['enterprise'] == 'medium' and expected['illustrious'] == 'heavy'
    assert expected['kaga'] == 'medium' and expected['avrora'] == 'medium'
    saved = world.save_manager.serialize_world()
    assert 'armor_type' not in str(saved)
    assert world.save_manager.deserialize_world(saved) is None
    for key, ship in world.npc_manager.shipgirls.items():
        assert 'armor_type' not in ship.talent
        assert ship.get_state()['armor_type'] == expected[key]


def test_original_rarity_is_defined_for_every_ship(npcs):
    allowed = get_args(ShipRarity)
    for ship in npcs.values():
        assert ship.rarity in allowed, ship.name
        assert ship.get_state()['rarity'] == ship.rarity
        assert 'rarity' not in ship.talent

    # 皇家新月与重樱新月同名。拉菲、圣地亚哥等以原版为准，不套用二型或改造值。
    assert npcs['crescent_jp'].rarity == npcs['shiranui'].rarity == 'N'
    assert npcs['juno'].rarity == npcs['juneau'].rarity == 'R'
    assert npcs['laffey'].rarity == npcs['Z23'].rarity == 'SR'
    assert npcs['san_diego'].rarity == npcs['warspite'].rarity == 'SSR'


def test_rarity_comes_from_static_data_after_loading(world, z23_nearby):
    saved = world.save_manager.serialize_world()
    assert 'rarity' not in saved['data']['player']
    assert all('rarity' not in record for record in saved['data']['shipgirls'].values())
    z23_nearby.rarity = None
    assert world.save_manager.deserialize_world(saved) is None
    state = world.get_state()
    assert 'rarity' not in state['player']
    z23 = next(s for s in state['nearby_npcs'] if s['id'] == 'Z23')
    assert z23['rarity'] == 'SR'


def test_details_use_real_talents_and_preserve_legacy_names(world):
    state = world.get_state()
    for person in [world.player, *world.npc_manager.shipgirls.values()]:
        view = person.get_state()
        names = view['talent_list' if person is world.player else 'talent']
        assert names == person.get_talent_list()
        assert [entry['name'] for entry in view['talent_details']] == [name for name in names if name]
    assert state['player']['talent_details'] == world.player.get_talent_details()


def test_talent_zero_levels_and_duplicate_names(z23):
    z23.talent = {
        'relationship': 0, 'courage': '0', 'morose': '0', 'bright': 0,
        'c_sensitivity': '1', 'a_sensitivity': '1', 'unknown_key': '1',
    }
    entries = z23.get_talent_details()
    assert [item['name'] for item in entries] == ['陌生', '敏感', '敏感']
    assert entries[1]['category'] != entries[2]['category']
    assert entries[1]['description'] != entries[2]['description']
    z23.set_talent('relationship', '999')
    assert not z23.get_talent_details()[0]['description']


def test_change_talent_and_restore_without_saving_ui_fields(world, z23):
    initial = z23.get_talent_details()
    saved = world.save_manager.serialize_world()
    assert 'talent_details' not in str(saved)
    assert 'relationship_reference' not in str(saved)
    z23.talent = {**z23.talent, 'courage': '-1'}
    changed = next(t for t in z23.get_state()['talent_details'] if t['id'] == 'courage')
    assert changed['name'] == '胆怯' and '提高' in changed['description']
    assert world.save_manager.deserialize_world(saved) is None
    assert world.npc_manager.shipgirls['Z23'].get_talent_details() == initial
