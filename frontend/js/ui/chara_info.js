// 全屏角色信息面板：分类 tab + 内容渲染
import { imagesEnabled, setGameImage } from './game_media.js';
// 数据来源：showCharacterInfo(npc) 传入的 nearby_npcs 单项（含 id/name/avatar/portrait/favor/trust/talent...）
// 皮肤页数据：通过 api.call('skin_manager', 'get_owned_skins', npc.id) 异步拉取

import { appendTalents, dismissTalentDetail } from './talent_badges.js';
import { call } from '../api.js';
import { showToast } from './daily_shop.js';
import { renderShipGearTab } from './ship_gear.js';
import { renderWardrobeTab } from './wardrobe.js';
import { renderOverviewLinks, renderPractice, renderSkills } from './character_summary.js';
import { node } from './port_controls.js';

const TABS = [
    { key: 'overview', name: '总览', enabled: true },
    { key: 'ability', name: '能力&经验', enabled: true },
    { key: 'skills', name: '技能', enabled: true },
    { key: 'gear', name: '战斗与舰装', enabled: true },
    { key: 'wardrobe', name: '日常着装', enabled: true },
    { key: 'costume', name: '外观皮肤', enabled: true },
    { key: 'body', name: '身体情报', enabled: false },
    { key: 'personal', name: '好友与活动', enabled: true },
    { key: 'fallen', name: '堕落状态', enabled: false },
];

let activeTab = 'overview';
let currentId = null;
let ownedSkins = [];       // 当前舰娘已拥有皮肤列表
let selectedSkinId = null; // 皮肤页当前选中（换装目标）
let onChanged = null;      // 换装等变更后的刷新回调（由 main.js 注入）
let ablDefsCache = {};     // 能力名称映射（含 group）
let expDefsCache = {};     // 经验名称映射（含 group）

export function showCharacterInfo(npc, changedCb, ablDefs, expDefs) {
    dismissTalentDetail();
    if (currentId !== npc.id) {
        currentId = npc.id;
        activeTab = 'overview';
        selectedSkinId = null;
    }
    ownedSkins = [];
    onChanged = changedCb || null;
    ablDefsCache = ablDefs || ablDefsCache;
    expDefsCache = expDefs || expDefsCache;
    const el = document.getElementById('fullscreen_charinfo');
    el.innerHTML = '';

    // ---- 顶部 tab 栏 ----
    const tabBar = document.createElement('div');
    tabBar.className = 'charinfo-tabbar';
    tabBar.setAttribute('aria-label', '角色资料分类');
    function openTab(key) {
        activeTab = key;
        selectedSkinId = null;
        showCharacterInfo(npc, onChanged);
        el.querySelector('.charinfo-tab.active')?.focus({ preventScroll: true });
    }
    for (const tab of TABS) {
        const t = document.createElement('button');
        t.type = 'button';
        t.disabled = !tab.enabled;
        t.setAttribute('aria-pressed', String(tab.key === activeTab));
        t.className = 'charinfo-tab' + (tab.key === activeTab ? ' active' : '') + (tab.enabled ? '' : ' disabled');
        t.textContent = tab.name;
        if (tab.enabled) t.onclick = () => openTab(tab.key);
        tabBar.appendChild(t);
    }
    el.appendChild(tabBar);

    // ---- 内容区 ----
    const content = document.createElement('div');
    content.className = 'charinfo-content';
    el.appendChild(content);
    if (['ability', 'skills', 'costume'].includes(activeTab)) {
        content.append(node('strong', 'charinfo-name', npc.name));
    }
    if (activeTab === 'overview') {
        renderProfile(content, npc);
        renderOverviewLinks(content, npc, openTab);
    } else if (activeTab === 'ability') {
        appendStatsSection(content, '能力', npc.abl, ablDefsCache, true);
        appendStatsSection(content, '经验', npc.exp, expDefsCache, false);
        renderPractice(content, npc);
    } else if (activeTab === 'skills') {
        renderSkills(content, npc);
    } else if (activeTab === 'gear') {
        renderShipGearTab(content, npc, onChanged);
    } else if (activeTab === 'wardrobe') {
        renderWardrobeTab(content, npc);
    } else if (activeTab === 'costume') {
        renderCostumeTab(content, npc);
    } else if (activeTab === 'personal') {
        renderSocialTab(content, npc);
    } else {
        const hint = document.createElement('div');
        hint.className = 'charinfo-hint';
        hint.textContent = '该页面尚未开放';
        content.appendChild(hint);
    }
    // ---- 底部操作栏（分界线 + 返回 / 更换）----
    renderCharinfoBottomBar(el, npc);

    document.getElementById('game_screen').style.display = 'none';
    el.style.display = 'block';
    el.scrollTop = 0;
}

