// 港区建设与造船共用一份后端快照。前端只展示实际候选、费用和剩余游戏时间。
import { call } from '../api.js';
import { node, action, tab, confirmCost } from './port_controls.js';

const buildingHints = {
    port: '开通阵营港区，解锁宿舍建设。',
    dorm: '安排舰娘入住，开放本阵营造船与商店。',
    kitchen: '开放烹饪和共同用餐。',
    hall: '开放聚会与演奏。',
    lounge: '提供休息与小睡的场所。',
};

function built(faction, id) {
    return Boolean(faction.buildings.find(b => b.id === id)?.built);
}

function showDuration(minutes) {
    const hours = Math.floor(minutes / 60);
    return (hours ? hours + ' 小时 ' : '') + (minutes % 60 ? minutes % 60 + ' 分钟' : '');
}

export async function openPort(view, refresh, openResearch, initialRegion = null) {
    if (document.getElementById('port_operations')) return;
    const dialog = node('dialog', 'port-panel');
    dialog.id = 'port_operations';
    dialog.setAttribute('aria-label', '港区管理');
    const header = node('header', 'port-top');
    const nav = node('div', 'port-inline');
    const summary = node('div', 'port-wallet');
    const message = node('div', 'port-message');
    message.setAttribute('role', 'status');
    const content = node('section', 'port-content');
    let state;
    let factionId;
    let poolId;
    let busy = false;
    let dirty = false;

    function close() {
        if (busy) return;
        dialog.close();
        dialog.remove();
    }
    header.append(nav, action('[返回]', close, 'port-link'));
    dialog.oncancel = event => { event.preventDefault(); close(); };
    dialog.onkeydown = event => {
        event.stopPropagation();
        if (event.key === 'Enter' && event.repeat) event.preventDefault();
    };
    dialog.append(header, summary, message, content);
    document.body.append(dialog);
    dialog.showModal();

    async function sync(method, ...args) {
        if (busy) return;
        busy = true;
        summary.inert = content.inert = nav.inert = true;
        message.textContent = method ? '正在办理…' : '正在读取港区…';
        try {
            if (method) {
                const result = await call('port_manager', method, ...args);
                message.textContent = result.message || (result.success ? '已办理。' : '未能办理。');
                dirty = result.success;
            } else message.textContent = '';
            state = await call('port_manager', 'get_state');
            if (dirty) {
                await refresh();
                dirty = false;
            }
            render();
            dialog.scrollTop = 0;
        } catch (err) {
            // 提交后若读取失败，不允许用旧余额或旧候选重试同一次操作。
            message.textContent = '港区状态尚未核实。' + (err?.message || err);
            content.replaceChildren(action('重新读取', () => sync()));
            summary.replaceChildren();
            nav.replaceChildren(node('strong', '', '港区管理'));
        } finally {
            busy = false;
            summary.inert = content.inert = nav.inert = false;
        }
    }

    function switchTo(next) {
        view = next;
        message.textContent = '';
        render();
        dialog.scrollTop = 0;
        nav.querySelector('[aria-pressed=true]').focus({preventScroll:true});
    }

    function render() {
        nav.replaceChildren(...[['buildings', '港区建设'], ['shipyard', '造船']].map(([id, name]) =>
            tab(name, view === id, () => switchTo(id))));
        const claim = action(state.can_claim_supply ? '领取今日补给' : '今日无待领补给', () => sync('claim_supply'));
        claim.disabled = !state.can_claim_supply;
        summary.replaceChildren(
            node('span', 'port-cash', `资金 ${state.money}`),
            node('span', 'port-gems', `钻石 ${state.diamonds}`),
            node('span', 'port-cubes', `心智魔方 ${state.cubes}`),
            node('span', '', `立即建造券 ${state.tickets}`),
            node('span', '', `已入港 ${state.owned_count} 人`), claim);
        content.replaceChildren();
        if (view === 'buildings') showDistrict();
        else showShipyard();
    }

    function showDistrict() {
        const current = state.factions.find(f => f.id === factionId)
            || state.factions.find(f => f.region === initialRegion)
            || state.factions.find(f => built(f, 'dorm')) || state.factions[0];
        factionId = current.id;
        const picks = node('div', 'port-districts');
        for (const f of state.factions) {
            const btn = tab(f.name, f === current, () => {
                factionId = f.id;
                message.textContent = '';
                render();
                content.querySelector('[aria-pressed=true]').focus({preventScroll:true});
            });
            const description = !built(f,'port') ? '未开港' : !built(f,'dorm') ? '待建宿舍' : `${f.owned}/${f.count} 人`;
            btn.append(node('small', '', description));
            picks.append(btn);
        }
        const title = node('div', 'port-inline');
        title.append(node('h2', '', current.name + '港区'));
        if (built(current, 'port') && built(current, 'dorm')) {
            title.append(action('阵营商店', () => {
                close();
                openResearch(refresh, current.id);
            }));
        }
        content.append(picks, title,
            node('p', 'port-help', '先开港，再建宿舍。两者齐备后开放阵营商店，本阵营尚未入港的舰娘可参与建造。'));
        for (const building of current.buildings) {
            const row = node('div', 'port-facility');
            const name = node('div');
            name.append(node('strong', '', building.name),
                node('small', '', buildingHints[building.id] || ''));
            row.append(name);
            if (building.built) row.append(node('span', 'port-built', '已建成'));
            else if (!building.available) row.append(node('span', 'port-help',
                built(current, 'port') ? '请先建设宿舍' : '请先开港'));
            else {
                const controls = node('div', 'port-inline');
                for (const [currency, label] of [['money','资金'],['diamonds','钻石']]) {
                    if (!(building[currency] > 0)) continue;
                    const price = `${building[currency]} ${label}`;
                    const btn = action(price, async () => {
                        if (await confirmCost(`使用 ${price} 建设${current.name}的${building.name}？`, '确认建设'))
                            await sync('build', current.id, building.id, currency);
                    });
                    btn.setAttribute('aria-label', `${building.name}，花费 ${price}`);
                    btn.disabled = state[currency] < building[currency];
                    controls.append(btn);
                }
                row.append(controls);
            }
            content.append(row);
        }
    }

    function showShipyard() {
        const pool = state.pools.find(p => p.id === poolId)
            || state.pools.find(p => p.id === 'ticket' && state.tickets)
            || state.pools.find(p => p.count) || state.pools[0];
        poolId = pool.id;
        const tabs = node('div', 'port-pools');
        for (const p of state.pools) {
            const btn = tab(p.name, p === pool, () => {
                poolId = p.id;
                message.textContent = '';
                render();
                content.querySelector('[aria-pressed=true]').focus({preventScroll:true});
            });
            btn.append(node('small', '', `${p.count} 人可建造`));
            tabs.append(btn);
        }
        const ticket = pool.id === 'ticket';
        const price = ticket ? '立即建造券 1 张' : `资金 ${pool.money} · 心智魔方 ${pool.cubes}`;
        const budget = node('div','port-inline port-order');
        const insufficient = ticket ? !state.tickets : state.money < pool.money || state.cubes < pool.cubes;
        const create = action(ticket ? '立即建造' : '开始建造', async () => {
            const prompt = `消耗${price}，从${pool.count} 人中随机建造 1 人。` +
                (ticket ? '建成后直接入港。' : '建成后需在造船页领取。');
            if (await confirmCost(prompt, '确认建造')) await sync('construct', pool.id);
        },'port-btn port-primary');
        create.disabled = !pool.count || insufficient;
        budget.append(node('strong', '', price), create);
        content.append(tabs, budget);
        if (!pool.count) {
            content.append(node('p','port-help','当前没有候选。已入港、建造中和待领取的舰娘不会重复出现。'),
                action('前往开通其他阵营', () => switchTo('buildings')));
        } else {
            if (insufficient) content.append(node('p', 'port-help', ticket ? '没有可用的立即建造券。' : '资金或心智魔方不足。'));
            const odds = node('div', 'port-inline');
            odds.append(node('span','port-help','稀有度概率'));
            for (const [rarity, value] of Object.entries(pool.odds)) {
                if (Number(value) > 0) odds.append(node('span',`port-${rarity}`,`${rarity} ${Number(Number(value).toFixed(2))}%`));
            }
            const names = node('details','port-candidates');
            names.append(node('summary','',`查看可建造名单 · ${pool.count} 人`));
            const list = node('div', 'port-candidates-list');
            for (const ship of pool.candidates) {
                const entry = node('div');
                entry.append(node('span',`port-grade port-${ship.rarity}`,ship.rarity),
                    node('strong','',ship.name), node('small','',
                        [ship.faction, ship.ship_type, !ticket && ship.minutes && showDuration(ship.minutes)]
                            .filter(Boolean).join(' · ')));
                list.append(entry);
            }
            names.append(list);
            content.append(odds, names);
        }
        content.append(node('h2', '', '建造订单'));
        if (!state.orders.length) content.append(node('p', 'port-help', '暂无订单。立即建造券获得的舰娘会直接入港。'));
        for (const order of state.orders) {
            const row = node('div', 'port-facility');
            const label = node('div');
            label.append(node('span', `port-grade port-${order.rarity}`,order.rarity),
                node('strong', '', order.name), node('small', '', order.faction));
            row.append(label, order.ready ? action('领取', () => sync('claim',order.id)) :
                node('span','port-help', '剩余 ' + showDuration(order.remaining)));
            content.append(row);
        }
    }

    await sync();
}
