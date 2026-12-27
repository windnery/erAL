import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { setImmediate } from 'node:timers/promises';
import { openFleetLoadout } from '../frontend/js/ui/fleet_loadout.js';
import { openFleetDrill } from '../frontend/js/ui/fleet_drill.js';
import { pickSeaFleet } from '../frontend/js/ui/sea_fleet.js';

const read = name => JSON.parse(readFileSync(new URL('../data/research/' + name + '.json', import.meta.url), 'utf8'));
const { items, ships } = read('ship_gear'), panels = read('ship_panels');
const gun = 'equip_11040', upgraded = gun + '+1';
const upgrades = read('gear_enhancement')[gun];
const roster = [
    ['Z23', 'Z23', '铁血'], ['laffey', '拉菲', '白鹰'], ['akashi', '明石', '重樱'],
].map(([id, name, faction]) => ({
    id, name, faction, type: ships[id].full.type, level: 1, row: id === 'akashi' ? '后排' : '前排',
    oil: panels[id].full.oil, equipped: 0, capacity: ships[id].full.slots.length,
}));

// 只模拟窗口与桥接。触发真实的点击、重绘和异步返回，不改动本机存档。
class Element {
    constructor(tag) {
        this.tag = tag;
        this.children = [];
        this.dataset = {};
        this.text = this.value = '';
        this.classList = { add() {}, toggle() {} };
    }
    set textContent(value) { this.text = String(value); this.replaceChildren(); }
    get textContent() { return this.text + this.children.map(el => el.textContent).join(' '); }
    get isConnected() { return this === document.body || Boolean(this.parent?.isConnected); }
    setAttribute(key, value) { this[key] = String(value); }
    add(item) { this.append(item); }
    append(...items) { for (const el of items) { el.parent = this; this.children.push(el); } }
    replaceChildren(...items) {
        for (const child of this.children) child.parent = null;
        this.children = [];
        this.append(...items);
    }
    remove() { this.parent.children = this.parent.children.filter(el => el !== this); this.parent = null; }
    find(check) {
        if (check(this)) return this;
        for (const child of this.children) {
            const hit = child.find(check);
            if (hit) return hit;
        }
    }
    querySelector(selector) {
        if (selector.startsWith('.')) return this.find(el => el.className?.split(' ').includes(selector.slice(1)));
        return this.find(el => el.tag === selector);
    }
    click() { if (!this.disabled) return this.onclick(); }
    showModal() { this.open = true; }
    close() { this.open = false; this.onclose?.(); }
    scrollIntoView() {}
    focus() {}
}

// 使用 76mm 火炮 T3 的逐级表构造报价回执，库存恰好能从零强化到 +2。
function preview(level, slot) {
    const materials = {}, parts = {};
    let money = 0;
    const steps = [{...(level ? upgrades[level - 1] : items[gun]), level, salvo: level}];
    for (const [index, row] of upgrades.entries()) {
        if (index < level) continue;
        money += row.money;
        for (const [code, amount] of Object.entries(row.parts)) {
            const key = 'plate_' + code;
            materials[key] = {name: '主炮部件T' + code.at(-1), owned: !level && code === '17011' ? 4 : 0,
                source: '每章第 1 关、第 4 关。'};
            parts[key] = (parts[key] ?? 0) + amount;
        }
        steps.push({...row, level: index + 1, salvo: index + 1, money, parts: {...parts}, affordable: index < 2});
    }
    return {...items[gun], revision: 77 + level, item: level ? gun + '+' + level : gun, level,
        max_level: upgrades.length, location: slot === null ? '背包' : 'Z23 · 1 号位',
        money: level ? 0 : 80, steps, materials};
}

