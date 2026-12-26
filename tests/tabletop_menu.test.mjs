import assert from 'node:assert/strict';
import test from 'node:test';
import { openTabletopMenu } from '../frontend/js/ui/guest_picker.js';

async function openMenu({ seated = [], switchTarget = false } = {}) {
    const state = { calls: [], refreshed: 0, target: 'a' };
    const value = { target_id: 'a', guest_ids: [], seated_ids: seated, minutes: seated.length ? 23 : 30 };
    const callbacks = {
        getSelectedTarget: () => ({ id: 'a', name: '甲' }),
        getSelectedNpc: () => state.target,
        getCmdOptions: async (key, target) => {
            assert.deepEqual([key, target], ['tabletop', 'a']);
            if (switchTarget) state.target = 'b';
            return [{
                value, max_players: 8, name: '一起玩桌游', player_name: '指挥官', seated,
                guests: [...'abcdefgh'].filter(id => !seated.includes(id)).map(id => ({ id, name: id })),
            }];
        },
        showFullscreenOptions: (rows, select, title) => Object.assign(state, { rows, select, title }),
        doCmd: async (key, payload) => { state.calls.push([key, payload]); return ['已完成']; },
        showFullscreenText: () => true,
        refresh: () => { state.refreshed++; },
    };
    await openTabletopMenu({ key: 'tabletop', npc_id: 'a' }, callbacks);
    state.item = id => state.rows.find(r => (r.id ?? r.key) === id);
    state.click = id => state.select(state.item(id));
    return state;
}

test('新局默认选中目标，取消后不能独自开局，可另选同室成员', async () => {
    const menu = await openMenu();
    assert.match(menu.title, /指挥官、a.*共2人，可再邀请6人/);
    assert.match(menu.item('a').name, /取消邀请/);
    await menu.click('a');
    assert.equal(menu.item('confirm').disabled, true);
    await menu.click('confirm');
    assert.deepEqual(menu.calls, []);
    for (const id of 'bcdefgh') await menu.click(id);
    assert.match(menu.title, /共8人，可再邀请0人/);
    assert.equal(menu.item('a').disabled, true);
    await menu.click('a');
    await menu.click('confirm');
    await menu.click('confirm');
    assert.deepEqual(menu.calls, [['tabletop', {
        target_id: 'b', guest_ids: [...'cdefgh'], seated_ids: [], minutes: 30,
    }]]);
});

test('加入旧局按原有成员计算余位，只能勾选空闲者', async () => {
    const seated = [...'abcdef'];
    const menu = await openMenu({ seated });
    assert.equal(menu.item('a'), undefined);
    assert.equal(menu.item('confirm').time, 23);
    assert.match(menu.title, /共7人，可再邀请1人/);
    await menu.click('g');
    assert.equal(menu.item('h').disabled, true);
    await menu.click('confirm');
    assert.deepEqual(menu.calls, [['tabletop', {
        target_id: 'a', guest_ids: ['g'], seated_ids: seated, minutes: 23,
    }]]);
});

test('返回、等待时或确认前切换目标不执行桌游', async () => {
    const menu = await openMenu();
    await menu.click('b');
    await menu.click('return');
    assert.equal(menu.refreshed, 1);
    assert.deepEqual(menu.calls, []);
    const stale = await openMenu({ switchTarget: true });
    assert.equal(stale.rows, undefined);
    assert.deepEqual(stale.calls, []);
    const changed = await openMenu();
    changed.target = 'b';
    await changed.click('confirm');
    assert.deepEqual(changed.calls, []);
    assert.equal(changed.refreshed, 1);
});
