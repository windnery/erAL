import assert from 'node:assert/strict';
import test from 'node:test';
import { setImmediate } from 'node:timers/promises';

// 只模拟战斗弹窗所用的浏览器控件，交战结果和战报始终由桥接返回。
class Element {
    constructor(tag) {
        this.tag = tag;
        this.children = [];
        this.dataset = {};
        this.text = '';
        this.classList = {
            add: value => { this.className += ' ' + value; },
            toggle: (value, active) => { this[value] = active; },
        };
    }
    set textContent(value) { this.text = String(value); this.children = []; }
    get textContent() { return this.text + this.children.map(el => el.textContent).join(''); }
    get childElementCount() { return this.children.length; }
    append(...items) { for (const el of items) { el.parent = this; this.children.push(el); } }
    replaceChildren(...items) { this.children = []; this.append(...items); }
    setAttribute(key, value) { this[key] = value; }
    contains(el) { return this.children.includes(el); }
    after(el) {
        el.remove();
        this.parent.children.splice(this.parent.children.indexOf(this) + 1, 0, el);
    }
    remove() { this.parent.children = this.parent.children.filter(el => el !== this); }
    find(check) {
        if (check(this)) return this;
        for (const child of this.children) {
            const hit = child.find(check);
            if (hit) return hit;
        }
    }
    click() { if (!this.disabled) return this.onclick(); }
    showModal() { this.open = true; }
    focus() { document.activeElement = this; }
    close() { this.open = false; if (!this.deferClose) this.onclose?.(); }
}

async function open(t, auto = false, notice = '') {
    const body = new Element('body');
    const calls = [];
    const unit = {row:'前排', type:'驱逐', kind:'雷击', hp:300, max_hp:400, level:1, damage:60, meter:0, rate:20};
    const battle = {
        stage_id:'1-1', wave:1, waves:2, is_boss:false, wave_name:'哨戒队', reports:[],
        elapsed:0, limit:120, result:'', recovery:0, log:[], damage_taken:100, targets:['enemy_1'],
        allies:[{...unit, id:'Z23', name:'Z23'}],
        enemies:[{...unit, id:'enemy_1', name:'敌驱逐'}],
        active:{reload:{duration:0, remaining:0, reason:''}},
    };
    const state = {
        revision:10, stage:{name:'近海演习'}, rank:1, max_rank:10, xp:1, step:3, bonus:0, points:1, oil:5978,
        name:'指挥官', learned:['reload'], battle,
        skills:{reload:{name:'速射指令', effect:'全队装填速度', duration:6, cooldown:16, value:60}},
    };
    const report = {wave:1, name:'哨戒队', result:'胜利', seconds:10, damage:200, damage_taken:100, recovery:0, remaining:1};
    const api = {call: async (manager, method, op, args) => {
        calls.push([manager, method, op, args.revision, args.key]);
        state.revision++;
        if (op === 'aim') battle.focus = args.key;
        if (op === 'cast') battle.active.reload = {duration:6, remaining:16, reason:'冷却中'};
        if (op === 'tick') {
            Object.assign(battle, {wave:2, is_boss:true, elapsed:10, wave_name:'旗舰队 · 大黄蜂',
                reports:[report], targets:['enemy_2'], focus:null,
                enemies:[{...unit, row:'后排', id:'enemy_2', name:'大黄蜂', is_boss:true, damage:0}]});
        }
        if (op === 'simulate') {
            battle.result = '胜利';
            battle.reports.push({...report, wave:2, name:'旗舰队 · 大黄蜂'});
            state.summary = {title:'战果', lines:['资金 +12', '单装127mm主炮T3图纸 +1　已集 1/5']};
        }
        if (op === 'leave') state.battle = null;
        return {ok:true, state:structuredClone(state)};
    }};
    globalThis.window = {pywebview:{api}};
    globalThis.document = {
        body, createElement: tag => new Element(tag), getElementById: () => ({addEventListener() {}}),
        querySelector: selector => body.find(el => el.className === selector.slice(1)),
    };
    t.after(() => { delete globalThis.window; delete globalThis.document; });
    const {openSeaBattle} = await import('../frontend/js/ui/fleet_drill.js');
    const done = openSeaBattle(structuredClone(state), {auto, notice});
    const button = label => body.find(el => el.tag === 'button' && el.textContent.startsWith(label));
    return {body, done, calls, button, state};
}

