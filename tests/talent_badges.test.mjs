import assert from 'node:assert/strict';
import test from 'node:test';
import { appendBar, hideCharacterInfo, relationshipGrade, showCharacterInfo } from '../frontend/js/ui/chara_info.js';
import { appendTalents, dismissTalentDetail } from '../frontend/js/ui/talent_badges.js';

class Element {
    children = [];
    dataset = {};
    style = { setProperty(key, value) { this[key] = String(value); } };
    text = '';
    set textContent(value) { this.text = String(value ?? ''); this.children = []; }
    get textContent() { return this.text + this.children.map(child => child.textContent).join(''); }
    append(...children) { this.children.push(...children); }
    appendChild(child) { this.append(child); }
    replaceChildren() { this.children = []; this.text = ''; }
    setAttribute(key, value) { this[key] = value; }
    removeAttribute(key) { delete this[key]; }
    contains(target) { return this === target || this.children.some(child => child.contains(target)); }
    querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
    querySelectorAll(selector) {
        const classes = selector.split(', ').map(part => part.slice(1));
        return this.children.filter(child => child instanceof Element).flatMap(child => [
            ...(classes.includes(child.className) ? [child] : []), ...child.querySelectorAll(selector),
        ]);
    }
    getBoundingClientRect() {
        const rect = this.rect ?? { left: 60, top: 100, bottom: 130, width: 56, height: 30 };
        return { ...rect, right: rect.left + rect.width };
    }
    matches() { return false; }
}

function useDocument(t) {
    const original = { document: globalThis.document, window: globalThis.window };
    globalThis.document = Object.assign(new EventTarget(), { createElement: () => new Element() });
    globalThis.window = Object.assign(new EventTarget(), { innerWidth: 320, innerHeight: 480 });
    t.after(() => {
        dismissTalentDetail();
        Object.assign(globalThis, original);
    });
}

function escape() {
    const event = Object.assign(new Event('keydown', { cancelable: true }), { key: 'Escape' });
    document.dispatchEvent(event);
    return event.defaultPrevented;
}

function render(t, character, options) {
    useDocument(t);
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
    const { buttons, detail } = render(t, { talent_details: [
        { id: 'a_sensitivity', category: 'A感度', name: '敏感', description: '说明 A' },
        { id: 'c_sensitivity', category: 'C感度', name: '敏感', description: '说明 C' },
    ] });
    const [a, c] = buttons;
    const [copy, close] = detail.children;
    assert.equal(a.textContent, '敏感');
    assert.equal(detail.hidden, true);
    const initial = detail.textContent;
    a.onpointerenter({ pointerType: 'mouse' });
    assert.equal(detail.hidden, false);
    assert.equal(close.hidden, true);
    assert.equal(a['aria-describedby'], copy.id);
    assert.match(detail.textContent, /A感度.*说明 A/);
    a.onpointerleave();
    assert.equal(detail.hidden, true);
    assert.equal(a['aria-describedby'], undefined);
    assert.equal(detail.textContent, initial);
    c.onpointerenter({ pointerType: 'touch' });
    assert.equal(detail.hidden, true);
    assert.equal(detail.textContent, initial);
    c.onclick();
    assert.equal(close.hidden, false);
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
    a.onfocus();
    assert.equal(c['aria-pressed'], 'false');
    assert.match(detail.textContent, /说明 A/);
    c.onclick();
    assert.equal(escape(), true);
    assert.equal(escape(), false);
    assert.equal(detail.hidden, true);
    assert.equal(c['aria-pressed'], 'false');
    assert.equal(detail.textContent, initial);
});

test('浮窗内可滚动，关闭按钮、外部点按、页面滚动和屏幕尺寸变化都能收起', t => {
    const { buttons: [badge], detail } = render(t, { talent_list: ['坚强'] });
    const [copy, close] = detail.children;
    badge.onclick();
    const scroll = new Event('scroll');
    Object.defineProperty(scroll, 'target', { value: copy });
    document.dispatchEvent(scroll);
    assert.equal(detail.hidden, false);
    close.onclick();
    assert.equal(detail.hidden, true);
    for (const [target, type] of [[document, 'pointerdown'], [document, 'scroll'], [window, 'resize']]) {
        badge.onclick();
        assert.equal(detail.hidden, false);
        target.dispatchEvent(new Event(type));
        assert.equal(detail.hidden, true);
        assert.equal(badge['aria-pressed'], 'false');
    }
});

