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
// 新增装饰类型：尺寸由渲染层按 CSS 像素绘制，坐标同为像素。
const desk = (x, y) => ({ kind: 'desk', x, y });
const sofa = (x, y) => ({ kind: 'sofa', x, y });
const shelf = (x, y) => ({ kind: 'shelf', x, y });
const planter = (x, y) => ({ kind: 'planter', x, y });
const fountain = (x, y) => ({ kind: 'fountain', x, y });
const lamp = (x, y) => ({ kind: 'lamp', x, y });
// 娱乐中心/公共浴场/医疗中心新增装饰：尺寸由渲染层按 CSS 像素绘制。
const gameConsole = (x, y) => ({ kind: 'console', x, y });
const screen = (x, y) => ({ kind: 'screen', x, y });
const speaker = (x, y) => ({ kind: 'speaker', x, y });
const locker = (x, y) => ({ kind: 'locker', x, y });
const pool = (x, y) => ({ kind: 'pool', x, y });
const medicalCross = (x, y) => ({ kind: 'medical_cross', x, y });
// 海滨休闲区/港区公园/港区码头/运动区新增装饰：尺寸由渲染层按 CSS 像素绘制。
const parasol = (x, y) => ({ kind: 'parasol', x, y });
const tree = (x, y) => ({ kind: 'tree', x, y });
const crane = (x, y) => ({ kind: 'crane', x, y });
const hoop = (x, y) => ({ kind: 'hoop', x, y });
const net = (x, y) => ({ kind: 'net', x, y });
const goal = (x, y) => ({ kind: 'goal', x, y });
const dumbbell = (x, y) => ({ kind: 'dumbbell', x, y });
const lanes = (x, y) => ({ kind: 'lanes', x, y });
const shower = (x, y) => ({ kind: 'shower', x, y });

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

// 指挥室：办公桌居中，会客室与档案室分居下方；出口开在办公桌左侧外墙。
function officeLayout() {
    return {
        defaultPage: 'office',
        pages: [{ id: 'office', title: '指挥室', panels: [{
            title: '指挥室', theme: 'office', width: 360, height: 372,
            rooms: [
                // 办公桌底部双门通下方会客室与档案室，左侧门为区域出口。
                room('desk', 1, 1, 28, 17, { bottom: [...door(8), ...door(22)], left: door(10) }, {
                    label: '办公桌', decor: [desk(136, 25), sofa(250, 155)],
                }),
                room('reception', 1, 18, 16, 12, { top: door(8) }, {
                    label: '会客室', decor: [sofa(34, 12), bench(104, 104)],
                }),
                room('archives', 17, 18, 12, 12, { top: door(6) }, {
                    label: '档案室', decor: [shelf(12, 12), shelf(60, 108)],
                }),
            ],
            notes: [{ x: 55, y: 132, text: '← 离开', exit: true }],
        }] }],
    };
}

// 图书室：阅览室居左，自习室与藏书区上下排列于右侧。
function libraryLayout() {
    return {
        defaultPage: 'library',
        pages: [{ id: 'library', title: '图书室', panels: [{
            title: '图书室', theme: 'library', width: 504, height: 360,
            rooms: [
                // 阅览室右侧双门通自习室与藏书区，左侧门为区域出口。
                room('reading_room', 1, 1, 24, 28, {
                    right: [...door(7), ...door(21)], left: door(14),
                }, {
                    label: '阅览室', decor: [
                        table(30, 26), table(150, 26), table(30, 92), table(150, 92),
                        table(30, 240), table(150, 240), table(30, 278), table(150, 278),
                    ],
                }),
                room('study_room', 25, 1, 16, 14, { left: door(7) }, {
                    label: '自习室', decor: [table(24, 20), table(128, 20), table(24, 124), table(128, 124)],
                }),
                room('stacks', 25, 15, 16, 14, { left: door(7) }, {
                    label: '藏书区', decor: [
                        shelf(16, 14), shelf(108, 14), shelf(16, 128), shelf(108, 128),
                    ],
                }),
            ],
            notes: [{ x: 55, y: 180, text: '← 离开', exit: true }],
        }] }],
    };
}