function scene(t, other = () => assert.fail('不应调用其他接口')) {
    const body = new Element('body'), calls = [], installed = new Map();
    function snapshot(id) {
        const ship = roster.find(row => row.id === id);
        const item = installed.get(id) ?? null;
        const level = Number(item?.split('+')[1] ?? 0);
        const enhanced = (n, holder) => ({...items[gun], ...upgrades[n - 1], owned: 0,
            equipped: [holder + ' · 1 号位'], level: n, name: items[gun].name + ' +' + n,
            effect: '齐射威力 +' + n + '%', max_level: upgrades.length});
        const stock = {
            [gun]: {...items[gun], owned: 1, equipped: [], level: 0, max_level: upgrades.length},
            [upgraded]: enhanced(1, '拉菲'),
        };
        if (level) stock[item] = enhanced(level, ship.name);
        return {
            ...ship, bonus: item ? stock[item].stats : {}, attributes: [], effects: stock[item]?.effect, items: stock,
            slots: ships[id].full.slots.map((_, index) => index === 0
                ? {item, types: [items[gun].category], choices: Object.keys(stock)}
                : {item: null, types: ['设备'], choices: []}),
        };
    }
    globalThis.document = {
        body, createElement: tag => new Element(tag), createElementNS: (_, tag) => new Element(tag),
        querySelector: selector => body.querySelector(selector.replace('[open]', '')),
    };
    globalThis.Option = class extends Element {
        constructor(label, value) { super('option'); this.text = label; this.value = value; }
    };
    globalThis.window = {pywebview: {api: {call: async (...args) => {
        calls.push(args);
        const [manager, method, op, payload] = args;
        if (manager !== 'research_manager') return other(...args);
        if (method === 'gear_roster') return roster.map(ship => ({...ship, equipped: installed.get(ship.id) ? 1 : 0}));
        if (method === 'snapshot') return snapshot(op);
        if (method === 'upgrade_preview') return {ok: true, state: preview(0, payload)};
        if (op === 'enhance_gear') {
            const state = preview(payload.target, payload.slot);
            installed.set(payload.id, state.item);
            return {ok: true, message: '强化完成', state};
        }
        assert.equal(op, 'change_gear');
        installed.set(payload.id, payload.item);
        return {ok: true, state: snapshot(payload.id), message: '已完成'};
    }}}};
    t.after(() => { delete globalThis.document; delete globalThis.Option; delete globalThis.window; });
    const button = name => body.find(el => el.tag === 'button' && el.textContent === name);
    const cls = name => body.querySelector('.' + name);
    return {body, calls, cls, button, installed};
}

test('全港按名、阵营选舰。远程换装只提交所选舰娘，写入时禁止返回，读回后可继续换人', async t => {
    const {body, calls, cls, button, installed} = scene(t);
    let refreshed = 0;
    const done = openFleetLoadout(() => { refreshed++; });
    await setImmediate();
    assert.equal(cls('charinfo-name').textContent, 'Z23');
    const [search, faction] = cls('fl-fields').children;
    search.value = ' 驱逐 ';
    search.oninput();
    assert.equal(cls('fl-count').textContent, '2 / 3 艘');
    faction.value = '白鹰';
    faction.onchange();
    assert.equal(cls('fl-count').textContent, '1 / 3 艘');
    cls('fl-list').find(el => el.dataset.shipId === 'laffey').click();
    await setImmediate();
    assert.equal(cls('charinfo-name').textContent, '拉菲');
    const pending = button('装上').click();
    button('[返回]').click();
    assert.ok(cls('fleet-loadout').open);
    await pending;
    assert.deepEqual(calls.at(-1), ['research_manager', 'execute', 'change_gear',
        {id: 'laffey', item: gun, expected: null, slot: 0}]);
    assert.ok(!installed.has('Z23'));
    assert.match(cls('gear-head').textContent, /炮击 \+12/);
    assert.ok(body.find(el => el.dataset.shipId === 'laffey').textContent.includes('1/5'));
    await button('卸下').click();
    assert.equal(calls.at(-1)[3].expected, gun);
    assert.equal(calls.at(-1)[3].item, null);
    button('[返回]').click();
    assert.equal(await done, true);
    assert.equal(refreshed, 1);
    assert.equal(body.children.length, 0);
});

test('强化区分背包和当前栏位，不为其他舰娘穿戴的强化件展示错误来源', async t => {
    const {calls, cls, button} = scene(t);
    const done = openFleetLoadout(null, 'Z23');
    await setImmediate();
    const enhanced = cls('gear-results').children.find(row => row.textContent.includes('齐射威力 +1%'));
    assert.ok(enhanced);
    assert.doesNotMatch(enhanced.textContent, /暂未开放|装上|强化|找科技箱/);
    await button('强化').click();
    assert.deepEqual(calls.at(-1), ['research_manager', 'upgrade_preview', 'Z23', null, gun]);
    button('返回').click();
    await button('装上').click();
    await button('强化').click();
    assert.deepEqual(calls.at(-1), ['research_manager', 'upgrade_preview', 'Z23', 0, gun]);
    button('返回').click();
    button('[返回]').click();
    assert.ok(await done);
});

