// 茗的超市道具柜台、礼品店和花店共用同一套购物车。
// 数据源：item_manager.get_shop_quote() / item_manager.buy_cart()
// 交互：
//   - 点击道具 -> 选中（字体变黄），下方描述块显示持有数与 desc
//   - 选中状态点击数量设置 [-10][-5][-1][设为0][+1][+5][+10] 调整购买数量
//   - 购买数量>0 的道具即使未选中也常驻黄色；列表中的 x 为购物车数量，与持有数分开显示
//   - 点「购买」 -> 整车核价后成交，失败保留购物车并更新价格、库存和资金。
//   - 点「返回」 -> 关闭商店，refresh 游戏界面
//   - 购买期间锁定数量调整与退出；切换、调整、购买及失败重绘后保留列表滚动位置，新进入商店置顶

import { call, getState } from '../api.js';
import { parseColoredMessage } from './colored_text.js';
import { renderStatusBar } from './status_bar.js';
import { openTechBoxes } from './research.js';

let shopItems = [];        // 商店在售道具列表
let quoteVersion = null;   // 结账或读档后必须重新取价
let selectedItemId = null; // 当前选中的道具 id
let buyCounts = {};        // item_id -> 购买数量（>0 常驻黄）
let playerMoney = 0;       // 玩家当前资金（用于购买禁用判断）
let shopOnClose = null;    // 关闭回调（由 main.js 注入，用于 refresh）
let isBuying = false;      // 购买请求进行中标志，防止连点与重复购买
let statusObserver = null; // 状态栏换行或横竖屏切换时更新面板位置

// 打开商店：拉取道具并渲染
export async function openDailyShop(onClose) {
    shopOnClose = onClose || null;
    selectedItemId = null;
    buyCounts = {};

    const el = document.getElementById('daily_shop_screen');
    const game = document.getElementById('game_screen');
    const statusBar = document.getElementById('status_bar');

    game.style.display = 'none';
    // 商店面板从状态栏底部开始，保证状态栏可见
    const resize = () => {
        const sbHeight = statusBar.offsetHeight || 50;
        el.style.top = sbHeight + 'px';
        el.style.height = 'calc(100% - ' + sbHeight + 'px)';
    };
    resize();
    statusObserver?.disconnect();
    if (typeof ResizeObserver !== 'undefined') {
        statusObserver = new ResizeObserver(resize);
        statusObserver.observe(statusBar);
    }
    el.style.display = 'flex';
    el.innerHTML = '';

    await syncPlayerMoney();
    await loadShopItems();
}

// 一次获取资金：同步 playerMoney 并刷新状态栏显示（避免重复请求）
async function syncPlayerMoney() {
    try {
        const state = await getState(null);
        if (state && state.player) {
            playerMoney = state.player.money || 0;
            renderStatusBar(state.location, state.time, state.player, state.cflag_defs);
        } else {
            playerMoney = 0;
        }
    } catch (e) {
        console.error('获取资金失败:', e);
        playerMoney = 0;
    }
}

// 拉取商店数据
async function loadShopItems(keepScroll = false) {
    const el = document.getElementById('daily_shop_screen');
    const scroll = keepScroll ? el.scrollTop : 0;

    try {
        const {items: data, version} = await call('item_manager', 'get_shop_quote');
        quoteVersion = version;
        // items_db 是 {item_id: {name, desc, price, ...}}，转成列表
        shopItems = Object.entries(data || {})
            .sort(([, a], [, b]) => (a.order ?? 0) - (b.order ?? 0))
            .map(([item_id, info]) => ({ item_id, ...info, owned: info.owned ?? 0 }));
        buyCounts = Object.fromEntries(shopItems.map(item =>
            [item.item_id, cappedCount(item, buyCounts[item.item_id] || 0)]));
        if (!shopItems.some(item => item.item_id === selectedItemId)) selectedItemId = null;
    } catch (e) {
        console.error('获取道具列表失败:', e);
        shopItems = [];
    }

    renderAll();
    el.scrollTop = scroll;
}

export function cappedCount(item, count) {
    return item.unavailable ? 0 : Math.max(0, Math.min(count, item.stock ?? Infinity));
}

export function shopLabel(item, count) {
    const offer = item.regular_price ? '特卖 ' : '';
    return `${offer}${item.name}(¥${item.price}) x${count}`;
}

export function stockLabel(item) {
    if (item.stock == null) return '';
    if (!item.stock) return '售罄';
    if (item.unavailable) return '未开放';
    return '余' + item.stock;
}

export function refreshLabel(until) {
    const minute = until % 1440;
    const hour = String(Math.floor(minute / 60)).padStart(2, '0');
    return `下次刷新 ${minute ? '今日' : '明日'} ${hour}:${String(minute % 60).padStart(2, '0')}`;
}

export function cartSummary(items, counts) {
    const entries = items.filter(item => counts[item.item_id] > 0);
    return {
        counts: Object.fromEntries(entries.map(item => [item.item_id, counts[item.item_id]])),
        until: entries[0]?.offer_until ?? null,
        price: entries.reduce((sum, item) => sum + item.price * counts[item.item_id], 0),
        saved: entries.reduce((sum, item) =>
            sum + ((item.regular_price ?? item.price) - item.price) * counts[item.item_id], 0),
    };
}

