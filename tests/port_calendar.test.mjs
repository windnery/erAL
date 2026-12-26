import assert from 'node:assert/strict';
import test from 'node:test';
import { renderCalendarButton } from '../frontend/js/ui/calendar.js';

// 只模拟日历用到的控件和浏览器桥接，日期与天气均由接口给出。
class Element {
    constructor(tag) {
        this.tag = tag;
        this.style = {};
        this.children = [];
        this.text = '';
    }
    set textContent(value) { this.text = value; this.children = []; }
    get textContent() { return this.text + this.children.map(c => c.textContent).join(''); }
    setAttribute(key, value) { this[key] = value; }
    append(...children) { this.children.push(...children); }
    replaceChildren(...children) { this.children = children; }
    find(check) {
        if (check(this)) return this;
        for (const child of this.children) {
            const hit = child.find(check);
            if (hit) return hit;
        }
    }
    querySelector(selector) {
        return this.find(el => selector === 'textarea' ? el.tag === 'textarea' : el['aria-pressed'] === 'true');
    }
    click() { if (!this.disabled) return this.onclick(); }
    showModal() { this.open = true; }
    close() { this.open = false; }
    remove() { document.body.children = []; }
    focus() { document.activeElement = this; }
}

function setup(t) {
    const body = new Element('body');
    const entry = new Element('button');
    const writes = [];
    const notes = new Map();
    const api = {
        call: async (manager, method, day, text) => {
            assert.equal(manager, 'time_manager');
            if (method === 'set_calendar_note') {
                writes.push([day, text]);
                if (api.fail) return false;
                notes.set(day, text);
                return true;
            }
            assert.equal(method, 'get_calendar');
            const april = day > 31;
            const dates = Array.from({ length: april ? 30 : 31 }, (_, i) => {
                const d = i + (april ? 32 : 1);
                return {
                    day: d, date: `1年${april ? 4 : 3}月${i + 1}日`, season: '春',
                    weekday: '周' + '一二三四五六日'[(d - 1) % 7],
                    festival: d === 32 ? '节日' : '', note: notes.get(d) || '',
                };
            });
            return {
                today: 1, selected: day || 1, dates,
                forecast: [1, 2].map(d => ({
                    day: d, date: `1年3月${d}日`,
                    periods: [{ start: '00:00', end: '06:00', weather: '雷雨', warning: '建议安排室内活动' }],
                })),
                schedule: ['07:00 指挥官起床'],
            };
        },
    };
    globalThis.window = { pywebview: { api } };
    globalThis.document = { body, createElement: tag => new Element(tag), getElementById: id => body.find(n => n.id === id) };
    t.after(() => { delete globalThis.document; delete globalThis.window; });
    renderCalendarButton(entry, {
        day: 1, calendar: { date: '1年3月1日', weekday: '周一', season: '春', weather: '雷雨', warning: '请留意天气' },
    });
    const action = label => body.find(n => n.tag === 'button' && n.textContent === label);
    const selected = () => body.querySelector('[aria-pressed="true"]');
    const edit = text => {
        const input = body.querySelector('textarea');
        input.value = text;
        input.oninput();
        return input;
    };
    return { body, entry, writes, action, selected, edit, api };
}

test('状态栏进入日历，方向键选日，跨月后天气仍指向今天和明天', async t => {
    const { entry, body, action, selected, writes } = setup(t);
    assert.match(entry.textContent, /第1天.*春 雷雨 ⚠/);
    await entry.click();
    await entry.click();
    assert.equal(body.children.length, 1);
    assert.equal(action('上月').disabled, true);
    assert.match(body.textContent, /指挥官起床/);
    assert.equal(selected()['aria-current'], 'date');
    await selected().onkeydown({ key: 'ArrowDown', preventDefault() {} });
    assert.equal(selected().textContent, '8');
    await action('下月').click();
    assert.equal(selected().style.gridColumnStart, '4');
    assert.match(selected().title, /4月1日.*节日/);
    assert.match(body.textContent, /今天天气.*3月1日.*建议安排室内活动.*明天天气.*3月2日/);
    await action('上月').click();
    assert.equal(selected().textContent, '31');
    await action('今天').click();
    assert.equal(selected().textContent, '1');
    assert.deepEqual(writes, []);
});

test('备忘保留未保存修改，支持撤销、80字、保存及清空，键盘事件不外传', async t => {
    const { entry, body, action, edit, selected, writes } = setup(t);
    await entry.click();
    const dialog = body.children[0];
    let stopped = false;
    dialog.onkeydown({ key: 'Enter', stopPropagation() { stopped = true; } });
    assert.ok(stopped);
    edit('字'.repeat(81));
    assert.equal(action('保存').disabled, true);
    await action('下月').click();
    dialog.oncancel({ preventDefault() {} });
    assert.ok(dialog.open);
    assert.match(body.textContent, /请先保存或撤销/);
    assert.equal(selected().textContent, '1');
    action('撤销').click();
    assert.equal(body.querySelector('textarea').value, '');
    const text = '🌧'.repeat(80);
    const input = edit(text);
    assert.equal(action('保存').disabled, false);
    await input.onkeydown({ key: 'Enter', ctrlKey: true, preventDefault() {} });
    assert.match(entry.textContent, /●/);
    assert.match(selected().title, /🌧/);
    await action('清空').click();
    assert.doesNotMatch(entry.textContent, /●/);
    assert.deepEqual(writes, [[1, text], [1, '']]);
    action('[返回]').click();
    assert.equal(body.children.length, 0);
});

test('保存失败保留输入，重试只更新所选日期，备忘按纯文本显示', async t => {
    const { entry, body, action, edit, selected, api } = setup(t);
    await entry.click();
    await action('2').click();
    const text = '<img src=x>';
    edit(text);
    api.fail = true;
    await action('保存').click();
    assert.match(body.textContent, /保存失败/);
    assert.equal(body.querySelector('textarea').value, text);
    api.fail = false;
    await action('保存').click();
    assert.match(selected().title, /<img src=x>/);
    assert.doesNotMatch(entry.textContent, /●/);
    await action('今天').click();
    assert.equal(body.querySelector('textarea').value, '');
});
