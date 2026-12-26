const PROFILE = new Map([
    ['alignment', '阵营'], ['ship_type', '舰种'], ['armor_type', '装甲'],
]);
const ARMOR = { light: '轻甲', medium: '中甲', heavy: '重甲' };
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

// 姓名前的性别、基础资料和各组素质共用一处说明，换页时固定状态一并销毁。
export function appendTalents(content, character, { ship = false, barRow } = {}) {
    const section = element('section', 'charinfo-talents');
    section.setAttribute('aria-label', '角色资料与素质');
    content.appendChild(section);
    const detail = element('div', 'charinfo-talent-detail');
    detail.setAttribute('role', 'status');
    detail.setAttribute('aria-atomic', 'true');

    let pinned = null;
    function describe(talent) {
        detail.replaceChildren();
        if (!talent) {
            detail.textContent = '移到标签上查看简介。点击固定，再点一次取消。';
            return;
        }
        const name = document.createElement('strong');
        name.textContent = talent.name;
        const category = document.createElement('span');
        category.className = 'talent-category';
        if (talent.category && talent.category !== talent.name) {
            category.textContent = ' · ' + talent.category;
        }
        const description = document.createElement('span');
        description.className = 'talent-description';
        description.textContent = talent.description || '暂无简介。';
        if (Number.isFinite(talent.remaining_minutes)) {
            category.textContent += ' · 剩余' + remainingTime(talent.remaining_minutes).full;
            if (talent.source) category.textContent += ' · 来源 ' + talent.source;
        }
        detail.append(name, category, description);
    }
    function unpin() {
        pinned?.setAttribute('aria-pressed', 'false');
        pinned = null;
        describe(null);
    }

    function makeButton(talent, label) {
        const button = element('button', 'charinfo-talent-item');
        button.type = 'button';
        if (talent.id) button.dataset.talent = talent.id;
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
            if (!pinned && event.pointerType !== 'touch') describe(talent);
        };
        button.onpointerleave = () => {
            if (!pinned && !button.matches(':focus-visible')) describe(null);
        };
        button.onfocus = () => { if (!pinned) describe(talent); };
        button.onblur = () => { if (!pinned) describe(null); };
        button.onclick = () => {
            if (pinned === button) return unpin();
            pinned?.setAttribute('aria-pressed', 'false');
            pinned = button;
            button.setAttribute('aria-pressed', 'true');
            describe(talent);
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
        if (!entry.name?.trim()) continue;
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
    if (ship || facts.size) {
        const profile = element('div', 'charinfo-facts');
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
    if (!groups.size && !facts.size && !sexButton) {
        section.appendChild(element('div', 'charinfo-hint', '暂无素质'));
        return;
    }
    section.appendChild(detail);
    section.onkeydown = event => {
        if (event.key === 'Escape' && !event.isComposing) unpin();
    };
    describe(null);
}
