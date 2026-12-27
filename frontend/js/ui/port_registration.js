// 登记只保存本次草稿。确认购买的永久名额单独写入玩家档案。
import { imagesEnabled } from './game_media.js';
import { call } from '../api.js';
import { node, action, tab, confirmCost } from './port_controls.js';

export async function createRegistration() {
    const [setup, codex] = await Promise.all([
        call('port_manager', 'get_setup'),
        call('codex_manager', 'get_state'),
    ]);
    let faction = setup.factions[0].id;
    let mode = 'new';
    const starters = setup.secretaries || [];
    let veteran = starters[0];
    const starter = () => mode === 'new' ? starters.find(s => s.faction === faction) : veteran;
    const secretary = node('div','port-secretary');
    const skip = node('input');
    skip.type = 'checkbox';
    const skipLabel = node('label','port-help');
    skipLabel.append(skip, node('span','',' 跳过到港指引'));
    let limit = codex.ssr_limit ?? setup.ssr_limit;
    let points = codex.points;
    let cost = codex.next_cost;
    let pending = false;
    const guaranteed = setup.ships.find(ship => ship.id === setup.guaranteed_id);
    const optional = setup.ships.filter(ship => ship !== guaranteed);
    const byId = new Map(optional.map(ship => [ship.id, ship]));
    const drafts = new Map();
    // 切换开局和阵营时各自保留草稿，只提交当前可见的选择。
    function selected() {
        const key = mode === 'new' ? faction : mode;
        if (!drafts.has(key)) drafts.set(key, new Set());
        return drafts.get(key);
    }
    function payload() {
        const result = { mode, faction, ship_ids: [...selected()] };
        if (starter()) {
            result.secretary_id = starter().id;
            result.orientation = mode === 'new' || !skip.checked;
        }
        return result;
    }
    function maxCount() { return mode === 'new' ? 6 : 18; }
    function usedSSR() { return [...selected()].filter(id => byId.get(id).rarity === 'SSR').length; }
    function tickets() { return mode === 'new' && !selected().size; }

    const settings = node('section','port-entry');
    const modes = node('div','port-mode');
    const description = node('p','port-help');
    const factions = node('div','port-factions');
    const budget = node('div','port-budget');
    const warning = node('div','port-message');
    warning.setAttribute('role','status');
    warning.textContent = codex.warning || '';
    settings.append(node('h2','','选择开局'), modes, description, factions, secretary, skipLabel, budget, warning);

    const crew = node('section','port-crew');
    const tools = node('div','port-roster-head');
    const count = node('h2');
    const search = node('input');
    search.type = 'search';
    search.placeholder = '查找舰名或舰种';
    search.setAttribute('aria-label', '查找初始舰娘');
    tools.append(count, search);
    const status = node('div','port-inline');
    const tally = node('span','port-tally');
    tally.setAttribute('role','status');
    const clear = action('清空选择', () => {
        selected().clear();
        updateSelection();
    },'port-link');
    status.append(tally, clear);
    const picked = node('div','port-picked');
    const list = node('div','port-roster');
    crew.append(tools, status, picked, list);
    let finish;
    let locked;
    let visible = [];

    async function buySlot() {
        if (pending || !cost || points < cost) return;
        if (!await confirmCost(`花费 ${cost} 点，永久增加 1 个 SSR 自选名额？返回主菜单也会保留购买结果。`, '确认购买')) return;
        setLocked(true);
        try {
            const result = await call('codex_manager', 'unlock_slot');
            warning.textContent = result.message;
            const fresh = await call('codex_manager', 'get_state');
            limit = fresh.ssr_limit;
            points = fresh.points;
            cost = fresh.next_cost;
            showBudget();
            updateSelection();
        } catch (err) {
            warning.textContent = '未能确认名额，请重新打开登记表核对。' + (err?.message || err);
        } finally {
            setLocked(false);
        }
    }

    function showBudget() {
        const buy = action(cost ? `增加 1 个名额 · ${cost} 点` : '名额已全开', buySlot);
        buy.disabled = !cost || points < cost;
        budget.replaceChildren(node('span','',`成就点 ${points}　SSR 上限 ${limit}`), buy);
    }

    function setLocked(value) {
        pending = value;
        locked.inert = value;
    }

    function updateSelection() {
        const chosen = selected();
        const remaining = limit - usedSSR();
        tally.textContent = `已选 ${chosen.size}/${maxCount()}　SSR 剩余 ${remaining}/${limit}`;
        clear.disabled = !chosen.size;
        finish.textContent = tickets() ? '领取 20 张券并入港' : `确认入港 · ${chosen.size + (guaranteed ? 1 : 0) + (starter() ? 1 : 0)} 人`;
        for (const {ship, btn} of visible) {
            const active = chosen.has(ship.id);
            const disabled = !active && (chosen.size >= maxCount() || (ship.rarity === 'SSR' && !remaining));
            btn.disabled = disabled;
            btn.setAttribute('aria-pressed', String(active));
            btn.title = disabled ? (chosen.size >= maxCount() ? '自选人数已满' : 'SSR 名额已满') : '';
        }
        picked.replaceChildren();
        if (!chosen.size) {
            picked.append(node('span','port-help',tickets() ?
                '不选人可领 20 张立即建造券，入港后在「造船」使用。' : '可从所有阵营自选至多 18 人，空名单不发券。'));
        }
        for (const id of chosen) {
            const ship = byId.get(id);
            const remove = action(`${ship.name} ×`, () => {
                chosen.delete(id);
                updateSelection();
                list.querySelector(`[data-id="${CSS.escape(id)}"]`)?.focus();
            },'port-chip');
            remove.setAttribute('aria-label',`移除${ship.name}`);
            picked.append(remove);
        }
    }

    function showList() {
        const keyword = search.value.trim().toLowerCase();
        const candidates = optional.filter(ship => ship.id !== starter()?.id &&
            (mode === 'veteran' || ship.faction === faction) &&
            [ship.name, ship.ship_type, ship.faction, ship.rarity, ship.id]
                .some(value => String(value).toLowerCase().includes(keyword)));
        count.textContent = (mode === 'new' ? faction : '全阵营') + ` · ${candidates.length} 人`;
        visible = [];
        list.replaceChildren();
        for (const ship of candidates) {
            const btn = action('', () => {
                const chosen = selected();
                if (!chosen.delete(ship.id)) chosen.add(ship.id);
                updateSelection();
            },'port-ship');
            btn.dataset.id = ship.id;
            if (ship.avatar && imagesEnabled()) {
                const avatar = node('img');
                avatar.alt = '';
                avatar.src = ship.avatar.replace(/^frontend\//, '');
                avatar.loading = 'lazy';
                btn.append(avatar);
            }
            const label = node('span');
            label.append(node('strong','',ship.name),
                node('small','', [mode === 'veteran' && ship.faction,ship.ship_type].filter(Boolean).join(' · ')));
            btn.append(label,node('span',`port-grade port-${ship.rarity}`,ship.rarity));
            visible.push({ship,btn});
            list.append(btn);
        }
        if (!candidates.length) list.append(node('p','port-help',!keyword && starter() ? '本阵营其余舰娘已随开局赠送，可以直接入港。' : '没有符合条件的舰娘。'));
        list.scrollTop = 0;
        updateSelection();
    }

    function changeMode(next, target) {
        mode = next;
        faction = target;
        search.value = '';
        showModes();
        showList();
    }

    function showModes() {
        const first = mode === 'new';
        modes.replaceChildren(...[['new','新手开荒'],['veteran','老手开荒']].map(([id,name]) =>
            tab(name,mode === id,() => {
                changeMode(id, faction);
                modes.querySelector('[aria-pressed="true"]').focus({preventScroll:true});
            })));
        description.textContent = first ? '开放一座阵营港区，自带宿舍、厨房和活动室。可自选 1～6 人或不选人领券。'
            : '开放全部阵营港区和宿舍，可跨阵营自选 0～18 人。功能房需要自行建设。';
        if (guaranteed) description.textContent += ` 额外赠送茗（${guaranteed.name}），不占自选人数和 SSR 名额。`;
        factions.hidden = !first;
        secretary.replaceChildren();
        skipLabel.hidden = first || !starter();
        if (starter()) {
            description.textContent = first ? '开放本阵营港区，可另选至多 6 人，留空领 20 张券。'
                : '开放全部阵营港区，可另选至多 18 人。';
            description.textContent += ' 初始秘书舰和茗免费入港，不占人数和 SSR 名额。';
            secretary.append(node('strong','', first ? '初始秘书舰 · ' + starter().name : '选择初始秘书舰'));
            if (!first) {
                const choices = node('div','port-factions');
                for (const ship of starters) {
                    const btn = tab(ship.name, veteran === ship, () => {
                        veteran = ship;
                        selected().delete(ship.id);
                        showModes();
                        showList();
                        secretary.querySelector('[aria-pressed="true"]').focus({preventScroll:true});
                    });
                    btn.title = ship.faction + ' · ' + ship.ship_type + ' · ' + ship.rarity;
                    choices.append(btn);
                }
                secretary.append(choices);
            }
        }
        factions.replaceChildren(...setup.factions.map(f =>
            tab(`${f.name} · ${optional.filter(s => s.faction === f.id && !starters.some(t => t.id === s.id)).length}`, faction === f.id, () => {
                changeMode('new', f.id);
                factions.querySelector('[aria-pressed="true"]').focus({preventScroll:true});
            })));
    }

    search.oninput = showList;
    showModes();
    showBudget();
    function attach(screen, personal, finishButton) {
        locked = screen;
        finish = finishButton;
        personal.append(settings);
        screen.append(crew);
        showList();
    }
    return { attach, payload, updateSelection };
}
