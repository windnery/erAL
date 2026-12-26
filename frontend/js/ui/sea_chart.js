// 海图只负责选择海域。能否开拓、出击和收油由海域面板按最新状态判断。
import { action, node } from './port_controls.js';

// 航标位置使用百分比，与下方的 SVG 共用坐标。相邻两关的文字分别向上、向下展开。
// 岛礁参数依次是中心、长短半径和旋转角，在货运航线两侧留出通道。
const charts = [
    {
        stops: [[18, 65], [37, 33], [60, 61], [82, 35]],
        land: [[28, 43, 95, 53, -25], [111, 60, 25, 12, 46], [130, 84, 11, 6, 40],
            [380, 306, 51, 18, -40], [421, 278, 13, 8, -30], [706, 335, 126, 53, -25],
            [628, 307, 20, 10, 22], [531, 39, 35, 13, 18]],
    },
    {
        stops: [[18, 35], [40, 62], [61, 32], [82, 66]],
        land: [[22, 305, 90, 47, 27], [129, 349, 40, 19, 12], [188, 358, 14, 8, 8],
            [259, 35, 51, 20, -15], [298, 68, 11, 8, -42], [496, 315, 52, 23, -23],
            [567, 337, 18, 8, 35], [713, 42, 115, 51, -36], [664, 112, 40, 14, -8]],
    },
    {
        stops: [[18, 62], [41, 36], [62, 67], [82, 34]],
        land: [[22, 40, 113, 78, 25], [142, 40, 32, 15, -42], [347, 324, 66, 18, -7],
            [309, 351, 24, 10, -8], [281, 320, 10, 6, 33], [469, 89, 20, 9, 48],
            [493, 64, 28, 9, -18], [714, 281, 52, 24, -56], [728, 374, 83, 27, -24]],
    },
    {
        stops: [[18, 33], [38, 66], [63, 37], [82, 63]],
        land: [[30, 326, 102, 43, -22], [120, 228, 20, 11, -48], [136, 209, 8, 6, -35],
            [288, 46, 89, 19, 32], [360, 101, 23, 8, 35], [490, 352, 62, 29, 25],
            [590, 91, 15, 8, -8], [683, 45, 79, 33, -19], [773, 158, 58, 18, 29]],
    },
    {
        stops: [[18, 66], [39, 37], [59, 63], [82, 32]],
        land: [[29, 43, 82, 48, 2], [119, 109, 36, 13, 35], [163, 138, 15, 8, 55],
            [300, 276, 44, 13, 23], [362, 312, 34, 12, 29], [422, 366, 13, 8, -2],
            [477, 35, 54, 27, -24], [661, 257, 39, 15, 29], [738, 335, 110, 53, 46]],
    },
    {
        stops: [[18, 37], [37, 61], [60, 34], [82, 67]],
        land: [[6, 292, 88, 62, 40], [103, 345, 45, 19, 10], [295, 11, 80, 44, -29],
            [329, 65, 23, 9, -30], [429, 264, 33, 12, -42], [476, 310, 12, 8, 17],
            [508, 348, 43, 17, 23], [663, 75, 81, 29, -33], [760, 125, 98, 27, -26]],
    },
];

function svg(tag, attrs) {
    const element = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key, value] of Object.entries(attrs)) element.setAttribute(key, value);
    return element;
}

function path(d, className) {
    return svg('path', { d, class: className });
}

// 固定的不同频率曲线叠出海湾和岬角，切换关卡或调整窗口不会改变岛形。
function island([x, y, rx, ry, angle], seed) {
    const group = svg('g', { transform: `translate(${x} ${y}) rotate(${angle})` });
    const points = [];
    for (let i = 0; i < 72; i++) {
        const t = Math.PI * i / 36;
        const r = .87 + .14 * Math.sin(3 * t + seed) + .11 * Math.cos(5 * t - seed)
            + .075 * Math.cos(9 * t + seed * 2) + .04 * Math.sin(17 * t + seed);
        points.push([Math.round(rx * Math.cos(t) * r), Math.round(ry * Math.sin(t) * r)]);
    }
    const coast = 'M' + points.join(' ') + 'Z';
    for (const [scale, name] of [[1.65, 'deep'], [1.32, 'reef'], [1, 'shore'], [.72, 'hills']]) {
        const layer = path(coast, 'sc-' + name);
        layer.setAttribute('transform', 'scale(' + scale + ')');
        group.append(layer);
    }
    return group;
}

