import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { openLeaveSelector, openMap } from '../frontend/js/ui/map_panel.js';
import { mapDirectory } from '../frontend/js/ui/map_directory.js';
import { facilityActions } from '../frontend/js/ui/map_facilities.js';

const load = path => JSON.parse(readFileSync(new URL('../data/maps/' + path, import.meta.url), 'utf8'));
const regions = load('_regions.json');

// 离线验证事件绑定及渲染结果，像素布局另由实际客户端验收。
class Element {
    constructor() {
        this.style = {};
        this.dataset = {};
        this.children = [];
        this.className = '';
        this.text = '';
        this.classList = {
            add: name => { this.className += ' ' + name; },
            toggle: (name, on) => {
                const classes = new Set(this.className.split(' '));
                if (on) classes.add(name);
                else classes.delete(name);
                this.className = [...classes].join(' ');
            },
        };
    }
    setAttribute(key, value) { this[key] = value; }
    get isConnected() { return this.root || !!this.parent?.isConnected; }
    get firstElementChild() { return this.children[0]; }
    get childNodes() { return this.children; }
    set innerHTML(s) { this.textContent = s; }
    get textContent() { return this.text + this.children.map(c => c.textContent).join(''); }
    set textContent(s) { this.replaceChildren(); this.text = s; }
    appendChild(child) {
        if (child.parent) child.parent.children = child.parent.children.filter(c => c !== child);
        child.parent = this;
        this.children.push(child);
    }
    append(...items) { items.forEach(item => this.appendChild(item)); }
    replaceChildren(...items) {
        this.children.forEach(c => { c.parent = null; });
        this.text = '';
        this.children = [];
        this.append(...items);
    }
    querySelectorAll(selector) {
        return this.children.flatMap(c => [
            ...(c.className.split(' ').includes(selector.slice(1)) ? [c] : []),
            ...c.querySelectorAll(selector),
        ]);
    }
    querySelector(selector) { return this.querySelectorAll(selector)[0]; }
    click() { if (!this.disabled) return this.onclick?.(); }
}

function view(region) {
    const { lines, tokens, ...nodes } = load(regions[region].micro_map);
    for (const node of Object.values(nodes)) {
        node.link_order = Object.keys(node.links);
        node.time = 12;
    }
    return { region, nodes, lines, tokens, entry_node: regions[region].entry_node };
}

function setup(t, origin) {
    const el = new Element();
    el.root = true;
    const game = new Element();
    const options = Object.entries(regions).filter(([key]) => key !== origin)
        .map(([key, info]) => ({ key, name: info.name, time: 5, origin, origin_name: regions[origin].name }));
    const calls = [];
    const callbacks = {
        getCmdOptions: async key => {
            assert.equal(key, 'leave');
            return [...options, { key: 'return', name: '返回' }];
        },
        doCmd: async (...args) => { calls.push(args); return ['移动完成']; },
        showFullscreenText: () => true,
        refresh: () => { game.style.display = 'block'; },
    };
    const api = { call: async (manager, fn, key) => {
        assert.equal(fn, 'get_map_view');
        const result = view(key || origin);
        if (result.region === origin) result.current_node = result.entry_node;
        return result;
    } };
    globalThis.window = Object.assign(new EventTarget(), { pywebview: { api } });
    globalThis.document = {
        getElementById: id => id === 'fullscreen_options' ? el : game,
        createElement: () => new Element(),
        createTextNode: text => Object.assign(new Element(), { text }),
    };
    t.after(() => { delete globalThis.window; delete globalThis.document; });
    return { el, callbacks, game, calls, api };
}

test('总览列出当前位置和全部目的地，确认之前不会出发', async t => {
    const { el, callbacks, calls } = setup(t, 'office');
    await openLeaveSelector(callbacks);
    const [go, , trip, overview] = el.querySelector('.leave-actions').children;
    await overview.click();
    const places = el.querySelectorAll('.port-place');
    assert.equal(places.length, Object.keys(regions).length);
    assert.equal(places.filter(place => place.disabled)[0].dataset.region, 'office');
    assert.equal(go.disabled, true);
    await places.find(place => place.dataset.region === 'park').click();
    assert.equal(trip.textContent, regions.park.name + ' · 12分钟');
    assert.deepEqual(calls, []);
    await go.click();
    assert.deepEqual(calls, [['leave', 'park']]);
});