// 特卖与常规货架共用同一商品行和购物车，每件商品只出现一次。
function itemButton(item) {
    const count = buyCounts[item.item_id] || 0;
    const button = document.createElement('button');
    button.id = 'shop_item_' + item.item_id;
    button.className = 'daily-shop-item'
        + (item.item_id === selectedItemId ? ' selected' : '')
        + (count > 0 ? ' has-count' : '');
    button.setAttribute('aria-pressed', String(item.item_id === selectedItemId));
    button.textContent = shopLabel(item, count);
    if (item.stock != null) {
        const status = document.createElement('span');
        status.className = 'daily-shop-stock';
        status.textContent = stockLabel(item);
        button.appendChild(status);
        if (item.unavailable) button.title = item.unavailable;
    }
    if (item.regular_price) {
        const saving = document.createElement('span');
        saving.className = 'daily-shop-saving';
        saving.textContent = `原价 ¥${item.regular_price}　每件省 ¥${item.regular_price - item.price}`;
        button.appendChild(saving);
    }
    button.onclick = () => {
        if (isBuying) return;
        selectedItemId = selectedItemId === item.item_id ? null : item.item_id;
        renderAll();
    };
    return button;
}

function renderItemList(el) {
    const list = document.createElement('div');
    list.className = 'daily-shop-list';

    const specials = shopItems.filter(item => item.regular_price);
    if (specials.length) {
        const title = document.createElement('div');
        title.className = 'daily-shop-offer-title';
        title.textContent = '茗的超市 · 限时特卖　' + refreshLabel(specials[0].offer_until);
        const times = document.createElement('span');
        times.textContent = '每日 00:00、12:00、18:00 轮换，限购仅在次日补货';
        title.appendChild(times);
        const offers = document.createElement('div');
        offers.className = 'daily-shop-offers';
        offers.append(...specials.map(itemButton));
        list.append(title, offers);
    }
    let section = '';
    for (const item of shopItems) {
        if (item.regular_price) continue;
        const heading = item.retrofit_faction ? '茗的超市 · 改造专属道具　建成对应阵营的港区和宿舍后上架。'
            : item.faction ? '茗的超市 · 阵营专柜　建成各阵营港区和宿舍后，新增对应组合包。'
            : specials.length ? '常规货架' : '';
        if (heading && heading !== section) {
            const divider = document.createElement('div');
            divider.className = 'daily-shop-factions';
            divider.textContent = heading;
            list.appendChild(divider);
        }
        section = heading;
        list.appendChild(itemButton(item));
    }
    el.appendChild(list);
}

// 全量重渲染（选中态/数量/描述/底部栏都更新）
function renderAll() {
    const el = document.getElementById('daily_shop_screen');
    if (!el) return;
    const scrollTop = el.scrollTop;
    const focusId = el.contains(document.activeElement) ? document.activeElement.id : '';
    el.innerHTML = '';
    if (shopItems.length === 0) {
        const empty = document.createElement('div');
        empty.className = 'daily-shop-empty';
        empty.textContent = '商店暂时没有可购买的道具';
        el.appendChild(empty);
    } else {
        renderItemList(el);
    }
    renderDescBlock(el);
    renderBottomBar(el);
    el.scrollTop = scrollTop;
    if (focusId) {
        const target = document.getElementById(focusId);
        const fallback = document.getElementById('shop_item_' + selectedItemId);
        (target && !target.disabled ? target : fallback)?.focus({ preventScroll: true });
    }
}

// 描述区：固定展示区域，选中道具时显示持有数与 desc，未选中为空
function renderDescBlock(el) {
    const desc = document.createElement('div');
    desc.className = 'daily-shop-desc';
    const selected = shopItems.find(i => i.item_id === selectedItemId);
    if (selected) {
        const owned = selected.bundle ? '' : `持有 ${selected.owned}　`;
        const sale = selected.regular_price ? `原价 ¥${selected.regular_price}　` : '';
        const stock = selected.unavailable ? selected.unavailable + '　' : selected.stock == null ? '' : '每日补货　';
        desc.textContent = owned + sale + stock + selected.desc;
    }
    el.appendChild(desc);
}


