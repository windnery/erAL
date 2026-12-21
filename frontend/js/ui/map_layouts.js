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
const shower = (x, y) => ({ kind: 'shower', x, y });
// 露景地图的景物：用于露天地点的 decor 和面板级 decor，尺寸由渲染层按 CSS 像素绘制。
// 公共：植被与岸线。
const pine = (x, y) => ({ kind: 'pine', x, y });
const bush = (x, y) => ({ kind: 'bush', x, y });
const rock = (x, y) => ({ kind: 'rock', x, y });
const wave = (x, y) => ({ kind: 'wave', x, y });
const gull = (x, y) => ({ kind: 'gull', x, y });
const buoy = (x, y) => ({ kind: 'buoy', x, y });
const boat = (x, y) => ({ kind: 'boat', x, y });
// 海滨休闲区。
const railing = (x, y) => ({ kind: 'railing', x, y });
const scope = (x, y) => ({ kind: 'scope', x, y });
const flag = (x, y) => ({ kind: 'flag', x, y });
const steps = (x, y) => ({ kind: 'steps', x, y });
const awning = (x, y) => ({ kind: 'awning', x, y });
const hut = (x, y) => ({ kind: 'hut', x, y });
const mat = (x, y) => ({ kind: 'mat', x, y });
const ball = (x, y) => ({ kind: 'ball', x, y });
const castle = (x, y) => ({ kind: 'castle', x, y });
const palm = (x, y) => ({ kind: 'palm', x, y });
const shell = (x, y) => ({ kind: 'shell', x, y });
const starfish = (x, y) => ({ kind: 'starfish', x, y });
const crab = (x, y) => ({ kind: 'crab', x, y });
const tower = (x, y) => ({ kind: 'tower', x, y });
const kiosk = (x, y) => ({ kind: 'kiosk', x, y });
const rod = (x, y) => ({ kind: 'rod', x, y });
const bucket = (x, y) => ({ kind: 'bucket', x, y });
// 港区公园。
const flowerbed = (x, y) => ({ kind: 'flowerbed', x, y });
const pavilion = (x, y) => ({ kind: 'pavilion', x, y });
const reeds = (x, y) => ({ kind: 'reeds', x, y });
const stones = (x, y) => ({ kind: 'stones', x, y });
const lantern = (x, y) => ({ kind: 'lantern', x, y });
const duck = (x, y) => ({ kind: 'duck', x, y });
const lotus = (x, y) => ({ kind: 'lotus', x, y });
const swing = (x, y) => ({ kind: 'swing', x, y });
const slide = (x, y) => ({ kind: 'slide', x, y });
const log = (x, y) => ({ kind: 'log', x, y });
// 港区码头。
const ship = (x, y) => ({ kind: 'ship', x, y });
const lighthouse = (x, y) => ({ kind: 'lighthouse', x, y });
const bollard = (x, y) => ({ kind: 'bollard', x, y });
const cargo = (x, y) => ({ kind: 'cargo', x, y });
const barrel = (x, y) => ({ kind: 'barrel', x, y });
const anchor = (x, y) => ({ kind: 'anchor', x, y });
const stack = (x, y) => ({ kind: 'stack', x, y });
const lifebuoy = (x, y) => ({ kind: 'lifebuoy', x, y });
const dolphin = (x, y) => ({ kind: 'dolphin', x, y });
// 室内：地毯、热气与盆栽。
const rug = (x, y) => ({ kind: 'rug', x, y });
const steam = (x, y) => ({ kind: 'steam', x, y });
const pot = (x, y) => ({ kind: 'pot', x, y });
// 运动区及公共设施。
const sign = (x, y) => ({ kind: 'sign', x, y });
const canopy = (x, y) => ({ kind: 'canopy', x, y });
const vend = (x, y) => ({ kind: 'vend', x, y });
const scoreboard = (x, y) => ({ kind: 'scoreboard', x, y });
const bleacher = (x, y) => ({ kind: 'bleacher', x, y });
const cone = (x, y) => ({ kind: 'cone', x, y });
const hurdle = (x, y) => ({ kind: 'hurdle', x, y });
const treadmill = (x, y) => ({ kind: 'treadmill', x, y });
const rack = (x, y) => ({ kind: 'rack', x, y });
const banner = (x, y) => ({ kind: 'banner', x, y });
const bin = (x, y) => ({ kind: 'bin', x, y });
const bike = (x, y) => ({ kind: 'bike', x, y });

