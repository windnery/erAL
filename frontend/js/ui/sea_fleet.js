// 出击编队只维护本次选择。确认后由海域面板带上原来的版本号提交，避免误改其他存档。
import { action, node } from './port_controls.js';
import { setGameImage } from './game_media.js';
import { openFleetLoadout, withLoadoutButton } from './fleet_loadout.js';

const hasOil = ship => Number.isInteger(ship.oil) && ship.oil > 0;

export function seaFleetDraft({ roster, formation, rows, capacity, oil }) {
    // 海域名单来自后端已入港舰娘。即使传入演习编队，也不带入借用的教练舰。
    const ships = new Map(roster.filter(s => rows.includes(s.row) && !s.id.startsWith('drill_'))
        .map(ship => [ship.id, ship]));
    const picked = new Set();
    const rowShips = row => [...picked].map(id => ships.get(id)).filter(ship => ship.row === row);
    const canAdd = ship => hasOil(ship) && rowShips(ship.row).length < capacity;
    function assign(ids) {
        picked.clear();
        for (const id of ids) {
            const ship = ships.get(id);
            if (ship && canAdd(ship)) picked.add(id);
        }
    }
    function toggle(id) {
        const ship = ships.get(id);
        if (ship && !picked.delete(id) && canAdd(ship)) picked.add(id);
    }
    function summary() {
        const ids = [...picked];
        const cost = ids.reduce((sum, id) => sum + ships.get(id).oil, 0);
        const missing = rows.filter(row => !rowShips(row).length);
        const absent = missing.filter(row => ![...ships.values()].some(s => s.row === row && hasOil(s)));
        let hint = '按选择顺序站位，点击已选舰娘可移除。';
        if (absent.length) hint = '港区缺少可出击的' + absent.join('、') + '舰娘。';
        else if (missing.length) hint = missing.join('、') + (missing.length > 1 ? '各' : '') + '需 1～' + capacity + ' 艘舰娘。';
        else if (cost > oil) hint = '出击还差 ' + (cost - oil) + ' 石油，仍可确认编队。';
        else if (ids.length === rows.length * capacity) hint = '两排已满，点击已选舰娘移除后再换人。';
        return { ids, cost, valid: !missing.length, hint };
    }
    function matches(ship, filter, keyword) {
        return (!filter || ship.row === filter)
            && (ship.name + ' ' + ship.type).toLowerCase().includes(keyword.trim().toLowerCase());
    }
    assign(formation);
    return { ships, rowShips, canAdd, assign, toggle, summary, matches };
}

function shipButton(ship, inSlot, toggle) {
    const button = action('', () => toggle(ship), 'fd-pick');
    button.dataset.shipId = ship.id;
    const portrait = node('span', 'fd-symbol', ship.type);
    portrait.setAttribute('aria-hidden', 'true');
    if (ship.avatar) {
        const image = node('img');
        image.alt = '';
        if (!inSlot) image.loading = 'lazy';
        image.onerror = () => image.remove();
        setGameImage(image, ship.avatar);
        portrait.append(image);
    }
    const label = node('span', 'sf-name', ship.name);
    const detail = node('small', 'sf-detail');
    detail.append(node('span', '', `${ship.type} Lv.${ship.level}`),
        node('span', '', '油耗 ' + (hasOil(ship) ? ship.oil : '未知')));
    label.append(detail);
    const badge = node('small', 'sf-badge', inSlot ? '移除' : ship.row);
    button.append(portrait, label, badge);
    if (inSlot) {
        button.title = '移除' + ship.name;
        button.setAttribute('aria-label', `移除${ship.row}${ship.name}，${ship.type}，等级 ${ship.level}，油耗 ${ship.oil}`);
    }
    return { button, badge };
}

