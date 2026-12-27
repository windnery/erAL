// 角色面板与立绘区（头像排）渲染
// 数据来源：state.nearby_npcs（每只舰娘含 id / name / base / talent ...）
// 选中态由 main.js 维护并传入，本模块只负责渲染。

import { parseColoredMessage } from './colored_text.js';
import { imagesEnabled, setGameImage } from './game_media.js';

export function renderPortrait(npcs, selectedId, onSelect) {
    const el = document.getElementById('charaPortrait');
    // 选人后会重绘两次，保留横向滚动位置和键盘焦点。
    const focusedId = el.contains(document.activeElement) ? document.activeElement.dataset.npcId : null;
    const scrollLeft = el.scrollLeft;
    el.innerHTML = '';

    if (npcs.length === 0) {
        el.textContent = '附近没有舰娘';
        return;
    }

    let focusedAvatar;
    const sortedNpcs = [...npcs].sort((a, b) =>
        (b.favor ?? 0) - (a.favor ?? 0) || (b.trust ?? 0) - (a.trust ?? 0));
    for (let npc of sortedNpcs) {
        const selected = npc.id === selectedId;
        const avatar = document.createElement('button');
        avatar.type = 'button';
        avatar.className = 'npc-avatar' + (selected ? ' selected' : '');
        avatar.dataset.npcId = npc.id;
        avatar.title = selected && imagesEnabled() ? `查看${npc.name}的立绘` : `选择${npc.name}`;
        avatar.setAttribute('aria-pressed', String(selected));
        if (focusedId === npc.id) focusedAvatar = avatar;

        const img = document.createElement('img');
        // 优先用后端下发的当前穿戴皮肤头像路径；无则按约定拼接默认皮肤
        setGameImage(img, npc.avatar || `assets/avatars/${npc.name}/${npc.id}_default.webp`);
        img.alt = '';
        img.className = 'npc-avatar-img';
        avatar.appendChild(img);

        const label = document.createElement('span');
        label.className = 'npc-avatar-name';
        label.textContent = npc.name;
        avatar.appendChild(label);

        avatar.onclick = () => onSelect(npc.id);
        el.appendChild(avatar);
    }
    el.scrollLeft = scrollLeft;
    focusedAvatar?.focus({ preventScroll: true });
}

export function renderCharaPanel(npcs, selectedId, palamDefs, palamLvMap, cflagDefs) {
    const el = document.getElementById('charaPanel');
    el.innerHTML = '';

    const npc = npcs.find(n => n.id === selectedId);
    if (!npc) {
        if (!npcs.length) return;
        const hint = document.createElement('div');
        hint.className = 'chara-hint';
        hint.textContent = '选择头像查看状态，再次选择查看立绘';
        el.appendChild(hint);
        return;
    }

    const base = npc.base || {};

    // 仅展示后端已提供的性格倾向，完整素质在角色信息中查看。
    const name = document.createElement('div');
    name.className = 'chara-name';
    const flags = Object.entries(npc.cflag || {})
        .filter(([k, v]) => {
            if (v !== true) return false;
            const def = cflagDefs && cflagDefs[k];
            if (def && typeof def === 'object' && def.is_shown === false) {
                return false;
            }
            return true;
        })
        .map(([k]) => {
            if (k === 'following' && npc.follow_remaining != null) return `同行剩余${npc.follow_remaining}分钟`;
            const def = cflagDefs && cflagDefs[k];
            if (def && typeof def === 'object') {
                return def.name || k;
            }
            return def || k;
        });

    const title = document.createElement('strong');
    title.textContent = npc.name;
    if (npc.color) title.style.setProperty('--npc-color', npc.color);
    name.appendChild(title);
    const favor = document.createElement('span');
    favor.className = 'chara-favor';
    favor.textContent = `好感 ${npc.favor ?? 0}`;
    const trust = document.createElement('span');
    trust.className = 'chara-trust';
    trust.textContent = `信赖 ${npc.trust ?? 0}`;
    name.append(favor, trust);

    if (npc.mood_label) {
        const moodColors = {
            '幸福': '#ffd400',
            '好心情': '#66ccff',
            '愤怒': '#ff0000'
        };
        const moodSpan = document.createElement('span');
        moodSpan.style.color = npc.mood_color || moodColors[npc.mood_label] || '#66ccff';
        moodSpan.textContent = npc.mood_label;
        name.appendChild(moodSpan);
    }

    if (flags.length) {
        // 疲倦用红色展示，其余 cflag 保持默认色
        const flagColors = { '疲倦': '#ff4d4f' };
        for (const f of flags) {
            const flagSpan = document.createElement('span');
            if (flagColors[f]) {
                flagSpan.style.color = flagColors[f];
            }
            flagSpan.textContent = `[${f}]`;
            name.appendChild(flagSpan);
        }
    }
    if (npc.social?.traits?.length) {
        const traits = document.createElement('span');
        traits.className = 'chara-traits';
        traits.textContent = '活动倾向　' + npc.social.traits.join(' · ');
        name.appendChild(traits);
    }
    el.appendChild(name);

    // 体力条（绿）/ 气力条（蓝）同一行
    const barRow = document.createElement('div');
    barRow.className = 'chara-bar-row';
    appendBar(barRow, '体力', base.stamina, base.max_stamina, 'chara-bar-fill-sta');
    appendBar(barRow, '气力', base.energy, base.max_energy, 'chara-bar-fill-ene');
    el.appendChild(barRow);

    // 情绪每满 200 增加一颗心，理性每减少 200 少一颗星。
    appendRating(barRow, '情绪', Math.floor((base.emotion ?? 0) / 200), '❤', 'chara-hearts');
    appendRating(barRow, '理性', Math.ceil((base.rationality ?? 1000) / 200), '★', 'chara-stars');

    // 由可用宽度决定列数，避免窄屏在固定行尾留下空位。
    const grid = document.createElement('div');
    grid.className = 'palam-row';
    for (const [key, value] of Object.entries(npc.palam || {})) {
        const item = document.createElement('span');
        item.className = 'palam-item';
        const lv = npc.palam_lv?.[key] ?? 0;
        const displayName = document.createElement('span');
        displayName.textContent = palamDefs?.[key] || key;
        const level = document.createElement('span');
        level.className = 'palam-name-lv';
        level.textContent = `Lv${lv}`;

        const barTrack = document.createElement('span');
        barTrack.className = 'palam-bar-track';
        const barFill = document.createElement('span');
        barFill.className = 'palam-bar-fill';
        const lower = Number(palamLvMap?.[lv]) || 0;
        const upper = Number(palamLvMap?.[lv + 1]);
        const pct = upper > lower ? Math.max(0, Math.min(100, ((value - lower) / (upper - lower)) * 100)) : 100;
        barFill.style.width = pct + '%';
        barTrack.appendChild(barFill);

        const valSpan = document.createElement('span');
        valSpan.className = 'palam-val';
        valSpan.textContent = value;
        if (valSpan.textContent.length > 6) grid.classList.add('palam-wide');
        item.append(displayName, level, barTrack, valSpan);
        grid.appendChild(item);
    }
    if (grid.childElementCount) el.appendChild(grid);
}