export function renderSocialTab(content, npc) {
    const social = npc.social || {};
    const row = (text, style = 'charinfo-info-row') => {
        const el = document.createElement('div');
        el.className = style;
        el.textContent = text;
        content.appendChild(el);
    };
    row(npc.name + (social.traits?.length ? '　' + social.traits.join(' · ') : ''));
    if (npc.activity_desc) row(npc.activity_desc);
    if (social.privacy) row(social.privacy, 'charinfo-hint');
    if (npc.participation) row(npc.participation, 'charinfo-hint');
    row('已知好友', 'charinfo-section-title');
    if (!social.friends?.length) row('还没有已知的交往记录。', 'charinfo-hint');
    for (const friend of social.friends || []) {
        row(friend.name + '　' + (friend.sisters ? '姐妹 · ' : '') + friend.level + '　共同活动 ' + friend.minutes + ' 分钟');
    }
    row('累计活动时间', 'charinfo-section-title');
    if (!social.activities?.length) row('当前存档还没有活动记录。', 'charinfo-hint');
    for (const activity of social.activities || []) row(activity.name + '　' + activity.minutes + ' 分钟');
}

// ---------- 总览 ----------

function renderProfile(content, npc) {
    const base = npc.base || {};

    const profile = document.createElement('div');
    profile.className = 'charinfo-profile';
    const summary = document.createElement('div');
    summary.className = 'charinfo-summary';

    const barRow = document.createElement('div');
    barRow.className = 'charinfo-bar-row';
    barRow.setAttribute('role', 'group');
    barRow.setAttribute('aria-label', '体力和气力');
    appendBar(barRow, '体力', base.stamina, base.max_stamina, 'stamina');
    appendBar(barRow, '气力', base.energy, base.max_energy, 'energy');
    appendTalents(summary, npc, { ship: true, barRow, relationshipBars });

    const portraitButton = document.createElement('button');
    portraitButton.type = 'button';
    portraitButton.className = 'charinfo-portrait-button';
    portraitButton.setAttribute('aria-label', '查看' + npc.name + '的立绘');
    const avatar = document.createElement('img');
    avatar.className = 'charinfo-avatar';
    setGameImage(avatar, npc.avatar || `assets/avatars/${npc.name}/${npc.id}_default.webp`);
    avatar.alt = npc.name;
    portraitButton.onclick = function (e) {
        e.stopPropagation();
        if (!imagesEnabled()) return;
        const portraitEl = document.getElementById('fullscreen_portrait');
        portraitEl.innerHTML = `<img src="${npc.portrait || `assets/portraits/${npc.name}/${npc.id}_default.webp`}" alt="${npc.name}">`;
        portraitEl.style.display = 'flex';
    };
    portraitButton.append(avatar, '查看立绘');
    profile.append(portraitButton, summary);
    content.appendChild(profile);
}

