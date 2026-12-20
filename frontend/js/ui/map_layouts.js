// 地图布局坐标独立于游戏中的 links，门洞与实际通行关系对应。
// room.x/y/w/h 为整数网格单位，w/h 是两边的距离；panel.width/height 与 decor/notes 仍为 CSS 像素。
// 统一整数格网尺寸，渲染时按该尺寸换算像素。
export const MAP_GRID_SIZE = 12;
// door(center) 返回 [[center-2, center+3]] 半开区间：边方向相对整格坐标恰好留 5 格。
const door = center => [[center - 2, center + 3]];
const room = (node, x, y, w, h, openings = {}, extra = {}) => ({
    node, x, y, w, h, openings, decor: [], ...extra,
});
const table = (x, y) => ({ kind: 'table', x, y });
const counter = (x, y) => ({ kind: 'counter', x, y });
const stair = (x, y) => ({ kind: 'stairs', x, y });
const bed = (x, y) => ({ kind: 'bed', x, y });
const bench = (x, y) => ({ kind: 'bench', x, y });

function canteenLayout() {
    // 三层并排展示，楼梯与各层取餐窗口可直接选择。
    const first = {
        title: '一楼', width: 400, height: 390,
        rooms: [
            room('hall', 1, 1, 31, 20, { bottom: door(16), right: door(14) }, {
                label: '大厅', decor: [table(30, 32), table(100, 32), table(175, 32),
                    table(250, 32), table(320, 32), table(30, 190), table(100, 190),
                    table(175, 190), table(250, 190), table(320, 190), stair(325, 92)],
            }),
            room('food_window', 8, 21, 17, 10, { top: door(9) }, {
                label: '取餐窗口', decor: [counter(24, 96)],
            }),
        ],
        notes: [
            { x: 345, y: 138, text: '↑ 2F', node: 'second_floor' },
            { x: 351, y: 178, text: '离开 →', exit: true },
        ],
    };
    const second = {
        title: '二楼', width: 400, height: 390,
        rooms: [
            room('west_dining', 1, 1, 16, 12, { bottom: door(8) }, {
                label: '西侧用餐厅', decor: [table(22, 20), table(136, 20), table(22, 112), table(136, 112)],
            }),
            room('east_dining', 17, 1, 15, 12, { bottom: door(7) }, {
                label: '东侧用餐厅', decor: [table(22, 20), table(136, 20), table(22, 112), table(136, 112)],
            }),
            room('second_floor', 1, 13, 31, 7, {
                top: [...door(8), ...door(23)], bottom: door(16),
            }, { label: '楼梯间', decor: [stair(23, 15), stair(324, 15)] }),
            room('food_window_2', 8, 20, 17, 11, { top: door(9) }, {
                label: '取餐窗口', decor: [counter(24, 105)],
            }),
        ],
        notes: [
            { x: 54, y: 221, text: '↓ 1F', node: 'hall' },
            { x: 352, y: 221, text: '↑ 3F', node: 'third_floor' },
        ],
    };
    const third = {
        title: '三楼', width: 400, height: 390,
        rooms: [
            room('terrace', 1, 1, 31, 12, { bottom: door(16) }, {
                label: '露天用餐区', tone: 'outdoor',
                decor: [table(32, 22), table(106, 22), table(246, 22), table(320, 22)],
            }),
            room('third_floor', 1, 13, 31, 7, {
                top: door(16), bottom: [...door(5), ...door(16), ...door(26)],
            }, { label: '楼梯间', decor: [stair(23, 15)] }),
            room('private_room', 1, 20, 10, 11, { top: door(5) }, {
                label: '包厢', decor: [table(44, 105)],
            }),
            room('food_window_3', 11, 20, 11, 11, { top: door(6) }, {
                label: '取餐窗口', decor: [counter(15, 105)],
            }),
            room('rest_area', 22, 20, 10, 11, { top: door(5) }, {
                label: '休息区', decor: [bench(21, 105)],
            }),
        ],
        notes: [{ x: 54, y: 221, text: '↓ 2F', node: 'second_floor' }],
    };
    return { defaultPage: 'canteen', pages: [{ id: 'canteen', title: '食堂', panels: [first, second, third] }] };
}

