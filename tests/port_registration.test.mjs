import assert from 'node:assert/strict';
import test from 'node:test';
import { createRegistration } from '../frontend/js/ui/port_registration.js';

// 对照登记界面接收的桥接结构，校验切换、筛选和实际提交名单。
class Element {
    constructor(tag) {
        this.tag = tag;
        this.children = [];
        this.dataset = {};
        this.value = '';
    }
    setAttribute(key, value) { this[key] = value; }
    append(...children) { this.children.push(...children); }
    replaceChildren(...children) { this.children = children; }
    find(check) {
        if (check(this)) return this;
        for (const child of this.children) {
            const result = child.find(check);
            if (result) return result;
        }
    }
    querySelector(selector) {
        return this.find(item => selector.includes('aria-pressed') && item['aria-pressed'] === 'true');
    }
    focus() {}
    click() { if (!this.disabled) return this.onclick(); }
}

async function setup(t, secretaries = []) {
    const ships = Array.from({length: 23}, (_, index) => ({
        id: 'id_' + index, name: '舰娘' + index,
        rarity: index < 2 ? 'SSR' : 'SR', ship_type: '轻巡', faction: index < 9 ? '白鹰' : '皇家',
    }));
    ships.push({ id:'akashi', name:'明石', rarity:'SSR', ship_type:'维修', faction:'重樱' },
        { id:'shiranui', name:'不知火', rarity:'N', ship_type:'驱逐', faction:'重樱' });
    const factions = ['白鹰', '皇家', '重樱'].map(id => ({
        name: id, id, count: ships.filter(ship => ship.faction === id).length,
    }));
    globalThis.window = { pywebview: { api: { call: async (manager, name) => {
        if (manager === 'port_manager' && name === 'get_setup') return {ships, factions, secretaries, guaranteed_id:'akashi'};
        if (manager === 'codex_manager' && name === 'get_state') return {ssr_limit:1, points:0, next_cost:20};
        throw new Error('非预期的桥接调用');
    } } } };
    globalThis.document = { createElement: tag => new Element(tag) };
    t.after(() => { delete globalThis.window; delete globalThis.document; });
    const draft = await createRegistration();
    const screen = new Element('div'), personal = new Element('div'), finish = new Element('button');
    screen.append(personal);
    draft.attach(screen, personal, finish);
    const button = name => screen.find(item => item.textContent === name);
    const ship = index => screen.find(item => item.dataset.id === 'id_' + index);
    return {draft, screen, finish, button, ship};
}

test('新手默认领券，SSR 共享上限，切换阵营后只提交当前草稿', async t => {
    const { draft, finish, button, ship } = await setup(t);
    assert.deepEqual(draft.payload(), {mode:'new', faction:'白鹰', ship_ids:[]});
    assert.match(finish.textContent, /20 张券/);
    ship(0).click();
    assert.equal(ship(1).disabled,true);
    for (let index = 2; index < 7; index++) ship(index).click();
    assert.equal(ship(7).disabled, true);
    assert.equal(draft.payload().ship_ids.length, 6);
    button('皇家 · 14').click();
    assert.deepEqual(draft.payload().ship_ids, []);
    ship(10).click();
    assert.deepEqual(draft.payload().ship_ids, ['id_10']);
    button('白鹰 · 9').click();
    assert.equal(draft.payload().ship_ids.length, 6);
    button('清空选择').click();
    assert.match(finish.textContent,/20 张券/);
});

test('老手跨阵营 18 人封顶，搜索过滤不改变已选名单', async t => {
    const { draft, screen, finish, button, ship } = await setup(t);
    button('老手开荒').click();
    assert.doesNotMatch(finish.textContent, /券/);
    for (let i = 0; i < 23; i++) ship(i).click();
    const before = draft.payload();
    assert.equal(before.mode, 'veteran');
    assert.equal(before.ship_ids.length, 18);
    assert.equal(finish.textContent, '确认入港 · 19 人');
    assert.ok(before.ship_ids.includes('id_0') && before.ship_ids.includes('id_10'));
    const search = screen.find(item => item.type === 'search');
    search.value = '舰娘22';
    search.oninput();
    assert.equal(ship(22).disabled, true);
    assert.deepEqual(draft.payload(),before);
    button('清空选择').click();
    assert.deepEqual(draft.payload().ship_ids, []);
    assert.doesNotMatch(finish.textContent, /券/);
    assert.equal(finish.textContent, '确认入港 · 1 人');
});

test('明石由港区赠送，不重复出现在自选列表，不影响不知火自选及领券', async t => {
    const { draft, screen, finish, button } = await setup(t);
    button('重樱 · 1').click();
    assert.ok(screen.find(el => el.textContent?.includes('额外赠送茗（明石）')));
    assert.ok(!screen.find(el => el.dataset.id === 'akashi'));
    assert.match(finish.textContent, /20 张券/);
    screen.find(el => el.dataset.id === 'shiranui').click();
    assert.deepEqual(draft.payload().ship_ids, ['shiranui']);
    assert.equal(finish.textContent, '确认入港 · 2 人');
});

test('新手随阵营赠送秘书舰，老手换人不重复收费或占用名额', async t => {
    const {draft, button, ship, finish} = await setup(t, [
        {id:'id_0', name:'甲', faction:'白鹰'}, {id:'id_10', name:'乙', faction:'皇家'},
    ]);
    assert.equal(draft.payload().secretary_id, 'id_0');
    assert.equal(ship(0), undefined);
    button('皇家 · 13').click();
    assert.equal(draft.payload().secretary_id, 'id_10');
    button('老手开荒').click();
    ship(10).click();
    button('乙').click();
    assert.deepEqual(draft.payload().ship_ids, []);
    assert.equal(draft.payload().secretary_id, 'id_10');
    assert.equal(finish.textContent, '确认入港 · 2 人');
    assert.ok(ship(0));
});