// 通用属性块：大标题 + 按 group 分组渲染（组间空行分隔，不显示组名）
// showRank=true 时数值带等级字母+变色（能力）；false 时纯数字（经验）
export function appendStatsSection(content, title, data, defs, showRank) {
    // 大标题（能力 / 经验）
    const divider = document.createElement('div');
    divider.className = 'charinfo-section-divider';
    const titleEl = document.createElement('span');
    titleEl.className = 'charinfo-section-title';
    titleEl.textContent = title;
    const line = document.createElement('span');
    line.className = 'charinfo-divider-line';
    divider.appendChild(titleEl);
    divider.appendChild(line);
    content.appendChild(divider);

    // 空数据兜底
    if (!data || Object.keys(data).length === 0) {
        const empty = document.createElement('div');
        empty.className = 'charinfo-hint';
        empty.textContent = '暂无数据';
        content.appendChild(empty);
        return;
    }

    // 辅助：渲染一格
    function makeItem(key) {
        const def = defs && defs[key];
        const name = (def && def.name) || key;
        const value = data[key] ?? 0;
        const item = document.createElement('span');
        item.className = 'charinfo-stats-item';
        item.title = `${name} ${value}`;
        const nameSpan = document.createElement('span');
        nameSpan.className = 'charinfo-stats-name';
        nameSpan.textContent = name;
        const valueSpan = document.createElement('span');
        valueSpan.className = 'charinfo-stats-value';
        if (showRank) {
            valueSpan.style.color = rankColor(value);
            valueSpan.textContent = `${rankLetter(value)} ${value}`;
        } else {
            valueSpan.textContent = value;
        }
        item.appendChild(nameSpan);
        item.appendChild(valueSpan);
        return item;
    }

    // 按 group 分组（无 group 的归入 0）
    const grouped = {};
    for (const key of Object.keys(data)) {
        const g = (defs && defs[key] && defs[key].group) || 0;
        if (!grouped[g]) grouped[g] = [];
        grouped[g].push(key);
    }

    // 按 group 数字排序渲染，每组一个网格，组间用 margin 分隔（不显示组名）
    const sortedGroups = Object.keys(grouped).sort((a, b) => Number(a) - Number(b));
    for (const g of sortedGroups) {
        const grid = document.createElement('div');
        grid.className = 'charinfo-stats-grid';
        for (const key of grouped[g]) {
            grid.appendChild(makeItem(key));
        }
        content.appendChild(grid);
    }
}

// 数值 -> 等级字母：0 F, 1 E, 2 D, 3 C, 4 B, 5 A, 6 S, 7+ SS
function rankLetter(value) {
    const ranks = ['F', 'E', 'D', 'C', 'B', 'A', 'S', 'SS'];
    const v = Math.max(0, Math.floor(value));
    return ranks[Math.min(v, ranks.length - 1)];
}

// 数值 -> 颜色：0 灰, 1 白, 2 绿, 3 蓝, 4 紫, 5 金, 6 橙, 7+ 红
function rankColor(value) {
    const colors = ['#888', '#fff', '#4f4', '#4af', '#c4f', '#fc0', '#f80', '#f33'];
    const v = Math.max(0, Math.floor(value));
    return colors[Math.min(v, colors.length - 1)];
}

// ---------- 外观皮肤页 ----------

async function renderCostumeTab(content, npc) {
    const hint = document.createElement('div');
    hint.className = 'charinfo-hint';
    hint.textContent = '正在读取皮肤……';
    content.appendChild(hint);

    let skins = [];
    try {
        skins = await call('skin_manager', 'get_owned_skins', npc.id) || [];
    } catch (e) {
        hint.textContent = '皮肤数据加载失败';
        return;
    }
    if (!content.isConnected) return;
    ownedSkins = skins;
    hint.remove();
    content.append(node('p', 'sheet-note', '更换外观会更新头像和立绘。衣物请在「日常着装」中穿戴。'));

    if (skins.length === 0) {
        const empty = document.createElement('div');
        empty.className = 'charinfo-hint';
        empty.textContent = '暂无已拥有的皮肤';
        content.appendChild(empty);
        return;
    }

    const grid = document.createElement('div');
    grid.className = 'charinfo-skin-grid';
    for (const skin of skins) {
        grid.appendChild(makeOwnedSkinCard(skin, npc));
    }
    content.appendChild(grid);
}

