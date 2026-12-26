import assert from 'node:assert/strict';
import test from 'node:test';
import { renderCurrencies, renderStatusBar } from '../frontend/js/ui/status_bar.js';

test('状态栏和商店分别刷新资金与钻石，读取旧档时不沿用上次的钻石', t => {
    const fields = new Map();
    const previous = globalThis.document;
    globalThis.document = {
        getElementById(id) {
            if (!fields.has(id)) fields.set(id, { style: {} });
            return fields.get(id);
        },
    };
    t.after(() => {
        if (previous === undefined) delete globalThis.document;
        else globalThis.document = previous;
    });
    const time = { day: 1, hour: 12, minute: 0, period: { name: '中午' } };
    const player = {
        name: '指挥官', money: 123456789, diamonds: 88,
        base: { stamina: 10, max_stamina: 10, energy: 10, max_energy: 10, vitality: 10, max_vitality: 10 },
    };
    const balances = () => ['money', 'diamonds'].map(id => fields.get(id).textContent);
    renderStatusBar('客厅', time, player);
    assert.deepEqual(balances(), ['资金 123456789', '钻石 88']);
    renderCurrencies({ money: 0, diamonds: 88 });
    assert.deepEqual(balances(), ['资金 0', '钻石 88']);
    delete player.diamonds;
    renderStatusBar('客厅', time, player);
    assert.deepEqual(balances(), ['资金 123456789', '钻石 0']);
});
