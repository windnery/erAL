// 手机桌面只负责入口和未读提示。游戏时间、消息和资源均取自同一份港区状态。
import { call } from '../api.js';
import { action, node } from './port_controls.js';
import { openMessages } from './juus.js';
import { openPort } from './port_operations.js';
import { openResearch } from './research.js';
import { openFleetDrill } from './fleet_drill.js';
import { openSea } from './map_facilities.js';
import { openPortCodex } from './port_codex.js';

// 每个应用在此登记一次。啾信包含全部通讯页签。
export const apps = [
    ['juus', '啾信', '#169d88', 'M23 13a10 9 0 0 1-10 9l-6 2 1-3a10 9 0 1 1 15-8Z M9 13h.2m4 0h.2m4 0h.2', openMessages],
    ['settings', '游戏设置', '#64738e', 'M11 4h6l.5 3L20 8l3-1 2 5-2.5 2 0 2 2 2-3 4-3-1-2 1-1 3h-5l-1-3-2-1-3 1-2.5-4 2-2v-3L3 11l2-4 3 1 2.5-1ZM18 14a4 4 0 1 1-8 0 4 4 0 1 1 8 0', async () => (await import('./system_settings.js')).openSettings()],
    ['codex', '图鉴', '#8d6bc5', 'M14 8q-5-4-11-2v15q6-2 11 2 5-4 11-2V6q-6-2-11 2v15M7 11l3 1m8 0 3-1', () => openPortCodex()],
    ['port', '港区建设', '#248fa6', 'M3 23h22M6 23 9 5h3l3 18M8 10h17L12 5M5 10h4m12 0v6a2 2 0 1 1-2 2M8 14l6 6M13 14l-6 6', c => openPort('buildings', c.refresh)],
    ['shipyard', '造船', '#397ccc', 'M5 20 3 14l11-4 11 4-2 6M14 10v9M8 12V7h12v5M12 7V4h4v3M3 23q3 2 6 0 5 2 10 0 3 2 6 0', c => openPort('shipyard', c.refresh)],
    ['research', '科研区', '#158f93', 'M10 4h8M12 4v7L5 22q-1 2 2 2h14q3 0 2-2l-7-11V4M9 16q3-2 6 0t4 0M13 20h.1', c => openResearch(c.refresh)],
    ['drill', '舰队演习', '#bc615e', 'M20 21 4 5l5 1 13 13M16 22l6-6m-2 4 4 4M18 11l5-6-5 1-3 3M11 18l-4 4M5 16l6 6m-5-1-3 3', c => openFleetDrill(c.refresh)],
    ['sea', '海域开拓', '#2c81ab', 'M25 14A11 11 0 1 1 3 14a11 11 0 0 1 22 0M19 8l-3 8-8 4 4-8Z M12 12l4 4', c => openSea(c.refresh)],
];

function badge(button, count) {
    const mark = button.querySelector('.phone-count');
    mark.hidden = !count;
    mark.textContent = count > 99 ? '99+' : String(count || '');
    button.setAttribute('aria-label', button.dataset.label + (count ? '，' + count + ' 条未读' : ''));
}

function setup(home, trigger) {
    const grid = home.querySelector('.phone-apps');
    let opening = false;
    for (const [id, label, tint, path, launch] of apps) {
        const tile = action('', async () => {
            if (opening) return;
            if (id === 'juus') home.close();
            opening = true;
            try {
                await launch(homeCallbacks);
            } finally {
                opening = false;
            }
        }, 'phone-app');
        tile.dataset.label = label;
        tile.id = 'open_' + id;
        tile.setAttribute('aria-haspopup', 'dialog');
        tile.style.setProperty('--tile', tint);
        const icon = node('span', 'phone-art');
        icon.innerHTML = '<svg viewBox="0 0 28 28" aria-hidden="true"><path d="' + path + '"/></svg>';
        const count = node('span', 'phone-count');
        count.hidden = true;
        icon.append(count);
        tile.append(icon, node('span', 'phone-label', label));
        grid.append(tile);
    }
    grid.append(node('span', 'phone-guide'));
    document.getElementById('phone_prev').onclick = () => showPage(page - 1);
    document.getElementById('phone_next').onclick = () => showPage(page + 1);
    let startX;
    grid.ontouchstart = e => { startX = e.touches[0].clientX; };
    grid.ontouchend = e => {
        const dx = e.changedTouches[0].clientX - startX;
        if (Math.abs(dx) > 50) showPage(page - Math.sign(dx));
    };
    trigger.dataset.label = '指挥终端';
    trigger.onclick = () => openJuus(homeCallbacks);
    const close = () => home.close();
    document.getElementById('phone_close').onclick = close;
    document.getElementById('phone_back').onclick = close;
    home.onkeydown = event => {
        event.stopPropagation();
        if (event.key === 'ArrowLeft') showPage(page - 1);
        if (event.key === 'ArrowRight') showPage(page + 1);
        if (event.repeat && event.key === 'Enter') event.preventDefault();
        if (!event.isComposing && !event.ctrlKey && !event.metaKey && !event.altKey &&
            event.key.toLowerCase() === 'x') close();
    };
    home.onclick = event => {
        if (event.target !== home) return;
        const rect = home.getBoundingClientRect();
        if (event.clientX < rect.left || event.clientX > rect.right ||
            event.clientY < rect.top || event.clientY > rect.bottom) close();
    };
}