// 列表包含已用、不可读、无法核实和空槽。存档只接受海战与槽位的原始版本。
function mockSaves(state, {read, write} = {}) {
    const rows = Array.from({length: 10}, (_, i) => ({slot: i + 1, has_save: false, version: ''}));
    Object.assign(rows[0], {has_save: true, version: '1:2:3', player_name: '旧港', day: 4, hour: 9, minute: 7});
    rows[1].version = '2:3:4';
    rows[2].version = null;
    const requests = [];
    const api = window.pywebview.api, invoke = api.call;
    api.call = async (manager, method, ...args) => {
        if (manager === 'save_manager' && method === 'get_save_list') return read ? read(rows) : rows;
        if (manager === 'sea_manager' && method === 'save_paused') {
            requests.push(args);
            return write ? write() : {ok: true, message: '战况已保存到槽位 ' + args[1]};
        }
        if (manager === 'sea_manager' && method === 'snapshot') return structuredClone(state);
        return invoke(manager, method, ...args);
    };
    return requests;
}

test('跨波更换目标，保留指挥冷却和累计承伤，结束后把最新海图交回调用方', async t => {
    const {body, done, calls, button} = await open(t);
    await button('敌驱逐').click();
    assert.match(body.textContent, /集火 敌驱逐/);
    await button('速射指令').click();
    await button('推进 1 秒').click();
    assert.ok(!button('敌驱逐') && button('大黄蜂'));
    assert.equal(button('速射指令').disabled, true);
    assert.match(body.textContent, /承受伤害 100/);
    await button('大黄蜂').click();
    await button('直接战至结束').click();
    assert.match(body.textContent, /战果.*资金 \+12.*单装127mm主炮T3图纸 \+1.*已集 1\/5/);
    assert.equal(body.find(el => el.tag === 'details').open, true);
    assert.equal(body.find(el => el.tag === 'tbody').childElementCount, 2);
    await button('返回海图').click();
    const latest = await done;
    assert.equal(latest.battle, null);
    assert.equal(latest.revision, 16);
    assert.ok(calls.every(([manager, method]) => manager === 'sea_manager' && method === 'execute'));
    assert.deepEqual(calls.map(call => call.slice(2)), [
        ['aim', 10, 'enemy_1'], ['cast', 11, 'reload'], ['tick', 12, undefined],
        ['aim', 13, 'enemy_2'], ['simulate', 14, undefined], ['leave', 15, undefined],
    ]);
});

test('自动交战时先暂停，撤退可以取消，二次确认后仅发送一次离开', async t => {
    const {body, done, calls, button} = await open(t, true);
    const escape = () => body.children[0].oncancel({preventDefault() {}});
    assert.equal(button('推进 1 秒').disabled, true);
    button('速度 ×2').click();
    assert.ok(button('速度 ×4'));
    escape();
    assert.equal(button('推进 1 秒').disabled, false);
    escape();
    assert.match(body.textContent, /不退还石油和时间/);
    button('继续作战').click();
    assert.deepEqual(calls, []);
    button('撤退').click();
    await button('确认撤退').click();
    assert.equal((await done).battle, null);
    assert.equal(body.childElementCount, 0);
    assert.deepEqual(calls, [['sea_manager', 'execute', 'leave', 10, undefined]]);
});

test('旧窗口的撤退被拒绝时按新战斗重建同一波，不能沿用上次确认', async t => {
    const {body, button, done, state} = await open(t);
    const api = window.pywebview.api;
    const execute = api.call;
    api.call = async () => {
        api.call = execute;
        state.revision++;
        Object.assign(state.battle.allies[0], {id:'laffey', name:'拉菲'});
        Object.assign(state.battle.enemies[0], {name:'敌轻巡'});
        return {ok:false, message:'出击状态已变化', state:structuredClone(state)};
    };
    button('撤退').click();
    await button('确认撤退').click();
    assert.match(body.textContent, /出击状态已变化/);
    assert.match(body.textContent, /拉菲/);
    assert.ok(button('敌轻巡') && !button('敌驱逐') && !button('确认撤退'));
    button('撤退').click();
    await button('确认撤退').click();
    assert.equal((await done).battle, null);
});

