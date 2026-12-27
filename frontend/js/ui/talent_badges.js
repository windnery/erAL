const PROFILE = new Map([
    ['alignment', '阵营'], ['ship_type', '舰种'], ['armor_type', '装甲'], ['rarity', '稀有度'],
]);
export const ARMOR = { light: '轻甲', medium: '中甲', heavy: '重甲' };
const RARITIES = new Map([
    ['N', '普通'], ['R', '稀有'], ['SR', '精锐'], ['SSR', '超稀有'],
    ['UR', '海上传奇'], ['PR', '最高方案'], ['DR', '决战方案'],
]);
const GROUPS = new Map([
    ['combat', '战斗素质'], ['mind', '性格素质'], ['body', '身体素质'],
    ['history', '关系经历'], ['other', '其他素质'],
]);

function element(tag, className, text) {
    const node = document.createElement(tag);
    node.className = className;
    if (text) node.textContent = text;
    return node;
}

// 随游戏状态更新，现实时间流逝不消耗剩余时长。
function remainingTime(minutes) {
    const days = Math.floor(minutes / 1440);
    const hours = Math.floor(minutes % 1440 / 60);
    const mins = minutes % 60;
    return {
        short: days ? days + 'd' : hours ? hours + 'h' : mins + 'm',
        full: (days ? days + '天' : '') + (hours ? hours + '小时' : '') + (mins ? mins + '分钟' : ''),
    };
}

function makeHeading(character, sexButton) {
    const heading = element('div', 'charinfo-identity');
    if (sexButton) heading.appendChild(sexButton);
    heading.appendChild(element('strong', 'charinfo-name', character.name));
    if (character.mood_label) {
        const mood = element('span', 'charinfo-mood', character.mood_label);
        const colors = { '幸福': '#ffd400', '好心情': '#66ccff', '愤怒': '#ff0000' };
        mood.style.color = character.mood_color || colors[character.mood_label] || '#66ccff';
        heading.appendChild(mood);
    }
    return heading;
}

// 同时只会打开一份资料。面板重绘前也要释放挂在页面上的临时事件。
let closeActive = null;
export function dismissTalentDetail() {
    closeActive?.();
}

// 浮窗使用视口坐标，不受资料页内滚动位置或窄屏网格的影响。
function positionDetail(button, detail, section) {
    const edge = 10;
    const gap = 10;
    const view = window.visualViewport;
    const width = view?.width ?? window.innerWidth;
    const height = view?.height ?? window.innerHeight;
    const left = view?.offsetLeft ?? 0;
    const top = view?.offsetTop ?? 0;
    const bottom = top + height - edge;
    const rect = button.getBoundingClientRect();
    detail.style.maxWidth = (width - 2 * edge) + 'px';
    detail.style.maxHeight = (height - 2 * edge) + 'px';
    const box = detail.getBoundingClientRect();

    // 标签右侧足够宽时让整组保持可点，标题与当前标签对齐。
    const peers = section.querySelectorAll('.charinfo-talent-item, .charinfo-name, .charinfo-fact-empty, .charinfo-mood');
    const boxes = Array.from(peers, node => node.getBoundingClientRect());
    const right = Math.max(rect.right, ...boxes.map(r => r.right)) + gap;
    if (right + box.width <= left + width - edge) {
        detail.dataset.side = 'right';
        detail.style.left = right + 'px';
        detail.style.top = Math.max(top + edge, Math.min(rect.top - 6, bottom - box.height)) + 'px';
        return;
    }

    // 窄屏优先放到最近的空隙。实在放不下时避开当前按钮，长文在窗内滚动。
    const center = rect.left + rect.width / 2;
    const x = Math.max(left + edge, Math.min(center - box.width / 2, left + width - edge - box.width));
    const rows = boxes.filter(r => r.right > x && r.left < x + box.width);
    const slots = rows.flatMap(r => [r.top - gap - box.height, r.bottom + gap])
        .filter(y => y >= top + edge && y + box.height <= bottom)
        .filter(y => rows.every(r => y + box.height <= r.top - 4 || y >= r.bottom + 4));
    const distance = y => Math.min(Math.abs(y + box.height + gap - rect.top), Math.abs(y - gap - rect.bottom));
    const [free] = slots.sort((a, b) => distance(a) - distance(b));
    const above = rect.top - top - gap - edge;
    const below = bottom - rect.bottom - gap;
    const up = free == null ? above >= below : free < rect.top;
    const room = Math.max(0, up ? above : below);
    const near = up ? rect.top - gap - Math.min(box.height, room) : rect.bottom + gap;
    detail.style.maxHeight = room + 'px';
    detail.style.left = x + 'px';
    detail.style.top = (free ?? near) + 'px';
    detail.dataset.side = free != null && Math.abs(free - near) > 1 ? 'apart' : up ? 'above' : 'below';
    detail.style.setProperty('--tip-x', Math.max(14, Math.min(box.width - 14, center - x)) + 'px');
}

