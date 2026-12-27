import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { seaChart } from '../frontend/js/ui/sea_chart.js';

const { chapters } = JSON.parse(readFileSync(new URL('../data/sea/stages.json', import.meta.url), 'utf8'));
const zones = chapters.flatMap(({ name, stages }, i) => stages.map(row => ({
    id: row.id, name: row.name, chapter: i + 1, chapter_name: name,
    known: row.id === '1-1', open: row.id === '1-1', cleared: false, island: null, danger: row.id === '1-1' ? 100 : null,
})));

// 使用项目关卡数据，模拟的节点只提供海图渲染与按钮点击用到的浏览器接口。
class Element {
    constructor(tag) {
        this.tag = tag;
        this.children = [];
        this.dataset = {};
        this.attrs = {};
        this.style = { setProperty(key, value) { this[key] = value; } };
    }
    setAttribute(key, value) { this.attrs[key] = String(value); }
    removeAttribute(key) { delete this.attrs[key]; }
    replaceChildren(...children) { this.children = []; this.append(...children); }
    find(check) {
        if (check(this)) return this;
        for (const child of this.children) {
            const hit = child.find(check);
            if (hit) return hit;
        }
    }
    querySelector(selector) { return this.find(el => el.className === selector.slice(1)); }
    append(...children) {
        for (const child of children) child.parent = this;
        this.children.push(...children);
        if (this.tag === 'select') this.value = this.children.find(child => child.selected)?.value;
    }
    remove() { this.parent.children = this.parent.children.filter(child => child !== this); }
    focus() { document.activeElement = this; }
    closest(selector) {
        assert.equal(selector, '[aria-busy=true]');
        return this.attrs['aria-busy'] === 'true' ? this : this.parent?.closest(selector);
    }
    showModal() { this.open = true; }
    // 隐藏的 WebView 会推迟 close 事件，关闭时应当立即释放窗口。
    close() { this.open = false; }
    click() { if (!this.disabled) return this.onclick(); }
    get text() { return [this.textContent, ...this.children.map(child => child.text)].join(' '); }
}

function scene(t) {
    const previous = globalThis.document;
    globalThis.document = {
        body: new Element('body'),
        createElement: tag => new Element(tag),
        createElementNS: (ns, tag) => {
            assert.equal(ns, 'http://www.w3.org/2000/svg');
            return new Element(tag);
        },
    };
    t.after(() => {
        if (previous === undefined) delete globalThis.document;
        else globalThis.document = previous;
    });
    const picks = [];
    return (data, selected) => {
        const [nav, map] = seaChart(data, selected, id => picks.push(id)).children;
        const [prev, heading, next] = nav.children;
        const [drawing, ...buttons] = map.children;
        return { prev, heading, next, drawing, buttons, picks };
    };
}

test('六章各有四个可点航标，已通关区和未开放区都能单独查看', t => {
    const render = scene(t);
    const all = zones.map(row => Object.freeze({ ...row, known: true, open: true, cleared: true, danger: 0 }));
    const layouts = new Set();
    for (const [index, chapter] of chapters.entries()) {
        const selected = chapter.stages[2].id;
        const { prev, next, heading, drawing, buttons, picks } = render(all, selected);
        assert.ok(heading.text.includes(chapter.name));
        assert.match(heading.text, /已通 4\/4/);
        assert.equal(prev.disabled, index === 0);
        assert.equal(next.disabled, index === chapters.length - 1);
        assert.equal(drawing.attrs['aria-hidden'], 'true');
        assert.equal(drawing.children.filter(row => row.attrs.class === 'sc-route sc-route-cleared').length, 3);
        assert.deepEqual(buttons.map(b => b.dataset.zoneId), chapter.stages.map(row => row.id));
        layouts.add(buttons.map(b => [b.style.left, b.style['--sc-y']]).join('|'));
        for (const [i, button] of buttons.entries()) {
            assert.equal(button.tag, 'button');
            assert.equal(button.attrs['aria-pressed'], String(i === 2));
            assert.ok(button.text.includes(chapter.stages[i].name));
            assert.match(button.attrs['aria-label'], /已通关.*危险度 0/);
            button.click();
            assert.equal(picks.at(-1), chapter.stages[i].id);
        }
        assert.equal(picks.length, (index + 1) * 4);
    }
    assert.equal(layouts.size, 6);
});

