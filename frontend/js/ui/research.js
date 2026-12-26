// 科研区与各阵营商店共用同一份服务端库存、进度和价格。
import { call } from '../api.js';
import { action, confirmCost, node, tab } from './port_controls.js';

const sections = { ships: '科研船', training: '战斗训练', weapons: '武器研发', refits: '舰娘改造', shop: '材料商店' };
const phases = ['立项', '训练', '核心', '建造'];
const duration = minutes => {
    const days = Math.floor(minutes / 1440), hours = Math.floor(minutes % 1440 / 60);
    return (days ? days + '天' : '') + (hours ? hours + '小时' : '') + (minutes % 60 ? minutes % 60 + '分钟' : '');
};
const date = value => '第' + (Math.floor(value / 1440) + 1) + '天 ' +
    [Math.floor(value / 60) % 24, value % 60].map(v => String(v).padStart(2, '0')).join(':');

export async function openResearch(refresh, faction = null) {
    if (document.getElementById('research_area')) return;
    const dialog = node('dialog', 'lab');
    dialog.id = 'research_area';
    dialog.setAttribute('aria-label', '科研区');
    const head = node('header'), wallet = node('div', 'lab-wallet');
    const nav = node('nav'), message = node('div', 'lab-message');
    message.setAttribute('role', 'status');
    const layout = node('div', 'lab-layout'), sidebar = node('section', 'lab-sidebar');
    const list = node('div', 'lab-list'), detail = node('section', 'lab-detail');
    const filter = node('select'), query = node('input');
    filter.setAttribute('aria-label', '筛选阵营');
    query.type = 'search';
    query.placeholder = '搜索名称';
    query.setAttribute('aria-label', '搜索名称');
    const fields = node('div', 'lab-fields');
    fields.append(filter, query);
    sidebar.append(fields, list);
    layout.append(sidebar, detail);
    const back = action('[返回]', () => { if (!busy) { dialog.close(); dialog.remove(); } }, 'port-link');
    head.append(node('strong', '', '科研区'), wallet, back);
    dialog.append(head, nav, message, layout);
    dialog.oncancel = event => { event.preventDefault(); back.click(); };
    dialog.onkeydown = event => {
        event.stopPropagation();
        if (event.repeat && event.key === 'Enter') event.preventDefault();
    };
    document.body.append(dialog);
    dialog.showModal();
    let state, page = faction ? 'shop' : 'ships', busy = false, selected = null;
    let shoppingCount = 1, returnTo = null;

    function say(text, error = false) {
        message.textContent = text;
        message.classList.toggle('lab-warn', error);
    }

    async function execute(name, args, prompt, label) {
        if (busy || !await confirmCost(prompt, label) || busy) return;
        busy = true;
        layout.inert = nav.inert = true;
        try {
            const result = await call('research_manager', 'execute', name, args);
            state = result.state;
            say(result.message, !result.ok);
            render();
            if (result.ok) await refresh?.();
        } catch (err) {
            say('科研区操作未能确认，请重新打开核对。' + err.message, true);
        } finally {
            busy = false;
            layout.inert = nav.inert = false;
        }
    }

    function change(next, id = null, location = '', count = 1) {
        if (busy) return;
        page = next;
        selected = id;
        shoppingCount = count;
        say('');
        filter.replaceChildren();
        query.value = '';
        const places = page === 'ships' ? [...new Set(state.projects.map(p => p.faction))] : state.factions;
        filter.add(new Option(page === 'shop' ? '公共商店' : '全部阵营', ''));
        for (const f of places) filter.add(new Option(f, f));
        filter.value = places.includes(location) ? location : '';
        fields.hidden = page === 'weapons';
        list.scrollTop = 0;
        render();
        list.querySelector('[aria-pressed="true"]')?.scrollIntoView({block: 'nearest'});
    }

    function choices() {
        if (page === 'ships') {
            return [...state.projects].sort((a, b) =>
                Number(a.owned) - Number(b.owned) || Number(Boolean(b.stage)) - Number(Boolean(a.stage))
                || Number(state.factions.includes(b.faction)) - Number(state.factions.includes(a.faction))
                || Number(Boolean(a.reason)) - Number(Boolean(b.reason)));
        }
        if (page === 'weapons') return Object.keys(state.recipes).map(id => ({id, ...state.items[id]}));
        if (page === 'shop') return Object.entries(state.items)
            .filter(([, m]) => m.price && (m.faction || '') === filter.value)
            .map(([id, m]) => ({id, ...m}));
        return state.members.filter(m => page !== 'refits' || m.refit);
    }

    function caption(row) {
        if (page === 'shop') return row.price + ' 资金　持有 ' + row.owned;
        if (page === 'weapons') return '已研发库存 ' + row.owned;
        let status;
        if (page === 'ships') {
            status = row.owned ? '已入港' : row.remaining ? '余 ' + duration(row.remaining)
                : row.stage === 4 ? '可领取' : row.stage ? '待提交' : row.reason ? '条件不足' : '可立项';
        } else {
            status = page === 'training' ? 'Lv.' + row.level : row.step + ' / ' + state.steps.length;
        }
        return row.faction + ' · ' + row.rarity + '　' + status;
    }

    function render() {
        wallet.replaceChildren(node('span', '', date(state.now)), node('b', '', '资金 ' + state.money),
            node('span', '', '魔方 ' + state.cubes));
        nav.replaceChildren(...Object.entries(sections).map(([id, text]) => tab(text, id === page, () => {
            returnTo = null;
            change(id);
        })));
        const rows = choices().filter(row => (!filter.value || filter.value === row.faction)
            && row.name.toLowerCase().includes(query.value.trim().toLowerCase()));
        const current = rows.find(r => r.id === selected) || rows[0];
        selected = current?.id;
        const scroll = list.scrollTop;
        list.replaceChildren(...rows.map(row => {
            const btn = action(row.name, () => {
                selected = row.id;
                shoppingCount = 1;
                for (const item of list.children) item.setAttribute('aria-pressed', String(item === btn));
                show(row);
            }, 'lab-row');
            btn.setAttribute('aria-pressed', String(row === current));
            btn.append(node('small', '', caption(row)));
            return btn;
        }));
        list.scrollTop = scroll;
        show(current);
    }

    function line(label, value, good = true) {
        const el = node('div', 'lab-line');
        el.append(node('span', '', label), node('span', good ? '' : 'lab-warn', value));
        detail.append(el);
        return el;
    }

    const note = text => detail.append(node('p', '', text));
    function button(text, fn, enabled = true) {
        const btn = action(text, fn, 'port-btn port-primary');
        btn.disabled = !enabled;
        detail.append(btn);
    }

    function show(row) {
        detail.replaceChildren();
        detail.scrollTop = 0;
        if (!row) {
            note(page === 'refits' ? '当前名单没有符合条件的可改造舰娘。'
                : page === 'shop' ? '当前商店没有符合条件的材料。' : '当前名单为空。');
            return;
        }
        detail.append(node('h2', '', row.name));
        if (page === 'ships') showProject(row);
        if (page === 'training') showTraining(row);
        if (page === 'weapons') showRecipe(row);
        if (page === 'refits') showRefit(row);
        if (page === 'shop') showShop(row);
    }

    function showProject(p) {
        note([p.faction, p.ship_type, p.rarity === 'PR' ? '最高方案 PR' : '决战方案 DR'].join(' · '));
        if (p.owned) { note('已入港，可在战斗训练中查看。'); return; }
        const needs = ['同阵营 ' + p.people + ' / ' + p.minimum + ' 人',
            '101 级以上 ' + p.veterans + ' / ' + p.high + ' 人',
            '心智魔方 ' + p.cubes, '资金 ' + p.money];
        phases.forEach((name, i) => {
            const step = i + 1;
            const mark = step < p.stage || (step === p.stage && !p.remaining) ? '✓'
                : step === p.stage ? '研究中' : step;
            line(mark + '　' + name, needs[i]);
        });
        if (p.remaining) {
            const bar = node('progress');
            bar.max = state.stage_minutes;
            bar.value = bar.max - p.remaining;
            detail.append(bar);
            note('剩余 ' + duration(p.remaining) + '，预计 ' + date(p.finish) + ' 完成。');
        } else if (p.reason) {
            detail.append(node('p', 'lab-warn', p.reason));
            if (p.stage === 1 && p.veterans < p.high) button('前往训练', () => change('training', null, p.faction));
        } else if (p.stage === 4) {
            button('领取舰娘', () => execute('collect', {id: p.id}, '确认让' + p.name + '入港？', '领取'));
        } else {
            const title = '开始' + phases[p.stage];
            button(title, () => execute('start', {id: p.id, stage: p.stage + 1},
                p.name + ' · ' + phases[p.stage] + '，' + (p.stage >= 2 ? '消耗' : '要求') +
                needs[p.stage] + '。研究耗时 10 天。', title));
        }
        note('每阶段 10 个游戏日，期满后手动进入下一阶段。同阵营同时只能研究一艘。');
    }

    function showTraining(row) {
        const t = state.training;
        note(row.faction + ' · ' + row.ship_type + '　战斗等级 ' + row.level + ' / ' + t.max_level);
        note('等级达到 101 级计入科研训练人数。费用和时间按实际提升的等级收取。');
        const seen = new Set();
        for (const count of t.batch) {
            const gain = Math.min(count, t.max_level - row.level);
            if (!gain || seen.has(gain)) continue;
            seen.add(gain);
            const fee = t.money_per_level * gain;
            const text = '升至 ' + (row.level + gain) + ' 级　' + fee + ' 资金 · ' + duration(t.minutes_per_level * gain);
            button(text, () => execute('train', {id: row.id, count}, row.name + ' · ' + text, '训练'), state.money >= fee);
        }
        if (!seen.size) note('已达当前训练上限。');
        else if (state.money < t.money_per_level) note('训练资金不足。');
    }

    function needs(inputs) {
        let enough = true;
        for (const [key, total] of Object.entries(inputs)) {
            const m = state.items[key];
            const row = line(m.name, m.owned + ' / ' + total, m.owned >= total);
            if (m.owned >= total) continue;
            enough = false;
            const n = total - m.owned;
            if (m.price) row.append(action('去买 ' + n, () => {
                returnTo = {page, selected};
                change('shop', key, m.faction, n);
            }, 'port-link'));
            else row.append(action('去研发', () => change('weapons', key), 'port-link'));
        }
        return enough;
    }

    function showRecipe(row) {
        const recipe = state.recipes[row.id];
        note('背包持有 / 研发需要。前置装备会随材料一起消耗。');
        const enough = needs(recipe.inputs);
        line('资金', state.money + ' / ' + recipe.money, state.money >= recipe.money);
        const summary = Object.entries(recipe.inputs).map(([k, n]) => state.items[k].name + ' × ' + n).join('、');
        button('研发一件', () => execute('craft', {id: row.id},
            '消耗' + summary + '及 ' + recipe.money + ' 资金，获得' + row.name + '。', '研发'),
            enough && state.money >= recipe.money);
    }

    function showRefit(row) {
        const r = row.refit;
        const before = row.ship_type + ' ' + row.rarity;
        const after = r.ship_type + ' ' + r.rarity;
        if (row.step === state.steps.length) {
            note('改造完成 · ' + after + '。改造换装已解锁，可在换装中切换。');
            return;
        }
        note(row.faction + ' · ' + before + ' → ' + after + '　全部完成后升档。');
        note(state.steps.map((name, i) => (i < row.step ? '✓ ' : i === row.step ? '▶ ' : '') + name).join('　'));
        const enough = needs({gold_bulin: 1, ['part_' + row.id]: 1});
        line('资金', state.money + ' / ' + r.money, state.money >= r.money);
        line('魔方', state.cubes + ' / ' + r.cubes, state.cubes >= r.cubes);
        const name = state.steps[row.step];
        button('开始' + name, () => execute('retrofit', {id: row.id, step: row.step + 1},
            row.name + ' · ' + name + '，消耗 ' + r.money + ' 资金、' + r.cubes + ' 魔方、1 个金布里和 1 件专用组件。', '改造'),
            enough && state.money >= r.money && state.cubes >= r.cubes);
    }

    function showShop(row) {
        note((row.faction ? row.faction + '商店' : '公共商店') + ' · 每件 ' + row.price + ' 资金，已持有 ' + row.owned + ' 件。');
        if (row.ship) note('供' + row.name.replace('专用改造组件', '') + '改造使用，每个项目消耗一件。');
        const quantity = node('input');
        quantity.type = 'number';
        quantity.min = 1;
        quantity.max = 99;
        quantity.value = shoppingCount;
        quantity.setAttribute('aria-label', '购买数量');
        line('购买数量', '1～99').append(quantity);
        const purchase = action('', () => execute('buy', {id: row.id, count: shoppingCount},
            '购买' + row.name + ' × ' + shoppingCount + '，共 ' + shoppingCount * row.price + ' 资金。', '购买'),
            'port-btn port-primary');
        function preview() {
            shoppingCount = quantity.valueAsNumber;
            const valid = Number.isInteger(shoppingCount) && shoppingCount >= 1 && shoppingCount <= 99;
            const money = shoppingCount * row.price;
            purchase.textContent = valid ? '购买 · ' + money + ' 资金' + (money > state.money ? '（不足）' : '') : '数量无效';
            purchase.disabled = !valid || money > state.money;
        }
        quantity.oninput = preview;
        preview();
        detail.append(purchase);
        if (returnTo) button('返回' + sections[returnTo.page], () => {
            const previous = returnTo;
            returnTo = null;
            change(previous.page, previous.selected);
        });
    }

    filter.onchange = query.oninput = () => {
        selected = null;
        shoppingCount = 1;
        list.scrollTop = 0;
        render();
    };
    try {
        state = await call('research_manager', 'snapshot');
        change(page, null, faction);
    } catch (err) {
        say('无法读取科研区。' + err.message, true);
    }
}