// 商店街：露天街道横贯左侧，两侧店铺朝街开门，右端接街心广场。
function shopStreetLayout() {
    return {
        defaultPage: 'shop_street',
        pages: [{ id: 'shop_street', title: '商店街', panels: [{
            title: '商店街', theme: 'shop_street', width: 780, height: 408,
            rooms: [
                // 上排店铺底边开门朝街，下排三店顶边开门朝街；
                // 街道底部仅开三个门洞对应下排店铺；左右各留一门：左为出口，右通广场。
                room('street', 1, 12, 48, 10, {
                    top: [...door(6), ...door(18), ...door(30), ...door(42)],
                    bottom: [...door(6), ...door(18), ...door(30)],
                    left: door(5), right: door(5),
                }, {
                    label: '街道', tone: 'outdoor',
                    decor: [lamp(70, 60), lamp(220, 12), lamp(490, 60), bench(150, 96), bench(390, 96)],
                }),
                room('shop', 1, 1, 12, 11, { bottom: door(6) }, {
                    label: '商店', decor: [shelf(36, 12), counter(20, 104)],
                }),
                room('gift_shop', 13, 1, 12, 11, { bottom: door(6) }, {
                    label: '礼品店', decor: [shelf(36, 12), counter(20, 104)],
                }),
                room('flower_shop', 25, 1, 12, 11, { bottom: door(6) }, {
                    label: '花店', decor: [planter(12, 12), planter(108, 12), counter(20, 104)],
                }),
                room('clothing_shop', 37, 1, 12, 11, { bottom: door(6) }, {
                    label: '服装店', decor: [shelf(36, 12), counter(20, 104)],
                }),
                room('cafe', 1, 22, 12, 11, { top: door(6) }, {
                    label: '咖啡馆', decor: [table(18, 20), table(94, 20), counter(20, 104)],
                }),
                room('snack_shop', 13, 22, 12, 11, { top: door(6) }, {
                    label: '小吃店', decor: [counter(20, 12), counter(20, 104)],
                }),
                room('dessert_shop', 25, 22, 12, 11, { top: door(6) }, {
                    label: '甜品店', decor: [counter(20, 12), counter(20, 104)],
                }),
                // 广场左门与街道右门对齐，同为露天区域。
                room('plaza', 49, 9, 15, 16, { left: door(8) }, {
                    label: '街心广场', tone: 'outdoor',
                    decor: [fountain(70, 18), bench(20, 140), planter(130, 140)],
                }),
            ],
            notes: [{ x: 55, y: 204, text: '← 离开', exit: true }],
        }] }],
    };
}

// 娱乐中心：大厅居中，四间娱乐场所分列上下；左门为区域出口。
function entertainmentCenterLayout() {
    return {
        defaultPage: 'entertainment_center',
        pages: [{ id: 'entertainment_center', title: '娱乐中心', panels: [{
            title: '娱乐中心', theme: 'entertainment_center', width: 408, height: 408,
            rooms: [
                room('lobby', 1, 13, 32, 8, {
                    top: [...door(8), ...door(24)], bottom: [...door(8), ...door(24)],
                    left: door(4),
                }, {
                    label: '大厅', decor: [bench(20, 16), bench(294, 16), bench(20, 74), bench(294, 74)],
                }),
                room('arcade', 1, 1, 16, 12, { bottom: door(8) }, {
                    label: '游戏厅', decor: [gameConsole(24, 12), gameConsole(138, 12)],
                }),
                room('cinema', 17, 1, 16, 12, { bottom: door(8) }, {
                    label: '电影院', decor: [screen(41, 10), bench(24, 118), bench(100, 118)],
                }),
                room('tabletop', 1, 21, 16, 12, { top: door(8) }, {
                    label: '桌游室', decor: [table(24, 14), table(130, 14), table(24, 92), table(130, 92)],
                }),
                room('karaoke', 17, 21, 16, 12, { top: door(8) }, {
                    label: 'KTV', decor: [speaker(24, 12), speaker(130, 12), sofa(24, 116)],
                }),
            ],
            notes: [{ x: 55, y: 204, text: '← 离开', exit: true }],
        }] }],
    };
}

