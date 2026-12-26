// 研发分组取自配方。同一枚通用鱼雷可以出现在不同阵营，不改变背包中的物品编号。
import { action, node } from './port_controls.js';
import { gearArt } from './gear_art.js';

const memory = new WeakMap();
const W = 142, H = 96, DX = 180, DY = 120, PAD = 20;
const factions = ['白鹰', '皇家', '重樱', '铁血', '撒丁帝国', '北方联合', '鸢尾教国'];
const categories = ['驱逐主炮', '轻巡主炮', '重巡主炮', '巡洋主炮', '战列主炮', '水面鱼雷', '防空炮', '战斗机', '鱼雷&轰炸', '舰载机'];

export function weaponGroups(recipes) {
    const groups = new Map();
    for (const [to, recipe] of Object.entries(recipes)) {
        [recipe, ...(recipe.alternatives || [])].forEach(({ faction, category, inputs }, variant) => {
            const key = faction + '/' + category;
            if (!groups.has(key)) groups.set(key, {key, faction, category, ids: new Set(), links: []});
            const {ids, links} = groups.get(key);
            for (const from of Object.keys(inputs).filter(id => id.startsWith('equip_'))) {
                ids.add(from);
                links.push({from, to, variant});
            }
            ids.add(to);
        });
    }
    return [...groups.values()].sort((a, b) => factions.indexOf(a.faction) - factions.indexOf(b.faction)
        || categories.indexOf(a.category) - categories.indexOf(b.category));
}

// 先按最长前置链分列，再按各分支的实际叶子数分行。汇合点只占一格，保留所有入线。
export function weaponLayout({ids, links}) {
    const columns = new Map(), rows = new Map();
    const parents = id => links.filter(e => e.to === id).map(e => e.from);
    // Web 服务与桌面端的对象键可能顺序不同，按编号稳定排列同级节点。
    const children = id => links.filter(e => e.from === id).map(e => e.to).sort();
    const roots = [...ids].filter(id => !parents(id).length).sort();
    function column(id) {
        if (!columns.has(id)) columns.set(id, Math.max(0, ...parents(id).map(p => column(p) + 1)));
        return columns.get(id);
    }
    for (const id of ids) column(id);
    // 并行起点排在汇合点前一列，避免从画布最左侧横跨其他装备。
    for (const root of roots) {
        if (children(root).length) columns.set(root, Math.min(...children(root).map(column)) - 1);
    }
    let count = 0;
    function allocate(id) {
        const branch = children(id).filter(child => {
            const upstream = parents(child);
            return upstream.sort((a, b) => column(b) - column(a))[0] === id;
        });
        // 汇合点排在同级分支下方，和后续独立起点相邻，不与另一支共用竖线。
        const span = branch.sort((a, b) => parents(a).length - parents(b).length).map(allocate);
        const row = span.length ? (span[0] + span.at(-1)) / 2 : count++;
        rows.set(id, row);
        return row;
    }
    roots.forEach(allocate);
    const cards = new Map([...ids].map(id => [id, {
        x: PAD + column(id) * DX, y: PAD + rows.get(id) * DY, w: W, h: H,
    }]));
    const height = 2 * PAD + H + (count - 1) * DY;
    const wires = links.map(link => {
        const a = cards.get(link.from), b = cards.get(link.to);
        const x = a.x + W, y = a.y + H / 2, end = b.y + H / 2;
        // 备选前置从靠近成品的一侧汇入，和同列分叉的主线留出间隔。
        const lane = link.variant ? 10 : 0;
        const mid = x + (DX - W) / 2 + lane, far = b.x - (DX - W) / 2 + lane;
        // 跨列的备选路线绕画布外沿，折角只落在列间隙。
        const outside = y > height / 2 ? height - 7 : 7;
        const bends = mid === far ? [[mid, y], [mid, end]]
            : [[mid, y], [mid, outside], [far, outside], [far, end]];
        return {...link, points: [[x, y], ...bends, [b.x, end]]};
    });
    return {cards, wires, width: 2 * PAD + W + Math.max(...columns.values()) * DX, height};
}

function drawLinks(layout, selected, variant) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('width', layout.width);
    svg.setAttribute('height', layout.height);
    svg.setAttribute('aria-hidden', 'true');
    const related = new Set();
    const active = edge => edge.from === selected || (edge.to === selected && edge.variant === variant);
    for (const edge of layout.wires.sort((a, b) => Number(active(a)) - Number(active(b)))) {
        const path = document.createElementNS(svg.namespaceURI, 'path');
        const [x, y] = edge.points.at(-1);
        const points = edge.points.map(pair => pair.join(' ')).join(' L');
        path.setAttribute('d', 'M' + points + ' M' + (x - 6) + ' ' + (y - 4) + ' l5 4 -5 4');
        if (active(edge)) {
            path.setAttribute('class', 'wt-linked');
            related.add(edge.from === selected ? edge.to : edge.from);
        }
        svg.append(path);
    }
    return {svg, related};
}

