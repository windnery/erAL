import assert from 'node:assert/strict';
import test from 'node:test';
import { appendPresentationText, createPresentationBlock, normalizePresentation } from '../frontend/js/ui/presentation.js';

function element(tag) {
    return {
        tag, style: {}, dataset: {}, children: [],
        appendChild(child) { this.children.push(child); },
        set innerHTML(_) { assert.fail('剧情只能写入纯文本'); },
    };
}

function render(t, text) {
    const previous = globalThis.document;
    globalThis.document = { createElement: element };
    t.after(() => {
        if (previous === undefined) delete globalThis.document;
        else globalThis.document = previous;
    });
    const p = element('p');
    appendPresentationText(p, text);
    return p.children.map(node => [node.tag, node.textContent, node.style.color]);
}

test('划线可放在旁白或明石对白里，台词之外保持原色', (t) => {
    assert.deepEqual(render(t, '看见[[s]]冤大头[[/s]]金主。[[c:#8CDDB1]]「欢迎[[s]]大客户[[/s]]指挥官！」[[/c]]'), [
        ['span', '看见', undefined],
        ['s', '冤大头', undefined],
        ['span', '金主。', undefined],
        ['span', '「欢迎', '#8CDDB1'],
        ['s', '大客户', '#8CDDB1'],
        ['span', '指挥官！」', '#8CDDB1'],
    ]);
});

test('玩家名字里的标签和残缺标记都只显示文字', (t) => {
    const text = '<img src=x onerror="void 0">，[[s]]这里少了后半段';
    assert.deepEqual(render(t, text), [['span', text, undefined]]);
});

test('正常抵达与偶遇后继续行走的消息按相同顺序分段', (t) => {
    const story = ['【初次光临】', '[[c:#8CDDB1]]「欢迎喵！」[[/c]]'];
    const arrival = normalizePresentation(['来到了商店。', '', ...story]);
    const resumed = normalizePresentation({ blocks: [
        { kind: 'narrative', lines: ['来到了商店。'] },
        { kind: 'narrative', lines: story },
    ] });
    assert.deepEqual(arrival.map(b => b.lines), resumed.map(b => b.lines));
    render(t, '');
    const page = createPresentationBlock(resumed[1]);
    assert.equal(page.dataset.kind, 'narrative');
    assert.equal(page.children[1].children[0].textContent, '「欢迎喵！」');
    assert.equal(page.children[1].children[0].style.color, '#8CDDB1');
});