// 公共浴场：前厅与休息室居左，更衣间居中，大浴池在右；前厅左门为区域出口。
function publicBathLayout() {
    return {
        defaultPage: 'public_bath',
        pages: [{ id: 'public_bath', title: '公共浴场', panels: [{
            title: '公共浴场', theme: 'public_bath', width: 648, height: 312,
            rooms: [
                room('lobby', 1, 1, 14, 12, {
                    bottom: door(7), right: door(6), left: door(6),
                }, {
                    label: '前厅', decor: [bench(12, 12), bench(94, 12), table(58, 116)],
                }),
                room('rest_area', 1, 13, 14, 12, { top: door(7), right: door(6) }, {
                    label: '休息室', decor: [sofa(16, 12), bench(16, 120), table(100, 116)],
                }),
                room('changing_room', 15, 1, 18, 24, {
                    left: [...door(6), ...door(18)], right: door(12),
                }, {
                    label: '更衣间', decor: [
                        locker(20, 20), locker(124, 20),
                        locker(20, 228), locker(124, 228),
                    ],
                }),
                room('bath_pool', 33, 5, 20, 16, { left: door(8) }, {
                    label: '大浴池', decor: [pool(36, 12), bench(24, 140), planter(180, 140)],
                }),
            ],
            notes: [{ x: 42, y: 84, text: '← 离开', exit: true }],
        }] }],
    };
}

// 医疗中心：医务室居左，休养室在右；医务室左门为区域出口。
function medicalCenterLayout() {
    return {
        defaultPage: 'medical_center',
        pages: [{ id: 'medical_center', title: '医疗中心', panels: [{
            title: '医疗中心', theme: 'medical_center', width: 504, height: 204,
            rooms: [
                room('clinic', 1, 1, 18, 15, { right: door(7), left: door(7) }, {
                    label: '医务室', decor: [
                        bed(16, 14), bed(90, 14), medicalCross(150, 14), counter(16, 128),
                    ],
                }),
                room('recovery_room', 19, 1, 22, 15, { left: door(7) }, {
                    label: '休养室', decor: [
                        bed(20, 14), bed(100, 14), bed(20, 128), bed(100, 128),
                    ],
                }),
            ],
            notes: [{ x: 50, y: 96, text: '← 离开', exit: true }],
        }] }],
    };
}

// 海滨休闲区：步道横贯中部，沙滩在南侧，观景台、垂钓区与海滨餐厅排在北侧朝步道开门；步道左门为区域出口。
function seasideLayout() {
    return {
        defaultPage: 'seaside',
        pages: [{ id: 'seaside', title: '海滨休闲区', panels: [{
            title: '海滨休闲区', theme: 'seaside', width: 600, height: 408,
            rooms: [
                room('viewpoint', 1, 1, 16, 12, { bottom: door(8) }, {
                    label: '观景台', tone: 'outdoor',
                    decor: [bench(10, 12), bench(112, 12), planter(12, 108), planter(156, 108), lamp(90, 14)],
                }),
                room('fishing_spot', 17, 1, 16, 12, { bottom: door(8) }, {
                    label: '垂钓区', tone: 'outdoor',
                    decor: [bench(10, 12), bench(112, 12), planter(12, 108), tree(156, 60), lamp(90, 14)],
                }),
                room('restaurant', 33, 1, 16, 12, { bottom: door(8) }, {
                    label: '海滨餐厅',
                    decor: [counter(24, 12), table(16, 108), table(144, 108)],
                }),
                // 步道顶部三门对准北侧三处地点，底部中门通沙滩，左门为区域出口。
                room('promenade', 1, 13, 48, 8, {
                    top: [...door(8), ...door(24), ...door(40)], bottom: door(24), left: door(4),
                }, {
                    label: '海滨步道', tone: 'outdoor',
                    decor: [lamp(150, 20), tree(200, 16), tree(370, 16), lamp(420, 20),
                        bench(84, 62), bench(480, 60), planter(545, 14)],
                }),
                room('beach', 1, 21, 48, 12, { top: door(24) }, {
                    label: '沙滩', tone: 'outdoor',
                    decor: [parasol(40, 22), bench(90, 26), parasol(130, 92), parasol(200, 92),
                        parasol(370, 92), parasol(430, 24), parasol(510, 92), tree(540, 20)],
                }),
            ],
            notes: [{ x: 55, y: 204, text: '← 离开', exit: true }],
        }] }],
    };
}

