// 科研区与各阵营商店共用同一份服务端库存、进度和价格。
import { call } from '../api.js';
import { action, confirmCost, node, tab } from './port_controls.js';
import { renderWeaponTree } from './weapon_tree.js';
import { gearArt } from './gear_art.js';

const sections = { ships: '科研船', training: '战斗训练', weapons: '武器研发', refits: '舰娘改造', boxes: '科技箱', shop: '材料商店' };
const phases = ['立项', '训练', '核心', '建造'];
const duration = minutes => {
    const days = Math.floor(minutes / 1440), hours = Math.floor(minutes % 1440 / 60);
    return (days ? days + '天' : '') + (hours ? hours + '小时' : '') + (minutes % 60 ? minutes % 60 + '分钟' : '');
};
const date = value => '第' + (Math.floor(value / 1440) + 1) + '天 ' +
    [Math.floor(value / 60) % 24, value % 60].map(v => String(v).padStart(2, '0')).join(':');

// 这里只列基础资料，未强化、未计入实战修正。
export function gearStats(item) {
    const parts = Object.entries(item.stats).filter(([, value]) => value).map(([key, value]) => key + ' +' + value);
    const weapon = item.weapon;
    if (weapon['弹种']) parts.push(weapon['弹种']);
    if (weapon['伤害']) parts.push('伤害 ' + weapon['伤害']);
    if (weapon['飞机基础耐久']) parts.push('飞机耐久 ' + weapon['飞机基础耐久']);
    if (weapon['飞机速度']) parts.push('航速 ' + weapon['飞机速度']);
    return parts.join('　');
}

const variants = recipe => recipe ? [recipe, ...(recipe.alternatives || [])] : [];
const hasDrop = (box, key) => Object.values(box.pools).some(ids => ids.includes(key));

// 从背包或超市进入只处理科技箱，避免训练推进时间引起在场角色变化。
export function openTechBoxes(refresh, origin, boxId = null) {
    return openResearch(refresh, null, null, 'boxes', {origin, boxId});
}

