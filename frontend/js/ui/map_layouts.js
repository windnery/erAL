// 地图布局坐标独立于游戏中的 links，门洞与实际通行关系对应。
const door = center => [[center - 30, center + 30]];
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
            room('hall', 10, 10, 380, 245, { bottom: door(190), right: door(166) }, {
                label: '大厅', decor: [table(30, 32), table(100, 32), table(175, 32),
                    table(250, 32), table(320, 32), table(30, 190), table(100, 190),
                    table(175, 190), table(250, 190), table(320, 190), stair(325, 92)],
            }),
            room('food_window', 100, 255, 200, 120, { top: door(100) }, {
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
            room('west_dining', 10, 10, 190, 140, { bottom: door(95) }, {
                label: '西侧用餐厅', decor: [table(22, 20), table(136, 20), table(22, 112), table(136, 112)],
            }),
            room('east_dining', 200, 10, 190, 140, { bottom: door(95) }, {
                label: '东侧用餐厅', decor: [table(22, 20), table(136, 20), table(22, 112), table(136, 112)],
            }),
            room('second_floor', 10, 150, 380, 96, {
                top: [...door(95), ...door(285)], bottom: door(190),
            }, { label: '楼梯间', decor: [stair(23, 15), stair(324, 15)] }),
            room('food_window_2', 100, 246, 200, 129, { top: door(100) }, {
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
            room('terrace', 10, 10, 380, 140, { bottom: door(190) }, {
                label: '露天用餐区', tone: 'outdoor',
                decor: [table(32, 22), table(106, 22), table(246, 22), table(320, 22)],
            }),
            room('third_floor', 10, 150, 380, 96, {
                top: door(190), bottom: [...door(63), ...door(190), ...door(317)],
            }, { label: '楼梯间', decor: [stair(23, 15)] }),
            room('private_room', 10, 246, 126, 129, { top: door(63) }, {
                label: '包厢', decor: [table(44, 105)],
            }),
            room('food_window_3', 136, 246, 128, 129, { top: door(64) }, {
                label: '取餐窗口', decor: [counter(15, 105)],
            }),
            room('rest_area', 264, 246, 126, 129, { top: door(63) }, {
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
    const roomWidth = 190;
    const width = columns * roomWidth;
    const upper = destinations.slice(0, columns);
    const lower = destinations.slice(columns);
    const doorsFor = ids => ids.flatMap((_, i) => door(i * roomWidth + roomWidth / 2));
    const center = room(centerId, 10, 142, width, 96, {
        top: doorsFor(upper), bottom: doorsFor(lower), left: [[28, 68]],
    }, { label: isLobby ? '宿舍大厅' : '走廊' });
    const rooms = [center];
    const appendRow = (ids, y, side) => ids.forEach((id, i) => {
        const node = view.nodes[id];
        rooms.push(room(id, 10 + i * roomWidth, y, roomWidth, 132, { [side]: door(roomWidth / 2) }, {
            label: isLobby ? node.name.replace(/走廊$/, '') : node.name,
            decor: isLobby ? [] : [bed(18, side === 'bottom' ? 18 : 106)],
        }));
    });
    appendRow(upper, 10, 'bottom');
    appendRow(lower, 238, 'top');
    return {
        title, width: width + 20, height: 385, rooms,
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
    const lobby = { id: 'corridor', title: '大厅与公共设施', panels: [
        dormPanel(view, 'corridor', destinations, '白鹰宿舍大厅', true),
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
    if (view.region === 'eagle_union_dorm') return dormLayout(view);
    return null;
}