// 露景地图：墙砖只表示真正的墙体（建筑）。露天地点标记 open 后不绘制墙体和地面，
// 地面由地形层提供，地点之间以相邻表示通行关系；建筑以门洞通向相邻的露天地点。
// zone：露天地点，仅有可点击的地点标记与装饰，坐标为整数格网。
const zone = (node, x, y, w, h, extra = {}) => room(node, x, y, w, h, {}, { open: true, ...extra });
// terrain：地形色块，kind 对应 .terrain-* 样式；radius 为可选的 CSS 圆角（像素或百分比）。
const terrain = (kind, x, y, w, h, radius) => (radius === undefined
    ? { kind, x, y, w, h }
    : { kind, x, y, w, h, radius });
// trail：小径，格网坐标折线，仅示意通行路线。
const trail = (...points) => ({ points });
// scene：面板级景物（不属于任何地点的树木、波浪、船只等），kind 对应 .decor-* 样式，坐标为 CSS 像素。
const scene = (kind, x, y) => ({ kind, x, y });

function canteenLayout() {
    // 三层并排展示，楼梯与各层取餐窗口可直接选择。
    const first = {
        title: '一楼', width: 400, height: 390,
        rooms: [
            room('hall', 1, 1, 31, 20, { bottom: door(16), right: door(14) }, {
                label: '大厅', floor: 'paving', decor: [rug(111, 106), table(30, 32), table(100, 32), table(175, 32),
                    table(250, 32), table(320, 32), table(30, 190), table(100, 190),
                    table(175, 190), table(250, 190), table(320, 190), stair(325, 92)],
            }),
            room('food_window', 8, 21, 17, 10, { top: door(9) }, {
                label: '取餐窗口', floor: 'paving', decor: [counter(24, 96)],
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
                label: '西侧用餐厅', floor: 'wood', decor: [table(22, 20), table(136, 20), table(22, 112), table(136, 112)],
            }),
            room('east_dining', 17, 1, 15, 12, { bottom: door(7) }, {
                label: '东侧用餐厅', floor: 'wood', decor: [table(22, 20), table(136, 20), table(22, 112), table(136, 112)],
            }),
            room('second_floor', 1, 13, 31, 7, {
                top: [...door(8), ...door(23)], bottom: door(16),
            }, { label: '楼梯间', floor: 'plaza', decor: [stair(23, 15), stair(324, 15)] }),
            room('food_window_2', 8, 20, 17, 11, { top: door(9) }, {
                label: '取餐窗口', floor: 'paving', decor: [counter(24, 105)],
            }),
        ],
        notes: [
            { x: 54, y: 221, text: '↓ 1F', node: 'hall' },
            { x: 352, y: 221, text: '↑ 3F', node: 'third_floor' },
        ],
    };
    const third = {
        title: '三楼', width: 400, height: 390,
        // 露天用餐区是露天地点，地面为木平台；楼梯间顶部的门通向这里。
        terrain: [terrain('wood', 1, 1, 31, 12)],
        rooms: [
            zone('terrace', 1, 1, 31, 12, {
                label: '露天用餐区',
                decor: [table(32, 22), table(106, 22), table(246, 22), table(320, 22), railing(140, 6),
                    planter(16, 100), planter(330, 100)],
            }),
            room('third_floor', 1, 13, 31, 7, {
                top: door(16), bottom: [...door(5), ...door(16), ...door(26)],
            }, { label: '楼梯间', floor: 'plaza', decor: [stair(23, 15)] }),
            room('private_room', 1, 20, 10, 11, { top: door(5) }, {
                label: '包厢', floor: 'carpet', decor: [table(44, 105)],
            }),
            room('food_window_3', 11, 20, 11, 11, { top: door(6) }, {
                label: '取餐窗口', floor: 'paving', decor: [counter(15, 105)],
            }),
            room('rest_area', 22, 20, 10, 11, { top: door(5) }, {
                label: '休息区', floor: 'carpet', decor: [bench(21, 105)],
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
    }, {
        label: centerLabel, floor: 'carpet',
        decor: [pot(8, 60), pot(gridWidth * MAP_GRID_SIZE - 26, 60)],
    });
    const rooms = [center];
    // appendRow 的 y/h 为整数网格单位；上排 y=1 h=11、下排 y=20 h=11。
    const appendRow = (ids, y, h, side) => ids.forEach((id, i) => {
        const node = view.nodes[id];
        rooms.push(room(id, 1 + i * roomWidth, y, roomWidth, h, { [side]: door(8) }, {
            label: isLobby ? node.name.replace(/走廊$/, '') : node.name,
            floor: 'wood',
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
                    label: '办公桌', floor: 'wood', decor: [desk(136, 25), sofa(250, 155)],
                }),
                room('reception', 1, 18, 16, 12, { top: door(8) }, {
                    label: '会客室', floor: 'carpet', decor: [rug(21, 58), sofa(34, 12), bench(104, 104)],
                }),
                room('archives', 17, 18, 12, 12, { top: door(6) }, {
                    label: '档案室', floor: 'wood', decor: [shelf(12, 12), shelf(60, 108)],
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
                    label: '阅览室', floor: 'carpet', decor: [
                        rug(75, 154), table(30, 26), table(150, 26), table(30, 92), table(150, 92),
                        table(30, 240), table(150, 240), table(30, 278), table(150, 278),
                    ],
                }),
                room('study_room', 25, 1, 16, 14, { left: door(7) }, {
                    label: '自习室', floor: 'wood', decor: [table(24, 20), table(128, 20), table(24, 124), table(128, 124)],
                }),
                room('stacks', 25, 15, 16, 14, { left: door(7) }, {
                    label: '藏书区', floor: 'wood', decor: [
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
            // 街道与街心广场是露天地点，地面由地形层铺出；西端留一小段出口道路。
            terrain: [
                terrain('paving', 1, 12, 48, 10),
                terrain('road', 1, 15, 4, 4),
                terrain('plaza', 49, 9, 15, 16),
            ],
            rooms: [
                // 上排店铺底边开门朝街，下排三店顶边开门朝街；街道西端为区域出口，东端接广场。
                zone('street', 1, 12, 48, 10, {
                    label: '街道',
                    decor: [lamp(70, 60), lamp(220, 12), lamp(490, 60), bench(150, 96), bench(390, 96),
                        tree(100, 10), tree(420, 12), flowerbed(250, 100), bin(96, 66)],
                }),
                room('shop', 1, 1, 12, 11, { bottom: door(6) }, {
                    label: '商店', floor: 'paving', decor: [shelf(36, 12), counter(20, 104)],
                }),
                room('gift_shop', 13, 1, 12, 11, { bottom: door(6) }, {
                    label: '礼品店', floor: 'paving', decor: [shelf(36, 12), counter(20, 104)],
                }),
                room('flower_shop', 25, 1, 12, 11, { bottom: door(6) }, {
                    label: '花店', floor: 'paving', decor: [planter(12, 12), planter(108, 12), counter(20, 104)],
                }),
                room('clothing_shop', 37, 1, 12, 11, { bottom: door(6) }, {
                    label: '服装店', floor: 'paving', decor: [shelf(36, 12), counter(20, 104)],
                }),
                room('cafe', 1, 22, 12, 11, { top: door(6) }, {
                    label: '咖啡馆', floor: 'wood', decor: [table(18, 20), table(94, 20), counter(20, 104)],
                }),
                room('snack_shop', 13, 22, 12, 11, { top: door(6) }, {
                    label: '小吃店', floor: 'paving', decor: [counter(20, 12), counter(20, 104)],
                }),
                room('dessert_shop', 25, 22, 12, 11, { top: door(6) }, {
                    label: '甜品店', floor: 'paving', decor: [counter(20, 12), counter(20, 104)],
                }),
                zone('plaza', 49, 9, 15, 16, {
                    label: '街心广场',
                    decor: [fountain(70, 18), bench(20, 140), planter(130, 140),
                        planter(20, 16), tree(132, 16), lamp(100, 128), flowerbed(56, 164)],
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
                    label: '大厅', floor: 'carpet',
                    decor: [rug(117, 34), bench(20, 16), bench(294, 16), bench(20, 74), bench(294, 74)],
                }),
                room('arcade', 1, 1, 16, 12, { bottom: door(8) }, {
                    label: '游戏厅', floor: 'carpet', decor: [gameConsole(24, 12), gameConsole(138, 12)],
                }),
                room('cinema', 17, 1, 16, 12, { bottom: door(8) }, {
                    label: '电影院', floor: 'carpet', decor: [screen(41, 10), bench(24, 118), bench(100, 118)],
                }),
                room('tabletop', 1, 21, 16, 12, { top: door(8) }, {
                    label: '桌游室', floor: 'wood', decor: [table(24, 14), table(130, 14), table(24, 92), table(130, 92)],
                }),
                room('karaoke', 17, 21, 16, 12, { top: door(8) }, {
                    label: 'KTV', floor: 'carpet', decor: [speaker(24, 12), speaker(130, 12), sofa(24, 116)],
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
                    label: '前厅', floor: 'paving', decor: [bench(12, 12), bench(94, 12), table(58, 116)],
                }),
                room('rest_area', 1, 13, 14, 12, { top: door(7), right: door(6) }, {
                    label: '休息室', floor: 'wood', decor: [sofa(16, 12), bench(16, 120), table(100, 116)],
                }),
                room('changing_room', 15, 1, 18, 24, {
                    left: [...door(6), ...door(18)], right: door(12),
                }, {
                    label: '更衣间', floor: 'paving', decor: [
                        locker(20, 20), locker(124, 20),
                        locker(20, 228), locker(124, 228),
                    ],
                }),
                room('bath_pool', 33, 5, 20, 16, { left: door(8) }, {
                    label: '大浴池', floor: 'paving', decor: [pool(24, 16), steam(60, 20), steam(150, 30), wave(40, 70), wave(160, 90),
                        bench(24, 150), planter(180, 150)],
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
                    label: '医务室', floor: 'paving', decor: [
                        bed(16, 14), bed(90, 14), medicalCross(150, 14), counter(16, 128),
                    ],
                }),
                room('recovery_room', 19, 1, 22, 15, { left: door(7) }, {
                    label: '休养室', floor: 'paving', decor: [
                        bed(20, 14), bed(100, 14), bed(20, 128), bed(100, 128),
                    ],
                }),
            ],
            notes: [{ x: 50, y: 96, text: '← 离开', exit: true }],
        }] }],
    };
}

// 海滨休闲区：扩大沙滩与海面，观景台、餐厅和垂钓平台沿海滨步道布置。
function seasideLayout() {
    return {
        defaultPage: 'seaside',
        pages: [{ id: 'seaside', title: '海滨休闲区', panels: [{
            title: '海滨休闲区', theme: 'seaside', width: 1008, height: 600,
            terrain: [
                terrain('grass', 1, 1, 82, 16), terrain('sea', 1, 17, 82, 32),
                // 沙滩向海面过渡，浅水和浪花沿错落的岸线铺设。
                terrain('shallow', 1, 38, 57, 5),
                terrain('sand', 1, 24, 57, 14),
                terrain('sand', 1, 38, 14, 1), terrain('sand', 15, 38, 18, 2),
                terrain('sand', 33, 38, 13, 1), terrain('sand', 46, 38, 12, 2),
                terrain('foam', 1, 41, 14, 1), terrain('foam', 15, 42, 18, 1),
                terrain('foam', 33, 41, 13, 1), terrain('foam', 46, 42, 12, 1),
                terrain('paving', 1, 17, 62, 7), terrain('road', 1, 19, 6, 3),
                terrain('wood', 3, 8, 19, 9), terrain('wood', 63, 17, 16, 13),
                terrain('wood', 69, 30, 4, 5),
            ],
            rooms: [
                zone('viewpoint', 3, 8, 19, 9, {
                    label: '观景台',
                    decor: [railing(66, 10), scope(20, 44), bench(136, 84), flag(190, 20)],
                }),
                room('restaurant', 39, 4, 20, 13, { bottom: door(10) }, {
                    label: '海滨餐厅', floor: 'wood',
                    decor: [counter(36, 18), table(28, 62), table(180, 62), table(28, 116), table(180, 116)],
                }),
                zone('promenade', 1, 17, 62, 7, {
                    label: '海滨步道',
                    decor: [lamp(84, 12), lamp(264, 8), lamp(524, 8), bench(168, 60), bench(478, 60), palm(672, 10)],
                }),
                zone('fishing_spot', 63, 17, 16, 13, {
                    label: '垂钓区',
                    decor: [lamp(144, 24), rod(24, 105), rod(148, 105), bucket(169, 137)],
                }),
                zone('beach', 1, 24, 57, 14, {
                    label: '沙滩',
                    // 西侧集中布置遮阳伞与躺椅，东侧保留运动和救生设施，中部及岸边留空。
                    decor: [parasol(60, 36), mat(36, 84), mat(100, 84),
                        parasol(228, 36), mat(204, 84), mat(268, 120), net(510, 48), tower(612, 24)],
                }),
            ],
            // 树林集中在北侧，海面仅用少量船只和浪花点缀。
            decor: [
                tree(60, 36), pine(108, 48), tree(156, 30), tree(204, 54),
                tree(312, 36), bush(360, 60), pine(744, 42), tree(792, 66),
                tree(840, 36), bush(888, 60), pine(936, 42),
                tree(540, 10), tree(612, 10), steps(135, 198),
                boat(120, 522), boat(384, 540), boat(900, 510),
                wave(264, 506), wave(552, 528), wave(778, 545), gull(336, 470), gull(672, 480),
            ],
            notes: [{ x: 55, y: 246, text: '← 离开', exit: true }, { x: 156, y: 570, text: '海' }],
        }] }],
    };
}

// 港区公园（露景）：整片草地上的开放公园，北、西、东三面是树篱，南面是林带。
// 花园靠着西门，草坪在东北并带一组游乐设施，凉亭在西南，湖畔占东南一角并带一片湖面和小岛；
// 小径把四处连成一圈，另有一条支路通向湖岸。花园西侧为区域出口。
function parkLayout() {
    return {
        defaultPage: 'park',
        pages: [{ id: 'park', title: '港区公园', panels: [{
            title: '港区公园', theme: 'park', width: 600, height: 408,
            terrain: [
                terrain('grass', 1, 1, 48, 32),
                terrain('lake', 30, 23, 18, 10, '45%'),
                terrain('grass', 38, 27, 3, 2, '50%'),
                terrain('plaza', 1, 14, 8, 3),
                terrain('hedge', 1, 1, 47, 1),
                terrain('hedge', 1, 2, 1, 12),
                terrain('hedge', 1, 17, 1, 16),
                terrain('hedge', 48, 1, 1, 32),
            ],
            // 小径：西门进入后沿外圈绕行一周，串起花园、草坪、湖畔与凉亭；支路通向湖岸。
            paths: [
                trail([1, 15], [7, 15]),
                trail([7, 14], [43, 14], [43, 19], [23, 19], [23, 30], [7, 30], [7, 14]),
                trail([23, 22], [29, 22]),
            ],
            rooms: [
                zone('garden', 1, 1, 24, 16, {
                    label: '花园',
                    decor: [flowerbed(24, 20), flowerbed(200, 20), fountain(24, 56), lamp(96, 22), lamp(200, 60),
                        bench(100, 50), tree(216, 66), bush(208, 120), flowerbed(200, 136),
                        sign(10, 102), bike(64, 104), flowerbed(76, 140), stones(144, 150), bin(12, 170)],
                }),
                zone('lawn', 25, 1, 24, 16, {
                    label: '草坪',
                    decor: [swing(20, 14), slide(72, 10), bench(110, 20), pine(190, 14), tree(244, 44),
                        tree(178, 104), bush(40, 130), log(56, 100), lamp(84, 124), mat(130, 134)],
                }),
                zone('pavilion', 1, 17, 24, 16, {
                    label: '凉亭',
                    decor: [pavilion(102, 6), table(128, 30), bench(190, 30), lantern(94, 78), lantern(188, 78),
                        tree(28, 108), bush(206, 112), stones(118, 138)],
                }),
                // 湖畔的标记放在西岸，湖面与其中的小岛在东南。
                zone('lakefront', 25, 17, 24, 16, {
                    label: '湖畔', labelAt: [30, 96],
                    decor: [bench(80, 28), stones(52, 52), reeds(70, 76), reeds(110, 56), lantern(88, 102),
                        duck(196, 92), duck(140, 156), lotus(150, 110), lotus(220, 160), lotus(120, 90),
                        tree(226, 40), pine(34, 126)],
                }),
            ],
            // 面板级景物：树篱内侧的树木与灌木、南面的林带、湖中岛上的树、西门外的告示牌。
            decor: [
                tree(122, 22), pine(150, 24), bush(176, 40), tree(522, 22), bush(556, 34),
                tree(552, 92), bush(548, 150), pine(544, 196),
                tree(104, 366), pine(150, 362), bush(196, 372), tree(240, 366), pine(290, 366),
                tree(460, 318),
            ],
            notes: [
                { x: 55, y: 164, text: '← 离开', exit: true },
                { x: 408, y: 342, text: '湖' },
            ],
        }] }],
    };
}

// 港区码头（露景）：东北和南侧是海面，西北是陆地。委托中心是陆地北侧唯一的建筑，门开向南侧的广场；
// 广场东侧是石砌岸沿，栈桥自岸沿伸入海面，尽头东侧是停泊区，两艘轮船停靠在栈桥旁；
// 东缘是一道防波堤，灯塔立在堤的北端。广场西侧为区域出口。
function harborLayout() {
    return {
        defaultPage: 'harbor',
        pages: [{ id: 'harbor', title: '港区码头', panels: [{
            title: '港区码头', theme: 'harbor', width: 600, height: 408,
            terrain: [
                terrain('sea', 1, 1, 48, 32),
                terrain('grass', 1, 1, 24, 12),
                terrain('plaza', 1, 13, 26, 16),
                // 岸沿：陆地与广场朝水的一侧，以及东缘的防波堤。
                terrain('quay', 25, 1, 1, 12),
                terrain('quay', 25, 13, 2, 1),
                terrain('quay', 27, 13, 1, 16),
                terrain('quay', 1, 29, 27, 1),
                terrain('quay', 48, 3, 1, 23),
                terrain('wood', 27, 17, 12, 8),
                terrain('road', 1, 20, 6, 4),
            ],
            rooms: [
                room('commission_office', 4, 3, 15, 10, { bottom: door(8) }, {
                    label: '委托中心', labelAt: [90, 66], floor: 'carpet',
                    decor: [desk(8, 10), shelf(100, 12), planter(150, 44), table(16, 96), table(140, 96)],
                }),
                zone('plaza', 1, 13, 26, 16, {
                    label: '码头广场',
                    decor: [lamp(40, 12), planter(60, 14), bench(12, 48), bin(100, 60), stack(198, 10),
                        stack(244, 12), cargo(200, 40), barrel(236, 42), anchor(236, 120),
                        bollard(292, 16), bollard(292, 60), lifebuoy(282, 80), bollard(292, 104),
                        lamp(280, 118), bollard(292, 148), stack(250, 164),
                        planter(52, 148), kiosk(76, 146), bench(120, 150), flowerbed(124, 172),
                        cargo(200, 168), barrel(226, 172)],
                }),
                zone('pier', 27, 17, 12, 8, {
                    label: '栈桥',
                    decor: [crane(8, 6), lamp(102, 8), bollard(48, 8), bollard(120, 8), rod(100, 36),
                        cargo(12, 62), barrel(52, 76), lamp(126, 66)],
                }),
                zone('berths', 39, 5, 10, 24, {
                    label: '停泊区',
                    decor: [ship(6, 36), boat(6, 78), ship(6, 200), boat(6, 238),
                        buoy(6, 12), buoy(96, 150), buoy(104, 70)],
                }),
            ],
            // 面板级景物：陆地上的树木与灌木、灯塔、海面上的波浪、海鸥与海豚。
            decor: [
                bush(56, 14), bush(104, 16), bush(160, 14), bush(206, 16),
                tree(14, 44), bush(10, 96), pine(258, 44), tree(240, 86), bush(256, 124),
                lighthouse(568, 36),
                wave(340, 36), wave(400, 24), wave(470, 44), wave(524, 30), wave(360, 84), wave(434, 100),
                wave(520, 78), wave(350, 136), wave(420, 148), wave(500, 130), wave(548, 160),
                wave(380, 186), wave(454, 180), wave(500, 240), wave(480, 336),
                wave(30, 380), wave(110, 380), wave(200, 372), wave(260, 382), wave(330, 370),
                wave(410, 378), wave(474, 362), wave(556, 350), boat(150, 358),
                gull(392, 60), gull(486, 84), gull(440, 200), gull(466, 236), gull(400, 292), gull(544, 66),
                dolphin(562, 330), dolphin(72, 368),
            ],
            notes: [
                { x: 55, y: 252, text: '← 离开', exit: true },
                { x: 520, y: 384, text: '海' },
            ],
        }] }],
    };
}

// 运动区：北侧更衣与洗浴设施，中部横向运动场和室内设施，南侧为入口步道及两个独立球场。
function sportsAreaLayout() {
    return {
        defaultPage: 'sports_area',
        pages: [{ id: 'sports_area', title: '运动区', panels: [{
            title: '运动区', theme: 'sports_area', width: 1056, height: 636,
            terrain: [
                terrain('grass', 1, 1, 86, 51),
                // 横向环形跑道及中央草坪。
                terrain('clay', 2, 10, 30, 18, '108px'),
                terrain('lane', 3, 11, 28, 16, '96px'),
                terrain('lane', 4, 12, 26, 14, '84px'),
                terrain('lawn', 5, 13, 24, 12, '72px'),
                terrain('poolwater', 64, 9, 22, 20),
                terrain('plaza', 20, 29, 54, 7), terrain('road', 1, 31, 19, 3),
                terrain('basketball', 7, 37, 28, 13), terrain('tennis', 51, 37, 28, 13),
            ],
            rooms: [
                room('changing_room', 26, 1, 46, 8, {
                    bottom: [...door(3), ...door(16), ...door(30), ...door(42)], right: door(4),
                }, {
                    label: '更衣间', floor: 'paving',
                    decor: [locker(22, 8), locker(150, 8), locker(332, 8), locker(445, 8)],
                }),
                room('shower_room', 72, 1, 14, 8, { left: door(4) }, {
                    label: '洗浴间', floor: 'paving',
                    decor: [shower(18, 8), shower(140, 8), bench(48, 76)],
                }),
                zone('sports_field', 1, 9, 32, 20, {
                    label: '运动场',
                    decor: [goal(68, 114), goal(280, 114)],
                }),
                room('gym', 35, 9, 14, 20, { top: door(7), bottom: door(7) }, {
                    label: '健身房', floor: 'paving',
                    decor: [treadmill(10, 14), treadmill(130, 14), rack(10, 62), dumbbell(128, 62),
                        rack(10, 176), dumbbell(126, 172), bench(84, 210)],
                }),
                zone('rest_area', 51, 9, 11, 20, {
                    label: '休息区',
                    decor: [canopy(30, 14), bench(31, 47), bench(31, 192), pot(10, 164)],
                }),
                room('swimming_pool', 64, 9, 22, 20, { top: door(4), bottom: door(4) }, {
                    label: '游泳池', ground: true,
                    decor: [wave(32, 56), wave(180, 172)],
                }),
                zone('basketball_court', 5, 36, 32, 15, {
                    label: '篮球场',
                    decor: [hoop(36, 78), hoop(328, 78)],
                }),
                zone('entrance', 20, 29, 54, 7, {
                    label: '入口',
                    decor: [banner(120, 8), lamp(220, 8), lamp(458, 8), bench(110, 62), bench(500, 62)],
                }),
                zone('tennis_court', 49, 36, 32, 15, {
                    label: '网球场',
                    decor: [net(168, 24), net(168, 138)],
                }),
            ],
            // 看台和记分牌集中布置于运动场北侧，其他景物仅作为外围绿化。
            decor: [
                bleacher(42, 66), bleacher(124, 66), scoreboard(210, 64),
                tree(22, 18), pine(62, 20), bush(108, 28), tree(174, 16), tree(262, 36),
                tree(450, 466), pine(490, 480), bush(536, 500),
                tree(990, 448), pine(1008, 486), bush(990, 542),
            ],
            notes: [{ x: 284, y: 390, text: '← 离开', exit: true }],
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
// 露天地点（open）没有墙体，不参与绘制。
export function getWallTiles(rooms) {
    const tiles = new Map();
    // openings 为相对边起点的区间；判断整格相对坐标 t - e.from 是否落在任一 [a, b) 半开门洞内。
    const inDoor = (intervals, t) => intervals.some(([a, b]) => t >= a && t < b);
    for (const r of rooms) {
        if (r.open) continue;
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