function enablePan(view) {
    // 触摸交给浏览器的惯性滚动，鼠标拖动超过阈值才接管，保留点选和键盘操作。
    let drag;
    view.onpointerdown = event => {
        if (event.pointerType !== 'mouse' || event.button !== 0) return;
        drag = {x: event.clientX, y: event.clientY, left: view.scrollLeft, top: view.scrollTop};
    };
    view.onpointermove = event => {
        if (!drag || !(event.buttons & 1)) return;
        const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
        if (!drag.moving && Math.hypot(dx, dy) < 5) return;
        if (!drag.moving) {
            view.setPointerCapture(event.pointerId);
            drag.moving = true;
        }
        view.scrollLeft = drag.left - dx;
        view.scrollTop = drag.top - dy;
    };
    view.onpointerup = view.onpointercancel = () => { drag = null; };
}

function showInside(view, target) {
    const inside = view.getBoundingClientRect(), card = target.getBoundingClientRect();
    const dx = card.left - inside.left, dy = card.top - inside.top;
    view.scrollLeft += Math.min(0, dx - 8) + Math.max(0, dx + card.width + 8 - view.clientWidth);
    view.scrollTop += Math.min(0, dy - 8) + Math.max(0, dy + card.height + 8 - view.clientHeight);
}

function weaponButton(id, item, rect, selected, related, choose) {
    const button = action('', choose, 'wt-card');
    button.style.cssText = 'left:' + rect.x + 'px;top:' + rect.y + 'px;width:' + rect.w + 'px;height:' + rect.h + 'px';
    const [name, tech] = item.name.split(/(T\d+)$/);
    button.title = item.name + ' · ' + item.rarity + ' · 背包 ' + item.owned + ' 件';
    button.dataset.id = id;
    button.setAttribute('aria-label', button.title);
    button.setAttribute('aria-pressed', String(selected));
    if (related) button.classList.add('wt-related');
    button.append(gearArt({...item, id}), node('span', 'wt-tech', tech || ''),
        node('span', 'wt-name', name.replace(/Mark (?=[A-Z0-9])/g, 'Mark\u00a0')));
    if (item.owned) button.append(node('span', 'wt-amount', '×' + item.owned));
    else if (item.equipped?.length) button.append(node('span', 'wt-equipped', '已装'));
    return button;
}