export function pickSeaFleet(state, reloadFleet) {
    if (document.querySelector('.sea-fleet[open]')) return Promise.resolve(null);
    let draft = seaFleetDraft(state), reloading = false;
    const dialog = node('dialog', 'fleet-drill sea-fleet');
    dialog.setAttribute('aria-label', '出击编队');
    const header = node('header', 'fd-top');
    const title = node('strong', 'fd-title', '出击编队');
    // 打开时不自动聚焦搜索框，避免手机键盘挡住名单。
    title.tabIndex = -1;
    title.autofocus = true;
    const budget = node('span', 'sf-budget');
    budget.setAttribute('aria-live', 'polite');
    header.append(title, node('span', 'fd-tip', '演习与出击共用编队'), budget);

    const slots = node('div', 'fd-fleet');
    const tools = node('div', 'sf-tools');
    const search = node('input');
    search.type = 'search';
    search.placeholder = '搜索舰名或舰种';
    search.setAttribute('aria-label', search.placeholder);
    const filters = node('div', 'fd-tabs');
    const count = node('span', 'fd-tip');
    const recommend = action('推荐编队', () => { draft.assign(state.recommended); refresh(); });
    const clear = action('清空', () => { draft.assign([]); refresh(); });
    tools.append(search, filters, count, recommend, clear);
    const list = node('div', 'fd-list');
    list.setAttribute('aria-label', '已入港舰娘');
    const empty = node('span', 'sf-empty', '没有匹配的舰娘。');
    const candidates = new Map();
    let filter = '';
    for (const row of ['', ...state.rows]) {
        const tab = action(row || '全部', () => {
            filter = row;
            filterShips();
        });
        tab.dataset.row = row;
        filters.append(tab);
    }
    search.oninput = filterShips;
    // 搜索与增减成员时保留同一组候选按钮，不重载头像或丢失键盘焦点、滚动位置。
    function buildCandidates() {
        candidates.clear();
        list.replaceChildren();
        for (const ship of draft.ships.values()) {
            const entry = shipButton(ship, false, () => {
                draft.toggle(ship.id);
                refresh();
            });
            entry.card = withLoadoutButton(entry.button, ship, editGear);
            candidates.set(ship.id, entry);
            list.append(entry.card);
        }
        list.append(empty);
    }
    function filterShips() {
        let shown = 0;
        for (const tab of filters.children) tab.setAttribute('aria-pressed', String(tab.dataset.row === filter));
        for (const [id, { card }] of candidates) {
            card.hidden = !draft.matches(draft.ships.get(id), filter, search.value);
            if (!card.hidden) shown++;
        }
        count.textContent = shown + ' 艘';
        empty.hidden = shown > 0;
        list.scrollTop = 0;
    }

    const footer = node('footer', 'fd-foot');
    const hint = node('span', 'sf-hint');
    hint.setAttribute('role', 'status');
    // 后台 WebView 可能暂停渲染，不依赖下一帧的 close 事件传回选择。
    let finish;
    const result = new Promise(resolve => { finish = resolve; });
    function close(ids = null) {
        if (!dialog.open) return;
        dialog.close();
        dialog.remove();
        finish(ids);
    }
    dialog.oncancel = event => { event.preventDefault(); if (!reloading) close(); };
    const cancel = action('取消', () => close());
    const retry = action('重新读取', reload);
    retry.hidden = true;
    const confirm = action('确认编队', () => {
        const choice = draft.summary();
        if (!choice.valid || !dialog.open) return;
        close(choice.ids);
    }, 'port-btn port-primary');
    footer.append(hint, retry, cancel, confirm);
    dialog.append(header, slots, tools, list, footer);

    async function editGear(ship) {
        if (reloading || !await openFleetLoadout(null, ship.id) || !dialog.open) return;
        await reload();
    }
    async function reload() {
        const scroll = list.scrollTop;
        const ids = draft.summary().ids;
        reloading = dialog.inert = true;
        try {
            // 装备立即生效。重算最新名单和油耗，仍用本窗口的选人次序，确认前不写回编队。
            const latest = await reloadFleet();
            if (!latest || latest.battle || latest.port_choice) return close();
            state = latest;
            draft = seaFleetDraft({...state, formation: ids});
            retry.hidden = true;
            slots.inert = tools.inert = list.inert = false;
            buildCandidates();
            filterShips();
            refresh();
            list.scrollTop = scroll;
        } catch (error) {
            // 未能核对最新油耗时，保留草稿供重试，禁止用旧报价强行提交。
            slots.inert = tools.inert = list.inert = confirm.disabled = true;
            retry.hidden = false;
            hint.textContent = '未能更新编队，请重新读取。' + error.message;
            hint.classList.add('sf-warning');
        } finally {
            reloading = dialog.inert = false;
        }
    }

    function refresh() {
        const { ids, cost, valid, hint: message } = draft.summary();
        slots.replaceChildren();
        for (const row of state.rows) {
            const selected = draft.rowShips(row);
            const group = node('div', 'fd-group');
            const heading = node('div', 'fd-row-title', row);
            heading.append(node('small', '', selected.length + '/' + state.capacity));
            const line = node('div', 'fd-slots');
            for (let i = 0; i < state.capacity; i++) {
                const ship = selected[i];
                if (!ship) {
                    line.append(node('span', 'fd-empty', '空位 ' + (i + 1)));
                    continue;
                }
                const { button } = shipButton(ship, true, () => {
                    draft.toggle(ship.id);
                    refresh();
                    const candidate = candidates.get(ship.id);
                    // 筛选隐藏了对应候选时回到当前分类，避免手机误弹出搜索键盘。
                    (candidate.card.hidden ? filters.querySelector('[aria-pressed="true"]') : candidate.button).focus();
                });
                line.append(withLoadoutButton(button, ship, editGear));
            }
            group.append(heading, line);
            slots.append(group);
        }
        for (const [id, { button, badge }] of candidates) {
            const ship = draft.ships.get(id);
            const selected = ids.includes(id);
            button.setAttribute('aria-pressed', String(selected));
            button.disabled = !selected && !draft.canAdd(ship);
            button.title = !hasOil(ship) ? '油耗资料不完整，暂时不能出击'
                : button.disabled ? ship.row + '已满，请先移除一艘' : (selected ? '移除' : '加入') + ship.name;
            badge.textContent = selected ? '已选' : ship.row;
        }
        budget.textContent = '出击油耗 ' + cost + '　持有石油 ' + state.oil;
        budget.classList.toggle('sf-warning', cost > state.oil);
        hint.textContent = message;
        hint.classList.toggle('sf-warning', !valid || cost > state.oil);
        clear.disabled = !ids.length;
        confirm.disabled = !valid;
    }
    buildCandidates();
    filterShips();
    refresh();
    dialog.onkeydown = event => {
        event.stopPropagation();
        if (event.key === 'Enter' && event.repeat) event.preventDefault();
    };
    document.body.append(dialog);
    dialog.showModal();
    return result;
}
