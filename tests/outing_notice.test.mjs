import assert from 'node:assert/strict';
import test from 'node:test';
import { renderCommands } from '../frontend/js/ui/commands.js';

test('天气提示单独显示，地点或条件改变后不保留旧提示', t => {
    function element() {
        return {
            children: [],
            dataset: {},
            classList: { add() {} },
            set innerHTML(value) { this.children = []; },
            appendChild(child) { this.children.push(child); },
        };
    }
    const original = globalThis.document;
    const act = element();
    globalThis.document = {
        getElementById: id => id === 'Act_COM' ? act : null,
        createElement: element,
    };
    t.after(() => { globalThis.document = original; });
    const callbacks = { getSelectedNpc: () => null };
    const notice = '晒太阳需要晴天。';
    renderCommands([], 'act', callbacks, notice);
    const line = act.children.find(child => child.className === 'outing-notice');
    assert.equal(line.textContent, notice);
    assert.equal(line.onclick, undefined);
    renderCommands([{ key: 'sunbathe', name: '晒太阳' }], 'act', callbacks, '');
    assert.equal(act.children.some(child => child.className === 'outing-notice'), false);
    const commands = act.children.find(child => child.className === 'act-commands');
    assert.equal(commands.children[0].textContent, '晒太阳');
});
