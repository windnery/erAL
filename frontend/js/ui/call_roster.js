// 远程选择本局已入港的舰娘，保留主界面当前互动对象。时间仅在主动等候时推进。
import { call } from '../api.js';
import { setGameImage } from './game_media.js';
import { action, node, tab } from './port_controls.js';

const active = ship => ship.call_status === 'travel' || ship.call_status === 'arrived';
const rank = ship => active(ship) ? 0 : ship.call_available ? 1 : 2;
const normalize = value => value.normalize('NFKC').toLowerCase().replace(/\s+/g, '');

export function callChoices(ships, keyword, filter) {
    const term = normalize(keyword);
    return ships.filter(ship =>
        (filter !== 'available' || ship.call_available) && (filter !== 'active' || active(ship)) &&
        [ship.name, ship.id, ship.faction, ship.ship_type].some(text => normalize(text || '').includes(term))
    ).sort((a, b) => rank(a) - rank(b));
}

function statusText(ship) {
    if (ship.call_status === 'travel') return '赴约途中 · 还需 ' + ship.call_eta + ' 分钟';
    if (ship.call_status === 'arrived') return '已到达 · 还会停留 ' + ship.call_remaining + ' 分钟';
    return ship.call_available ? '预计 ' + ship.call_eta + ' 分钟到达' : ship.call_reason;
}

export async function openCallRoster(callbacks) {
    if (document.querySelector('.call-roster[open]')) return;
    const dialog = node('dialog', 'port-panel call-roster');
    dialog.setAttribute('aria-label', '呼叫舰娘');
    const header = node('header', 'call-header');
    const place = node('span');
    const back = action('[返回]', close, 'port-link');
    back.autofocus = true;
    header.append(node('strong', '', '呼叫舰娘'), place, back);
    const tools = node('div', 'call-tools');
    const search = node('input');
    search.type = 'search';
    search.placeholder = '搜索舰名、阵营或舰种';
    search.setAttribute('aria-label', search.placeholder);
    const filters = node('div', 'call-filters');
    tools.append(search, filters);
    const hint = node('div', 'port-help');
    const message = node('div', 'call-message', '正在读取名单…');
    message.setAttribute('role', 'status');
    const list = node('div', 'call-list');
    dialog.append(header, tools, hint, message, list);
    let state, busy = false, filter = 'all';

    function close() {
        if (busy) return;
        dialog.close();
        dialog.remove();
    }

    function row(ship) {
        const item = node('div', 'call-row');
        item.dataset.shipId = ship.id;
        item.dataset.state = active(ship) ? 'active' : ship.call_available ? 'ready' : 'busy';
        const identity = node('div', 'call-identity');
        if (ship.avatar) {
            const avatar = node('img', 'juus-contact-avatar');
            avatar.alt = '';
            avatar.loading = 'lazy';
            avatar.onerror = () => avatar.remove();
            setGameImage(avatar, ship.avatar);
            identity.append(avatar);
        }
        const label = node('div');
        label.append(node('strong', '', ship.name), node('div', 'port-help', ship.faction + ' · ' + ship.ship_type));
        identity.append(label);
        const status = node('span', 'call-state', statusText(ship));
        if (ship.fatigue) {
            const warning = '疲倦将消耗体力和气力各 ' + ship.fatigue +
                (ship.fatigue >= state.stamina ? '，体力耗尽后将强制休息并结算当日工作。' : '。');
            status.append(node('small', '', warning));
        }
        const actions = node('div', 'call-actions');
        function operation(key, text, primary) {
            const button = action(text, () => send(key, ship), primary ? 'port-btn port-primary' : 'port-btn');
            button.setAttribute('aria-label', text + ' · ' + ship.name);
            actions.append(button);
            return button;
        }
        if (active(ship)) {
            if (ship.call_status === 'travel') operation('wait', '原地等候', true);
            operation('cancel', '取消呼叫');
        } else {
            operation('call', '呼叫', ship.call_available).disabled = !ship.call_available;
        }
        item.append(identity, status, actions);
        return item;
    }

    function render() {
        const ships = state.ships;
        filters.replaceChildren();
        const counts = {all: ships.length, available: ships.filter(s => s.call_available).length,
            active: ships.filter(active).length};
        for (const [key, label] of Object.entries({all: '全部', available: '可呼叫', active: '赴约中'})) {
            filters.append(tab(label + ' ' + counts[key], filter === key, () => {
                filter = key;
                render();
                filters.querySelector('[aria-pressed=true]').focus({preventScroll: true});
            }));
        }
        const choices = callChoices(ships, search.value, filter);
        list.replaceChildren(...choices.map(row));
        if (!choices.length) {
            const text = !ships.length ? '暂无已入港舰娘' : search.value ? '未找到符合条件的舰娘' :
                filter === 'active' ? '当前没有赴约安排' : '暂时无人可以赴约，请在「全部」查看原因。';
            list.append(node('div', 'call-empty', text));
        }
        list.scrollTop = 0;
    }

    async function load(notice = '') {
        try {
            const result = await call('juus_manager', 'get_call_roster');
            if (!dialog.open) return;
            if (!Array.isArray(result?.ships)) throw new Error(result?.message || '名单读取失败。');
            state = result;
            place.textContent = '会合地点　' + state.location;
            hint.textContent = state.destination.region === 'home'
                ? '指挥官家有门禁，请前往公共场所再呼叫。'
                : '呼叫不耗时，可原地等候或继续行动。到达后停留 ' + state.wait_minutes + ' 分钟，离开此处会取消约定。';
            message.textContent = notice;
            search.disabled = false;
            render();
        } catch (error) {
            state = null;
            search.disabled = true;
            filters.replaceChildren();
            list.replaceChildren();
            message.textContent = [notice, error.message].filter(Boolean).join(' ');
            message.append(action('重试', () => load(), 'port-link'));
        }
    }

    async function send(key, ship) {
        if (busy || !state) return;
        busy = true;
        list.inert = tools.inert = back.disabled = true;
        try {
            const result = await callbacks.doCmd('call_ship', {
                action: key, id: ship.id, destination: state.destination, minutes: ship.call_eta,
            });
            if (key === 'wait' && result?.blocks) {
                dialog.close();
                dialog.remove();
                if (!callbacks.showFullscreenText(result)) await callbacks.refresh();
                return;
            }
            if (result?.success && filter === 'available') filter = 'all';
            await load(result?.message || '赴约状态已变化，请重试。');
        } catch {
            await load('操作未能确认，请核对最新的赴约状态。');
        } finally {
            list.inert = tools.inert = back.disabled = busy = false;
            if (dialog.open) {
                const current = Array.from(list.children).find(el => el.dataset.shipId === ship.id);
                (current?.querySelector('button:enabled') || back).focus();
            }
        }
    }

    search.disabled = true;
    search.oninput = () => { if (state) render(); };
    dialog.oncancel = event => { event.preventDefault(); close(); };
    dialog.onkeydown = event => {
        event.stopPropagation();
        if (event.key === 'Enter' && event.repeat) event.preventDefault();
    };
    document.body.append(dialog);
    dialog.showModal();
    await load();
}
