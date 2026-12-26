import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { setImmediate, setTimeout } from 'node:timers/promises';

// 只模拟主菜单、登记表和存档列表使用的节点，事件由真实入口绑定。
class Element extends EventTarget {
    children = [];
    style = {};
    dataset = {};
    value = '';
    classList = { add() {}, toggle() {} };

    set innerHTML(value) {
        assert.equal(value, '');
        this.replaceChildren();
    }
    setAttribute(key, value) { this[key] = value; }
    append(...children) { this.children.push(...children); }
    appendChild(child) { this.append(child); }
    replaceChildren(...children) { this.children = children; }
    focus() {}
    click() {
        if (this.disabled) return;
        this.dispatchEvent(new Event('click'));
        this.onclick?.();
    }
    findText(text) {
        if (this.textContent === text) return this;
        for (const child of this.children) {
            const match = child.findText(text);
            if (match) return match;
        }
    }
}

test('启动后可打开入港登记表、读取存档，读取失败时可重试或返回', { timeout: 10000 }, async t => {
    const page = new URL('../frontend/index.html', import.meta.url);
    const html = await readFile(page, 'utf8');
    const elements = new Map();
    for (const [tag, id] of html.matchAll(/<\w+\b[^>]*\sid=["']([^"']+)["'][^>]*>/g)) {
        const el = new Element();
        el.hidden = /\shidden\b/.test(tag);
        elements.set(id, el);
    }
    const get = id => elements.get(id) ?? null;
    const document = Object.assign(new EventTarget(), {
        documentElement: new Element(),
        getElementById: get,
        createElement: () => new Element(),
        querySelectorAll: () => [],
    });
    // 仅替换桌面桥接，不读写本地存档。
    const results = {
        'setting_manager.get_system_settings': { values: { images: true } },
        'setting_manager.get_initial_setting_defs': { default_name: '测试指挥官' },
        'port_manager.get_setup': { factions: [{ id: '白鹰', name: '白鹰', count: 0 }], ships: [] },
        'codex_manager.get_state': { ssr_limit: 1, points: 0, next_cost: 20 },
        'save_manager.get_save_list': [{ slot: 1, has_save: true, day: 2, hour: 8, minute: 5, player_name: '测试存档' }],
    };
    const reports = [];
    let failRead = false;
    async function call(manager, method) {
        const key = `${manager}.${method}`;
        if (failRead && key === 'save_manager.get_save_list') throw new Error('读取失败');
        if (key === 'save_manager.load_game') throw new Error('载入失败');
        assert.ok(key in results, `非预期的桥接调用 ${key}`);
        return results[key];
    }
    const api = { call, report_frontend_error: (message, source) => reports.push(source) };
    globalThis.document = document;
    globalThis.window = Object.assign(new EventTarget(), {
        location: new URL('http://127.0.0.1/index.html'), pywebview: { api },
    });
    t.after(() => { delete globalThis.window; delete globalThis.document; });

    const options = get('menu_options');
    const retry = get('startup_retry');
    assert.ok(options.hidden && retry.hidden);
    for (const [, src] of html.matchAll(/<script\b[^>]*\bsrc=["']([^"']+)["']/g)) {
        await import(new URL(src, page));
    }
    // 入口异步加载主模块。等到菜单可用或报错，不假设磁盘加载耗时。
    while (options.hidden && retry.hidden) await setTimeout(5, null, { signal: t.signal });
    assert.equal(options.hidden, false, get('startup_message').textContent);
    assert.ok(get('startup_status').hidden);

    const menu = get('main_menu');
    const setup = get('new_game_setup');
    const slots = get('fullscreen_options');
    get('new_game_btn').click();
    await setImmediate();
    assert.equal(menu.style.display, 'none');
    assert.equal(setup.style.display, 'block');
    assert.ok(setup.findText('测试指挥官'));
    setup.findText('返回主菜单').click();
    assert.equal(setup.style.display, 'none');
    assert.equal(menu.style.display, 'flex');

    const savedSlot = '槽位1：第2天 08:05 测试存档';
    get('continue_game_btn').click();
    assert.ok(slots.findText('正在读取存档列表…'));
    await setImmediate();
    assert.equal(menu.style.display, 'none');
    assert.equal(slots.style.display, 'block');
    assert.ok(slots.findText(savedSlot));
    slots.findText('返回主菜单').click();
    assert.equal(slots.style.display, 'none');
    assert.equal(menu.style.display, 'flex');

    failRead = true;
    get('continue_game_btn').click();
    await setImmediate();
    assert.equal(slots.style.display, 'block');
    assert.ok(slots.findText('重新读取'));
    slots.findText('返回主菜单').click();
    assert.equal(slots.style.display, 'none');
    assert.equal(menu.style.display, 'flex');

    get('continue_game_btn').click();
    await setImmediate();
    failRead = false;
    slots.findText('重新读取').click();
    await setImmediate();
    assert.equal(slots.style.display, 'block');
    assert.ok(slots.findText(savedSlot));
    slots.findText(savedSlot).click();
    await setImmediate();
    slots.findText('返回读档列表').click();
    await setImmediate();
    assert.ok(slots.findText(savedSlot));
    slots.findText('返回主菜单').click();
    assert.equal(menu.style.display, 'flex');
    assert.deepEqual(reports, ['getSaveList', 'getSaveList', 'doLoad']);
});

test('主模块无法加载时保留提示，可重新加载页面', { timeout: 5000 }, async t => {
    const status = new Element();
    const retry = new Element();
    const menu = new Element();
    menu.hidden = retry.hidden = true;
    const elements = { startup_message: status, startup_retry: retry, menu_options: menu };
    const reload = t.mock.fn();
    globalThis.window = { location: { protocol: 'http:', reload } };
    globalThis.document = { getElementById: id => elements[id] };
    t.after(() => { delete globalThis.window; delete globalThis.document; });
    t.mock.method(console, 'error', () => {});

    // 使用不能解析相对路径的地址，真实触发主模块导入失败，不改动游戏文件。
    const source = await readFile(new URL('../frontend/js/startup.js', import.meta.url), 'utf8');
    await import('data:text/javascript,' + encodeURIComponent(source));
    await setImmediate();
    assert.match(status.textContent, /加载失败/);
    assert.ok(menu.hidden);
    assert.equal(retry.hidden, false);
    retry.click();
    assert.equal(reload.mock.callCount(), 1);
});