// 港区公园：花园、草坪、凉亭与湖畔围成四环，相邻地点两两开门；花园左门为区域出口。
function parkLayout() {
    return {
        defaultPage: 'park',
        pages: [{ id: 'park', title: '港区公园', panels: [{
            title: '港区公园', theme: 'park', width: 552, height: 360,
            rooms: [
                // 花园右门通草坪，底门通凉亭，左门为区域出口。
                room('garden', 1, 1, 22, 14, { right: door(7), bottom: door(11), left: door(4) }, {
                    label: '花园', tone: 'outdoor',
                    decor: [planter(46, 12), planter(120, 12), planter(228, 12), lamp(60, 100),
                        tree(196, 104), planter(232, 132), planter(36, 130)],
                }),
                room('lawn', 23, 1, 22, 14, { left: door(7), bottom: door(11) }, {
                    label: '草坪', tone: 'outdoor',
                    decor: [tree(20, 16), tree(200, 16), tree(40, 116), bench(184, 122), lamp(244, 94)],
                }),
                room('pavilion', 1, 15, 22, 14, { top: door(11), right: door(7) }, {
                    label: '凉亭', tone: 'outdoor',
                    decor: [bench(14, 16), bench(180, 16), table(116, 120), lamp(28, 118)],
                }),
                // 湖畔以水面装饰示意湖岸。
                room('lakefront', 23, 15, 22, 14, { top: door(11), left: door(7) }, {
                    label: '湖畔', tone: 'outdoor',
                    decor: [tree(16, 16), bench(184, 20), lamp(240, 70), tree(16, 128), pool(84, 114)],
                }),
            ],
            notes: [{ x: 55, y: 60, text: '← 离开', exit: true }],
        }] }],
    };
}

// 港区码头：委托中心在广场北侧，栈桥自广场向右延伸至停泊区；广场左门为区域出口。
function harborLayout() {
    return {
        defaultPage: 'harbor',
        pages: [{ id: 'harbor', title: '港区码头', panels: [{
            title: '港区码头', theme: 'harbor', width: 600, height: 312,
            rooms: [
                room('commission_office', 1, 1, 16, 12, { bottom: door(8) }, {
                    label: '委托中心',
                    decor: [desk(24, 10), shelf(110, 12), table(16, 110), table(144, 110)],
                }),
                // 停泊区左门与栈桥右门对齐，水面装饰示意泊位。
                room('berths', 33, 1, 16, 24, { left: door(18) }, {
                    label: '停泊区', tone: 'outdoor',
                    decor: [crane(44, 12), crane(136, 12), pool(12, 64), bench(116, 190), lamp(150, 258)],
                }),
                // 广场顶门通委托中心，右门通栈桥，左门为区域出口。
                room('plaza', 1, 13, 16, 12, { top: door(8), right: door(6), left: door(6) }, {
                    label: '码头广场', tone: 'outdoor',
                    decor: [planter(12, 12), lamp(46, 12), planter(156, 12), planter(16, 112), bench(116, 112)],
                }),
                room('pier', 17, 13, 16, 12, { left: door(6), right: door(6) }, {
                    label: '栈桥', tone: 'outdoor',
                    decor: [lamp(20, 12), lamp(160, 12), locker(60, 112)],
                }),
            ],
            notes: [{ x: 42, y: 228, text: '← 离开', exit: true }],
        }] }],
    };
}

