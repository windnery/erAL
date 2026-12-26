import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {weaponGroups, weaponLayout} from '../frontend/js/ui/weapon_tree.js';

const load = name => JSON.parse(readFileSync(new URL('../data/research/' + name + '.json', import.meta.url), 'utf8'));
const {recipes} = load('workshop');
const {items} = load('ship_gear');
const groups = weaponGroups(recipes);

test('按真实阵营和兵种展示所有配方，备选路线各自保留编号', () => {
    assert.equal(groups.length, 48);
    const shown = new Set(groups.flatMap(g => [...g.ids]));
    assert.equal(shown.size, 328);
    assert.deepEqual([...new Set(groups.map(g => g.faction))],
        ['白鹰', '皇家', '重樱', '铁血', '撒丁帝国', '北方联合', '鸢尾教国']);
    for (const [to, recipe] of Object.entries(recipes)) {
        for (const [variant, row] of [recipe, ...(recipe.alternatives || [])].entries()) {
            const group = groups.find(g => g.faction === row.faction && g.category === row.category);
            assert.ok(group.ids.has(to));
            for (const from of Object.keys(row.inputs).filter(k => items[k])) {
                assert.ok(group.links.some(e => e.from === from && e.to === to && e.variant === variant), to);
            }
        }
    }
});

test('皇家舰炮分支与汇合显示在正确分组', () => {
    const next = (category, id) => groups.find(g => g.key === '皇家/' + category)
        .links.filter(e => e.from === 'equip_' + id).map(e => Number(e.to.slice(6))).sort();
    assert.deepEqual(next('驱逐主炮', 21040), [21140, 21340]);
    assert.deepEqual(next('驱逐主炮', 21140), [21160, 21240]);
    assert.deepEqual(next('驱逐主炮', 21340), [21440, 21620]);
    assert.deepEqual(next('轻巡主炮', 22040), [22060]);
    assert.deepEqual(next('轻巡主炮', 22060), [22140, 22240]);
    assert.deepEqual(next('重巡主炮', 23200), [23100, 23220]);
    assert.deepEqual(next('重巡主炮', 23100), [23120]);
    assert.deepEqual(next('水面鱼雷', 25000), [25020]);
    assert.deepEqual(next('水面鱼雷', 5140), [25020]);
});

test('无关联的线路不共用线段，桌面端和 Web 端的键顺序不影响布局', () => {
    const sorted = Object.fromEntries(Object.entries(recipes).sort(([a], [b]) => a.localeCompare(b)));
    assert.deepEqual(weaponGroups(sorted).map(g => g.key), groups.map(g => g.key));
    for (const source of [recipes, sorted]) {
        for (const group of weaponGroups(source)) {
            const {cards, wires} = weaponLayout(group);
            const original = groups.find(g => g.key === group.key);
            assert.deepEqual(cards, weaponLayout(original).cards);
            const segments = wires.flatMap(({from, to, points}) => points.slice(1).map(([x, y], i) => {
                const [u, v] = points[i];
                return {from, to, x: Math.min(x, u), y: Math.min(y, v), w: Math.abs(x - u), h: Math.abs(y - v)};
            }));
            for (const a of segments) {
                for (const b of segments) {
                    if (a.from === b.from || a.to === b.to) continue;
                    assert.ok(a.x + a.w < b.x || b.x + b.w < a.x || a.y + a.h < b.y || b.y + b.h < a.y,
                        [group.key, a.from, a.to, b.from, b.to].join(' '));
                }
            }
        }
    }
});

for (const group of groups) {
    test(group.key + ' 每件装备只出现一次，折线不穿过其他名牌', () => {
        const {cards, wires, width, height} = weaponLayout(group);
        assert.equal(cards.size, group.ids.size);
        for (const [id, a] of cards) {
            assert.ok(a.x > 0 && a.y > 0 && a.x + a.w < width && a.y + a.h < height);
            for (const [other, b] of cards) {
                if (other === id) continue;
                assert.ok(a.x + a.w < b.x || b.x + b.w < a.x || a.y + a.h < b.y || b.y + b.h < a.y);
            }
        }
        assert.equal(wires.length, group.links.length);
        for (const {from, to, points} of wires) {
            const a = cards.get(from), b = cards.get(to);
            assert.ok(a.x + a.w < b.x);
            assert.deepEqual(points[0], [a.x + a.w, a.y + a.h / 2]);
            assert.deepEqual(points.at(-1), [b.x, b.y + b.h / 2]);
            for (let i = 1; i < points.length; ++i) {
                const [x, y] = points[i - 1], [u, v] = points[i];
                assert.ok(x === u || y === v);
                for (const box of cards.values()) {
                    assert.ok(Math.min(x, u) >= box.x + box.w || Math.max(x, u) <= box.x ||
                        Math.min(y, v) >= box.y + box.h || Math.max(y, v) <= box.y);
                }
            }
        }
    });
}