function appendRating(row, label, count, symbol, fillClass) {
    const group = document.createElement('span');
    group.className = 'chara-rating';
    group.textContent = label;
    const icons = document.createElement('span');
    icons.className = fillClass;
    const filled = Math.max(0, Math.min(5, count));
    icons.textContent = symbol.repeat(filled);
    icons.dataset.empty = symbol.repeat(5 - filled);
    icons.setAttribute('role', 'img');
    icons.setAttribute('aria-label', `${filled} / 5`);
    group.appendChild(icons);
    row.appendChild(group);
}

function appendBar(row, label, value, max, fillClass) {
    const group = document.createElement('div');
    group.className = 'chara-meter';
    const lab = document.createElement('span');
    lab.className = 'chara-bar-label';
    lab.textContent = label;

    const track = document.createElement('div');
    track.className = 'bar-track';
    const fill = document.createElement('div');
    fill.className = 'bar-fill ' + fillClass;
    const pct = max ? Math.max(0, Math.min(100, (value / max) * 100)) : 0;
    fill.style.width = pct + '%';
    track.appendChild(fill);

    const txt = document.createElement('span');
    txt.className = 'chara-bar-text';
    txt.textContent = `${value ?? 0}/${max ?? 0}`;
    group.append(lab, track, txt);
    row.appendChild(group);
}

export function renderActivitiesStatus(npcs) {
    const el = document.getElementById('chara_activity_status');
    if (!el) return;
    el.innerHTML = '';
    const activeNpcs = (npcs || []).filter(n => n.activity_desc);
    if (activeNpcs.length === 0) {
        el.style.display = 'none';
        return;
    }
    el.style.display = 'flex';

    // 群聊场景下同组成员会收到完全相同的 activity_desc，用 Set 去重，仅展示一行群文案
    const seenDescs = new Set();

    for (const npc of activeNpcs) {
        // 已渲染过相同文案则跳过
        if (seenDescs.has(npc.activity_desc)) continue;
        seenDescs.add(npc.activity_desc);

        const item = document.createElement('div');
        item.className = 'chara-activity-desc';
        for (const node of parseColoredMessage(npc.activity_desc)) {
            const span = document.createElement('span');
            span.textContent = node.text;
            if (node.color) span.style.color = node.color;
            item.appendChild(span);
        }
        el.appendChild(item);
    }
}
