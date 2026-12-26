import test from 'node:test';
import assert from 'node:assert/strict';
import { renderCommands, updateCommandLine } from '../frontend/js/ui/commands.js';

// 只模拟指令区域用到的节点，按钮仍由游戏自身的渲染函数创建。
class Node {
    constructor(tag) {
        this.tag = tag;
        this.dataset = {};
        this.children = [];
        this.isConnected = true;
        this.classList = { add() {}, toggle() {} };
    }
    set innerHTML(value) {
        assert.equal(value, '');
        this.children = [];
    }
    appendChild(node) {
        this.children.push(node);
        node.parentElement = this;
    }
    querySelectorAll(selector) {
        const name = selector === '.act-cat-link' ? 'act-cat-link' : 'com-cmd';
        return this.children.flatMap(child => child.className === name ? [child] : child.querySelectorAll(selector));
    }
    click() { return this.onclick(); }
    focus() {}
    blur() {}
    select() {}
}

function scene(t) {
    const original = globalThis.document;
    const screen = new Node('div');
    const ids = ['Act_COM', 'Ex_COM', 'command_number', 'command_feedback', 'command_line'];
    const elements = Object.fromEntries(ids.map(id => [id, new Node('div')]));
    screen.appendChild(elements.Act_COM);
    screen.appendChild(elements.Ex_COM);
    globalThis.document = {
        createElement: tag => new Node(tag),
        getElementById: id => elements[id],
    };
    let selected = 'Z23';
    const calls = [];
    const callbacks = {
        getSelectedNpc: () => selected,
        updateCommandLine: () => updateCommandLine(screen),
        doCmd: async (...args) => calls.push(args),
        showFullscreenText: () => true,
        openMap: () => calls.push(['map']),
    };
    renderCommands([
        { key: 'talk', name: '会话', cat: '日常', needs_target: true },
        { key: 'pat', name: '摸头', cat: '亲昵', needs_target: true },
        { key: 'hug', name: '拥抱', cat: '亲昵', needs_target: true },
    ], 'act', callbacks);
    renderCommands([{ key: 'move', name: '移动' }], 'ex', callbacks);
    updateCommandLine(screen);
    const categories = screen.querySelectorAll('.act-cat-link');
    t.after(() => {
        try { categories[0].click(); }
        finally { globalThis.document = original; }
    });
    return {
        calls, categories, elements, select: id => { selected = id; },
        commands: () => screen.querySelectorAll('.com-cmd'),
        submit(number) {
            elements.command_number.value = number;
            elements.command_line.onsubmit({ preventDefault() {} });
        },
    };
}

test('指令编号跟随分类变化并保留原来的选人和地图入口', t => {
    const ui = scene(t);
    assert.deepEqual(ui.commands().map(b => b.dataset.number), ['01', '02']);
    assert.ok(ui.commands().every(b => b.tag === 'button'));
    ui.submit('01');
    ui.submit('2');
    ui.elements.command_number.value = '01';
    ui.categories[1].click();
    assert.equal(ui.elements.command_number.value, '');
    assert.deepEqual(ui.commands().map(b => b.dataset.number), ['01', '02', '03']);
    ui.submit('2');
    ui.submit('03');
    assert.deepEqual(ui.calls, [['talk', 'Z23'], ['map'], ['hug', 'Z23'], ['map']]);
});

test('无效、禁用、旧角色和已经移除的指令都不能通过编号执行', t => {
    const ui = scene(t);
    for (const value of ['', '0', '99', '-1', '1.0', '2e0', '1a']) {
        ui.submit(value);
        assert.match(ui.elements.command_feedback.textContent, /1 至 2/);
    }
    ui.select('laffey');
    ui.submit('01');
    ui.commands()[1].disabled = true;
    ui.submit('02');
    ui.commands()[1].disabled = false;
    ui.commands()[1].isConnected = false;
    ui.submit('02');
    assert.deepEqual(ui.calls, []);
});
