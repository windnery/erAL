// 衣橱和店铺共用分类、色样和商品列表。穿着记录不替换角色立绘。
import { call } from '../api.js';
import { action, node, tab } from './port_controls.js';

const shapes = {
    top: 'M10 4L4 7L1 13L6 16L8 13V27H24V13L26 16L31 13L28 7L22 4Q16 13 10 4Z',
    bottom: 'M9 5H23L29 26H3ZM8 9H24M13 10L11 26M19 10L21 26',
    dress: 'M11 3L7 6L11 14L4 27Q16 31 28 27L21 14L25 6L21 3L16 9ZM11 14H21',
    outer: 'M11 3L5 7L1 23L6 24L9 14L8 28H24L23 14L26 24L31 23L27 7L21 3L16 11ZM16 11V28M10 5L12 12L16 16L20 12L22 5',
    socks: 'M14 4H25V21Q25 26 20 26H7Q2 25 5 20L14 16ZM14 9H25M14 12H25M19 26Q19 20 25 20',
    shoes: 'M4 11Q10 15 16 9L22 16L28 18Q30 19 30 24H2ZM3 21H29M15 15L18 12M18 18L21 15',
    head: 'M3 16Q4 11 15 7L20 8Q28 9 29 16L24 21L7 23ZM7 23L8 26L25 24L24 21M16 7L15 4',
    neck: 'M5 6L15 13H18L27 6L29 22L18 18H14L3 22ZM13 13H19V18H13ZM14 18L10 27M18 18L22 27',
};

function sample(item) {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 32 32');
    svg.setAttribute('aria-hidden', 'true');
    svg.style.color = item.color;
    const path = document.createElementNS(ns, 'path');
    path.setAttribute('d', shapes[item.group]);
    svg.append(path);
    return svg;
}

export function openClothingShop(refresh) {
    const dialog = node('dialog', 'port-panel clothing-shop');
    dialog.setAttribute('aria-label', '服装店');
    const pane = node('div', 'wardrobe');
    const close = action('返回', () => dialog.close());
    dialog.append(close, pane);
    dialog.onkeydown = e => e.stopPropagation();
    dialog.oncancel = e => { if (pane.inert) e.preventDefault(); };
    dialog.onclose = () => {
        dialog.remove();
        refresh?.();
    };
    document.body.append(dialog);
    dialog.showModal();
    mount(pane, null);
}

export function renderWardrobeTab(content, npc) {
    const pane = node('section', 'wardrobe');
    content.append(pane);
    mount(pane, npc);
}