// 底部：分界线 + 数量设置行 + 购买/返回行
function renderBottomBar(el) {
    const oldBar = el.querySelector('.daily-shop-bottom');
    if (oldBar) oldBar.remove();

    const bar = document.createElement('div');
    bar.className = 'daily-shop-bottom';

    // ---- 第一行：数量设置 ----
    const countRow = document.createElement('div');
    countRow.className = 'daily-shop-countrow';

    const selected = shopItems.find(i => i.item_id === selectedItemId);
    const steps = [-10, -5, -1, 0, 1, 5, 10];
    for (const step of steps) {
        const btn = document.createElement('button');
        btn.id = 'shop_step_' + step;
        if (step === 0) {
            btn.textContent = '设为0';
        } else {
            btn.textContent = (step > 0 ? '+' : '') + step;
        }
        const enabled = selected && !selected.unavailable &&
            (step <= 0 || (buyCounts[selectedItemId] || 0) < (selected.stock ?? Infinity));
        btn.className = 'daily-shop-action' + (enabled ? '' : ' disabled');
        btn.disabled = !enabled;
        if (enabled) {
            btn.onclick = function () {
                adjustCount(step);
            };
        }
        countRow.appendChild(btn);
    }
    bar.appendChild(countRow);

    // ---- 分界线 ----
    const divider = document.createElement('div');
    divider.className = 'daily-shop-divider';
    bar.appendChild(divider);

    // ---- 第二行：购买 / 返回 ----
    const actionRow = document.createElement('div');
    actionRow.className = 'daily-shop-actionrow';

    // 购买对象是「所有购买数量>0 的道具」合集，总价为它们的总和
    const cart = cartSummary(shopItems, buyCounts);
    const hasItems = Object.keys(cart.counts).length > 0;
    const canBuy = hasItems && playerMoney >= cart.price;
    const buyBtn = document.createElement('button');
    buyBtn.id = 'shop_buy';
    buyBtn.className = 'daily-shop-action' + (canBuy ? '' : ' disabled');
    buyBtn.disabled = !canBuy;
    buyBtn.textContent = '购买';
    if (canBuy) {
        buyBtn.onclick = () => handleBuy(cart);
    }
    actionRow.appendChild(buyBtn);

    // 总花费提示（有任一数量>0 时展示合计）
    const totalSpan = document.createElement('span');
    totalSpan.className = 'daily-shop-total';
    totalSpan.textContent = hasItems ? `总花费 ¥${cart.price}` + (cart.saved ? `　省 ¥${cart.saved}` : '') : '';
    actionRow.appendChild(totalSpan);

    // 礼品店与花店不展示超市的科技箱柜台。另行结算后保留当前购物车。
    if (shopItems.some(item => !item.gift)) {
        const boxes = document.createElement('button');
        boxes.id = 'shop_boxes';
        boxes.className = 'daily-shop-action';
        boxes.textContent = '科技箱';
        boxes.onclick = () => {
            if (isBuying) return;
            return openTechBoxes(async () => {
                await syncPlayerMoney();
                await loadShopItems(true);
            }, '商店');
        };
        actionRow.appendChild(boxes);
    }

    // 返回
    const backBtn = document.createElement('button');
    backBtn.id = 'shop_back';
    backBtn.className = 'daily-shop-action';
    backBtn.textContent = '返回';
    backBtn.onclick = closeDailyShop;
    actionRow.appendChild(backBtn);

    bar.appendChild(actionRow);
    el.appendChild(bar);
}

// 提交数量、本次报价的版本和有效期，实际扣款以后台重新核验的货架为准。
async function handleBuy(cart) {
    if (isBuying) return;
    isBuying = true;
    try {
        const result = await call('item_manager', 'buy_cart', cart.counts, cart.until, quoteVersion);
        if (result?.[0]) buyCounts = {};
        else showToast(result?.[1] || '购买失败');
    } catch (error) {
        console.error('购买失败', error);
        showToast('购买失败');
    } finally {
        await syncPlayerMoney();
        await loadShopItems(true);
        isBuying = false;
    }
}

// 调整选中道具的购买数量（不允许负数）
function adjustCount(step) {
    if (isBuying || selectedItemId === null) return;
    const current = buyCounts[selectedItemId] || 0;
    const next = step === 0 ? 0 : current + step;
    const selected = shopItems.find(item => item.item_id === selectedItemId);
    if (!selected) return;
    buyCounts[selectedItemId] = cappedCount(selected, next);
    renderAll();
}

// 关闭商店并刷新游戏界面
function closeDailyShop() {
    if (isBuying) return;
    statusObserver?.disconnect();
    statusObserver = null;
    const el = document.getElementById('daily_shop_screen');
    el.style.display = 'none';
    el.innerHTML = '';
    selectedItemId = null;
    buyCounts = {};
    if (shopOnClose) shopOnClose();
}


// 轻提示条：界面内短暂显示消息，不打断操作；支持 [[c:#...]]彩色标记
let toastTimer = null;
export function showToast(msg) {
    let toast = document.getElementById('shop_toast');
    if (!toast) {
        toast = document.createElement('div');
        toast.id = 'shop_toast';
        toast.className = 'shop-toast';
        document.body.appendChild(toast);
    }
    // 解析彩色标记（多条消息用全角空格连接），逐段渲染为带色 span
    const text = Array.isArray(msg) ? msg.join('　') : msg;
    toast.innerHTML = '';
    for (const node of parseColoredMessage(text)) {
        const span = document.createElement('span');
        span.textContent = node.text;
        if (node.color) span.style.color = node.color;
        toast.appendChild(span);
    }
    toast.style.display = 'block';
    toast.style.opacity = '1';
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
        toast.style.opacity = '0';
        setTimeout(function () { toast.style.display = 'none'; }, 300);
    }, 2500);
}
