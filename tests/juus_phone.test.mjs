import assert from 'node:assert/strict';
import test from 'node:test';
import { readFile } from 'node:fs/promises';
import { apps, openJuus, updatePhone } from '../frontend/js/ui/juus_phone.js';

class Element {
    constructor() {
        this.children = [];
        this.dataset = {};
        this.style = {setProperty() {}};
        this.classList = { toggle: (key, flag) => { this[key] = flag; } };
    }
    setAttribute(key, value) { this[key] = value; }
    append(...children) { this.children.push(...children); }
    querySelector(selector) {
        return this.children.find(el => el.className === selector.slice(1))
            || this.children.map(el => el.querySelector(selector)).find(Boolean);
    }
    showModal() { this.open = true; }
    close() { this.open = false; }
}

test('指挥终端集中呈现港区应用与未读，刷新不重复造按钮，特殊状态不可打开', async t => {
    const html = await readFile(new URL('../frontend/index.html', import.meta.url), 'utf8');
    assert.doesNotMatch(html, /id="port_nav"/);
    assert.match(html, /id="juus_home" aria-label="指挥终端"/);
    assert.match(html, /id="open_phone"[^>]*aria-label="指挥终端"/);
    const prev = globalThis.document;
    t.after(() => { if (prev) globalThis.document = prev; else delete globalThis.document; });
    const elements = {};
    for (const id of ['juus_home', 'open_phone', 'phone_close', 'phone_back', 'phone_prev', 'phone_next', 'phone_page']) {
        assert.ok(html.includes('id="' + id + '"'));
        elements[id] = new Element();
    }
    const {juus_home: home, open_phone: trigger} = elements;
    function child(parent, cls) {
        const el = new Element();
        el.className = cls;
        parent.append(el);
        return el;
    }
    const grid = child(home, 'phone-apps');
    const clock = child(home, 'phone-clock');
    const date = child(home, 'phone-date');
    const badge = child(trigger, 'phone-count');
    globalThis.document = {
        createElement: () => new Element(),
        getElementById: id => elements[id] || grid.children.find(el => el.id === id),
    };
    const state = {time: {hour: 7, minute: 5, day: 1}, ex_com: [
        { key: 'juus', unread: {chat: 3, briefing: 1, group: 0, moments: 0} },
    ]};
    const callbacks = {};
    updatePhone(state, callbacks);
    const tiles = grid.children.filter(el => el.className === 'phone-app');
    const shown = () => tiles.filter(el => !el.hidden).map(el => el.dataset.label);
    assert.deepEqual(shown(), ['啾信', '游戏设置']);
    elements.phone_next.onclick();
    assert.deepEqual(shown(), []);
    assert.equal(elements.phone_page.textContent, '2 / 2');
    elements.phone_prev.onclick();
    updatePhone({...state, terminal_apps:['drill']}, callbacks);
    assert.deepEqual(shown(), ['啾信', '游戏设置', '舰队演习']);
    assert.equal(new Set(apps.map(app => app[0])).size, 8);
    assert.deepEqual(tiles.map(el => el.dataset.label).sort(),
        ['港区建设', '造船', '科研区', '舰队演习', '海域开拓', '图鉴', '游戏设置',
         '啾信'].sort());
    assert.equal(clock.textContent, '07:05');
    assert.equal(date.textContent, '第 1 天');
    assert.equal(home.night, false);
    trigger.onclick();
    assert.ok(home.open);
    assert.equal(badge.textContent, '4');
    assert.equal(trigger['aria-label'], '指挥终端，4 条未读');
    assert.equal(document.getElementById('open_juus')['aria-label'], '啾信，4 条未读');
    assert.ok(document.getElementById('open_port').querySelector('.phone-count').hidden);
    elements.phone_back.onclick();
    assert.equal(home.open, false);
    updatePhone({time: {day: 5, hour: 21, minute: 30}, ex_com: []}, callbacks);
    assert.deepEqual(shown(), ['啾信', '游戏设置']);
    assert.equal(clock.textContent, '21:30');
    assert.equal(home.night, true);
    assert.ok(badge.hidden);
    assert.equal(document.getElementById('open_juus')['aria-label'], '啾信');
    for (const field of ['train_mode', 'pending_choice', 'sea_underway']) {
        updatePhone(state, callbacks);
        openJuus(callbacks);
        assert.ok(home.open);
        updatePhone({...state, [field]: true}, callbacks);
        assert.ok(trigger.hidden && !home.open);
        openJuus(callbacks);
        assert.equal(home.open, false);
    }
});
