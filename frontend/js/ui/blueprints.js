// 图纸张数、费用和掉落关卡均取自当前目录，不按装备品质推算。
import { call } from '../api.js';
import { action, confirmCost, node, tab } from './port_controls.js';
import { gearArt } from './gear_art.js';
import { gearStats } from './gear_stats.js';

function quantity(row, money) {
    return Math.min(10, Math.floor(row.pieces / row.count), row.money ? Math.floor(money / row.money) : 10);
}

function status(row, money) {
    if (row.pieces < row.count) return '缺 ' + (row.count - row.pieces) + ' 张';
    return money < row.money ? '资金不足' : '可合成';
}

function sourceHint(row) {
    if (!row.target_yield) return '在以上关卡出击或扫荡，胜利后有机会获得图纸。';
    const wins = Math.ceil((row.count - row.pieces) / row.target_yield);
    const hint = '设为目标后，出击或扫荡每胜至少获得 ' + row.target_yield + ' 张图纸。';
    if (wins <= 0) return hint;
    return hint + (wins === 1 ? '再胜 1 场即可集齐。' : '最多再胜 ' + wins + ' 场即可集齐。');
}

function sortedItems({items, money}) {
    const rank = row => quantity(row, money) ? 0 : row.pieces >= row.count ? 1 : row.pieces ? 2 : 3;
    // 优先显示能合成的装备，再按图纸收集进度排列，同进度保留目录顺序。
    return [...items].sort((a, b) => rank(a) - rank(b) || b.pieces / b.count - a.pieces / a.count);
}

function option(value, label) {
    const item = node('option', '', label);
    item.value = String(value);
    return item;
}

function rarity(row) {
    const label = node('span', 'bp-rarity', row.rarity);
    label.dataset.rarity = row.rarity;
    return label;
}