test('已装炮查看缺口、选 +2 只付一次，强化后保留栏位并同步整舰效果', async t => {
    const {button, cls, calls} = scene(t);
    const done = openFleetLoadout(null, 'Z23');
    await setImmediate();
    await button('装上').click();
    const filter = cls('gear-filter').querySelector('input');
    filter.value = '76mm';
    filter.oninput();
    await button('强化').click();
    assert.equal(cls('gu-rank').textContent, '+0 / +7');
    assert.match(cls('gu-info').textContent, /Z23 · 1 号位/);
    button('+3').click();
    assert.equal(button('资源不足').disabled, true);
    assert.match(cls('gu-costs').textContent, /资金.*80 \/ 180.*主炮部件T1.*4 \/ 9.*第 1 关/);
    button('资源不足').click();
    button('+2').click();
    assert.match(cls('gu-values').textContent, /伤害.*3 × 1.*4 × 1/);
    assert.match(cls('gu-costs').textContent, /资金.*80 \/ 80.*主炮部件T1.*4 \/ 4/);
    const submit = button('强化至 +2 · 80 资金');
    const applying = submit.click();
    submit.click();
    await applying;
    assert.deepEqual(calls.filter(args => args[2] === 'enhance_gear'), [['research_manager', 'execute', 'enhance_gear',
        {id: 'Z23', slot: 0, item: gun, target: 2, revision: 77}]]);
    assert.equal(cls('gu-rank').textContent, '+2 / +7');
    assert.equal(button('资源不足').disabled, true);
    button('返回').click();
    assert.equal(filter.value, '76mm');
    assert.equal(cls('gear-slot')['aria-pressed'], 'true');
    assert.match(cls('gear-slot').textContent, /76mm火炮T3 \+2/);
    assert.match(cls('gear-effects').textContent, /齐射威力 \+2%/);
    assert.match(cls('gear-current').textContent, /76mm火炮T3 \+2.*4 × 1.*齐射威力 \+2%/);
    assert.equal(cls('fl-worn').textContent, '1/5');
    button('[返回]').click();
    assert.equal(await done, true);
});

test('过期入口不会擅自切换到另一艘舰娘，退出不引起额外刷新', async t => {
    const {button, cls, calls} = scene(t);
    const done = openFleetLoadout(() => assert.fail(), '不在港');
    await setImmediate();
    assert.match(cls('fl-detail').textContent, /重新选择/);
    assert.deepEqual(calls, [['research_manager', 'gear_roster']]);
    button('[返回]').click();
    assert.equal(await done, false);
});

test('出击编队换装后重算油耗，保留草稿与筛选。读取失败时禁止提交旧报价，重试后才可确认', async t => {
    const {button, cls} = scene(t);
    const state = { roster, formation: ['Z23', 'akashi'], rows: ['前排', '后排'], capacity: 3, oil: 100 };
    let attempt = 0;
    const done = pickSeaFleet(state, async () => {
        if (!attempt++) throw Error('网络异常');
        return {...state, oil: 10};
    });
    const search = cls('sf-tools').querySelector('input');
    search.value = '拉菲';
    search.oninput();
    const card = cls('fd-list').children.find(entry => !entry.hidden);
    card.querySelector('.fd-pick').click();
    const editing = card.querySelector('.fd-gear').click();
    await setImmediate();
    assert.equal(cls('charinfo-name').textContent, '拉菲');
    await button('装上').click();
    button('[返回]').click();
    await editing;
    assert.equal(button('确认编队').disabled, true);
    await button('重新读取').click();
    assert.match(cls('sf-budget').textContent, /持有石油 10/);
    assert.match(cls('sf-hint').textContent, /还差/);
    assert.equal(search.value, '拉菲');
    assert.equal(cls('fd-list').children.filter(entry => !entry.hidden).length, 1);
    button('确认编队').click();
    assert.deepEqual(await done, ['Z23', 'akashi', 'laffey']);
    assert.deepEqual(state.formation, ['Z23', 'akashi']);
});

test('演习教练舰不可换装，满编的候选仍能换装，返回保留难度和选人顺序并用新版本保存', async t => {
    const coach = {id: 'drill_后排', name: '后排教练舰', type: '战列', row: '后排', level: 1};
    let revision = 1;
    const {calls, cls, button} = scene(t, (_, method, op, payload) => {
        const state = {
            revision: revision++, roster: [...roster.slice(0, 2), coach], formation: payload?.ids ?? ['Z23', coach.id],
            rows: {前排: [], 后排: []}, capacity: 1, drill: payload?.drill ?? 'practice',
            drills: {practice: {name: '基础'}, hard: {name: '高难'}},
        };
        return method === 'snapshot' ? state : {ok: true, state};
    });
    const done = openFleetDrill();
    await setImmediate();
    const list = cls('fd-list');
    assert.ok(!list.children.at(-1).querySelector('.fd-gear'));
    cls('fd-line').querySelector('select').value = 'hard';
    cls('fd-line').querySelector('select').onchange();
    list.children[0].querySelector('.fd-pick').click();
    list.children[1].querySelector('.fd-pick').click();
    assert.equal(list.children[0].querySelector('.fd-pick').disabled, true);
    const editing = list.children[0].querySelector('.fd-gear').click();
    await setImmediate();
    await button('装上').click();
    button('[返回]').click();
    await editing;
    await button('保存编队').click();
    assert.deepEqual(calls.at(-1), ['battle_manager', 'execute', 'formation',
        {ids: [coach.id, 'laffey'], drill: 'hard', revision: 2}]);
    button('返回港区').click();
    await done;
});