test('跨区预览全部目的地，切页只读，取消不移动', async t => {
    const { el, callbacks, game, calls } = setup(t, 'office');
    await openLeaveSelector(callbacks);
    const regionsList = el.querySelectorAll('.leave-region');
    assert.deepEqual(regionsList.map(b => b.dataset.region).sort(), Object.keys(regions).sort());
    const [go, back, trip] = el.querySelector('.leave-actions').children;
    assert.deepEqual([go.textContent, back.textContent], ['前往', '返回']);
    for (const button of regionsList) {
        await button.click();
        const region = button.dataset.region;
        assert.equal(button.textContent, region.endsWith('_dorm') ? '宿舍与公共区' : regions[region].name);
        assert.deepEqual(regionsList.filter(b => b['aria-pressed'] === 'true'), [button]);
        assert.equal(trip.textContent, region === 'office' ? '办公桌 · 当前位置' : button.textContent + ' · 12分钟');
        assert.equal(go.disabled, region === 'office');
        const preview = el.querySelector('.leave-preview');
        assert.ok(preview.querySelector(region === 'home' ? '.map-art' : '.visual-map-board'));
        for (const page of preview.querySelectorAll('.visual-map-page-tab')) {
            page.click();
            assert.ok(page.className.includes('is-active'));
        }
        for (const selector of ['.map-token', '.visual-map-note-action', '.visual-map-destination']) {
            assert.ok(preview.querySelectorAll(selector).every(item => !item.onclick));
        }
    }
    back.click();
    assert.equal(game.style.display, 'block');
    assert.deepEqual(calls, []);
});

test('两个顶层地点只显示开放的阵营，移入当前阵营不改变次序，直达耗时保留真实末段', () => {
    const options = [
        { key: 'shop_street', name: '商店街', time: 10, shortcut_times: { shop: 13 } },
        { key: 'ironblood_dorm', name: '铁血港区', has_dorm: false, shortcut_times: { faction_office: 7 } },
        { key: 'park', name: '港区公园' }, { key: 'public_bath', name: '公共浴场' },
        { key: 'return' },
    ];
    const here = { ...view('eagle_union_dorm'), region_name: '白鹰宿舍区', has_dorm: true };
    const [port, city] = mapDirectory(options, here);
    assert.deepEqual([port.name, city.name], ['港区', '人类都市']);
    assert.deepEqual(port.groups.filter(g => g.faction).map(g => g.title), ['白鹰', '铁血']);
    assert.deepEqual(city.groups[0].places.map(p => p.key), ['shop_street', 'park', 'public_bath']);
    const entries = port.groups.flatMap(g => g.places);
    assert.deepEqual(entries.filter(p => p.node).map(p => [p.name, p.time]),
        [['茗的超市', 13], ['阵营办公室', 12], ['阵营办公室', 7]]);
    assert.equal(entries.find(p => p.key === 'ironblood_dorm').name, '区域大厅');
});

test('跨区快捷入口直接到房间，切换大地点与定位不执行移动', async t => {
    const { el, callbacks, calls } = setup(t, 'home');
    await openLeaveSelector(callbacks);
    const [port, city] = el.querySelectorAll('.leave-tab');
    const go = el.querySelector('.leave-actions').children[0];
    assert.equal(port['aria-pressed'], 'true');
    await city.click();
    assert.equal(city['aria-pressed'], 'true');
    await el.querySelector('.leave-locate').click();
    assert.equal(go.disabled, true);
    assert.equal(port['aria-pressed'], 'true');
    await el.querySelectorAll('.leave-shortcut').find(b => b.dataset.node === 'shop').click();
    assert.deepEqual(calls, []);
    await go.click();
    assert.deepEqual(calls, [['leave', {region: 'shop_street', node: 'shop'}]]);
});

test('玩家仍在本区时可以选择其他房间，锁门时不能出发', async t => {
    const { el, callbacks, calls, api } = setup(t, 'home');
    const home = { ...view('home'), current_node: 'living_room' };
    home.nodes.bedroom.locked = true;
    api.call = async () => home;
    await openLeaveSelector(callbacks);
    const picker = el.querySelector('.leave-target').children[1];
    const go = el.querySelector('.leave-actions').children[0];
    assert.ok(go.disabled);
    assert.ok(picker.children.find(o => o.value === 'bedroom').disabled);
    picker.value = 'bedroom';
    picker.onchange();
    assert.ok(go.disabled);
    picker.value = 'kitchen';
    picker.onchange();
    assert.deepEqual(calls, []);
    await go.click();
    assert.deepEqual(calls, [['leave', {region: 'home', node: 'kitchen'}]]);
});