test('宽屏在标签组右侧显示，窄屏留出相邻按钮的点按空间', t => {
    const { buttons: [first, second], detail } = render(t, { talent_list: ['坚强', '老实'] });
    first.rect = { left: 60, top: 160, bottom: 190, width: 56, height: 30 };
    second.rect = { left: 140, top: 160, bottom: 190, width: 56, height: 30 };
    detail.rect = { width: 210, height: 85 };
    window.innerWidth = 800;
    first.onclick();
    assert.ok(parseFloat(detail.style.left) > second.getBoundingClientRect().right);
    window.innerWidth = 320;
    window.dispatchEvent(new Event('resize'));
    second.onclick();
    const y = parseFloat(detail.style.top);
    assert.ok(y >= first.rect.bottom || y + detail.rect.height <= first.rect.top);
    assert.equal(first['aria-pressed'], 'false');
    assert.equal(second['aria-pressed'], 'true');
});

test('靠近屏幕四角时浮窗留在可见范围，并避开当前标签', t => {
    const { buttons: [badge], detail } = render(t, { talent_list: ['坚强'] });
    const view = Object.assign(new EventTarget(), { offsetLeft: 25, offsetTop: 30, width: 280, height: 220 });
    window.visualViewport = view;
    detail.rect = { width: 210, height: 85 };
    for (const left of [view.offsetLeft, view.offsetLeft + view.width - 50]) {
        for (const top of [view.offsetTop, view.offsetTop + view.height - 30]) {
            badge.rect = { left, top, width: 50, height: 30, bottom: top + 30 };
            badge.onclick();
            const x = parseFloat(detail.style.left);
            const y = parseFloat(detail.style.top);
            assert.ok(x >= view.offsetLeft && x + detail.rect.width <= view.offsetLeft + view.width);
            assert.ok(y >= view.offsetTop && y + detail.rect.height <= view.offsetTop + view.height);
            assert.ok(y >= badge.rect.bottom || y + detail.rect.height <= top);
            dismissTalentDetail();
        }
    }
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

test('女性标记排在舰娘名前，基础资料顺序固定，性别、装甲和素质共用简介区', t => {
    const barRow = new Element();
    const { section, facts, groups, buttons, detail } = render(t, {
        name: '企业',
        armor_type: 'medium',
        rarity: 'SSR',
        talent_details: [
            { id: 'courage', name: '坚强', group: 'mind', description: '胆量说明' },
            { id: 'sex', name: '女性', category: '性别', description: '已登记为女性' },
            { id: 'alignment', name: '白鹰' },
            { id: 'ship_type', name: '航母' },
        ],
    }, { ship: true, barRow });
    const [heading, profile, bars] = section.children;
    assert.equal(heading.textContent, '女性企业');
    assert.equal(section.textContent.match(/女性/g).length, 1);
    const sex = heading.children[0];
    assert.equal(sex.dataset.talent, 'sex');
    assert.equal(sex.dataset.sex, 'female');
    assert.equal(profile, facts);
    assert.equal(bars, barRow);
    assert.deepEqual(facts.children.map(node => node.textContent), [
        '阵营白鹰', '舰种航母', '装甲中甲', '稀有度SSR', '职务 —',
    ]);
    assert.deepEqual(groups.map(row => row.dataset.group), ['mind']);
    assert.deepEqual(buttons.map(node => node.textContent), ['坚强']);
    sex.onclick();
    assert.match(detail.textContent, /女性.*性别.*已登记为女性/);
    const armor = facts.children[2];
    armor.onclick();
    assert.equal(sex['aria-pressed'], 'false');
    assert.match(detail.textContent, /基础装甲.*中甲/);
    buttons[0].onclick();
    assert.equal(armor['aria-pressed'], 'false');
    assert.match(detail.textContent, /胆量说明/);
});

for (const [rarity, name] of [
    ['N', '普通'], ['R', '稀有'], ['SR', '精锐'], ['SSR', '超稀有'],
    ['UR', '海上传奇'], ['PR', '最高方案'], ['DR', '决战方案'],
]) {
    test(`舰娘稀有度 ${rarity} 可预览、固定和用键盘查看原生档位`, t => {
        const { facts, detail, groups } = render(t, { rarity }, { ship: true });
        const badge = facts.children[3];
        assert.equal(groups.length, 0);
        assert.equal(badge.dataset.rarity, rarity);
        assert.equal(badge['aria-label'], rarity + '，稀有度');
        badge.onpointerenter({ pointerType: 'mouse' });
        assert.match(detail.textContent, new RegExp('原生稀有度为' + name + '，不含改造'));
        badge.onclick();
        badge.onpointerleave();
        assert.equal(badge['aria-pressed'], 'true');
        assert.equal(escape(), true);
        assert.equal(detail.hidden, true);
        badge.onfocus();
        assert.equal(badge['aria-describedby'], 'ship-talent-description');
        assert.equal(detail.hidden, false);
        badge.onblur();
        assert.equal(detail.hidden, true);
    });
}

test('缺失或未识别的稀有度只显示占位，不误标成普通', t => {
    useDocument(t);
    for (const rarity of [undefined, null, '', '未知', 'constructor', ['SSR']]) {
        const content = new Element();
        appendTalents(content, { rarity }, { ship: true });
        const [facts] = content.querySelectorAll('.charinfo-facts');
        assert.equal(facts.children[3].textContent, '稀有度 —');
        assert.equal(facts.children[3].onclick, undefined);
    }
});

test('指挥官资料不显示舰娘稀有度，不补舰种、装甲和职务', t => {
    const { section, facts, groups, detail } = render(t, {
        name: '指挥官', rarity: 'SSR', talent_details: [
            { id: 'sex', name: '男性', category: '性别' },
            { id: 'rarity', name: 'SSR' },
        ],
    });
    const heading = section.children[0];
    assert.equal(heading.textContent, '男性指挥官');
    assert.equal(section.textContent.match(/男性/g).length, 1);
    const sex = heading.children[0];
    assert.equal(sex.dataset.sex, 'male');
    assert.equal(facts, undefined);
    assert.equal(groups.length, 0);
    const initial = detail.textContent;
    sex.onclick();
    assert.match(detail.textContent, /男性.*性别/);
    assert.equal(escape(), true);
    assert.equal(sex['aria-pressed'], 'false');
    assert.equal(detail.textContent, initial);
});

test('资料页进度条只限制色条宽度，保留负数、超出门槛的数值和完整上限', t => {
    useDocument(t);
    for (const [label, kind, value, limit, percent] of [
        ['体力', 'stamina', 825, 1650, 50],
        ['气力', 'energy', 0, 0, 0],
        ['好感度', 'favor', 123456, 800, 100],
        ['信赖度', 'trust', -7, 150, 0],
        ['好感度', 'favor', 42, undefined, 0],
    ]) {
        const row = new Element();
        appendBar(row, label, value, limit, kind);
        const [meter] = row.children;
        const [name, text, track] = meter.children;
        assert.equal(name.textContent, label);
        assert.equal(meter.dataset.stat, kind);
        assert.equal(text.textContent, limit == null ? String(value) : `${value} / ${limit}`);
        assert.equal(track.children[0].style.width, percent + '%');
        assert.equal(meter['aria-valuenow'], String(percent));
        assert.equal(meter['aria-valuetext'], text.textContent);
    }
});

test('好感度与信赖度各用自己的十档评级，负数、临界点和满级均保留', () => {
    const labels = ['G', 'F', 'E', 'D', 'C', 'B', 'A', 'S', 'SS', 'Ex'];
    for (const [kind, limits] of [
        ['favor', [100, 500, 1000, 1500, 3000, 5000, 10000, 30000, 50000]],
        ['trust', [10, 50, 100, 150, 500, 1000, 3000, 10000, 20000]],
    ]) {
        assert.equal(relationshipGrade(kind, -32).grade, 'G');
        assert.equal(relationshipGrade(kind, 0).grade, 'G');
        for (const [index, value] of limits.entries()) {
            assert.deepEqual(relationshipGrade(kind, value - 1), {
                grade: labels[index], nextGrade: labels[index + 1], nextValue: value,
            });
            assert.equal(relationshipGrade(kind, value).grade, labels[index + 1]);
        }
        assert.deepEqual(relationshipGrade(kind, 999999), { grade: 'Ex' });
    }
});

test('舰娘体力气力在素质上方，好感信赖在下方，评级提示与关系参考分开', t => {
    useDocument(t);
    const panel = new Element();
    document.getElementById = id => id === 'fullscreen_charinfo' ? panel : new Element();
    showCharacterInfo({
        name: 'Z23', id: 'Z23', favor: 1499, trust: 20000, combat_level: 101,
        base: { stamina: 1250, max_stamina: 1650, energy: 1600, max_energy: 1750 },
        talent_details: [{ id: 'courage', name: '坚强', group: 'mind' }],
        relationship_reference: { name: '朋友', favor: 800, trust: 150, intimacy_abl: 4 },
    });
    const section = panel.querySelectorAll('.charinfo-talents')[0];
    const [resources, traits, relations, detail] = section.children.slice(-4);
    assert.deepEqual(resources.children.map(m => m.dataset.stat), ['stamina', 'energy']);
    assert.equal(traits.dataset.group, 'mind');
    assert.deepEqual(relations.children.map(m => m.dataset.stat), ['favor', 'trust']);
    const [favor, trust] = relations.children;
    assert.equal(favor.children[1].textContent, '1499 / 800');
    assert.equal(trust.children[1].textContent, '20000 / 150');
    const [grade] = favor.children[0].children;
    assert.equal(grade.dataset.grade, 'D');
    grade.onpointerenter({ pointerType: 'mouse' });
    assert.match(detail.textContent, /好感度评级.*1500 升至 C.*还差 1.*朋友.*亲密 4 级/);
    grade.onpointerleave();
    assert.equal(detail.hidden, true);
    const [max] = trust.children[0].children;
    max.onclick();
    assert.match(detail.textContent, /Ex.*信赖度评级.*最高评级/);
    assert.equal(escape(), true);
    assert.equal(detail.hidden, true);
    const tabs = panel.children[0].children;
    assert.deepEqual(tabs.filter(tab => tab.disabled).map(tab => tab.textContent), ['身体情报', '堕落状态']);
});

test('总览的技能入口仅展示战斗和生活示例，能力与经验保留练习进度，退出后回到总览', async t => {
    useDocument(t);
    const panel = new Element();
    Object.defineProperty(panel, 'innerHTML', { set() { this.replaceChildren(); } });
    document.getElementById = id => id === 'fullscreen_charinfo' ? panel : new Element();
    document.createElement = () => Object.assign(new Element(), { isConnected: true });
    window.pywebview = { api: { call: async (manager, method, id) => {
        assert.deepEqual([manager, method, id], ['world', 'get_character_summary', 'javelin']);
        return { skills: [{ name: '钓鱼', level: 2, exp: 18, next: 20, max_level: 6, minutes: 6, per_exp: 10 }],
            combat_skills: [
                { name: '编队协同', kind: '被动', status: '设计示例', description: '同阵营编队加成' },
                { name: '集中火力', kind: '主动', status: '设计示例', description: '短时提升伤害' },
            ],
            life_skills: [
                { name: '八面玲珑', kind: '', status: '待开放', description: '好感增长加快' },
                { name: '天资聪慧', kind: '', status: '待开放', description: '获得更多经验' },
            ],
            equipment: ['76mm火炮T3'], slot_count: 5, clothes: ['纯白短袖'], skin: '原始皮肤' };
    } } };
    const npc = { id: 'javelin', name: '标枪', abl: { fishing_abl: 2 }, exp: { fishing_exp: 18 } };
    showCharacterInfo(npc);
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(panel.children[0].children[0].textContent, '总览');
    assert.equal(panel.children[0].children[0]['aria-pressed'], 'true');
    assert.equal(panel.querySelectorAll('.charinfo-stats-grid').length, 0);
    const links = panel.querySelectorAll('.sheet-link');
    assert.equal(links.length, 6);
    assert.match(links.map(el => el.textContent).join(''), /已装 1 \/ 5.*76mm火炮T3.*纯白短袖.*原始皮肤/);
    const skills = links.find(el => el.textContent.startsWith('技能'));
    assert.match(skills.textContent, /战斗技能.*通用示例.*生活技能.*待开放/);
    assert.doesNotMatch(skills.textContent, /钓鱼|已习得|已掌握/);
    skills.onclick();
    await new Promise(resolve => setImmediate(resolve));
    const groups = panel.querySelectorAll('.skill-group');
    assert.equal(groups.length, 2);
    assert.match(groups[0].textContent, /战斗技能.*设计示例.*未分配给本舰.*暂不参与战斗结算.*编队协同被动.*集中火力主动/);
    assert.match(groups[1].textContent, /生活技能.*待开放.*暂不生效.*八面玲珑.*好感增长加快.*天资聪慧.*获得更多经验/);
    assert.doesNotMatch(panel.querySelector('.charinfo-content').textContent, /钓鱼|升级还需|练习进度|76mm火炮T3/);
    panel.children[0].children.find(tab => tab.textContent === '能力&经验').onclick();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(panel.querySelectorAll('.skill-group').length, 0);
    assert.match(panel.querySelector('.practice-row').textContent, /钓鱼.*升级还需 2 经验.*6 \/ 10 分钟/);
    hideCharacterInfo();
    showCharacterInfo(npc);
    assert.equal(panel.children[0].children[0]['aria-pressed'], 'true');
    hideCharacterInfo();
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
