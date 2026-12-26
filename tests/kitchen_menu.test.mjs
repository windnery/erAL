/**
 * 测试 openKitchenMenu 的菜单行为。
 * 使用回调记录代替 DOM 观察 doCmd 与刷新调用。
 */
import assert from 'node:assert/strict';
import test from 'node:test';
import { hasKitchenMenu, openKitchenMenu } from '../frontend/js/ui/kitchen.js';

// 创建带记录的回调；options 为固定返回值。
function makeCallbacks({ selectedTarget = null, selectedNpc = null, options = [], switchTarget = false } = {}) {
    const record = { doCmd: [], refresh: 0, getOptions: [], last: null };
    let npc = selectedNpc;
    const callbacks = {
        getSelectedTarget: () => selectedTarget,
        getSelectedNpc: () => npc,
        getCmdOptions: async (key, targetId) => {
            record.getOptions.push([key, targetId]);
            if (switchTarget) npc = 'other';
            return options;
        },
        doCmd: async (key, value) => {
            record.doCmd.push([key, value]);
            return 'ok';
        },
        showFullscreenText: () => true,
        refresh: () => { record.refresh += 1; },
        showFullscreenOptions: (choices, onSelect) => { record.last = { choices, onSelect }; },
    };
    return { callbacks, record };
}

// 点击当前菜单中符合条件的选项。
async function click(record, predicate) {
    const choice = record.last.choices.find(predicate);
    assert.ok(choice, '未找到可点击选项');
    await record.last.onSelect(choice);
}

test('生活菜单能保留选中对象执行独自手作，园艺只提交有效选项', async () => {
    const options = [
        { key: 'shelf', value: { action: 'shelf' }, disabled: true },
        { key: 'water', value: { action: 'water' } },
        { key: 'return' },
    ];
    for (const key of ['handcraft', 'clean_room', 'care_guest', 'garden_together', 'reading', 'animal_care']) {
        assert.ok(hasKitchenMenu(key));
    }
    const solo = makeCallbacks({ selectedNpc: 'Z23', options });
    await openKitchenMenu({ key: 'handcraft', needs_target: false }, solo.callbacks);
    await click(solo.record, row => row.key === 'shelf');
    assert.deepEqual(solo.record.doCmd, []);
    await click(solo.record, row => row.key === 'return');
    assert.equal(solo.record.refresh, 1);
    const both = makeCallbacks({ selectedNpc: 'Z23', selectedTarget: { id: 'Z23' }, options });
    await openKitchenMenu({ key: 'garden_together', needs_target: true, npc_id: 'Z23' }, both.callbacks);
    await click(both.record, row => row.key === 'water');
    assert.deepEqual(both.record.getOptions, [['garden_together', 'Z23']]);
    assert.deepEqual(both.record.doCmd, [['garden_together', { action: 'water' }]]);
});

test('无菜单时吃饭按原有方式执行，做饭不执行', async () => {
    const solo = makeCallbacks();
    await openKitchenMenu({ key: 'eat', needs_target: false }, solo.callbacks);
    assert.deepEqual(solo.record.doCmd, [['eat', null]]);
    assert.deepEqual(solo.record.getOptions, [['eat', null]]);
    const target = { id: 'target', name: '目标' };
    const paired = makeCallbacks({ selectedTarget: target, selectedNpc: 'target' });
    await openKitchenMenu({ key: 'eat_together', needs_target: true, npc_id: 'target' }, paired.callbacks);
    assert.deepEqual(paired.record.doCmd, [['eat_together', 'target']]);
    const cook = makeCallbacks();
    await openKitchenMenu({ key: 'cook', needs_target: false }, cook.callbacks);
    assert.deepEqual(cook.record.doCmd, []);
    assert.equal(cook.record.refresh, 1);
    const mismatch = makeCallbacks({ selectedTarget: { id: 'other', name: '其他' } });
    await openKitchenMenu({ key: 'eat_together', needs_target: true, npc_id: 'target' }, mismatch.callbacks);
    assert.deepEqual(mismatch.record.doCmd, []);
    assert.deepEqual(mismatch.record.getOptions, []);
    assert.equal(mismatch.record.refresh, 1);
});

test('等待菜单时切换目标不提交旧操作', async () => {
    const { callbacks, record } = makeCallbacks({
        selectedTarget: { id: 'target', name: '目标' }, selectedNpc: 'target', switchTarget: true,
    });
    await openKitchenMenu({ key: 'eat_together', needs_target: true, npc_id: 'target' }, callbacks);
    assert.deepEqual(record.doCmd, []);
    assert.equal(record.refresh, 0);
});

test('邀请按剩余份数限制，确认提交原目标和新客人', async () => {
    const row = {
        key: 'dish_stew_0', name: '时蔬炖鸡·家常',
        value: { target_id: 'target', dish_id: 'dish_stew_0', guest_ids: [] }, servings: 3,
        guests: [{ id: 'guest1', name: '客人一' }, { id: 'guest2', name: '客人二' }],
    };
    const { callbacks, record } = makeCallbacks({
        selectedTarget: { id: 'target', name: '目标' }, selectedNpc: 'target', options: [row],
    });
    await openKitchenMenu({ key: 'eat_together', needs_target: true, npc_id: 'target' }, callbacks);
    assert.deepEqual(record.doCmd, []);
    await click(record, (choice) => choice.key === 'dish_stew_0');
    await click(record, (choice) => choice.id === 'guest1');
    assert.equal(record.last.choices.find((choice) => choice.id === 'guest1').disabled, false);
    assert.equal(record.last.choices.find((choice) => choice.id === 'guest2').disabled, true);
    await click(record, (choice) => choice.id === 'guest2');
    assert.deepEqual(record.doCmd, []);
    await click(record, (choice) => choice.id === 'guest1');
    assert.equal(record.last.choices.find((choice) => choice.id === 'guest2').disabled, false);
    await click(record, (choice) => choice.id === 'guest2');
    await click(record, (choice) => choice.key === 'confirm');
    assert.deepEqual(record.doCmd, [
        ['eat_together', { target_id: 'target', dish_id: 'dish_stew_0', guest_ids: ['guest2'] }],
    ]);
    await click(record, (choice) => choice.key === 'confirm');
    assert.equal(record.doCmd.length, 1);
});

test('邀请界面返回不执行并恢复菜单', async () => {
    const row = {
        key: 'dish_stew_0', name: '时蔬炖鸡·家常',
        value: { target_id: 'target', dish_id: 'dish_stew_0', guest_ids: [] }, servings: 3,
        guests: [{ id: 'guest1', name: '客人一' }],
    };
    const { callbacks, record } = makeCallbacks({
        selectedTarget: { id: 'target', name: '目标' }, selectedNpc: 'target', options: [row],
    });
    await openKitchenMenu({ key: 'eat_together', needs_target: true, npc_id: 'target' }, callbacks);
    await click(record, (choice) => choice.key === 'dish_stew_0');
    await click(record, (choice) => choice.key === 'return');
    assert.deepEqual(record.doCmd, []);
    assert.equal(record.refresh, 0);
    assert.deepEqual(record.last.choices, [row]);
});