function overview(heading) {
    heading.click();
    const [dialog] = document.body.children;
    const [header, grid] = dialog.children;
    const stops = grid.children.flatMap(card => card.children[1].children.slice(1));
    return { dialog, header, regions: grid.children, stops, back: header.children.at(-1) };
}

test('世界海图可直接跳转六章任意航标，未知关卡和岛屿不泄露详情', t => {
    const data = zones.map(row => Object.freeze({
        ...row, danger: row.known ? 100 : 0, island: row.known ? null : { name: '未揭示的岛名', status: 'built', stored: 144 },
    }));
    const { heading, picks, buttons } = scene(t)(data, '1-1');
    assert.equal(heading.tag, 'button');
    assert.equal(heading.attrs['aria-haspopup'], 'dialog');
    assert.match(heading.text, /世界海图/);
    heading.parent.setAttribute('aria-busy', 'true');
    heading.click();
    assert.equal(document.body.children.length, 0);
    heading.parent.setAttribute('aria-busy', 'false');
    const { dialog, header, regions, stops } = overview(heading);
    assert.equal(dialog.open, true);
    assert.equal(dialog.attrs['aria-label'], '世界海图');
    assert.match(header.text, /通关 0\/24.*安全 0\/24.*油井 0\/6/);
    assert.equal(regions.length, chapters.length);
    assert.deepEqual(stops.map(button => button.dataset.worldId), zones.map(row => row.id));
    assert.deepEqual(stops.filter(s => s.autofocus).map(s => s.dataset.worldId), ['1-1']);
    assert.equal(buttons.length, 4);
    for (const [index, stop] of stops.entries()) {
        assert.equal(stop.dataset.zoneId, undefined);
        assert.equal(stop.tag, 'button');
        assert.equal(stop.attrs['aria-pressed'], String(!index));
        if (!index) {
            assert.match(stop.title, /近海演习.*待首通.*危险度 100/);
            continue;
        }
        assert.match(stop.title, /未知海域.*未开放/);
        for (const text of [stop.text, stop.title, stop.attrs['aria-label']]) {
            assert.doesNotMatch(text, /未揭示的岛名|危险|安全|存油|待占/);
            assert.ok(!text.includes(zones[index].name));
        }
    }
    assert.deepEqual(picks, []);
    stops.at(-1).click();
    assert.equal(document.body.children.length, 0);
    stops.at(-1).click();
    assert.deepEqual(picks, ['6-4']);
});

test('世界海图区分通关与安全，统计已建油井，返回或取消不切换关卡', t => {
    const data = zones.map((row, i) => ({
        ...row, known: i <= 6, open: i <= 6, cleared: i < 6, danger: i < 2 ? 0 : i < 6 ? 60 : 100,
    }));
    data[0].island = { name: '白沙屿', status: 'built', stored: 144 };
    data[5].island = { name: '双灯礁', status: 'unclaimed' };
    const { heading, picks, buttons } = scene(t)(data, '2-3');
    const { header, regions, stops, back } = overview(heading);
    assert.match(header.text, /通关 6\/24.*安全 2\/24.*油井 1\/6/);
    assert.match(regions[1].text, /已通 2\/4/);
    assert.match(stops[0].text, /安全.*存油 144/);
    assert.match(stops[5].attrs['aria-label'], /已通关.*危险度 60.*双灯礁.*待清剿/);
    assert.match(stops[6].title, /待首通.*危险度 100/);
    assert.equal(stops[6].autofocus, true);
    back.click();
    assert.equal(document.activeElement, heading);
    assert.equal(document.body.children.length, 0);
    const {dialog} = overview(heading);
    let prevented = false;
    dialog.oncancel({preventDefault() { prevented = true; }});
    assert.equal(prevented, true);
    assert.equal(document.body.children.length, 0);
    assert.equal(buttons[2].attrs['aria-pressed'], 'true');
    assert.deepEqual(picks, []);
});