export function openBlueprints(refresh, gearKey = null) {
    if (document.getElementById('blueprint_desk')) return Promise.resolve(false);
    const dialog = node('dialog', 'port-panel bp-panel');
    dialog.id = 'blueprint_desk';
    dialog.setAttribute('aria-label', '装备图纸');
    const header = node('header', 'bp-header');
    const wallet = node('span', 'bp-money');
    const back = action('[返回]', () => close(), 'port-link');
    back.autofocus = true;
    header.append(node('strong', '', '装备图纸'), wallet, back);
    const message = node('div', 'bp-message');
    message.setAttribute('role', 'status');
    const layout = node('div', 'bp-layout');
    const sidebar = node('section', 'bp-sidebar');
    const tabs = node('nav', 'bp-tabs');
    tabs.setAttribute('aria-label', '筛选图纸');
    const fields = node('div', 'bp-fields');
    const search = node('input');
    search.type = 'search';
    search.placeholder = '名称或关卡';
    search.setAttribute('aria-label', '装备名、类别或关卡');
    search.title = '搜索装备名、类别、阵营或关卡';
    const quality = node('select');
    quality.setAttribute('aria-label', '筛选品质');
    fields.append(search, quality);
    const list = node('div', 'bp-list');
    const detail = node('section', 'bp-detail');
    sidebar.append(tabs, fields, list);
    layout.append(sidebar, detail);
    dialog.append(header, message, layout);

    let state, entries, selected = gearKey, mode = 'all';
    let busy = false, changed = false, finish;
    const done = new Promise(resolve => { finish = resolve; });
    function close() {
        if (busy || !dialog.open) return;
        dialog.close();
        dialog.remove();
        finish(changed);
    }
    function say(text, warning = false) {
        message.textContent = text;
        message.classList.toggle('bp-warn', warning);
    }

    function choose(row) {
        selected = row?.id;
        for (const btn of list.children) btn.setAttribute('aria-pressed', String(btn.dataset.id === selected));
        detail.replaceChildren();
        if (!row) {
            const empty = !state.items.length ? '暂无开放的装备图纸。'
                : search.value.trim() || quality.value ? '没有符合条件的图纸，请更换搜索词或品质。'
                : mode === 'ready' ? '目前没有可合成的装备，请查看全部图纸及缺口。'
                : '尚未收集到图纸。前往「海域开拓」，1-1 至 1-3 每胜获得一张随机蓝图，1-4 起可指定目标。';
            detail.append(node('p', 'bp-muted', empty));
            return;
        }
        const info = node('div', 'bp-info');
        const title = node('div', 'bp-title');
        const text = node('div');
        const tags = node('div', 'bp-tags');
        tags.append(rarity(row), node('span', '', [row.gear_faction, row.category].filter(Boolean).join(' · ')),
            node('span', '', '背包 ' + row.owned + ' 件'));
        text.append(node('h2', '', row.name), tags);
        title.append(gearArt(row), text);
        const line = (label, value, lack) => {
            const el = node('div', 'bp-line');
            el.append(node('span', '', label), node('b', '', value));
            if (lack) el.append(node('span', 'bp-warn', lack));
            return el;
        };
        const progress = node('progress');
        progress.max = row.count;
        progress.value = Math.min(row.pieces, row.count);
        progress.setAttribute('aria-label', '图纸收集进度');
        info.append(title,
            line('拥有设计图纸', row.pieces + ' / ' + row.count + ' 张',
                row.pieces < row.count && '还缺 ' + (row.count - row.pieces) + ' 张'),
            progress,
            line('每件合成费', row.money + ' 资金',
                state.money < row.money && '还缺 ' + (row.money - state.money) + ' 资金'));
        const stages = node('div', 'bp-stages');
        stages.append(node('span', '', '定向关卡'));
        for (const id of row.stages) stages.append(node('b', '', id));
        info.append(stages, node('p', 'bp-muted', sourceHint(row)));
        if (row.random_stages?.length) {
            const random = node('div', 'bp-stages');
            random.append(node('span', '', '随机掉落'));
            for (const id of row.random_stages) random.append(node('b', '', id));
            info.append(random);
        }
        const stats = gearStats(row);
        if (stats) info.append(node('p', 'bp-stats', stats));
        if (row.armor) info.append(node('p', 'bp-muted', '对轻 / 中 / 重甲　' + row.armor.map(n => n + '%').join(' / ')));

        const max = quantity(row, state.money);
        const controls = node('div', 'bp-controls');
        const amount = node('select');
        amount.setAttribute('aria-label', '合成数量');
        for (let i = 1; i <= Math.max(1, max); i++) amount.append(option(i, i + ' 件'));
        const total = node('span', 'bp-total');
        const compose = action('合成装备', () => submit(row, Number(amount.value)), 'port-btn port-primary');
        compose.disabled = amount.disabled = !max;
        amount.onchange = () => {
            const n = Number(amount.value);
            total.replaceChildren(node('span', '', '共需 ' + n * row.count + ' 张图纸'),
                node('span', '', n * row.money + ' 资金'));
        };
        amount.onchange();
        controls.append(total, amount, compose);
        detail.append(info, controls);
    }

    function renderList() {
        const term = search.value.trim().toLowerCase();
        const visible = entries.filter(({row, ready}) =>
            (mode === 'all' || (mode === 'ready' ? ready : row.pieces > 0))
            && (!quality.value || row.rarity === quality.value)
            && (!term || [row.name, row.category, row.gear_faction, ...row.stages, ...(row.random_stages ?? [])]
                .some(text => text?.toLowerCase().includes(term))));
        const current = visible.find(({row}) => row.id === selected) || visible[0];
        list.replaceChildren(...visible.map(entry => entry.button));
        choose(current?.row);
        list.scrollTop = 0;
        current?.button.scrollIntoView({block: 'nearest'});
    }

    function filter() {
        selected = null;
        say('');
        renderList();
    }

    function catalog(data) {
        state = data;
        wallet.textContent = '资金 ' + data.money;
        entries = sortedItems(data).map(row => {
            const ready = quantity(row, data.money) > 0;
            const button = action('', () => { say(''); choose(row); }, 'bp-item');
            button.dataset.id = row.id;
            const label = node('span', 'bp-item-label');
            const tags = node('span', 'bp-tags');
            tags.append(rarity(row), node('span', '', row.category));
            label.append(node('span', 'bp-name', row.name), tags);
            const stock = node('span', 'bp-stock');
            stock.append(node('span', '', row.pieces + '/' + row.count + ' 张'),
                node('span', ready ? 'bp-ready' : row.pieces ? 'bp-warn' : 'bp-muted', status(row, data.money)));
            button.append(gearArt(row), label, stock);
            return {row, ready, button};
        });
        // 筛选只移动已有的行，不重复生成装备图标。
        const previous = quality.value;
        const rarities = [...new Set(data.items.map(row => row.rarity))];
        quality.replaceChildren(option('', '全部品质'), ...rarities.map(text => option(text, text)));
        if (rarities.includes(previous)) quality.value = previous;
        const groups = [['all', '全部', entries.length], ['owned', '已有', entries.filter(e => e.row.pieces).length],
            ['ready', '可合成', entries.filter(e => e.ready).length]];
        tabs.replaceChildren(...groups.map(([key, label, count]) => {
            const button = tab(label + ' ' + count, mode === key, () => {
                mode = key;
                for (const item of tabs.children) item.setAttribute('aria-pressed', String(item === button));
                filter();
            });
            return button;
        }));
        layout.hidden = false;
        renderList();
    }

    function failure(text) {
        layout.hidden = true;
        say(text, true);
        message.append(action('重新读取', load, 'port-link'));
    }
    async function load() {
        layout.hidden = true;
        say('正在读取装备图纸……');
        try {
            const data = await call('research_manager', 'blueprint_catalog');
            if (!dialog.open) return;
            const missing = Boolean(selected) && !data.items.some(row => row.id === selected);
            say(missing ? '所选装备暂未开放图纸合成，以下为当前可收集的图纸。' : '', missing);
            catalog(data);
        } catch {
            if (dialog.open) failure('无法读取装备图纸。');
        }
    }

    async function submit(row, count) {
        if (busy || !dialog.open || layout.hidden || row.id !== selected || !state.items.includes(row) || !Number.isInteger(count)
            || count < 1 || count > quantity(row, state.money)) return;
        busy = true;
        const revision = state.revision;
        try {
            const prompt = '消耗 ' + row.count * count + ' 张设计图纸和 ' + row.money * count +
                ' 资金，合成「' + row.name + '」× ' + count + '。';
            if (!await confirmCost(prompt, '确认合成')) return;
            layout.inert = back.disabled = true;
            const result = await call('research_manager', 'execute', 'compose', {id: row.id, revision, count});
            say(result.message, !result.ok);
            catalog(result.state);
            changed ||= result.ok;
            // 旧确认被拒也意味着上层看到的库存或余额可能已变化。
            try {
                await refresh?.();
            } catch {
                say(result.message + '　上层库存未刷新，请重新打开核对。', true);
            }
        } catch {
            // 写入可能已完成，不能用旧目录再次提交。
            failure('未收到合成结果，请重新读取并核对库存。');
        } finally {
            const submitted = layout.inert;
            busy = layout.inert = back.disabled = false;
            if (submitted) (entries.find(e => e.row.id === selected)?.button || back).focus({preventScroll: true});
        }
    }

    search.oninput = quality.onchange = filter;
    dialog.oncancel = event => { event.preventDefault(); close(); };
    dialog.onkeydown = event => {
        event.stopPropagation();
        if (event.repeat && event.key === 'Enter') event.preventDefault();
    };
    document.body.append(dialog);
    dialog.showModal();
    load();
    return done;
}