export async function openResearch(refresh, faction = null, gearKey = null, initialPage = 'ships', source = null) {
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
    const origin = source?.origin || (gearKey ? '舰装' : '');
    const back = action('[返回' + origin + ']', () => { if (!busy) { dialog.close(); dialog.remove(); } }, 'port-link');
    head.append(node('strong', '', source ? '科技箱' : '科研区'), wallet, back);
    nav.hidden = Boolean(source);
    dialog.append(head, nav, message, layout);
    dialog.oncancel = event => { event.preventDefault(); back.click(); };
    dialog.onkeydown = event => {
        event.stopPropagation();
        if (event.repeat && event.key === 'Enter') event.preventDefault();
    };
    document.body.append(dialog);
    dialog.showModal();
    let state, page = faction ? 'shop' : initialPage, busy = false, selected = null;
    let shoppingCount = 1, returnTo = null, variant = 0, boxTarget = null, drops = null;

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
            drops = result.ok ? result.drops : null;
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

    function change(next, id = null, location = '', count = 1, recipeIndex = 0) {
        if (busy) return;
        page = next;
        selected = id;
        variant = recipeIndex;
        shoppingCount = count;
        drops = null;
        if (page !== 'boxes') boxTarget = null;
        say('');
        filter.replaceChildren();
        query.value = '';
        const boxes = page === 'boxes';
        const places = boxes ? [...new Set(boxRows().map(b => b.brand))]
            : page === 'ships' ? [...new Set(state.projects.map(p => p.faction))] : state.factions;
        filter.setAttribute('aria-label', boxes ? '筛选品牌' : '筛选阵营');
        filter.add(new Option(boxes ? '全部品牌' : page === 'shop' ? '公共商店' : '全部阵营', ''));
        for (const f of places) filter.add(new Option(f, f));
        filter.value = places.includes(location) ? location : '';
        query.placeholder = boxes ? '搜索箱子或装备' : '搜索名称';
        query.setAttribute('aria-label', query.placeholder);
        fields.hidden = page === 'weapons';
        list.classList.toggle('lab-tree', fields.hidden);
        layout.classList.toggle('lab-weapons', fields.hidden);
        layout.classList.toggle('lab-boxes', boxes);
        dialog.classList.toggle('lab-wide', fields.hidden);
        if (!fields.hidden) list.scrollTop = 0;
        render();
        if (!fields.hidden) list.querySelector('[aria-pressed="true"]')?.scrollIntoView({block: 'nearest'});
    }

    function choices() {
        if (page === 'ships') {
            return [...state.projects].sort((a, b) =>
                Number(a.owned) - Number(b.owned) || Number(Boolean(b.stage)) - Number(Boolean(a.stage))
                || Number(state.factions.includes(b.faction)) - Number(state.factions.includes(a.faction))
                || Number(Boolean(a.reason)) - Number(Boolean(b.reason)));
        }
        if (page === 'shop') return Object.entries(state.items)
            .filter(([, m]) => m.price && !m.category && !m.brand && (m.faction || '') === filter.value)
            .map(([id, m]) => ({id, ...m}));
        return state.members.filter(m => page !== 'refits' || m.refit);
    }

    function caption(row) {
        if (page === 'shop') return row.price + ' 资金　持有 ' + row.owned;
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
        // 从舰装页进入只开放无耗时的研发与采购，避免训练推进时间让角色离开现场。
        const entries = source ? [] : Object.entries(sections).filter(([id]) =>
            !gearKey || ['weapons', 'shop', 'boxes'].includes(id));
        nav.replaceChildren(...entries.map(([id, text]) => tab(text, id === page, () => {
            returnTo = null;
            boxTarget = null;
            change(id);
        })));
        if (page === 'weapons') {
            const id = renderWeaponTree(list, {state, selected, variant, onSelect: selectWeapon});
            if (id !== selected) variant = 0;
            selected = id;
            show(id ? {id, ...state.items[id]} : null);
            return;
        }
        if (page === 'boxes') {
            renderBoxes();
            return;
        }
        const rows = choices().filter(row => (!filter.value || filter.value === row.faction)
            && [row.name, row.ship_name].some(s => s?.toLowerCase().includes(query.value.trim().toLowerCase())));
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
            if (page === 'shop' && filter.value && !query.value.trim()) {
                const brand = boxRows().find(box => box.box_faction === filter.value)?.brand;
                note(filter.value + '暂无专属改造道具。');
                button('查看公共材料', () => change('shop'));
                button('查看' + (brand || '全部') + '科技箱', () => change('boxes', null, brand));
            } else {
                note(page === 'refits' ? '当前名单没有符合条件的可改造舰娘。'
                    : page === 'boxes' ? '没有匹配的科技箱，请更换品牌或搜索词。'
                    : page === 'weapons' ? '当前筛选范围内没有研发路线。'
                    : page === 'shop' ? '没有匹配的材料，请更换搜索词。' : '当前名单为空。');
            }
            returnButton();
            return;
        }
        const title = node('h2', '', row.name);
        if (page === 'boxes' || page === 'weapons') {
            title.className = 'lab-art-title';
            title.dataset.rarity = row.rarity;
            title.prepend(gearArt(row));
        }
        detail.append(title);
        if (page === 'ships') showProject(row);
        if (page === 'training') showTraining(row);
        if (page === 'weapons') showRecipe(row);
        if (page === 'refits') showRefit(row);
        if (page === 'shop') showShop(row);
        if (page === 'boxes') showBox(row);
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

    function selectWeapon(id, index = 0) {
        change('weapons', id, '', 1, index);
    }

    function rememberPage() {
        returnTo = {page, selected, variant, filter: filter.value};
    }

    function returnButton() {
        if (!returnTo) return;
        button('返回' + sections[returnTo.page], () => {
            const previous = returnTo;
            returnTo = null;
            change(previous.page, previous.selected, previous.filter, 1, previous.variant);
        });
    }

    function findBoxes(key) {
        if (page === 'weapons') rememberPage();
        boxTarget = key;
        // 优先显示已经持有的箱子，候选池与后端实际开箱范围一致。
        const rows = boxRows();
        const first = rows.find(box => box.owned) || rows[0];
        change('boxes', first?.id);
    }

    function needs(inputs) {
        let enough = true;
        for (const [key, total] of Object.entries(inputs)) {
            const m = state.items[key];
            const row = line(m.name, m.owned + ' / ' + total, m.owned >= total);
            if (m.owned >= total) continue;
            enough = false;
            const n = total - m.owned;
            if (m.equipped.length) {
                note(m.equipped.join('、') + ' 已装' + m.name + '，卸下后才可用作材料。');
            }
            if (m.price && !m.category) {
                row.append(action('去买 ' + n, () => {
                    rememberPage();
                    change('shop', key, m.faction, n);
                }, 'port-link'));
            } else {
                if (state.recipes[key]) row.append(action('去研发', () => selectWeapon(key), 'port-link'));
                if (m.boxes?.length) row.append(action('找科技箱', () => findBoxes(key), 'port-link'));
                if (!state.recipes[key] && !m.boxes?.length) row.append(node('small', 'lab-warn', '暂无获取途径'));
            }
        }
        return enough;
    }

    function describe(pairs) {
        return pairs.map(([k, n]) => state.items[k].name + ' × ' + n).join('、');
    }

    function showRecipe(row) {
        const options = variants(state.recipes[row.id]);
        showGear(row);
        detail.append(node('p', row.owned ? 'lab-owned' : '', '背包 ' + row.owned + ' 件　已装 ' + row.equipped.length + ' 件'));
        if (row.boxes?.length) {
            detail.append(action('查看可开出此装备的科技箱', () => findBoxes(row.id), 'port-link'));
        }
        if (options.length > 1) {
            const picker = node('select', 'lab-variant');
            picker.setAttribute('aria-label', '选择研发配方');
            options.forEach((recipe, index) => {
                const gear = Object.keys(recipe.inputs).filter(id => state.items[id].category);
                const title = gear.map(id => state.items[id].name).join('、') || '仅材料';
                picker.add(new Option('方案 ' + (index + 1) + ' · ' + title, String(index)));
            });
            picker.value = String(variant);
            picker.onchange = () => selectWeapon(row.id, Number(picker.value));
            detail.append(picker);
        }
        if (options.length) {
            const recipe = options[variant];
            if (recipe.note) note(recipe.note);
            const again = row.owned || row.equipped.length;
            note('背包持有 / 研发所需。前置舰装会随材料一起消耗。');
            const enough = needs(recipe.inputs);
            line('研发费', state.money + ' / ' + recipe.money, state.money >= recipe.money);
            const inputs = Object.entries(recipe.inputs);
            const missing = inputs.filter(([k, n]) => state.items[k].owned < n)
                .map(([k, n]) => [k, n - state.items[k].owned]);
            if (missing.length && missing.every(([key]) => state.items[key].price && !state.items[key].category)) {
                const cost = missing.reduce((sum, [key, n]) => sum + state.items[key].price * n, 0);
                const gap = cost + recipe.money - state.money;
                if (gap > 0) note('补齐材料并完成研发还差 ' + gap + ' 资金。');
                button('补齐本步材料 · ' + cost + ' 资金', () => execute('buy_missing',
                    {id: row.id, variant, missing: Object.fromEntries(missing)},
                    '花费 ' + cost + ' 资金购买' + describe(missing) + '。另需 ' + recipe.money + ' 资金研发。', '购买'),
                    state.money >= cost);
            }
            button(again ? '再研发一件' : '研发一件', () => execute('craft', {id: row.id, variant},
                '消耗' + describe(inputs) + '及 ' + recipe.money + ' 资金，获得' + row.name + '。', '研发'),
                enough && state.money >= recipe.money);
        } else {
            note(row.boxes?.length ? '起始舰装可从科技箱随机获得。' : '当前没有研发配方或科技箱来源。');
        }
        // 同一成品可能有多种前置。沿这条路线前进时同时选中对应配方。
        for (const [key, output] of Object.entries(state.recipes)) {
            const index = variants(output).findIndex(r => Object.hasOwn(r.inputs, row.id));
            if (index < 0) continue;
            detail.append(action((row.owned ? '继续研发' : '查看下一步') + ' → ' + state.items[key].name,
                () => selectWeapon(key, index), 'port-link lab-next'));
        }
    }

    function showGear(row) {
        note(row.category + ' · ' + row.rarity + '　' + gearStats(row));
        if (row.armor) note('对轻 / 中 / 重甲　' + row.armor.map(n => n + '%').join(' / '));
        if (row.equipped.length) note('已安装在' + row.equipped.join('、') + '。');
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
        if (r.special_item && row.step < state.steps.length - 1) note('最后一步需另备' + r.special_item + ' × 1。');
        const enough = needs(r.items);
        line('资金', state.money + ' / ' + r.money, state.money >= r.money);
        line('魔方', state.cubes + ' / ' + r.cubes, state.cubes >= r.cubes);
        const name = state.steps[row.step];
        const returns = row.returns.length ? '改造后将卸下' + row.returns.join('、') + '并放回背包。' : '';
        if (returns) note(returns);
        button('开始' + name, () => execute('retrofit', {id: row.id, step: row.step + 1},
            row.name + ' · ' + name + '，消耗 ' + r.money + ' 资金、' + r.cubes + ' 魔方、'
            + describe(Object.entries(r.items)) + '。' + returns, '改造'),
            enough && state.money >= r.money && state.cubes >= r.cubes);
    }

    function boxRows() {
        const order = ['白鹰', '皇家', '重樱', '铁血'];
        return Object.entries(state.items)
            .filter(([, item]) => item.is_tech_box && (!boxTarget || hasDrop(item, boxTarget)))
            .map(([id, item]) => ({id, ...item}))
            .sort((a, b) => order.indexOf(a.box_faction) - order.indexOf(b.box_faction) || a.tier - b.tier);
    }

    function renderBoxes() {
        const search = query.value.trim().toLowerCase();
        const rows = boxRows().filter(box => (!filter.value || filter.value === box.brand)
            && (!search || (box.name + box.box_faction).toLowerCase().includes(search)
                || Object.values(box.pools).flat().some(id => state.items[id].name.toLowerCase().includes(search))));
        const current = rows.find(row => row.id === selected) || rows[0];
        selected = current?.id;
        const scroll = list.scrollTop;
        list.replaceChildren();
        if (boxTarget) {
            const target = node('div', 'lab-target', '可开出 ' + state.items[boxTarget].name);
            target.append(action('查看全部', () => {
                boxTarget = null;
                change('boxes', selected);
            }, 'port-link'));
            list.append(target);
        }
        let brand, group;
        for (const row of rows) {
            if (brand !== row.brand) {
                brand = row.brand;
                group = node('div', 'lab-box-rack');
                list.append(node('h3', '', brand + ' · ' + row.box_faction), group);
            }
            const btn = action('', () => {
                selected = row.id;
                drops = null;
                shoppingCount = 1;
                say('');
                for (const el of list.querySelectorAll('.lab-box')) el.setAttribute('aria-pressed', String(el === btn));
                show(row);
            }, 'lab-box');
            btn.dataset.rarity = row.rarity;
            btn.setAttribute('aria-label', row.name + '，持有 ' + row.owned + ' 箱');
            btn.setAttribute('aria-pressed', String(current === row));
            btn.append(gearArt(row), node('b', '', 'T' + row.tier), node('small', '', '×' + row.owned));
            group.append(btn);
        }
        list.scrollTop = scroll;
        show(current);
    }

    function showBox(row) {
        note(row.box_faction + ' · 每箱 ' + row.price + ' 资金　持有 ' + row.owned + ' 箱');
        const chances = node('div', 'lab-rates');
        for (const [rarity, rate] of Object.entries(row.rates)) {
            const mark = node('span', '', rarity + ' ' + rate + '%');
            mark.dataset.rarity = rarity;
            chances.append(mark);
        }
        detail.append(chances);
        if (boxTarget) {
            const wanted = state.items[boxTarget];
            note('寻找 ' + wanted.name + ' · 背包 ' + wanted.owned + ' 件。');
        }
        if (drops) {
            const results = node('section', 'lab-results');
            results.append(node('strong', '', '本次开箱所得'));
            for (const [id, count] of Object.entries(drops)) {
                const item = state.items[id];
                const entry = node('div', 'lab-drop');
                entry.dataset.rarity = item.rarity;
                entry.append(gearArt({id, ...item}), node('span', '', item.name), node('b', '', '×' + count));
                results.append(entry);
            }
            detail.append(results);
        }
        tradeControls(row);
        returnButton();
        const pool = node('details', 'lab-pool');
        const count = Object.values(row.pools).flat().length;
        pool.append(node('summary', '', '查看可开出的装备 · ' + count + ' 款'));
        for (const [rarity, ids] of Object.entries(row.pools)) {
            const group = node('section');
            const label = node('strong', '', rarity + ' · ' + row.rates[rarity] + '% · ' + ids.length + ' 款');
            label.dataset.rarity = rarity;
            group.append(label);
            for (const id of ids) {
                const item = state.items[id];
                const entry = node('div', 'lab-pool-item' + (boxTarget === id ? ' lab-owned' : ''));
                entry.append(node('span', '', item.name), node('small', '', '背包 ' + item.owned));
                group.append(entry);
            }
            pool.append(group);
        }
        detail.append(pool);
        note('每箱随机获得一件装备，百分比表示该稀有度的总概率。');
    }

    function showShop(row) {
        note((row.faction ? row.faction + '商店' : '公共商店') + ' · 每件 ' + row.price + ' 资金，已持有 ' + row.owned + ' 件。');
        if (row.ship) note(row.ship_name + '的近代化改造只需一件。');
        tradeControls(row);
        returnButton();
    }

    function tradeControls(row) {
        const quantity = node('input');
        quantity.type = 'number';
        quantity.min = 1;
        quantity.max = 99;
        quantity.value = shoppingCount;
        quantity.setAttribute('aria-label', row.is_tech_box ? '箱子数量' : '购买数量');
        const controls = line('数量', '1～99');
        controls.append(quantity);
        const buttons = node('div', 'port-inline lab-trade');
        const purchase = action('', () => execute('buy', {id: row.id, count: shoppingCount},
            '购买' + row.name + ' × ' + shoppingCount + '，共 ' + shoppingCount * row.price + ' 资金。', '购买'),
            'port-btn port-primary');
        buttons.append(purchase);
        let open;
        if (row.is_tech_box) {
            const fill = action('全部', () => {
                quantity.value = Math.min(row.owned, 99);
                preview();
            }, 'port-link');
            fill.disabled = !row.owned;
            controls.append(fill);
            open = action('', () => execute('open_box', {id: row.id, count: shoppingCount},
                '开启' + row.name + ' × ' + shoppingCount + '，随机获得 ' + shoppingCount + ' 件装备。', '开箱'),
                'port-btn port-primary');
            buttons.append(open);
        }
        function preview() {
            shoppingCount = quantity.valueAsNumber;
            const valid = Number.isInteger(shoppingCount) && shoppingCount >= 1 && shoppingCount <= 99;
            const money = shoppingCount * row.price;
            purchase.textContent = valid ? '购买 · ' + money + ' 资金' + (money > state.money ? '（不足）' : '') : '数量无效';
            purchase.disabled = !valid || money > state.money;
            if (open) {
                open.textContent = valid ? '开箱 × ' + shoppingCount + (shoppingCount > row.owned ? '（不足）' : '') : '开箱';
                open.disabled = !valid || shoppingCount > row.owned;
            }
        }
        quantity.oninput = preview;
        preview();
        detail.append(buttons);
    }

    filter.onchange = query.oninput = () => {
        selected = null;
        shoppingCount = 1;
        drops = null;
        say('');
        list.scrollTop = 0;
        render();
    };
    try {
        state = await call('research_manager', 'snapshot');
        if (gearKey) {
            if (initialPage === 'boxes' || !state.recipes[gearKey]) findBoxes(gearKey);
            else selectWeapon(gearKey);
        } else change(page, source?.boxId, faction);
    } catch (err) {
        say('无法读取科研区。' + err.message, true);
    }
}