test('世界海图可用键盘沿航线移动，跨章定位不提前触发选择', t => {
    const { heading, picks } = scene(t)(zones, '1-4');
    const { dialog, stops } = overview(heading);
    const press = (key, target, repeat = false) => {
        const event = {
            key, target, repeat,
            stopPropagation() { this.stopped = true; },
            preventDefault() { this.prevented = true; },
        };
        dialog.onkeydown(event);
        assert.equal(event.stopped, true);
        assert.equal(event.prevented, true);
    };
    press('ArrowRight', stops[3]);
    assert.equal(document.activeElement, stops[4]);
    press('ArrowLeft', stops[4]);
    assert.equal(document.activeElement, stops[3]);
    press('End', stops[3]);
    assert.equal(document.activeElement, stops.at(-1));
    press('Home', stops.at(-1));
    assert.equal(document.activeElement, stops[0]);
    press('Enter', stops[0], true);
    assert.deepEqual(picks, []);
    document.activeElement.click();
    assert.deepEqual(picks, ['1-1']);
});

test('未知海域不泄露名称、危险度或岛屿，第一章和末章按钮不越界', t => {
    const render = scene(t);
    const data = zones.map(row => ({ ...row, open: false, known: false, danger: 100, island: { name: '隐藏岛', status: 'unclaimed' } }));
    const { prev, next, buttons, picks } = render(data, '1-1');
    for (const [i, button] of buttons.entries()) {
        assert.match(button.text, /未知海域/);
        assert.match(button.title, /未开放/);
        for (const value of [button.text, button.title, button.attrs['aria-label']]) {
            assert.doesNotMatch(value, /隐藏岛|危险|100|待占/);
            assert.ok(!value.includes(data[i].name));
        }
    }
    prev.click();
    buttons[3].click();
    next.click();
    const last = render(data, '6-4');
    last.next.click();
    last.prev.click();
    assert.deepEqual(picks, ['1-4', '2-1', '5-1']);
});

test('翻章优先定位可进且未通关的海域，采油岛按当前状态提示', t => {
    const render = scene(t);
    const data = zones.map((row, i) => ({
        ...row, known: i <= 6, open: i <= 6, cleared: i < 6, danger: i < 6 ? 0 : 100,
    }));
    const { next, picks } = render(data, '1-4');
    next.click();
    render(data, '3-1').prev.click();
    assert.deepEqual(picks, ['2-3', '2-3']);
    for (const [status, label] of [['unclaimed', '待占'], ['occupied', '待建'], ['built', '存油 144']]) {
        data[0].island = { name: '白沙屿', status, stored: status === 'built' ? 144 : 0 };
        const [island] = render(data, '1-1').buttons;
        assert.match(island.attrs['aria-label'], /采油岛 白沙屿/);
        assert.ok(island.text.includes(label));
    }
    const { buttons } = render(data, '不存在的选择');
    assert.equal(buttons[2].attrs['aria-pressed'], 'true');
    assert.match(buttons[2].title, /危险度 100/);
    const first = [{ ...data[0], cleared: false, danger: 100, island: { name: '白沙屿', status: 'unclaimed' } }];
    const known = render(first, '1-1').buttons[0];
    assert.match(known.title, /待首通.*危险度 100.*待清剿/);
    assert.doesNotMatch(known.text, /待占|可出击/);
});

