import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { seaFleetDraft } from '../frontend/js/ui/sea_fleet.js';

// 使用实际角色编号、舰名和满突破油耗，验证选择顺序、每排上限及正式出击与演习的边界。
const panels = JSON.parse(readFileSync(new URL('../data/research/ship_panels.json', import.meta.url), 'utf8'));
const roster = [
    ['Z23', 'Z23', '驱逐', '前排'],
    ['laffey', '拉菲', '驱逐', '前排'],
    ['shiranui', '不知火', '驱逐', '前排'],
    ['indianapolis', '印第安纳波利斯', '重巡', '前排'],
    ['akashi', '明石', '维修', '后排'],
    ['langley', '兰利', '轻航', '后排'],
    ['ranger', '突击者', '轻航', '后排'],
    ['enterprise', '企业', '航母', '后排'],
].map(([id, name, type, row]) => ({ id, name, type, row, oil: panels[id].full.oil }));
const state = {
    roster, formation: ['Z23', 'akashi'], rows: ['前排', '后排'], capacity: 3, oil: 20,
};

test('前后排各一至三艘，按选择顺序入队，替换或清空只改草稿', () => {
    const original = structuredClone(state);
    const draft = seaFleetDraft(state);
    assert.equal(draft.summary().cost, 20);
    assert.equal(draft.summary().valid, true);
    assert.doesNotMatch(draft.summary().hint, /还差/);
    draft.toggle('Z23');
    assert.equal(draft.summary().valid, false);
    assert.match(draft.summary().hint, /前排/);
    draft.assign(roster.map(ship => ship.id));
    assert.deepEqual(draft.summary().ids, ['Z23', 'laffey', 'shiranui', 'akashi', 'langley', 'ranger']);
    assert.equal(draft.summary().cost, 54);
    assert.equal(draft.canAdd(draft.ships.get('enterprise')), false);
    draft.toggle('enterprise');
    assert.equal(draft.summary().ids.includes('enterprise'), false);
    draft.toggle('langley');
    draft.toggle('enterprise');
    assert.deepEqual(draft.rowShips('后排').map(s => s.id), ['akashi', 'ranger', 'enterprise']);
    assert.equal(draft.summary().valid, true);
    assert.match(draft.summary().hint, /还差 38 石油/);
    draft.assign([]);
    assert.equal(draft.summary().cost, 0);
    assert.equal(draft.summary().valid, false);
    assert.deepEqual(state, original);
});

test('重复编号、未入港舰娘、教练舰与无油耗的舰娘不加入正式编队', () => {
    const draft = seaFleetDraft({
        ...state, roster: [
            roster[0], { ...roster[4], oil: null }, { ...roster[5], id: 'drill_后排' },
        ],
    });
    draft.assign(['Z23', 'Z23', 'laffey', 'drill_后排', 'akashi']);
    assert.deepEqual(draft.summary().ids, ['Z23']);
    assert.equal(draft.ships.has('drill_后排'), false);
    assert.equal(draft.summary().valid, false);
    assert.match(draft.summary().hint, /缺少可出击的后排/);
    draft.toggle('drill_后排');
    assert.equal(draft.summary().cost, 9);
});

test('舰名、舰种与前后排联合筛选，不改变已选编队', () => {
    const draft = seaFleetDraft(state);
    const search = (row, term) => [...draft.ships.values()].filter(s => draft.matches(s, row, term)).map(s => s.id);
    assert.deepEqual(search('', ' z23 '), ['Z23']);
    assert.deepEqual(search('后排', '驱逐'), []);
    assert.deepEqual(search('后排', '轻航'), ['langley', 'ranger']);
    assert.deepEqual(search('前排', '纳波'), ['indianapolis']);
    assert.deepEqual(draft.summary().ids, state.formation);
});
