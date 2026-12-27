// 全港、演习和出击都用同一套舰装栏。这里选中的舰娘与港区当前互动对象相互独立。
import { call } from '../api.js';
import { node, action } from './port_controls.js';
import { setGameImage } from './game_media.js';
import { renderShipGearTab } from './ship_gear.js';

// 入队按钮可能因满编而禁用。舰装按钮与它并列，避免点换装时同时增减成员。
export function withLoadoutButton(pick, ship, edit) {
    if (ship.id.startsWith('drill_')) return pick;
    const card = node('div', 'fd-member');
    const gear = action('舰装', () => edit(ship), 'fd-gear');
    gear.dataset.shipId = ship.id;
    gear.title = '为' + ship.name + '更换舰装';
    gear.setAttribute('aria-label', gear.title);
    gear.setAttribute('aria-haspopup', 'dialog');
    card.append(pick, gear);
    return card;
}

export function openFleetLoadout(refresh, shipId = null) {
    if (document.querySelector('.fleet-loadout[open]')) return Promise.resolve(false);
    const dialog = node('dialog', 'port-panel fleet-loadout');
    dialog.setAttribute('aria-label', '舰装管理');
    const header = node('header', 'fl-header');
    const title = node('strong', '', '舰装管理');
    const count = node('span', 'fl-count');
    const back = action('[返回]', close, 'port-link');
    back.autofocus = true;
    header.append(title, count, node('span', 'fl-hint', '换装立即生效，卸下的装备退回背包。'), back);
    const body = node('div', 'fl-body');
    const side = node('section', 'fl-side');
    const fields = node('div', 'fl-fields');
    const search = node('input'), faction = node('select');
    search.type = 'search';
    search.placeholder = '舰名或舰种';
    search.setAttribute('aria-label', '搜索舰名或舰种');
    faction.setAttribute('aria-label', '筛选阵营');
    fields.append(search, faction);
    const list = node('div', 'fl-list');
    list.setAttribute('aria-label', '已入港舰娘');
    const empty = node('p', 'gear-muted');
    const content = node('section', 'fl-detail', '正在读取已入港名单……');
    side.append(fields, list);
    body.append(side, content);
    dialog.append(header, body);

    let roster = [], selected = shipId, changed = false, busy = false, finish;
    const done = new Promise(resolve => { finish = resolve; });
    const entries = new Map();
    function setBusy(active) {
        busy = side.inert = back.disabled = active;
    }
    function close() {
        if (busy || !dialog.open) return;
        dialog.close();
        dialog.remove();
        finish(changed);
        if (changed) refresh?.();
    }
    function filter() {
        const query = search.value.trim().toLowerCase();
        let total = 0;
        for (const ship of roster) {
            const entry = entries.get(ship.id);
            entry.hidden = Boolean(faction.value && ship.faction !== faction.value)
                || !(ship.name + ' ' + ship.type).toLowerCase().includes(query);
            if (!entry.hidden) total++;
        }
        count.textContent = total + ' / ' + roster.length + ' 艘';
        empty.hidden = total > 0;
        empty.textContent = roster.length ? '没有匹配的舰娘。' : '暂无已入港舰娘。';
    }
    function choose(ship) {
        if (busy) return;
        selected = ship.id;
        for (const [id, entry] of entries) entry.setAttribute('aria-pressed', String(id === selected));
        content.replaceChildren();
        content.scrollTop = 0;
        renderShipGearTab(content, ship, async () => {
            // 研发、训练、改造及图纸合成可能改变舰种、库存或入港名单。
            changed = true;
            await loadRoster(false);
        }, {
            setBusy,
            equipped(state) {
                changed = true;
                if (!state) return;
                const entry = entries.get(ship.id);
                if (entry) entry.querySelector('.fl-worn').textContent = worn(state.slots.filter(s => s.item).length, state.slots.length);
            },
        });
    }
    function worn(amount, capacity) {
        return amount + '/' + capacity;
    }
    function member(ship) {
        const entry = action('', () => choose(ship), 'fl-member');
        entry.dataset.shipId = ship.id;
        entry.setAttribute('aria-pressed', String(ship.id === selected));
        const portrait = node('span', 'fd-symbol', ship.type);
        portrait.setAttribute('aria-hidden', 'true');
        if (ship.avatar) {
            const image = node('img');
            image.alt = '';
            image.loading = 'lazy';
            image.onerror = () => image.remove();
            setGameImage(image, ship.avatar);
            portrait.append(image);
        }
        const identity = node('span', 'fl-identity', ship.name);
        identity.append(node('small', '', [ship.faction, ship.type, 'Lv.' + ship.level].filter(Boolean).join(' · ')));
        const installed = node('span', 'fl-worn', worn(ship.equipped, ship.capacity));
        installed.title = '已装备 / 总栏位';
        entry.append(portrait, identity, installed);
        return entry;
    }
    async function loadRoster(initial) {
        try {
            const rows = await call('research_manager', 'gear_roster');
            if (!dialog.open) return;
            if (!Array.isArray(rows)) throw Error(rows?.message || '名单无效');
            roster = rows;
            const previous = faction.value, scroll = list.scrollTop;
            const groups = [...new Set(roster.map(ship => ship.faction).filter(Boolean))];
            faction.replaceChildren(new Option('全部阵营', ''), ...groups.map(name => new Option(name, name)));
            faction.value = groups.includes(previous) ? previous : '';
            entries.clear();
            for (const ship of roster) entries.set(ship.id, member(ship));
            list.replaceChildren(...entries.values(), empty);
            filter();
            list.scrollTop = scroll;
            const target = selected ? roster.find(ship => ship.id === selected) : roster[0];
            if (!target) {
                content.textContent = roster.length ? '这名舰娘已不在港区，请重新选择。' : '有舰娘入港后即可管理舰装。';
            } else if (initial) {
                choose(target);
                entries.get(target.id).scrollIntoView({block: 'nearest'});
            }
        } catch (error) {
            if (!dialog.open) return;
            list.replaceChildren(node('p', 'gear-error', '无法读取名单。' + error.message),
                action('重试', () => loadRoster(initial)));
            if (initial) content.replaceChildren();
        }
    }
    search.oninput = faction.onchange = () => { filter(); list.scrollTop = 0; };
    dialog.oncancel = event => { event.preventDefault(); close(); };
    dialog.onkeydown = event => {
        event.stopPropagation();
        if (event.key === 'Enter' && event.repeat) event.preventDefault();
    };
    document.body.append(dialog);
    dialog.showModal();
    loadRoster(true);
    return done;
}