// 通过海图弹窗与确认框检查实际提交的操作。战斗内的界面另由 sea_battle.test.mjs 覆盖。
async function openMap(t, id, {cleared = false, open = true, oil = 6000, claimed = false} = {}) {
    scene(t);
    const body = document.body;
    document.querySelector = selector => body.querySelector(selector);
    document.getElementById = key => key === 'open_drill' ? { addEventListener() {} } : null;
    const {openSeaMap} = await import('../frontend/js/ui/sea_map.js');
    const index = zones.findIndex(row => row.id === id);
    const definition = chapters.flatMap(chapter => chapter.stages)[index];
    const stage = { ...zones[index], ...definition, cleared, open, known: open, previous: zones[index - 1]?.id,
        danger: !open ? null : cleared ? 60 : 100,
        boss: definition.bosses.join('、'), waves: definition.encounters.length + 1 };
    if (!stage.open) stage.name = '未知海域';
    const design = {
        '1-1': {id: 'equip_41040', name: '单装127mm主炮T3', rarity: '稀有', pieces: 0, count: 5, target_yield: 0},
        '1-4': {id: 'equip_21340', name: '120mm单装炮(皇家)T3', rarity: '稀有', pieces: 0, count: 5, target_yield: 2},
        '2-4': {id: 'equip_42040', name: '单装SKC28式150mm主炮T3', rarity: '精锐', pieces: 0, count: 10, target_yield: 2},
        '6-4': {id: 'equip_35220', name: '四联装610mm鱼雷T2', rarity: '精锐', pieces: 0, count: 10, target_yield: 2},
    }[id];
    const ranges = {'1-1': {min: 65, max: 93}, '1-4': {min: 88, max: 133}, '2-4': {min: 91, max: 137},
        '6-4': {min: 117, max: 181}};
    const bonus = id.endsWith('-4') ? {money: 1000, oil: 150, cubes: 2} : {money: 300, oil: 50, cubes: 1};
    const state = {
        revision: 9, stage, zones: zones.map(row => row.id === id ? stage : row),
        money: 100, oil, diamonds: 0, now: 420, formation: ['Z23', 'akashi'],
        quote: {ok: oil >= 20, cost: 20, message: oil < 20 ? '石油不足' : ''}, rows: ['前排', '后排'], capacity: 1,
        roster: [{id: 'Z23', row: '前排', name: 'Z23', type: '驱逐', level: 1, oil: 9},
            {id: 'akashi', row: '后排', name: '明石', type: '维修', level: 1, oil: 11}],
        minutes: {start: stage.waves * 10}, fatigue: {},
        victory_money: open ? ranges[id] : null, first_clear: open && !cleared ? bonus : null,
        designs: open ? [design] : [], design_target: open && design.target_yield ? design.id : null,
        random_design: open && !design.target_yield,
        drops: id === '2-4' ? [{name: '普通钢材', count: 2, owned: 0}] : [],
        supplies_claimed: claimed,
        upgrade_parts: id === '6-4' ? {
            regular: '主炮、防空炮　T1 各 2　T2 各 4　T3 各 8',
            daily: claimed ? '' : '五类 T4 各 10，试作型突破部件 1，特装型突破部件 1',
        } : null,
        rate: 0, stored: 0, monthly: 0,
    };
    const requests = [];
    const previous = globalThis.window;
    globalThis.window = {pywebview: {api: {call(manager, method, ...args) {
        assert.equal(manager, 'sea_manager');
        if (method === 'snapshot') return structuredClone(state);
        assert.equal(method, 'execute');
        requests.push(args);
        return {ok: true, state: structuredClone(state)};
    }}}};
    t.after(() => {
        if (previous === undefined) delete globalThis.window;
        else globalThis.window = previous;
    });
    await openSeaMap();
    assert.doesNotMatch(body.text, /同步失败|探索|侦察不消耗/);
    const button = name => body.find(el => el.tag === 'button' && el.textContent === name);
    return {body, button, requests};
}