const capacity = 12;
let page = 0;
let installed = [];
function showPage(index) {
    // 保留第二屏供玩家翻阅开发提示，应用增多后自动按每页十二个扩展。
    const pages = Math.max(2, Math.ceil(installed.length / capacity));
    page = Math.max(0, Math.min(index, pages - 1));
    const visible = installed.slice(page * capacity, (page + 1) * capacity);
    for (const [id] of apps) {
        const tile = document.getElementById('open_' + id);
        tile.hidden = !visible.includes(id);
        tile.disabled = tile.hidden;
    }
    const guide = document.getElementById('juus_home').querySelector('.phone-guide');
    guide.hidden = visible.length > 6;
    guide.textContent = visible.length ? '前往茗的超市，委托开发新应用'
        : installed.length < apps.length ? '本页暂无应用 · 前往茗的超市开发' : '本页暂无应用';
    document.getElementById('phone_page').textContent = (page + 1) + ' / ' + pages;
    document.getElementById('phone_prev').disabled = page === 0;
    document.getElementById('phone_next').disabled = page === pages - 1;
}

let homeCallbacks;
export function updatePhone(state, callbacks) {
    const home = document.getElementById('juus_home');
    const trigger = document.getElementById('open_phone');
    if (!homeCallbacks) setup(home, trigger);
    homeCallbacks = callbacks;
    installed = apps.map(([id]) => id).filter(id =>
        id === 'juus' || id === 'settings' || state.terminal_apps?.includes(id));
    showPage(home.open ? page : 0);
    trigger.hidden = Boolean(state.train_mode || state.pending_choice || state.sea_underway);
    if (trigger.hidden && home.open) home.close();
    const counts = state.ex_com?.find(cmd => cmd.key === 'juus')?.unread || {};
    const unread = Object.values(counts).reduce((a, b) => a + b, 0);
    badge(trigger, unread);
    badge(document.getElementById('open_juus'), unread);
    const {hour, minute, day, calendar: info} = state.time;
    home.querySelector('.phone-clock').textContent = [hour, minute].map(n => String(n).padStart(2, '0')).join(':');
    home.querySelector('.phone-date').textContent = info
        ? [info.date.replace(/^\d+年/, ''), info.weekday, info.weather].filter(Boolean).join(' · ')
        : '第 ' + day + ' 天';
    home.classList.toggle('night', hour < 6 || hour >= 18);
}

export function openJuus(callbacks) {
    const home = document.getElementById('juus_home');
    if (home.open || document.getElementById('open_phone').hidden) return;
    homeCallbacks = callbacks;
    showPage(0);
    home.showModal();
}

export async function openWorkshop(refresh) {
    const dialog = node('dialog', 'port-confirm terminal-workshop');
    dialog.setAttribute('aria-label', '茗的超市 · 应用开发');
    const status = node('p', '', '正在联系茗……');
    status.setAttribute('role', 'status');
    const list = node('div', 'terminal-catalog');
    const back = action('返回', () => dialog.close());
    dialog.append(node('strong', '', '茗的超市 · 应用开发'), status, list, back);
    dialog.onclose = () => dialog.remove();
    dialog.onkeydown = e => e.stopPropagation();
    dialog.oncancel = e => { if (back.disabled) e.preventDefault(); };
    document.body.append(dialog);
    dialog.showModal();
    async function request(id) {
        list.inert = back.disabled = true;
        try {
            const result = await call('port_manager', 'terminal_workshop', id ?? null);
            status.textContent = result.message;
            list.replaceChildren();
            for (const key of result.catalog || []) {
                const app = apps.find(([code]) => code === key);
                if (!app) continue;
                const done = result.installed.includes(key);
                const btn = action(app[1] + (done ? ' · 已安装' : ' · 开发'), () => request(key));
                btn.disabled = done || !result.success;
                list.append(btn);
            }
            if (id && result.success) await refresh();
        } catch {
            status.textContent = '暂时无法连接开发柜台，请返回后重试。';
        } finally {
            list.inert = back.disabled = false;
        }
    }
    await request();
}
