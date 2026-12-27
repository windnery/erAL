import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {setImmediate} from 'node:timers/promises';
import {openBlueprints} from '../frontend/js/ui/blueprints.js';

const read = file => JSON.parse(readFileSync(new URL('../data/research/' + file + '.json', import.meta.url), 'utf8'));
const {items} = read('ship_gear');
const costs = read('blueprint_costs');
const sources = JSON.parse(readFileSync(new URL('../data/sea/blueprints.json', import.meta.url), 'utf8'));
const gear = (id, pieces, stages = Object.keys(sources).filter(key => sources[key].includes(id))) =>
    ({...items[id], ...costs[id], id, pieces, stages, owned: 0,
        target_yield: items[id].rarity === '超稀有' ? 1 : 2});

// 通过公共入口、真实装备与图纸费用测试。用临时节点和桥接回执模拟浏览器，不写入游戏存档。
class Element {
    constructor(tag) {
        this.tag = tag;
        this.children = [];
        this.dataset = {};
        this.text = '';
        this.classList = {toggle: (name, active) => { this[name] = active; }};
    }
    get value() { return this.input ?? this.children[0]?.value ?? ''; }
    set value(value) { this.input = String(value); }
    get textContent() { return this.text + this.children.map(child => child.textContent).join(' '); }
    set textContent(text) { this.text = String(text); this.children = []; }
    setAttribute(key, value) { this[key] = String(value); }
    append(...rows) { for (const row of rows) { row.parent = this; this.children.push(row); } }
    replaceChildren(...rows) { this.children = []; this.append(...rows); }
    remove() { this.parent.children = this.parent.children.filter(node => node !== this); }
    click() { if (!this.disabled) return this.onclick(); }
    showModal() { this.open = true; }
    close() { this.open = false; }
    focus() { document.activeElement = this; }
    scrollIntoView() { this.scrolled = true; }
    find(check) {
        if (check(this)) return this;
        for (const child of this.children) {
            const item = child.find(check);
            if (item) return item;
        }
    }
}

async function open(t, {key, catalog, execute, refresh} = {}) {
    const body = new Element('body');
    const data = {revision: 31, money: 260, items: [
        gear('equip_11040', 0), gear('equip_17340', 4),
        // 前六章只开放 15 张的金色图纸，借真实的 25 张配方模拟未来扩充。
        gear('equip_12200', 25, ['7-1']), gear('equip_1140', 9), gear('equip_11240', 15),
    ]};
    const requests = [];
    let updated = 0;
    globalThis.document = {
        body, getElementById: id => body.find(el => el.id === id),
        createElement: tag => new Element(tag), createElementNS: (_, tag) => new Element(tag),
    };
    globalThis.window = {pywebview: {api: {call: async (...args) => {
        requests.push(args);
        if (args[1] === 'blueprint_catalog') return catalog ? catalog(data) : structuredClone(data);
        return execute(data, args[3]);
    }}}};
    t.after(() => { delete globalThis.window; delete globalThis.document; });
    const done = openBlueprints(refresh ?? (() => { updated++; }), key);
    await setImmediate();
    const cls = name => body.find(el => el.className === name);
    const button = text => body.find(el => el.tag === 'button' && el.textContent === text);
    const control = label => body.find(el => el['aria-label'] === label);
    return {body, button, cls, control, done, requests, data, updated: () => updated};
}

test('图纸齐全且资金足够的装备置顶，金色图纸按实际配方分别需要 15 张或 25 张', async t => {
    const {button, cls, requests, done} = await open(t);
    assert.deepEqual(requests, [['research_manager', 'blueprint_catalog']]);
    const list = cls('bp-list').children;
    assert.deepEqual(list.map(row => row.dataset.id), ['equip_11240', 'equip_12200', 'equip_1140', 'equip_17340', 'equip_11040']);
    assert.ok(button('全部 5') && button('已有 4') && button('可合成 1'));
    assert.match(cls('bp-detail').textContent, /超稀有.*15 \/ 15 张.*200 资金.*5-1/);
    assert.match(cls('bp-detail').textContent, /每胜至少获得 1 张图纸/);
    assert.doesNotMatch(cls('bp-detail').textContent, /再胜/);
    assert.equal(button('合成装备').disabled, false);
    list[1].click();
    assert.match(cls('bp-detail').textContent, /超稀有.*25 \/ 25 张.*500 资金.*还缺 240 资金.*7-1/);
    assert.equal(button('合成装备').disabled, true);
    list[2].click();
    assert.match(cls('bp-detail').textContent, /还缺 1 张.*2-3.*2-4/);
    assert.match(cls('bp-detail').textContent, /每胜至少获得 2 张图纸。再胜 1 场即可集齐/);
    assert.equal(button('合成装备').disabled, true);
    button('[返回]').click();
    assert.equal(await done, false);
    assert.equal(requests.length, 1);
});

