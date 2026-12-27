"""技能页的设计示例与可结算的能力练习相互独立。"""

from api import Api


def test_skill_previews_are_separate_from_practice_and_save(world, z23, tmp_path):
    world.save_manager.sav_dir = tmp_path
    bridge = Api.__new__(Api)
    bridge._bind(world)
    z23.abl['fishing_abl'] = 2
    z23.exp['fishing_exp'] = 18
    original = world.save_manager.serialize_world()['data']
    data = bridge.call('world', 'get_character_summary', z23.id)

    fishing = next(row for row in data['skills'] if row['name'] == '钓鱼')
    assert (fishing['level'], fishing['exp'], fishing['next']) == (2, 18, 20)
    combat = data['combat_skills']
    life = data['life_skills']
    assert [(s['name'], s['kind']) for s in combat] == [('编队协同', '被动'), ('集中火力', '主动')]
    assert all(s['status'] == '设计示例' for s in combat)
    assert '至少 3 名同阵营舰娘' in combat[0]['description']
    assert [s['name'] for s in life] == ['八面玲珑', '天资聪慧']
    assert all(s['status'] == '待开放' for s in life)
    assert '好感' in life[0]['description'] and '经验' in life[1]['description']
    assert all(set(s) == {'name', 'kind', 'description', 'status'} for s in combat + life)

    # 一个调用者修改收到的预览，不应影响后续请求、其他舰娘或本局存档。
    combat[0]['name'] = '已修改'
    life.clear()
    later = bridge.call('world', 'get_character_summary', z23.id)
    other = bridge.call('world', 'get_character_summary', 'z1')
    assert later['combat_skills'][0]['name'] == '编队协同'
    assert len(later['life_skills']) == 2
    for key in ('combat_skills', 'life_skills'):
        assert later[key] == other[key]
        assert later[key][0] is not other[key][0]
    assert world.save_manager.serialize_world()['data'] == original