// 已拥有皮肤卡片：头像 + 名字 + 穿戴中标注；选中黄框只包围头像
function makeOwnedSkinCard(skin, npc) {
    const card = document.createElement('div');
    card.className = 'skin-card' + (skin.skin_id === selectedSkinId ? ' selected' : '');

    const avatarWrap = document.createElement('div');
    avatarWrap.className = 'skin-card-avatar';

    const img = document.createElement('img');
    img.className = 'skin-card-img';
    setGameImage(img, skin.avatar || '');
    img.alt = `${skin.chara_name}-${skin.skin_name}`;
    img.onerror = function () {
        img.remove();
        const ph = document.createElement('div');
        ph.className = 'skin-card-placeholder';
        ph.textContent = skin.skin_name;
        avatarWrap.prepend(ph);
    };
    avatarWrap.appendChild(img);
    card.appendChild(avatarWrap);

    const label = document.createElement('div');
    label.className = 'skin-card-label';
    label.textContent = skin.skin_name;
    if (skin.is_wearing) {
        label.textContent += '（穿戴中）';
        label.style.color = '#fc0';
    }
    card.appendChild(label);

    card.onclick = function () {
        if (selectedSkinId === skin.skin_id) {
            // 已选中 -> 弹全屏立绘
            showOwnedSkinPortrait(skin);
        } else {
            // 未选中 -> 选中该皮肤
            selectedSkinId = skin.skin_id;
            document.querySelectorAll('#fullscreen_charinfo .skin-card').forEach(c => c.classList.remove('selected'));
            card.classList.add('selected');
            renderCharinfoBottomBar(document.getElementById('fullscreen_charinfo'), npc);
        }
    };
    return card;
}

// 已拥有皮肤全屏立绘（点击任意处关闭回皮肤页）
function showOwnedSkinPortrait(skin) {
    if (!imagesEnabled()) return;
    const portrait = document.getElementById('skin_shop_portrait');
    portrait.innerHTML = '';

    const img = document.createElement('img');
    img.src = skin.portrait || '';
    img.alt = `${skin.chara_name}-${skin.skin_name}`;
    img.onerror = function () {
        img.remove();
        const ph = document.createElement('div');
        ph.className = 'skin-portrait-placeholder';
        ph.textContent = `${skin.chara_name}-${skin.skin_name}（暂无立绘）`;
        portrait.appendChild(ph);
    };
    portrait.appendChild(img);

    portrait.style.display = 'flex';
}

// ---------- 底部操作栏 ----------

// 所有分类页底部统一：分界线 + 操作项（指令样式）
// 皮肤页：更换（选中后可用）+ 返回；其他页：返回
function renderCharinfoBottomBar(el, npc) {
    const oldBar = el.querySelector('.charinfo-bottom');
    if (oldBar) oldBar.remove();

    const bar = document.createElement('div');
    bar.className = 'charinfo-bottom';

    const divider = document.createElement('div');
    divider.className = 'charinfo-bottom-divider';
    bar.appendChild(divider);

    const actions = document.createElement('div');
    actions.className = 'charinfo-bottom-actions';

    if (activeTab === 'costume') {
        const selected = ownedSkins.find(s => s.skin_id === selectedSkinId);
        const changeBtn = document.createElement('span');
        changeBtn.className = 'charinfo-bottom-action' + (selected ? '' : ' disabled');
        changeBtn.textContent = '更换';
        if (selected) {
            changeBtn.onclick = async function () {
                const result = await call('skin_manager', 'equip_skin', npc.id, selected.skin_id);
                if (result && result[0]) {
                    // 换装成功：通过 onChanged 回调通知 main.js 重新拉数据
                    // （更新 currentNearby 中的 avatar/portrait，重开面板显示「穿戴中」）
                    if (onChanged) {
                        onChanged(npc.id);
                    } else {
                        // 兜底：无回调时直接留在皮肤页刷新
                        activeTab = 'costume';
                        selectedSkinId = null;
                        showCharacterInfo(npc);
                    }
                } else {
                    showToast((result && result[1]) || '更换失败');
                }
            };
        }
        actions.appendChild(changeBtn);
    }

    const backBtn = document.createElement('button');
    backBtn.type = 'button';
    backBtn.className = 'charinfo-bottom-action';
    backBtn.textContent = '返回';
    backBtn.onclick = function () {
        hideCharacterInfo();
    };
    actions.appendChild(backBtn);

    bar.appendChild(actions);
    el.appendChild(bar);
}

// ---------- 通用 ----------

