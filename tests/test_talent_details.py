"""用实际角色与定义核对资料页标签、档位简介和存档边界。"""
from config.attr_defs import ATTR_DEFS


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
            assert entry['description'].strip() and '{' not in entry['description']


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
    z23.talent = {**z23.talent, 'courage': '-1'}
    changed = next(t for t in z23.get_state()['talent_details'] if t['id'] == 'courage')
    assert changed['name'] == '胆怯' and '提高' in changed['description']
    assert world.save_manager.deserialize_world(saved) is None
    assert world.npc_manager.shipgirls['Z23'].get_talent_details() == initial
