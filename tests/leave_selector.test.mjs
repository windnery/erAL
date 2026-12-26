import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { openLeaveSelector, openMap } from '../frontend/js/ui/map_panel.js';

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
        return view(key || origin);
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
    assert.equal(regionsList.length, 17);
    const [go, back, trip] = el.querySelector('.leave-actions').children;
    assert.deepEqual([go.textContent, back.textContent], ['前往', '返回']);
    for (const button of regionsList) {
        await button.click();
        const region = button.dataset.region;
        assert.equal(button.textContent, '[' + regions[region].name + ']');
        assert.deepEqual(regionsList.filter(b => b['aria-pressed'] === 'true'), [button]);
        assert.equal(trip.textContent, regions[region].name + ' · 12分钟');
        assert.equal(go.disabled, false);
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