async function mount(pane, npc) {
    const shop = !npc;
    const heading = node('header');
    const filters = node('nav');
    const grid = node('div', 'clothes-list');
    const footer = node('footer');
    const message = node('div', 'clothes-feedback');
    message.setAttribute('role', 'status');
    pane.append(heading, filters, grid, footer, message);
    let state, selected, group = '', count = 1;

    async function update(operation, ...args) {
        if (pane.inert) return;
        pane.inert = true;
        const close = pane.closest('dialog')?.querySelector('button');
        if (close) close.disabled = true;
        try {
            const result = operation && await call('wardrobe_manager', operation, ...args);
            state = await call('wardrobe_manager', 'snapshot', npc?.id ?? null);
            if (!pane.isConnected) return;
            if (!state.success) throw new Error(state.message);
            count = 1;
            const offset = grid.scrollTop;
            render();
            grid.scrollTop = offset;
            message.textContent = result?.message || '';
            message.classList.toggle('warning', result?.success === false);
        } catch (error) {
            message.classList.add('warning');
            message.textContent = '无法更新衣橱，请重新打开。' + error.message;
            footer.replaceChildren();
        } finally {
            pane.inert = false;
            if (close) close.disabled = false;
        }
    }

    function render() {
        const items = state.items.filter(i => shop || i.owned);
        const worn = items.filter(i => i.wearing);
        heading.replaceChildren(node('strong', '', shop ? '服装店' : npc.name + ' · 日常着装'));
        if (shop) {
            heading.append(node('span', 'clothes-gold', '资金 ' + state.money));
            heading.append(node('small', '', '购入后可在角色信息的「日常着装」中穿戴'));
        } else {
            heading.append(node('span', '', '当前穿着　' + (worn.map(i => i.name).join('、') || '默认着装')));
            heading.append(node('small', '', '共享衣橱　·　商店街 → 服装店 → 选购服装　·　立绘可在「外观皮肤」更换'));
        }
        filters.replaceChildren();
        for (const [key, label] of Object.entries({'': '全部', ...state.groups})) {
            if (!items.length || (key && !items.some(i => i.group === key))) continue;
            const button = tab(label, key === group, () => {
                group = key;
                count = 1;
                selected = null;
                message.textContent = '';
                render();
                filters.querySelector('[aria-pressed=true]').focus({preventScroll: true});
                grid.scrollTop = 0;
            });
            filters.append(button);
        }
        const shown = items.filter(i => !group || i.group === group);
        grid.replaceChildren();
        if (!shown.length) {
            grid.append(node('span', 'clothes-empty', '衣橱里还没有衣物。可前往商店街的服装店选购。'));
            return;
        }
        const current = shown.find(i => i.id === selected) || shown[0];
        selected = current.id;
        for (const item of shown) {
            const card = action('', () => {
                count = 1;
                selected = item.id;
                grid.querySelector('[aria-pressed=true]')?.setAttribute('aria-pressed', 'false');
                card.setAttribute('aria-pressed', 'true');
                message.textContent = '';
                renderDetail(item);
            }, 'port-btn clothes-item');
            card.dataset.clothing = item.id;
            card.setAttribute('aria-pressed', String(selected === item.id));
            const desc = node('span', '', item.name);
            desc.append(node('small', '', state.groups[item.group] + (shop
                ? ' · 持有 ' + item.owned : ' · 可用 ' + item.available + ' / ' + item.owned)));
            card.append(sample(item), desc);
            if (shop) card.append(node('b', 'clothes-gold', item.price));
            else if (item.wearing) card.append(node('b', '', '穿着中'));
            grid.append(card);
        }
        renderDetail(current);
    }

    function renderDetail(item) {
        const info = node('div', 'clothes-detail', item.name);
        const controls = node('div', 'port-inline');
        footer.replaceChildren(info, controls);
        if (shop) {
            const change = delta => {
                count += delta;
                renderDetail(item);
                const buttons = footer.querySelectorAll('button');
                const preferred = buttons[delta < 0 ? 0 : 1];
                (preferred.disabled ? buttons[2] : preferred).focus({preventScroll: true});
            };
            const minus = action('−', () => change(-1));
            const plus = action('＋', () => change(1));
            minus.setAttribute('aria-label', '减少数量');
            plus.setAttribute('aria-label', '增加数量');
            const total = count * item.price;
            minus.disabled = count <= 1;
            plus.disabled = count >= 99 || total + item.price > state.money;
            const buy = action('购买 · ' + total, () => update('buy', item.id, count), 'port-btn port-primary');
            buy.disabled = !state.at_shop || total > state.money;
            const hint = !state.at_shop ? '已离开服装店' : total > state.money
                ? '资金不足，还差 ' + (total - state.money) : '购买后剩余资金 ' + (state.money - total);
            info.append(node('small', '', hint));
            controls.append(minus, node('span', '', count), plus, buy);
        } else {
            const change = action(item.wearing ? '脱下' : '穿上',
                () => update('change', npc.id, item.id, !item.wearing), 'port-btn port-primary');
            change.disabled = !item.wearing && !item.available;
            info.append(node('small', '', change.disabled ? '没有空闲的这款衣物'
                : item.wearing ? '脱下后放回共享衣橱'
                : item.replaces.length ? '将换下并归还　' + item.replaces.join('、') : '穿上后占用一件'));
            if (item.wearers.length) info.append(node('small', '', '正在穿着　' + item.wearers.join('、')));
            controls.append(change);
        }
    }
    await update();
}
