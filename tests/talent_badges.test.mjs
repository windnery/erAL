import assert from 'node:assert/strict';
import test from 'node:test';
import { appendTalents } from '../frontend/js/ui/talent_badges.js';

class Element {
    children = [];
    dataset = {};
    style = { setProperty(key, value) { this[key] = String(value); } };
    text = '';
    set textContent(value) { this.text = value; this.children = []; }
    get textContent() { return this.text + this.children.map(child => child.textContent).join(''); }
    append(...children) { this.children.push(...children); }
    appendChild(child) { this.append(child); }
    replaceChildren() { this.children = []; this.text = ''; }
    setAttribute(key, value) { this[key] = value; }
    matches() { return false; }
}

function render(t, character, options) {
    const original = globalThis.document;
    globalThis.document = { createElement: () => new Element() };
    t.after(() => { globalThis.document = original; });
    const content = new Element();
    appendTalents(content, character, options);
    const section = content.children[0];
    const facts = section.children.find(node => node.className === 'charinfo-facts');
    const detail = section.children.find(node => node.className === 'charinfo-talent-detail');
    const groups = section.children.filter(node => node.dataset.group);
    const buttons = groups.flatMap(row =>
        row.children.find(node => node.className === 'charinfo-talent-list').children);
    return { section, facts, groups, buttons, detail };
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

test('舰娘资料置顶，顺序固定且不重复，装甲和普通素质共用简介区', t => {
    const barRow = new Element();
    const { section, facts, groups, buttons, detail } = render(t, {
        armor_type: 'medium',
        talent_details: [
            { id: 'courage', name: '坚强', group: 'mind', description: '胆量说明' },
            { id: 'sex', name: '女性' },
            { id: 'alignment', name: '白鹰' },
            { id: 'ship_type', name: '航母' },
        ],
    }, { ship: true, barRow });
    assert.equal(section.children[0], facts);
    assert.equal(section.children[1], barRow);
    assert.deepEqual(facts.children.map(node => node.textContent), [
        '阵营白鹰', '舰种航母', '性别女性', '装甲中甲', '职务 —',
    ]);
    assert.deepEqual(groups.map(row => row.dataset.group), ['mind']);
    assert.deepEqual(buttons.map(node => node.textContent), ['坚强']);
    const armor = facts.children[3];
    armor.onclick();
    assert.match(detail.textContent, /基础装甲.*中甲/);
    buttons[0].onclick();
    assert.equal(armor['aria-pressed'], 'false');
    assert.match(detail.textContent, /胆量说明/);
});

test('指挥官资料只显示已有字段，不补舰种、装甲和职务', t => {
    const { facts, groups } = render(t, { talent_details: [{ id: 'sex', name: '男性' }] });
    assert.equal(facts.textContent, '性别男性');
    assert.equal(groups.length, 0);
});

test('临时素质留在所属分组，角标显示简写，详情保留完整时长和来源', t => {
    const { groups, buttons, detail } = render(t, { talent_details: [
        { name: '身体状态', group: 'body', remaining_minutes: 15, duration_minutes: 60 },
        { name: '坚强', group: 'mind' },
        { name: '临时心情', group: 'mind', remaining_minutes: 18 * 60, duration_minutes: 24 * 60 },
        { name: '战斗状态', group: 'combat', remaining_minutes: 4 * 1440 + 65, source: '训练' },
        { name: '已到期', group: 'body', remaining_minutes: 0 },
        { name: '已失效', group: 'other', remaining_minutes: -1 },
    ] });
    assert.deepEqual(groups.map(row => row.dataset.group), ['combat', 'mind', 'body']);
    assert.match(groups[1].textContent, /性格素质.*坚强.*临时心情/);
    assert.match(groups[2].textContent, /身体素质.*身体状态/);
    assert.deepEqual(buttons.map(node => node.textContent), ['战斗状态4d', '坚强', '临时心情18h', '身体状态15m']);
    const [combat, permanent, mind, body] = buttons;
    assert.doesNotMatch(permanent.className, /is-temporary/);
    assert.match(combat.className, /is-temporary/);
    assert.equal(mind.style['--remaining'], '0.75');
    assert.equal(body.style['--remaining'], '0.25');
    combat.onclick();
    assert.match(detail.textContent, /剩余4天1小时5分钟.*来源 训练/);
    assert.match(combat['aria-label'], /剩余4天1小时5分钟/);
});