// 运动区：更衣间沿顶部横贯，洗浴间靠其左端；运动场、健身房、休息区与游泳池居中一排，
// 上通更衣间、下通入口，篮球场与网球场分列两端；入口横贯底部，左门为区域出口。
function sportsAreaLayout() {
    return {
        defaultPage: 'sports_area',
        pages: [{ id: 'sports_area', title: '运动区', panels: [{
            title: '运动区', theme: 'sports_area', width: 852, height: 324,
            rooms: [
                // 更衣间左门通洗浴间，底部四门对准下方四间设施。
                room('changing_room', 10, 1, 51, 7, {
                    left: door(4), bottom: [...door(3), ...door(15), ...door(27), ...door(39)],
                }, {
                    label: '更衣间',
                    decor: [locker(76, 8), locker(200, 8), locker(388, 8), locker(528, 8)],
                }),
                room('shower_room', 1, 1, 9, 7, { right: door(4) }, {
                    label: '洗浴间',
                    decor: [shower(10, 8)],
                }),
                room('basketball_court', 1, 8, 9, 11, { bottom: door(4) }, {
                    label: '篮球场', tone: 'outdoor',
                    decor: [hoop(10, 8), hoop(78, 8)],
                }),
                // 四间设施的顶部与底部各开一门，分别对准更衣间与入口。
                room('sports_field', 10, 8, 12, 11, { top: door(3), bottom: door(3) }, {
                    label: '运动场', tone: 'outdoor',
                    decor: [goal(102, 12), lamp(106, 52), goal(102, 106)],
                }),
                room('gym', 22, 8, 12, 11, { top: door(3), bottom: door(3) }, {
                    label: '健身房',
                    decor: [dumbbell(104, 14), dumbbell(104, 52), dumbbell(104, 84), dumbbell(104, 112)],
                }),
                room('rest_area', 34, 8, 12, 11, { top: door(3), bottom: door(3) }, {
                    label: '休息区',
                    decor: [table(102, 10), lamp(106, 54), table(102, 106)],
                }),
                room('swimming_pool', 46, 8, 15, 11, { top: door(3), bottom: door(3) }, {
                    label: '游泳池',
                    decor: [lanes(122, 14)],
                }),
                room('tennis_court', 61, 8, 9, 11, { bottom: door(4) }, {
                    label: '网球场', tone: 'outdoor',
                    decor: [net(30, 8), lamp(84, 100)],
                }),
                // 入口顶部六门自左至右对应篮球场、四间设施与网球场，左门为区域出口。
                room('entrance', 1, 19, 69, 7, {
                    top: [...door(4), ...door(12), ...door(24), ...door(36), ...door(48), ...door(64)],
                    left: door(4),
                }, {
                    label: '入口', tone: 'outdoor',
                    decor: [planter(84, 30), planter(350, 30), bench(482, 30), bench(644, 30), planter(718, 30)],
                }),
            ],
            notes: [{ x: 55, y: 276, text: '← 离开', exit: true }],
        }] }],
    };
}

export function getMapLayout(view) {
    if (!view?.nodes) return null;
    if (view.region === 'canteen') return canteenLayout();
    // 新增三个单页区域：指挥室、图书室与商店街。
    if (view.region === 'office') return officeLayout();
    if (view.region === 'library') return libraryLayout();
    if (view.region === 'shop_street') return shopStreetLayout();
    // 新增三个单页区域：娱乐中心、公共浴场与医疗中心。
    if (view.region === 'entertainment_center') return entertainmentCenterLayout();
    if (view.region === 'public_bath') return publicBathLayout();
    if (view.region === 'medical_center') return medicalCenterLayout();
    // 海滨休闲区、港区公园与港区码头。
    if (view.region === 'seaside') return seasideLayout();
    if (view.region === 'park') return parkLayout();
    if (view.region === 'harbor') return harborLayout();
    // 运动区：入口与更衣间两条通道交叉连接四间设施。
    if (view.region === 'sports_area') return sportsAreaLayout();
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
