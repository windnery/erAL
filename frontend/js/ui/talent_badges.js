// 舰娘与指挥官共用。说明区跟随列表渲染，换页时固定状态一并销毁。
export function appendTalents(content, character) {
    const section = document.createElement('section');
    section.className = 'charinfo-talents';
    section.setAttribute('aria-label', '素质');
    content.appendChild(section);

    // 只有旧版接口返回纯名称。保留名称，不猜测同名素质的含义。
    const entries = character.talent_details
        ?? (character.talent ?? character.talent_list ?? []).map(name => ({ name }));
    const talents = entries.filter(entry => entry.name?.trim());

    const heading = document.createElement('div');
    heading.className = 'charinfo-section-divider';
    const title = document.createElement('span');
    title.className = 'charinfo-section-title';
    title.textContent = '素质';
    const line = document.createElement('span');
    line.className = 'charinfo-divider-line';
    heading.append(title, line);
    section.appendChild(heading);
    if (!talents.length) {
        const empty = document.createElement('div');
        empty.className = 'charinfo-hint';
        empty.textContent = '暂无素质';
        section.appendChild(empty);
        return;
    }

    const list = document.createElement('div');
    list.className = 'charinfo-talent-list';
    const detail = document.createElement('div');
    detail.className = 'charinfo-talent-detail';
    detail.setAttribute('role', 'status');
    detail.setAttribute('aria-atomic', 'true');
    section.append(list, detail);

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
        detail.append(name, category, description);
    }
    function unpin() {
        pinned?.setAttribute('aria-pressed', 'false');
        pinned = null;
        describe(null);
    }

    for (const talent of talents) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'charinfo-talent-item';
        button.textContent = talent.name;
        if (talent.id) button.dataset.talent = talent.id;
        button.setAttribute('aria-pressed', 'false');
        if (talent.category && talent.category !== talent.name) {
            button.setAttribute('aria-label', talent.name + '，' + talent.category);
        }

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
        list.appendChild(button);
    }
    section.onkeydown = event => {
        if (event.key === 'Escape' && !event.isComposing) unpin();
    };
    describe(null);
}
