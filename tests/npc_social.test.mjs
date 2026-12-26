import assert from 'node:assert/strict';
import test from 'node:test';
import { renderSocialTab } from '../frontend/js/ui/chara_info.js';

test('好友与活动按后端顺序展示已知关系、真实分钟和参与提示，兼容旧状态', t => {
    const original = globalThis.document;
    globalThis.document = { createElement: () => ({}) };
    t.after(() => { globalThis.document = original; });
    const rows = [];
    const content = { appendChild: el => rows.push(el.textContent) };
    renderSocialTab(content, {
        name: '平海',
        activity_desc: '正在参加品茶会。',
        participation: '还剩7分钟。',
        social: {
            traits: ['开朗'],
            friends: [
                { name: '宁海', sisters: true, level: '好友', minutes: 0 },
                { name: '标枪', sisters: false, level: '熟悉', minutes: 42 },
            ],
            activities: [{ name: '阵营聚会', minutes: 7 }],
        },
    });
    assert.deepEqual(rows, [
        '平海　开朗', '正在参加品茶会。', '还剩7分钟。', '已知好友',
        '宁海　姐妹 · 好友　共同活动 0 分钟', '标枪　熟悉　共同活动 42 分钟',
        '累计活动时间', '阵营聚会　7 分钟',
    ]);
    rows.length = 0;
    renderSocialTab(content, { name: '平海' });
    assert.ok(rows.includes('还没有已知的交往记录。'));
    assert.ok(rows.includes('当前存档还没有活动记录。'));
});