test('阵营办公室显示实际排班，无值班者时保留扩建操作，未装演习模块时无空入口', t => {
    setup(t, 'office');
    const duty = { name: '企业', hours: '09:00–12:00 / 14:00–17:00', acting: false };
    const room = { region: 'eagle_union_dorm', node: 'faction_office' };
    assert.match(facilityActions(room, null, duty).textContent, /安排扩建.*旗舰 · 企业.*排班 09:00/);
    assert.match(facilityActions(room, null, { ...duty, acting: true, name: '拉菲' }).textContent, /代班 · 拉菲/);
    assert.match(facilityActions(room).textContent, /安排扩建.*暂无值班安排/);
    assert.equal(facilityActions({ ...room, node: 'corridor' }, null, duty), null);
    document.getElementById = () => null;
    assert.equal(facilityActions({ region: 'harbor', node: 'berths' }), null);
    assert.equal(facilityActions({ region: 'military_academy', node: 'classroom' }).textContent, '战斗训练');
});

test('委托试算只读取本局战斗等级，筛选不丢选人，门槛与结果即时联动', async t => {
    const { api } = setup(t, 'office');
    const reads = [];
    api.call = async (...args) => {
        reads.push(args);
        return { members: [
            {id: 'Z23', name: 'Z23', faction: '铁血', ship_type: '驱逐', level: 9},
            {id: 'akashi', name: '明石', faction: '重樱', ship_type: '维修', level: 1},
        ] };
    };
    document.body = new Element();
    document.getElementById = () => null;
    document.createElement = () => {
        const el = new Element();
        el.value = '';
        el.showModal = () => { el.open = true; };
        return Object.defineProperty(el, 'valueAsNumber', { get() { return Number(el.value); } });
    };
    const actions = facilityActions({ region: 'office', node: 'desk' });
    await actions.children[0].click();
    const dialog = document.body.children[0];
    const [condition, output] = dialog.querySelector('.port-budget').children;
    const limit = condition.children[1];
    const [search, reset] = dialog.querySelector('.port-roster-head').children;
    function pickFirst() {
        const box = dialog.querySelector('.port-ship').children[0];
        box.checked = true;
        box.onchange();
    }
    pickFirst();
    assert.match(output.textContent, /总等级 9.*还差 1 级/);
    search.value = '维修';
    search.oninput();
    pickFirst();
    assert.match(output.textContent, /已选 2 人.*总等级 10.*已达标/);
    limit.value = '0';
    limit.oninput();
    assert.match(output.textContent, /请输入正整数/);
    limit.value = '20';
    limit.oninput();
    assert.match(output.textContent, /还差 10 级/);
    reset.click();
    assert.match(output.textContent, /已选 0 人.*总等级 0/);
    assert.deepEqual(reads, [['research_manager', 'snapshot']]);
});

test('迟到的旧预览不覆盖新选择，确认期间连点只移动一次', async t => {
    const { el, callbacks, calls, api } = setup(t, 'home');
    await openLeaveSelector(callbacks);
    const choices = el.querySelectorAll('.leave-region');
    const [go, , trip] = el.querySelector('.leave-actions').children;
    let resolve;
    const lag = new Promise(done => { resolve = done; });
    api.call = async (_, fn, key) => key === 'park' ? lag : view(key);
    const loading = choices.find(x => x.dataset.region === 'park').click();
    assert.equal(go.disabled, true);
    await choices.find(x => x.dataset.region === 'library').click();
    resolve(view('park'));
    await loading;
    assert.ok(trip.textContent.includes('图书室'));
    assert.ok(el.querySelector('.theme-library'));
    await Promise.all([go.click(), go.click()]);
    assert.deepEqual(calls, [['leave', 'library']]);
});

for (const region of ['home', 'eagle_union_dorm']) {
    test(region + ' 地图出口返回时保留原页及位置', async t => {
        const { el, callbacks, calls } = setup(t, region);
        await openMap(callbacks);
        const map = el.firstElementChild;
        const exit = el.querySelectorAll(region === 'home' ? '.map-token' : '.visual-map-note-action')
            .find(btn => btn.textContent.includes('离开'));
        el.scrollTop = 31;
        await exit.click();
        el.querySelector('.leave-actions').children[1].click();
        assert.equal(el.firstElementChild, map);
        assert.equal(el.scrollTop, 31);
        assert.deepEqual(calls, []);
        el.querySelector(region === 'home' ? '.map-close' : '.visual-map-action').click();
    });
}
