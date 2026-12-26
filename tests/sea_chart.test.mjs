import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { seaChart } from '../frontend/js/ui/sea_chart.js';

const { chapters } = JSON.parse(readFileSync(new URL('../data/sea/stages.json', import.meta.url), 'utf8'));
const zones = chapters.flatMap(({ name, stages }, i) => stages.map(row => ({
    id: row.id, name: row.name, chapter: i + 1, chapter_name: name,
    known: false, open: row.id === '1-1', cleared: false, island: null, danger: null,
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
    append(...children) {
        for (const child of children) child.parent = this;
        this.children.push(...children);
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
    click() { if (!this.disabled) this.onclick(); }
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
        ...row, danger: 0, island: { name: '未揭示的岛名', status: 'built', stored: 144 },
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
        assert.match(stop.title, index ? /未知海域.*未开放/ : /未知海域.*可探索/);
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
    assert.match(stops[6].title, /已探索.*危险度 100/);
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
    const data = zones.map(row => ({ ...row, danger: 100, island: { name: '隐藏岛', status: 'unclaimed' } }));
    const { prev, next, buttons, picks } = render(data, '1-1');
    for (const [i, button] of buttons.entries()) {
        assert.match(button.text, /未知海域/);
        assert.match(button.title, i ? /未开放/ : /可探索/);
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
    assert.match(known.title, /已探索.*危险度 100.*待清剿/);
    assert.doesNotMatch(known.text, /待占|可出击/);
});