// 大厅及各宿舍分区共用上下两排房间、中央走廊的布局模板。
function dormPanel(view, centerId, destinations, title, isLobby) {
    const columns = Math.ceil(destinations.length / 2);
    const roomWidth = 16;
    const gridWidth = columns * roomWidth;
    const upper = destinations.slice(0, columns);
    const lower = destinations.slice(columns);
    const doorsFor = ids => ids.flatMap((_, i) => door(i * roomWidth + 8));
    const centerLabel = isLobby && !view.nodes[centerId].name.endsWith('走廊') ? '宿舍大厅' : '走廊';
    const center = room(centerId, 1, 12, gridWidth, 8, {
        top: doorsFor(upper), bottom: doorsFor(lower), left: [[2, 6]],
    }, { label: centerLabel });
    const rooms = [center];
    // appendRow 的 y/h 为整数网格单位；上排 y=1 h=11、下排 y=20 h=11。
    const appendRow = (ids, y, h, side) => ids.forEach((id, i) => {
        const node = view.nodes[id];
        rooms.push(room(id, 1 + i * roomWidth, y, roomWidth, h, { [side]: door(8) }, {
            label: isLobby ? node.name.replace(/走廊$/, '') : node.name,
            decor: id.endsWith('_room') ? [bed(18, side === 'bottom' ? 18 : 106)] : [],
        }));
    });
    appendRow(upper, 1, 11, 'bottom');
    appendRow(lower, 20, 11, 'top');
    return {
        title, width: (gridWidth + 2) * MAP_GRID_SIZE, height: 385, rooms,
        notes: [isLobby
            ? { x: 63, y: 190, text: '← 离开', exit: true }
            : { x: 63, y: 190, text: '← 大厅', node: 'corridor' }],
    };
}

function dormLayout(view) {
    const nodes = view.nodes;
    const connected = nodes.corridor.link_order;
    const zones = connected.filter(id => id.endsWith('_corridor'));
    const destinations = [...zones, ...connected.filter(id => !zones.includes(id))];
    const lobby = { id: 'corridor', title: zones.length ? '大厅与公共设施' : nodes.corridor.name, panels: [
        dormPanel(view, 'corridor', destinations, nodes.corridor.name, true),
    ] };
    const pages = [lobby];
    let defaultPage = lobby.id;
    for (const zone of zones) {
        const title = nodes[zone].name.replace(/走廊$/, '');
        const rooms = nodes[zone].link_order.filter(id => id !== 'corridor');
        pages.push({ id: zone, title, panels: [dormPanel(view, zone, rooms, title, false)] });
        if (view.current_node === zone || rooms.includes(view.current_node)) defaultPage = zone;
    }
    return { defaultPage, pages };
}

export function getMapLayout(view) {
    if (!view?.nodes) return null;
    if (view.region === 'canteen') return canteenLayout();
    if (view.region?.endsWith('_dorm') && view.nodes.corridor) return dormLayout(view);
    return null;
}

// getWallTiles(rooms)：遍历每个房间 4 条边（含端点），门洞区间内跳过整格；
// 用 Map 按绝对整数 x,y 去重，共用墙只生成一格；转角/T交点完整且可复用。
// tone 为 outdoor 或 indoor：任意室内房间占用同一格子时选 indoor，结果不依赖房间顺序。
export function getWallTiles(rooms) {
    const tiles = new Map();
    // openings 为相对边起点的区间；判断整格相对坐标 t - e.from 是否落在任一 [a, b) 半开门洞内。
    const inDoor = (intervals, t) => intervals.some(([a, b]) => t >= a && t < b);
    for (const r of rooms) {
        const tone = r.tone === 'outdoor' ? 'outdoor' : 'indoor';
        const x0 = r.x, x1 = r.x + r.w, y0 = r.y, y1 = r.y + r.h;
        // 每条边从起点到终点逐格遍历（包含两端点）。
        const edges = [
            { side: 'top',    from: x0, to: x1, fixed: y0 },
            { side: 'bottom', from: x0, to: x1, fixed: y1 },
            { side: 'left',   from: y0, to: y1, fixed: x0 },
            { side: 'right',  from: y0, to: y1, fixed: x1 },
        ];
        for (const e of edges) {
            const horizontal = e.side === 'top' || e.side === 'bottom';
            for (let t = e.from; t <= e.to; t++) {
                if (inDoor(r.openings[e.side] || [], t - e.from)) continue;
                const x = horizontal ? t : e.fixed;
                const y = horizontal ? e.fixed : t;
                // indoor 优先覆盖 outdoor，避免结果依赖房间顺序。
                const prev = tiles.get(`${x},${y}`);
                if (!prev || tone === 'indoor') tiles.set(`${x},${y}`, { x, y, tone });
            }
        }
    }
    return Array.from(tiles.values());
}