// 姓名前的性别、基础资料和各组素质共用一处说明，换页时固定状态一并销毁。
export function appendTalents(content, character, { ship = false, barRow, relationshipBars } = {}) {
    const section = element('section', 'charinfo-talents');
    section.setAttribute('aria-label', '角色资料与素质');
    content.appendChild(section);
    const detail = element('div', 'charinfo-talent-detail');
    const copy = element('div', 'charinfo-talent-copy');
    copy.id = ship ? 'ship-talent-description' : 'player-talent-description';
    copy.setAttribute('role', 'tooltip');
    const close = element('button', 'charinfo-talent-close', '×');
    close.type = 'button';
    close.setAttribute('aria-label', '关闭素质简介');
    detail.append(copy, close);
    detail.hidden = true;

    let anchor = null;
    let pinned = false;
    let listeners;
    function hide() {
        listeners?.abort();
        closeActive = null;
        anchor?.setAttribute('aria-pressed', 'false');
        anchor?.removeAttribute('aria-describedby');
        anchor = null;
        pinned = false;
        detail.hidden = true;
        copy.replaceChildren();
    }
    close.onclick = hide;

    function show(button, talent, pin = false) {
        dismissTalentDetail();
        anchor = button;
        pinned = pin;
        closeActive = hide;
        const name = element('strong', 'talent-title', talent.name);
        const category = element('span', 'talent-category');
        if (talent.category && talent.category !== talent.name) {
            category.textContent = ' · ' + talent.category;
        }
        copy.append(name, category);
        if (Number.isFinite(talent.remaining_minutes)) {
            const source = talent.source ? ' · 来源 ' + talent.source : '';
            copy.appendChild(element('div', 'talent-duration', '剩余' + remainingTime(talent.remaining_minutes).full + source));
        }
        copy.appendChild(element('div', 'talent-description', talent.description || '暂无简介。'));
        copy.scrollTop = 0;
        close.hidden = !pin;
        detail.hidden = false;
        detail.dataset.pinned = String(pin);
        button.setAttribute('aria-pressed', String(pin));
        button.setAttribute('aria-describedby', copy.id);
        positionDetail(button, detail, section);

        // 仅在浮窗打开期间监听。滚动简介正文时不收起，滚动资料页或旋转屏幕时收起。
        listeners = new AbortController();
        const options = { capture: true, signal: listeners.signal };
        const outside = event => {
            if (!detail.contains(event.target) && !button.contains(event.target)) hide();
        };
        document.addEventListener('pointerdown', outside, options);
        document.addEventListener('focusin', outside, options);
        document.addEventListener('keydown', event => {
            if (event.key !== 'Escape' || event.isComposing) return;
            event.preventDefault();
            event.stopPropagation();
            hide();
        }, options);
        document.addEventListener('scroll', event => {
            if (!detail.contains(event.target)) hide();
        }, options);
        window.addEventListener('resize', hide, options);
        window.visualViewport?.addEventListener('resize', hide, options);
    }

    function makeButton(talent, label) {
        const button = element('button', 'charinfo-talent-item');
        button.type = 'button';
        if (talent.id) button.dataset.talent = talent.id;
        if (talent.id === 'rarity') button.dataset.rarity = talent.name;
        if (label) button.appendChild(element('span', 'charinfo-fact-key', label));
        button.appendChild(element('span', 'charinfo-talent-name', talent.name));
        button.setAttribute('aria-pressed', 'false');
        const title = [talent.name];
        if (talent.category && talent.category !== talent.name) title.push(talent.category);
        const minutes = talent.remaining_minutes;
        if (Number.isFinite(minutes)) {
            const time = remainingTime(minutes);
            button.className += ' is-temporary';
            button.appendChild(element('span', 'charinfo-talent-time', time.short));
            title.push('剩余' + time.full);
            const duration = talent.duration_minutes;
            if (Number.isFinite(duration) && duration > 0) {
                button.style.setProperty('--remaining', Math.min(1, minutes / duration));
            }
        }
        button.setAttribute('aria-label', title.join('，'));

        button.onpointerenter = event => {
            if (!pinned && event.pointerType !== 'touch') show(button, talent);
        };
        button.onpointerleave = () => {
            if (anchor === button && !pinned && !button.matches(':focus-visible')) hide();
        };
        button.onfocus = () => { if (anchor !== button) show(button, talent); };
        button.onblur = () => { if (anchor === button && !pinned) hide(); };
        button.onclick = () => {
            if (pinned && anchor === button) hide();
            else show(button, talent, true);
        };
        return button;
    }

    // 按登记的标识分组。同名档位和旧接口的纯名称都不按文字猜类别。
    const entries = character.talent_details
        ?? (character.talent ?? character.talent_list ?? []).map(name => ({ name }));
    const facts = new Map();
    const groups = new Map();
    let sexButton;
    for (const entry of entries) {
        // 稀有度只取舰娘资料中的原生档位，忽略同名素质。
        if (!entry.name?.trim() || entry.id === 'rarity') continue;
        if (Number.isFinite(entry.remaining_minutes) && entry.remaining_minutes <= 0) continue;
        if (entry.id === 'sex') {
            sexButton = makeButton(entry);
            if (entry.name === '女性') sexButton.dataset.sex = 'female';
            if (entry.name === '男性') sexButton.dataset.sex = 'male';
        } else if (PROFILE.has(entry.id)) {
            facts.set(entry.id, entry);
        } else {
            const group = GROUPS.has(entry.group) ? entry.group : 'other';
            if (!groups.has(group)) groups.set(group, []);
            groups.get(group).push(entry);
        }
    }
    section.appendChild(makeHeading(character, sexButton));
    if (ship && Object.hasOwn(ARMOR, character.armor_type)) {
        const name = ARMOR[character.armor_type];
        facts.set('armor_type', {
            id: 'armor_type', name, category: '装甲',
            description: '本舰的基础装甲为' + name + '。同一舰种的装甲也可能不同。',
        });
    }
    const currentRarity = character.effective_rarity || character.rarity;
    const rarityName = RARITIES.get(currentRarity);
    const hull = facts.get('ship_type');
    if (hull && character.retrofitted && character.effective_ship_type && hull.name !== character.effective_ship_type) {
        facts.set('ship_type', {...hull, name: character.effective_ship_type,
            description: '原生舰种为' + hull.name + '，改造后为' + character.effective_ship_type + '。'});
    }
    if (ship && rarityName) {
        facts.set('rarity', {
            id: 'rarity', name: currentRarity, category: '稀有度',
            description: character.retrofitted
                ? '原生稀有度为' + RARITIES.get(character.rarity) + '，改造后为' + rarityName + '。'
                : '本舰的原生稀有度为' + rarityName + '，不含改造后的变化。',
        });
    }
    if (ship || facts.size) {
        const profile = element('div', 'charinfo-facts');
        if (ship && character.combat_level) {
            profile.appendChild(element('span', 'charinfo-fact-empty', 'Lv.' + character.combat_level));
        }
        for (const [id, label] of PROFILE) {
            const fact = facts.get(id);
            if (fact) profile.appendChild(makeButton(fact, label));
            else if (ship) profile.appendChild(element('span', 'charinfo-fact-empty', label + ' —'));
        }
        if (ship) profile.appendChild(element('span', 'charinfo-fact-empty', '职务 —'));
        section.appendChild(profile);
    }
    if (barRow) section.appendChild(barRow);

    for (const [key, label] of GROUPS) {
        const talents = groups.get(key);
        if (!talents) continue;
        const row = element('div', 'charinfo-talent-group');
        row.dataset.group = key;
        const list = element('div', 'charinfo-talent-list');
        for (const talent of talents) list.appendChild(makeButton(talent));
        row.append(element('span', 'charinfo-group-title', label), list);
        section.appendChild(row);
    }
    if (relationshipBars) section.appendChild(relationshipBars(character, makeButton));
    if (!groups.size && !facts.size && !sexButton) {
        section.appendChild(element('div', 'charinfo-hint', '暂无素质'));
        if (!relationshipBars) return;
    }
    section.appendChild(detail);
}