test('从舰装直接定位缺图装备，可按来源、品质与库存筛选，取消窗口不写入', async t => {
    const {button, cls, control, requests, done} = await open(t, {key: 'equip_11040'});
    const list = cls('bp-list');
    assert.equal(list.children.at(-1)['aria-pressed'], 'true');
    assert.equal(list.children.at(-1).scrolled, true);
    assert.match(cls('bp-detail').textContent, /76mm火炮T3.*0 \/ 5 张.*3-3/);
    assert.match(cls('bp-detail').textContent, /最多再胜 3 场即可集齐/);
    const query = control('装备名、类别或关卡');
    query.value = '2-';
    query.oninput();
    assert.deepEqual(list.children.map(btn => btn.dataset.id), ['equip_1140']);
    query.value = '';
    query.oninput();
    const quality = control('筛选品质');
    quality.value = '精锐';
    quality.onchange();
    assert.deepEqual(list.children.map(btn => btn.dataset.id), ['equip_1140']);
    button('可合成 1').click();
    assert.equal(list.children.length, 0);
    assert.equal(button('合成装备'), undefined);
    button('已有 4').click();
    assert.equal(list.children.length, 1);
    control('装备图纸').oncancel({preventDefault() {}});
    assert.equal(await done, false);
    assert.equal(requests.length, 1);
});

test('搜索入门海域可以找到随机蓝图，保留原有定向来源和保底张数', async t => {
    const {cls, control, done} = await open(t, {
        catalog(data) {
            data.items.push({...gear('equip_41040', 1), random_stages: ['1-1']});
            return structuredClone(data);
        },
    });
    const query = control('装备名、类别或关卡');
    query.value = '1-1';
    query.oninput();
    assert.deepEqual(cls('bp-list').children.map(btn => btn.dataset.id), ['equip_41040']);
    assert.match(cls('bp-detail').textContent, /定向关卡.*1-4.*每胜至少获得 2 张.*随机掉落.*1-1/);
    control('装备图纸').oncancel({preventDefault() {}});
    assert.equal(await done, false);
});

test('批量上限取库存、资金和十件的最小值，取消不扣，重复点击只提交一次', async t => {
    const {button, cls, control, requests, updated, body, done} = await open(t, {
        key: 'equip_11040',
        catalog(data) {
            data.money = 800;
            data.items[0].pieces = 100;
            return structuredClone(data);
        },
        execute(data, {count}) {
            const row = data.items[0];
            row.pieces -= row.count * count;
            data.money -= row.money * count;
            row.owned += count;
            data.revision++;
            return {ok: true, message: '合成完成', state: data};
        },
    });
    const amount = control('合成数量');
    assert.equal(amount.children.length, 10);
    amount.value = '10';
    amount.onchange();
    assert.match(cls('bp-total').textContent, /50 张图纸.*600 资金/);
    const cancel = button('合成装备').click();
    assert.match(cls('port-confirm').textContent, /50 张设计图纸.*600 资金.*76mm火炮T3.*× 10/);
    button('取消').click();
    await cancel;
    assert.equal(requests.length, 1);
    const accepted = button('合成装备').click();
    await button('合成装备').click();
    assert.equal(body.children.length, 2);
    button('确认合成').click();
    await accepted;
    assert.deepEqual(requests[1], ['research_manager', 'execute', 'compose', {id: 'equip_11040', revision: 31, count: 10}]);
    assert.equal(requests.length, 2);
    assert.equal(updated(), 1);
    assert.equal(cls('bp-money').textContent, '资金 200');
    assert.match(cls('bp-detail').textContent, /背包 10 件.*50 \/ 5 张/);
    assert.equal(control('合成数量').children.length, 3);
    button('[返回]').click();
    assert.equal(await done, true);
    assert.equal(body.children.length, 0);
});

test('旧目录被拒绝后展示最新余额和图纸，失去回执必须重新读取后才能再操作', async t => {
    let attempts = 0;
    const {button, cls, requests, updated, done} = await open(t, {
        execute(data) {
            if (!attempts++) {
                data.revision = 32;
                data.money = 201;
                return {ok: false, message: '库存有变化', state: structuredClone(data)};
            }
            throw Error('连接中断');
        },
    });
    for (const revision of [31, 32]) {
        const submitted = button('合成装备').click();
        button('确认合成').click();
        await submitted;
        assert.equal(requests.at(-1)[3].revision, revision);
        if (revision === 31) {
            assert.match(cls('bp-message').textContent, /库存有变化/);
            assert.equal(cls('bp-money').textContent, '资金 201');
        }
    }
    assert.equal(updated(), 1);
    assert.equal(cls('bp-layout').hidden, true);
    assert.match(cls('bp-message').textContent, /未收到合成结果/);
    await button('重新读取').click();
    assert.equal(cls('bp-layout').hidden, false);
    assert.deepEqual(requests.map(args => args[1]), ['blueprint_catalog', 'execute', 'execute', 'blueprint_catalog']);
    button('[返回]').click();
    assert.equal(await done, false);
});

test('新存档还没有图纸也能查掉落地点，读取失败允许重试，同一时间只开一个窗口', async t => {
    let first = true;
    const {button, cls, body, done} = await open(t, {
        catalog(data) {
            if (first) {
                first = false;
                throw Error('目录读取失败');
            }
            data.items = data.items.map(row => ({...row, pieces: 0}));
            return data;
        },
    });
    assert.match(cls('bp-message').textContent, /无法读取装备图纸/);
    assert.equal(await openBlueprints(), false);
    assert.equal(body.children.length, 1);
    await button('重新读取').click();
    assert.match(cls('bp-detail').textContent, /拥有设计图纸.*0 \/ 5 张.*3-3/);
    assert.equal(button('合成装备').disabled, true);
    button('已有 0').click();
    assert.match(cls('bp-detail').textContent, /尚未收集到图纸.*海域开拓/);
    button('可合成 0').click();
    assert.match(cls('bp-detail').textContent, /目前没有可合成/);
    button('全部 5').click();
    assert.equal(cls('bp-list').children.length, 5);
    button('[返回]').click();
    assert.equal(await done, false);
});
