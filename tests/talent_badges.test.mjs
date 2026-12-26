import assert from 'node:assert/strict';
import test from 'node:test';
import { appendTalents } from '../frontend/js/ui/talent_badges.js';

class Element {
    children = [];
    dataset = {};
    text = '';
    set textContent(value) { this.text = value; this.children = []; }
    get textContent() { return this.text + this.children.map(child => child.textContent).join(''); }
    append(...children) { this.children.push(...children); }
    appendChild(child) { this.append(child); }
    replaceChildren() { this.children = []; this.text = ''; }
    setAttribute(key, value) { this[key] = value; }
    matches() { return false; }
}

function render(t, character) {
    const original = globalThis.document;
    globalThis.document = { createElement: () => new Element() };
    t.after(() => { globalThis.document = original; });
    const content = new Element();
    appendTalents(content, character);
    const section = content.children[0];
    const [, list, detail] = section.children;
    return { section, buttons: list.children, detail };
}

test('素质简介按类别区分同名档位，支持预览、固定、切换和取消', t => {
    const { section, buttons, detail } = render(t, { talent_details: [
        { id: 'a_sensitivity', category: 'A感度', name: '敏感', description: '说明 A' },
        { id: 'c_sensitivity', category: 'C感度', name: '敏感', description: '说明 C' },
    ] });
    const [a, c] = buttons;
    assert.equal(a.textContent, '敏感');
    const initial = detail.textContent;
    a.onpointerenter({ pointerType: 'mouse' });
    assert.match(detail.textContent, /A感度.*说明 A/);
    a.onpointerleave();
    assert.equal(detail.textContent, initial);
    c.onpointerenter({ pointerType: 'touch' });
    assert.equal(detail.textContent, initial);
    c.onclick();
    a.onpointerenter({ pointerType: 'mouse' });
    assert.equal(c['aria-pressed'], 'true');
    assert.match(detail.textContent, /C感度.*说明 C/);
    a.onclick();
    assert.equal(c['aria-pressed'], 'false');
    assert.match(detail.textContent, /说明 A/);
    a.onclick();
    assert.equal(detail.textContent, initial);
    c.onfocus();
    assert.match(detail.textContent, /说明 C/);
    c.onclick();
    section.onkeydown({ key: 'Escape' });
    assert.equal(c['aria-pressed'], 'false');
    assert.equal(detail.textContent, initial);
});

test('旧版素质列表不显示空框，缺少说明时仍能查看原名', t => {
    const { buttons, detail } = render(t, { talent_list: ['男性', '', ' '] });
    assert.equal(buttons.length, 1);
    buttons[0].onclick();
    assert.match(detail.textContent, /男性.*暂无简介/);
});

test('没有素质也能显示资料页', t => {
    assert.match(render(t, { talent: [] }).section.textContent, /暂无素质/);
});
