import test from 'node:test';
import assert from 'node:assert/strict';
import { callChoices, openCallRoster } from '../frontend/js/ui/call_roster.js';

const roster = [
    {id: 'akashi', name: '明石', faction: '重樱', ship_type: '维修', call_status: 'idle',
        call_available: false, call_reason: '正在工作'},
    {id: 'Z23', name: 'Z23', faction: '铁血', ship_type: '驱逐', call_status: 'idle',
        call_available: true, call_eta: 9},
    {id: 'laffey', name: '拉菲', faction: '白鹰', ship_type: '驱逐', call_status: 'arrived',
        call_available: false, call_remaining: 7},
];

test('呼叫名单优先展示赴约者，支持舰名、代号、舰种和阵营检索，不改写原名单', () => {
    const choices = (query, mode = 'all') => callChoices(roster, query, mode).map(row => row.id);
    assert.deepEqual(choices(''), ['laffey', 'Z23', 'akashi']);
    assert.deepEqual(choices('驱逐'), ['laffey', 'Z23']);
    assert.deepEqual(choices('  Ｚ２ ３ ', 'available'), ['Z23']);
    assert.deepEqual(choices('重樱', 'available'), []);
    assert.deepEqual(choices('LAFF', 'active'), ['laffey']);
    assert.deepEqual(choices('明石'), ['akashi']);
    assert.deepEqual(roster.map(row => row.id), ['akashi', 'Z23', 'laffey']);
});

// 用最少的页面节点驱动实际面板，记录前端送入指令系统的目标、约定地点和耗时。
class Element {
    constructor(tag) {
        this.tag = tag;
        this.children = [];
        this.dataset = {};
        this.value = '';
    }
    append(...items) { for (const child of items) { child.parent = this; this.children.push(child); } }
    replaceChildren(...items) { this.children = []; this.append(...items); }
    setAttribute(key, value) { this[key] = value; }
    showModal() { this.open = true; }
    close() { this.open = false; }
    remove() { this.parent.children = this.parent.children.filter(item => item !== this); }
    click() { if (!this.disabled) return this.onclick(); }
    focus() { document.activeElement = this; }
    find(check) {
        if (check(this)) return this;
        for (const item of this.children) {
            const result = item.find(check);
            if (result) return result;
        }
    }
    querySelector(selector) {
        if (selector === 'button:enabled') return this.find(item => item.tag === 'button' && !item.disabled);
        if (selector === '[aria-pressed=true]') return this.find(item => item['aria-pressed'] === 'true');
    }
}

test('呼叫与等候分开提交，忙碌、已到达和重复点击不产生额外指令，等候沿用全屏结算', async t => {
    const body = new Element('body');
    const data = {ships: structuredClone(roster), destination: {region: 'shop_street', node: 'street'},
        location: '商店街 · 街道', wait_minutes: 10, stamina: 3};
    const sent = [], shown = [];
    globalThis.document = {body, createElement: tag => new Element(tag), querySelector: () => null};
    globalThis.window = {pywebview: {api: {call: async (...args) => {
        assert.deepEqual(args, ['juus_manager', 'get_call_roster']);
        return structuredClone(data);
    }}}};
    t.after(() => { delete globalThis.window; delete globalThis.document; });
    await openCallRoster({
        doCmd: async (key, request) => {
            sent.push([key, request]);
            if (request.action === 'wait') return {blocks: [{kind: 'time', lines: ['度过了9分钟']}]};
            Object.assign(data.ships[1], {call_available: false, call_status: 'travel', fatigue: 9});
            return {success: true, message: 'Z23已接受呼叫'};
        },
        showFullscreenText: result => shown.push(result),
    });
    const button = name => body.find(item => item['aria-label'] === name);
    assert.ok(button('呼叫 · 明石').disabled);
    assert.ok(button('取消呼叫 · 拉菲'));
    assert.equal(button('原地等候 · 拉菲'), undefined);
    const call = button('呼叫 · Z23');
    await Promise.all([call.click(), call.click()]);
    assert.equal(sent.length, 1);
    assert.equal(shown.length, 0);
    assert.ok(button('取消呼叫 · Z23'));
    assert.ok(body.find(item => item.tag === 'small' && item.textContent.includes('强制休息并结算当日工作')));
    const wait = button('原地等候 · Z23');
    await Promise.all([wait.click(), wait.click()]);
    assert.deepEqual(sent, ['call', 'wait'].map(action => ['call_ship', {
        action, id: 'Z23', destination: data.destination, minutes: 9,
    }]));
    assert.equal(body.children.length, 0);
    assert.deepEqual(shown, [{blocks: [{kind: 'time', lines: ['度过了9分钟']}]}]);
});