test('1-1 首通奖励和普通掉落分行预览，确认时先扣油，不提交奖励数额', async t => {
    const {body, button, requests} = await openMap(t, '1-1');
    assert.match(body.text, /每次胜利.*资金 65～93.*随机蓝色图纸 ×1/);
    assert.match(body.text, /首通额外.*资金 300.*石油 50.*心智魔方 1/);
    assert.ok(button('出击') && !button('扫荡'));
    assert.ok(!body.find(el => el.tag === 'select'));
    const cancel = button('出击').click();
    const text = body.children.at(-1).text;
    assert.match(text, /用时 20 分钟\n出发时先消耗 20 石油，剩余 5980/);
    assert.match(text, /\n每次胜利　资金 65～93.*随机蓝色图纸/);
    assert.match(text, /\n首通额外　资金 300.*石油 50.*心智魔方 1/);
    button('取消').click();
    await cancel;
    assert.deepEqual(requests, []);
    const start = button('出击').click();
    button('确认出击').click();
    await start;
    assert.deepEqual(requests, [['start', {stage_id: '1-1', revision: 9, ids: ['Z23', 'akashi'], cost: 20}]]);
});

test('首通奖励不能抵扣出击所需的石油', async t => {
    const {body, button, requests} = await openMap(t, '1-1', {oil: 19});
    assert.match(body.text, /首通额外.*石油 50.*石油不足/);
    assert.equal(button('出击').disabled, true);
    button('出击').click();
    assert.ok(!button('确认出击'));
    assert.deepEqual(requests, []);
});

test('2-4 同时显示章末首通与今日首胜的不同奖励', async t => {
    const {body, button} = await openMap(t, '2-4');
    assert.match(body.text, /每次胜利.*资金 91～137.*首通额外.*资金 1000.*石油 150.*心智魔方 2/);
    assert.match(body.text, /今日首胜 · 研发原料.*普通钢材.*\+2/);
    const launch = button('出击').click();
    assert.match(body.children.at(-1).text, /\n首通额外　资金 1000.*石油 150.*心智魔方 2/);
    button('取消').click();
    await launch;
});

test('已通关的 1-4 重打和扫荡不再显示首通奖，确认时保留所选装备', async t => {
    const {body, button, requests} = await openMap(t, '1-4', {cleared: true});
    assert.match(body.text, /每次胜利.*资金 88～133.*装备图纸 ×3/);
    assert.doesNotMatch(body.text, /首通额外|心智魔方/);
    assert.ok(body.find(el => el.tag === 'select'));
    const replay = button('出击').click();
    assert.doesNotMatch(body.children.at(-1).text, /首通额外|心智魔方/);
    button('取消').click();
    await replay;
    const launch = button('扫荡').click();
    assert.match(body.children.at(-1).text, /资金 88～133.*\n其中120mm单装炮\(皇家\)T3图纸至少 2 张/);
    assert.doesNotMatch(body.children.at(-1).text, /首通额外|心智魔方/);
    button('确认扫荡').click();
    await launch;
    assert.equal(requests.length, 1);
    assert.equal(requests[0][0], 'sweep');
    assert.equal(requests[0][1].design_target, 'equip_21340');
});

for (const claimed of [false, true]) {
    test('6-4 海图和扫荡确认按领取状态预览强化部件，今日首胜' + (claimed ? '已领' : '未领'), async t => {
        const {body, button, requests} = await openMap(t, '6-4', {cleared: true, claimed});
        const panel = body.text;
        const launch = button('扫荡').click();
        for (const text of [panel, body.children.at(-1).text]) {
            assert.match(text, /强化部件.*主炮、防空炮.*T1 各 2.*T2 各 4.*T3 各 8/);
            if (claimed) assert.doesNotMatch(text, /五类 T4|突破部件/);
            else assert.match(text, /今日首胜.*五类 T4 各 10.*特装型突破部件 1/);
        }
        button('确认扫荡').click();
        await launch;
        assert.equal(requests[0][0], 'sweep');
        assert.ok(!('upgrade_parts' in requests[0][1]));
    });
}

test('尚未开放的海域只提示前置关卡，不显示战利品或作战按钮', async t => {
    const {body, button, requests} = await openMap(t, '1-2', {open: false});
    assert.match(body.text, /通关 1-1 后可在这里出击/);
    assert.doesNotMatch(body.text, /每次胜利|首通额外|目标图纸/);
    assert.ok(button('前往 1-1') && !button('出击') && !button('扫荡'));
    assert.deepEqual(requests, []);
});