test('旧海图打开已有战斗时提示拒绝原因，即使原来选了自动也等玩家重新下令', async t => {
    const {body, button, calls, done} = await open(t, true, '旧海图已失效，请重新确认。');
    assert.match(body.textContent, /旧海图已失效，请重新确认。/);
    assert.match(body.textContent, /已暂停/);
    assert.equal(button('推进 1 秒').disabled, false);
    assert.deepEqual(calls, []);
    await button('推进 1 秒').click();
    assert.doesNotMatch(body.textContent, /旧海图已失效/);
    assert.deepEqual(calls.map(call => call[2]), ['tick']);
    button('撤退').click();
    await button('确认撤退').click();
    assert.equal((await done).battle, null);
});

test('自动交战暂停后开放存档，窄屏底栏保留全部操作，选第十槽只保存一次且不推进战斗', async t => {
    const {body, button, calls, state} = await open(t, true);
    const writes = mockSaves(state);
    assert.equal(button('战中存档').hidden, true);
    button('暂停').click();
    const foot = body.find(el => el.className === 'fd-foot');
    assert.ok(foot['fd-paused']);
    assert.equal(foot.children.filter(el => !el.hidden).length, 6);
    await button('推进 1 秒').click();
    const pending = button('战中存档').click();
    await setImmediate();
    assert.match(body.textContent, /第 2\/2 波 · 10 秒/);
    assert.equal(body.find(el => el.className === 'fd-save-slots').childElementCount, 10);
    assert.equal(button('槽位 3').disabled, true);
    const last = button('槽位 10');
    assert.match(last.textContent, /空槽/);
    await Promise.all([last.click(), last.click(), pending]);
    assert.deepEqual(writes, [[11, 10, '']]);
    assert.match(body.textContent, /战况已保存到槽位 10/);
    assert.equal(button('战中存档').hidden, false);
    assert.deepEqual(calls.map(call => call[2]), ['tick']);
    await button('直接战至结束').click();
    assert.equal(button('战中存档'), undefined);
    await button('返回海图').click();
});

test('已用槽和不可读文件均要显式覆盖，取消不提交，保留原有的战况与槽位版本', async t => {
    const {body, button, state} = await open(t);
    const writes = mockSaves(state);
    const pending = button('战中存档').click();
    await setImmediate();
    const existing = button('槽位 1').click();
    const confirmation = body.find(el => el.className === 'port-confirm');
    assert.match(confirmation.textContent, /旧港.*第 4 天 09:07/);
    assert.equal(document.activeElement, button('取消'));
    button('取消').click();
    await existing;
    assert.deepEqual(writes, []);
    const unreadable = button('槽位 2').click();
    assert.match(body.find(el => el.className === 'port-confirm').textContent, /不可读.*替换原文件/);
    button('确认覆盖').click();
    await Promise.all([unreadable, pending]);
    assert.deepEqual(writes, [[10, 2, '2:3:4']]);
    assert.equal(body.childElementCount, 1);
    assert.match(body.textContent, /已暂停/);
});

test('列表读取失败可重试，过期战况拒绝写入后重新同步并保持暂停', async t => {
    const {body, button, state} = await open(t);
    let attempt = 0;
    const writes = mockSaves(state, {
        read(rows) { if (!attempt++) throw Error(); return rows; },
        write() { return {ok: false, message: '战况已变化'}; },
    });
    const pending = button('战中存档').click();
    await setImmediate();
    assert.match(body.textContent, /无法读取存档列表/);
    await button('重新读取').click();
    state.revision++;
    state.battle.elapsed = 3;
    await button('槽位 9').click();
    assert.ok(!button('槽位 9'));
    assert.deepEqual(writes, [[10, 9, '']]);
    button('返回并刷新战况').click();
    await pending;
    assert.match(body.textContent, /已暂停.*作战时间 3 .*战况已变化/);
});

test('隐藏的 WebView 不派发 close 时，取消选槽、保存与返回海图都能立即解除上层等待', async t => {
    const {body, button, state, done} = await open(t);
    const writes = mockSaves(state);
    const battle = body.children[0];
    battle.deferClose = true;
    for (const submit of [false, true]) {
        const pending = button('战中存档').click();
        await setImmediate();
        const picker = body.children[1];
        picker.deferClose = true;
        if (submit) await button('槽位 4').click();
        else picker.oncancel({preventDefault() {}});
        assert.equal(body.childElementCount, 1);
        assert.equal(picker.onclose, null);
        await pending;
    }
    assert.deepEqual(writes, [[10, 4, '']]);
    await button('直接战至结束').click();
    await button('返回海图').click();
    assert.equal(body.childElementCount, 0);
    assert.equal(battle.onclose, null);
    assert.equal((await done).battle, null);
});