function drawing(chart, rows, chapter) {
    const map = svg('svg', {
        class: 'sc-drawing', viewBox: '0 0 760 390', preserveAspectRatio: 'none', 'aria-hidden': 'true',
    });
    const terrain = svg('g', { class: 'sc-terrain' });
    chart.land.forEach((shape, i) => terrain.append(island(shape, chapter * 7 + i)));
    // 等深线以外的细网格及图边刻度。指北针留在起点文字的另一侧。
    let grid = '', ticks = '';
    for (let x = 38; x < 760; x += 38) {
        if (x % 76 === 0) grid += `M${x} 0V390`;
        ticks += `M${x} 0v5M${x} 390v-5`;
    }
    for (let y = 39; y < 390; y += 39) {
        if (y % 78 === 0) grid += `M0 ${y}H760`;
        ticks += `M0 ${y}h5M760 ${y}h-5`;
    }
    terrain.append(path(grid, 'sc-grid'), path(ticks, 'sc-ticks'));
    const rose = svg('g', { class: 'sc-compass', transform: `translate(47 ${chart.stops[0][1] > 50 ? 48 : 342})` });
    rose.append(svg('circle', { r: 22 }), path('M-29 0H29M0-31V30M-15-15L15 15M-15 15L15-15', 'sc-ticks'),
        path('M0-28L7 0L0 20L-7 0ZM0-28V20', 'sc-needle'));
    terrain.append(rose);
    map.append(terrain);
    const stops = chart.stops.map(([x, y]) => [x * 7.6, y * 3.9]);
    for (let i = 1; i < rows.length; i++) {
        const [x, y] = stops[i - 1], [u, v] = stops[i];
        const bow = (u - x) * .46;
        const d = `M${x} ${y}C${x + bow} ${y} ${u - bow} ${v} ${u} ${v}`;
        const state = rows[i].cleared ? 'cleared' : rows[i].open ? 'open' : 'closed';
        map.append(path(d, 'sc-track'), path(d, 'sc-route sc-route-' + state));
    }
    return map;
}

function marker(status) {
    const mark = svg('svg', { viewBox: '0 0 44 44', class: 'sc-mark', 'aria-hidden': 'true' });
    const icons = {
        cleared: 'M15 22l5 5 10-11',
        open: 'M22 13L30 30L22 26L14 30Z',
        closed: 'M16 21H28V29H16ZM18 21V18a4 4 0 0 1 8 0V21',
    };
    mark.append(svg('circle', { cx: 22, cy: 22, r: 15, class: 'sc-disc' }),
        path('M2 22h5M37 22h5M22 2v5M22 37v5M4 15V6h9M31 6h9v9M4 29v9h9M31 38h9v-9', 'sc-reticle'),
        path(icons[status], 'sc-symbol'));
    return mark;
}

function zoneButton(row, [x, y], active, select, overview = false) {
    const state = row.cleared ? 'cleared' : row.open ? 'open' : 'closed';
    const name = row.known && row.name ? row.name : '未知海域';
    const kind = overview ? 'sc-world-stop' : 'sc-zone';
    const button = action('', () => select(row.id), kind + ' sc-stop ' + (y < 50 ? 'sc-above' : 'sc-below'));
    button.dataset[overview ? 'worldId' : 'zoneId'] = row.id;
    button.dataset.state = state;
    button.setAttribute('aria-pressed', String(active));
    button.style.left = x + '%';
    button.style.setProperty('--sc-y', y + '%');

    const caption = node('span', 'sc-caption');
    const title = node('span', 'sc-name');
    title.append(node('b', '', row.id));
    if (!overview || row.known) title.append(node('span', '', name));
    const meta = node('span', 'sc-meta');
    const status = row.cleared ? '已通关' : !row.open ? '未开放' : row.known ? '已探索' : '可探索';
    const spoken = [row.id, name, status];
    if (!overview || !row.known || row.danger == null) meta.append(node('span', 'sc-state', status));
    if (row.known && row.danger != null) {
        spoken.push('危险度 ' + row.danger);
        const risk = overview && !row.danger ? '安全' : '危险 ' + row.danger;
        meta.append(node('span', row.danger ? 'sc-risk' : 'sc-safe', risk));
    }
    if (row.known && row.island) {
        const { name, status, stored } = row.island;
        const label = status === 'built' ? '存油 ' + stored : status === 'occupied' ? '待建'
            : row.danger ? '待清剿' : '待占';
        spoken.push('采油岛 ' + name, label);
        const oil = node('span', 'sc-oil');
        const icon = svg('svg', { viewBox: '0 0 14 18', 'aria-hidden': 'true' });
        icon.append(path('M7 0Q1 8 1 11a6 6 0 1 0 12 0Q13 8 7 0Z', 'sc-drop'));
        oil.append(icon, node('span', '', label));
        meta.append(oil);
    }
    button.title = spoken.join(' · ');
    button.setAttribute('aria-label', button.title);
    caption.append(title, meta);
    button.append(marker(state), caption);
    return button;
}