// 参考 eraTW 的 COMMON.ERB 中 MAX_50000 与 MAX_20000 两张评级表。
// 字母只表达单项数值的档位，进度条仍以本作关系阶段为参考。
const GRADES = ['G', 'F', 'E', 'D', 'C', 'B', 'A', 'S', 'SS', 'Ex'];
const GRADE_LIMITS = {
    favor: [100, 500, 1000, 1500, 3000, 5000, 10000, 30000, 50000],
    trust: [10, 50, 100, 150, 500, 1000, 3000, 10000, 20000],
};

export function relationshipGrade(kind, value) {
    const limits = GRADE_LIMITS[kind];
    const next = limits.findIndex(limit => (value ?? 0) < limit);
    if (next < 0) return { grade: GRADES.at(-1) };
    return { grade: GRADES[next], nextGrade: GRADES[next + 1], nextValue: limits[next] };
}

function relationshipBars(npc, makeButton) {
    const row = document.createElement('div');
    row.className = 'charinfo-bar-row charinfo-relationships';
    row.setAttribute('role', 'group');
    row.setAttribute('aria-label', '好感度和信赖度');
    const ref = npc.relationship_reference;
    for (const [kind, label] of [['favor', '好感度'], ['trust', '信赖度']]) {
        const value = npc[kind] ?? 0;
        const { grade, nextGrade, nextValue } = relationshipGrade(kind, value);
        const progress = nextGrade
            ? `达到 ${nextValue} 升至 ${nextGrade}，还差 ${nextValue - value}。`
            : '已达最高评级，数值仍可增长。';
        const reference = ref
            ? `进度条以「${ref.name}」为参考，需好感度 ${ref.favor}、信赖度 ${ref.trust}、亲密 ${ref.intimacy_abl} 级。`
            : '';
        const badge = makeButton({ name: grade, category: label + '评级', description: progress + reference });
        badge.dataset.grade = grade;
        appendBar(row, label, value, ref?.[kind], kind, reference, badge);
    }
    return row;
}

// 仅限制色条宽度。关系值可以为负或高于参考门槛，数字保留原值。
export function appendBar(row, label, value, max, kind, hint = '', badge = null) {
    const meter = document.createElement('div');
    meter.className = 'charinfo-meter';
    meter.dataset.stat = kind;
    if (hint && !badge) meter.title = hint;

    const lab = document.createElement('span');
    lab.className = 'charinfo-bar-label';
    lab.textContent = label;
    if (badge) lab.appendChild(badge);
    const txt = document.createElement('span');
    txt.className = 'charinfo-bar-text';
    txt.textContent = String(value ?? 0);
    if (max != null) {
        const reference = document.createElement('span');
        reference.className = 'charinfo-bar-limit';
        reference.textContent = ' / ' + max;
        txt.appendChild(reference);
    }

    const track = document.createElement('span');
    track.className = 'charinfo-bar-track';
    const fill = document.createElement('span');
    fill.className = 'charinfo-bar-fill';
    const ratio = max > 0 ? (value ?? 0) / max : 0;
    const percent = Math.max(0, Math.min(100, ratio * 100));
    fill.style.width = percent + '%';
    track.appendChild(fill);
    // 有交互的评级按钮不能嵌在辅助技术视作纯数值的 meter 里。
    const gauge = badge ? track : meter;
    gauge.setAttribute('role', 'meter');
    gauge.setAttribute('aria-label', label);
    gauge.setAttribute('aria-valuemin', '0');
    gauge.setAttribute('aria-valuemax', '100');
    gauge.setAttribute('aria-valuenow', String(percent));
    gauge.setAttribute('aria-valuetext', txt.textContent + (hint ? '，' + hint : ''));
    meter.append(lab, txt, track);
    row.appendChild(meter);
}

export function hideCharacterInfo() {
    dismissTalentDetail();
    currentId = null;
    activeTab = 'overview';
    const el = document.getElementById('fullscreen_charinfo');
    el.style.display = 'none';
    el.innerHTML = '';
    ownedSkins = [];
    selectedSkinId = null;
    document.getElementById('game_screen').style.display = 'block';
}
