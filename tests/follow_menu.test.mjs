import assert from 'node:assert/strict';
import test from 'node:test';
import { openFollowMenu } from '../frontend/js/ui/guest_picker.js';

async function menu() {
    const state = { selected: 'Z23', sent: [], refresh: 0 };
    const guests = [{ id: 'Z23', name: 'Z23' }, { id: 'laffey', name: '拉菲' }];
    await openFollowMenu({ key: 'invite_follow', npc_id: 'Z23' }, {
        getSelectedNpc: () => state.selected,
        getCmdOptions: async (key, id) => {
            assert.deepEqual([key, id], ['invite_follow', 'Z23']);
            return [{ guests, player_name: '指挥官', minutes: 60 }];
        },
        showFullscreenOptions: (rows, choose, title) => Object.assign(state, { rows, choose, title }),
        doCmd: async (...args) => { state.sent.push(args); return ['邀请完成']; },
        showFullscreenText: () => true,
        refresh: () => { state.refresh++; },
    });
    state.row = key => state.rows.find(r => (r.id ?? r.key) === key);
    state.click = key => state.choose(state.row(key));
    return state;
}

test('邀请同行预选当前对象，能增减成员，空名单、连续确认均不重复发送', async () => {
    const m = await menu();
    assert.match(m.title, /60 分钟.*指挥官、Z23/);
    m.click('Z23');
    assert.equal(m.row('confirm').disabled, true);
    await m.click('confirm');
    assert.deepEqual(m.sent, []);
    m.click('laffey');
    m.click('Z23');
    await m.click('confirm');
    await m.click('confirm');
    assert.deepEqual(m.sent, [['invite_follow', { target_id: 'laffey', guest_ids: ['Z23'] }]]);
});

test('返回或切换目标后不发送邀请', async () => {
    const m = await menu();
    m.click('return');
    assert.equal(m.refresh, 1);
    m.selected = 'laffey';
    await m.click('confirm');
    assert.deepEqual(m.sent, []);
    assert.equal(m.refresh, 2);
});