function worldChart(zones, current, select, trigger) {
    // 上一关的同步还没完成时，旧海图随时会被替换。
    if (trigger.closest('[aria-busy=true]')) return;
    const dialog = node('dialog', 'sc-world');
    dialog.setAttribute('aria-label', '世界海图');
    const header = node('header', 'sc-world-header');
    const stats = node('div', 'sc-world-stats');
    const grid = node('div', 'sc-world-grid');
    const groups = new Map();
    const stops = [];
    let activeRegion;
    for (const row of zones) {
        if (!groups.has(row.chapter)) groups.set(row.chapter, []);
        groups.get(row.chapter).push(row);
    }
    const cleared = zones.filter(row => row.cleared).length;
    const safe = zones.filter(row => row.known && row.danger === 0).length;
    const wells = zones.filter(row => row.known && row.island?.status === 'built').length;
    // 每章有一座资源岛，未探索时不指明它所在的关卡。
    stats.append(node('span', '', '通关 ' + cleared + '/' + zones.length),
        node('span', 'sc-safe', '安全 ' + safe + '/' + zones.length),
        node('span', 'sc-wells', '油井 ' + wells + '/' + groups.size));

    function close(id) {
        if (!dialog.open) return;
        dialog.close();
        dialog.remove();
        if (id) select(id);
        else trigger.focus();
    }
    header.append(node('strong', '', '世界海图'), stats, node('span', 'sc-world-hint', '选择航标查看海域'),
        action('返回分区', () => close(), 'port-btn'));
    for (const [chapter, rows] of groups) {
        const card = node('section', 'sc-region');
        if (chapter === current.chapter) activeRegion = card;
        const chart = charts[chapter - 1] || charts[0];
        const head = node('div', 'sc-region-head');
        const name = rows.some(row => row.known) ? rows[0].chapter_name : '未探索';
        head.append(node('span', '', '第 ' + chapter + ' 章'), node('strong', '', name),
            node('span', 'sc-count', '已通 ' + rows.filter(row => row.cleared).length + '/' + rows.length));
        const map = node('div', 'sc-chart-map');
        map.append(drawing(chart, rows, chapter));
        rows.forEach((row, i) => {
            const active = row.id === current.id;
            const button = zoneButton(row, chart.stops[i], active, close, true);
            button.autofocus = active;
            stops.push(button);
            map.append(button);
        });
        card.append(head, map);
        grid.append(card);
    }
    dialog.oncancel = event => { event.preventDefault(); close(); };
    dialog.onkeydown = event => {
        event.stopPropagation();
        if (event.key === 'Enter' && event.repeat) event.preventDefault();
        const i = stops.indexOf(event.target);
        if (i < 0) return;
        const next = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: stops.length - 1 }[event.key];
        if (stops[next]) {
            event.preventDefault();
            stops[next].focus();
        }
    };
    dialog.append(header, grid);
    document.body.append(dialog);
    dialog.showModal();
    // 原生弹窗的自动焦点不保证把当前海域滚入视野。
    if (grid.scrollHeight > grid.clientHeight) activeRegion.scrollIntoView({ block: 'nearest' });
}

export function seaChart(zones, selectedId, select) {
    const root = node('section', 'sea-chart');
    root.setAttribute('aria-label', '海域航线图');
    const current = zones.find(row => row.id === selectedId)
        || zones.find(row => row.open && !row.cleared) || zones[0];
    if (!current) {
        root.append(node('span', 'sc-empty', '暂无可查看的海域'));
        return root;
    }
    const chapter = current.chapter;
    const rows = zones.filter(row => row.chapter === chapter);
    const chart = charts[chapter - 1] || charts[0];
    const nav = node('nav', 'sc-nav');
    nav.setAttribute('aria-label', '切换章节');
    function switchButton(step) {
        const choices = zones.filter(row => row.chapter === chapter + step);
        const target = choices.find(row => row.open && !row.cleared) || choices[0];
        const button = action(step < 0 ? '上一章' : '下一章', () => select(target.id), 'sc-switch');
        button.disabled = !target;
        return button;
    }
    const title = action('', () => worldChart(zones, current, select, title), 'sc-chapter');
    title.setAttribute('aria-haspopup', 'dialog');
    title.append(node('span', '', '第 ' + chapter + ' 章'), node('strong', '', current.chapter_name),
        node('span', 'sc-count', '已通 ' + rows.filter(r => r.cleared).length + '/' + rows.length),
        node('span', 'sc-world-link', '世界海图'));
    nav.append(switchButton(-1), title, switchButton(1));
    const map = node('div', 'sc-chart-map');
    map.append(drawing(chart, rows, chapter));
    rows.forEach((row, i) => map.append(zoneButton(row, chart.stops[i], row.id === current.id, select)));
    root.append(nav, map);
    return root;
}