export function renderWeaponTree(list, {state, selected, variant = 0, onSelect}) {
    const groups = weaponGroups(state.recipes);
    const saved = memory.get(list) || {};
    const previous = groups.find(g => g.key === saved.key);
    list.replaceChildren();
    if (!groups.length) return null;
    const available = g => g.links.find(e => state.items[e.from].owned > 0 && e.variant === 0);
    const ready = groups.find(available);
    // 从详情点「去研发」要回到产出该装备的路线，直接点图里的共用起点则留在本组。
    const recipe = state.recipes[selected];
    const sameView = (saved.focus || saved.current === selected) && previous?.ids.has(selected);
    const group = (sameView && previous)
        || groups.find(g => g.faction === recipe?.faction && g.category === recipe.category)
        || groups.find(g => g.ids.has(selected)) || previous || ready
        || groups.find(g => g.key === '皇家/驱逐主炮') || groups[0];
    function entry(g) {
        const roots = [...g.ids].filter(id => !g.links.some(e => e.to === id));
        const start = roots.find(id => state.recipes[id]?.category === g.category);
        const first = g.links.find(e => roots.includes(e.from) && !e.variant);
        return available(g)?.to || start || first?.to || roots[0];
    }
    const remembered = group === previous && group.ids.has(saved.current) ? saved.current : null;
    const current = group.ids.has(selected) ? selected : remembered || entry(group);
    const same = saved.key === group.key;
    const memo = {key: group.key, current, zoom: saved.zoom || (list.clientWidth < 480 ? .875 : 1)};
    memory.set(list, memo);
    const top = node('div', 'wt-tabs'), types = node('div', 'wt-types');
    function filter(host, text, active, target) {
        const button = action(text, () => {
            if (active) return;
            memory.set(list, {key: target.key, zoom: memo.zoom, focus: host.className,
                factionScroll: top.scrollLeft, typeScroll: types.scrollLeft || types.scrollTop});
            onSelect(entry(target), 0);
        }, 'wt-filter');
        button.setAttribute('aria-pressed', String(active));
        host.append(button);
        return button;
    }
    for (const faction of new Set(groups.map(g => g.faction))) {
        const choices = groups.filter(g => g.faction === faction);
        filter(top, faction, faction === group.faction, choices.find(g => g.category === group.category) || choices[0]);
    }
    for (const option of groups.filter(g => g.faction === group.faction)) {
        const button = filter(types, option.category, option === group, option);
        button.append(node('span', 'wt-count', option.ids.size));
    }
    const shell = node('div', 'wt-main'), board = node('div', 'wt-board');
    const view = node('div', 'wt-scroll'), center = node('div', 'wt-center');
    const bounds = node('div', 'wt-bounds'), scene = node('div', 'wt-scene');
    view.tabIndex = 0;
    view.setAttribute('aria-label', group.faction + ' · ' + group.category + '，方向键滚动画布');
    const layout = weaponLayout(group);
    const {svg, related} = drawLinks(layout, current, variant);
    scene.append(svg);
    let target;
    const ordered = [...layout.cards].sort((a, b) => a[1].x - b[1].x || a[1].y - b[1].y);
    for (const [id, rect] of ordered) {
        const button = weaponButton(id, state.items[id], rect, id === current, related.has(id), () => {
            const route = group.links.find(e => e.to === id && e.from === current)
                || group.links.find(e => e.to === id && state.items[e.from].owned);
            memo.focus = 'wt-card';
            onSelect(id, id === current ? variant : route?.variant || 0);
        });
        if (id === current) target = button;
        scene.append(button);
    }
    const tools = node('div', 'wt-tools');
    const zoom = action('', () => resize(1), 'wt-scale');
    zoom.title = '恢复原始大小';
    function resize(scale) {
        memo.zoom = Math.max(.5, Math.min(1.5, scale));
        zoom.textContent = Math.round(memo.zoom * 100) + '%';
        bounds.style.width = layout.width * memo.zoom + 'px';
        bounds.style.height = layout.height * memo.zoom + 'px';
        scene.style.transform = 'scale(' + memo.zoom + ')';
        if (view.isConnected) showInside(view, target);
    }
    const minus = action('−', () => resize(memo.zoom - .125), 'wt-scale');
    const plus = action('+', () => resize(memo.zoom + .125), 'wt-scale');
    minus.setAttribute('aria-label', '缩小研发路线');
    plus.setAttribute('aria-label', '放大研发路线');
    tools.append(node('span', 'wt-guide', '拖动画布 · 点装备查看配方'), minus, zoom, plus);
    resize(memo.zoom);
    bounds.append(scene);
    center.append(bounds);
    view.append(center);
    enablePan(view);
    board.append(view, tools);
    shell.append(types, board);
    list.append(top, shell);
    // 优先保留型号完整，仅在当前字体下确实放不进两行时才允许行内断开。
    const longNames = [...scene.querySelectorAll('.wt-name')].filter(el => el.scrollHeight > el.clientHeight + 1);
    for (const label of longNames) label.classList.add('wt-long');
    view.onscroll = () => { memo.left = view.scrollLeft; memo.top = view.scrollTop; };
    top.onscroll = () => { memo.factionScroll = top.scrollLeft; };
    types.onscroll = () => { memo.typeScroll = types.scrollLeft || types.scrollTop; };
    if (same && saved.current) {
        view.scrollLeft = saved.left || 0;
        view.scrollTop = saved.top || 0;
    } else {
        view.scrollTop = (view.scrollHeight - view.clientHeight) / 2;
    }
    types.scrollLeft = types.scrollTop = saved.typeScroll || 0;
    top.scrollLeft = saved.factionScroll || 0;
    const pressed = host => host.querySelector('[aria-pressed=true]');
    for (const host of [top, types]) showInside(host, pressed(host));
    if (!same || saved.current !== current) showInside(view, target);
    // 只有视口尺寸真正变化才重新定位。普通刷新或拖动时保留玩家选定的浏览位置。
    let lastWidth = view.clientWidth, lastHeight = view.clientHeight;
    const observer = new ResizeObserver(() => {
        if (!view.isConnected) return observer.disconnect();
        if (lastWidth === view.clientWidth && lastHeight === view.clientHeight) return;
        lastWidth = view.clientWidth;
        lastHeight = view.clientHeight;
        for (const host of [top, types]) showInside(host, pressed(host));
        showInside(view, target);
    });
    observer.observe(view);
    if (saved.focus) {
        const button = saved.focus === 'wt-card' ? target : pressed(saved.focus === 'wt-tabs' ? top : types);
        button.focus({preventScroll: true});
    }
    return current;
}
