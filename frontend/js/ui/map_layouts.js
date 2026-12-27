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
const grassTuft = (x, y) => ({ kind: 'grass_tuft', x, y });
const pavilion = (x, y) => ({ kind: 'pavilion', x, y });
const reeds = (x, y) => ({ kind: 'reeds', x, y });
const stones = (x, y) => ({ kind: 'stones', x, y });
const lantern = (x, y) => ({ kind: 'lantern', x, y });
const duck = (x, y) => ({ kind: 'duck', x, y });
const lotus = (x, y) => ({ kind: 'lotus', x, y });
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
// scene：面板级景物（不属于任何地点的树木、波浪、船只等），kind 对应 .decor-* 样式，坐标为 CSS 像素。
const scene = (kind, x, y) => ({ kind, x, y });

function canteenLayout() {
    // 三楼同宽并排展示，楼梯与各层取餐窗口可直接选择。
    const first = {
        title: '一楼', width: 444, height: 444,
        rooms: [
            room('hall', 1, 1, 35, 22, { bottom: door(17), right: door(14) }, {
                label: '大厅', floor: 'paving', decor: [table(30, 36), table(100, 36), table(175, 36),
                    table(250, 36), table(320, 36), table(30, 190), table(100, 190),
                    table(175, 190), table(250, 190), table(320, 190), stair(348, 78)],
            }),
            room('food_window', 9, 23, 19, 12, { top: door(9) }, {
                label: '取餐窗口', floor: 'paving', decor: [counter(24, 120)],
            }),
        ],
        notes: [
            { x: 390, y: 142, text: '↑ 2F', node: 'second_floor' },
            { x: 399, y: 180, text: '离开 →', exit: true },
        ],
    };
    const second = {
        title: '二楼', width: 444, height: 444,
        rooms: [
            room('west_dining', 1, 1, 18, 14, { bottom: door(9) }, {
                label: '西侧用餐厅', floor: 'wood', decor: [table(24, 24), table(136, 24), table(24, 130), table(136, 130)],
            }),
            room('east_dining', 19, 1, 17, 14, { bottom: door(8) }, {
                label: '东侧用餐厅', floor: 'wood', decor: [table(22, 24), table(130, 24), table(22, 130), table(130, 130)],
            }),
            // 楼梯间：楼梯居两边，中间留通道。
            room('second_floor', 1, 15, 35, 8, {
                top: [...door(9), ...door(26)], bottom: door(17),
            }, { label: '楼梯间', floor: 'plaza', decor: [stair(24, 10), stair(348, 10)] }),
            // 取餐柜台贴底边。
            room('food_window_2', 9, 23, 19, 12, { top: door(9) }, {
                label: '取餐窗口', floor: 'paving', decor: [counter(24, 120)],
            }),
        ],
        notes: [
            { x: 54, y: 238, text: '↓ 1F', node: 'hall' },
            { x: 395, y: 238, text: '↑ 3F', node: 'third_floor' },
        ],
    };
    const third = {
        title: '三楼', width: 444, height: 444,
        // 屋顶露台：楼梯间通向木平台，三面安全护栏只作为景观绘制。
        terrain: [
            terrain('wood', 1, 1, 35, 14),
            terrain('balustrade_horizontal', 1, 1, 35, 1),
            terrain('balustrade_vertical', 1, 2, 1, 13),
            terrain('balustrade_vertical', 35, 2, 1, 13),
        ],
        rooms: [
            zone('terrace', 1, 1, 35, 14, {
                label: '露天用餐区',
                decor: [table(30, 24), table(106, 24), table(246, 24), table(320, 24),
                    planter(18, 104), planter(330, 104)],
            }),
            room('third_floor', 1, 15, 35, 8, {
                top: door(17), bottom: [...door(6), ...door(18), ...door(30)],
            }, { label: '楼梯间', floor: 'plaza', decor: [stair(24, 10)] }),
            room('private_room', 1, 23, 12, 12, { top: door(6) }, {
                label: '包厢', floor: 'carpet', decor: [table(44, 112)],
            }),
            room('food_window_3', 13, 23, 12, 12, { top: door(6) }, {
                label: '取餐窗口', floor: 'paving', decor: [counter(15, 120)],
            }),
            room('rest_area', 25, 23, 11, 12, { top: door(6) }, {
                label: '休息区', floor: 'carpet', decor: [bench(21, 112)],
            }),
        ],
        notes: [{ x: 54, y: 238, text: '↓ 2F', node: 'second_floor' }],
    };
    return { defaultPage: 'canteen', pages: [{ id: 'canteen', title: '食堂', panels: [first, second, third] }] };
}

// 大厅及各宿舍分区共用上下两排房间、中央走廊的布局模板。
function dormPanel(view, centerId, destinations, title, isLobby) {
    // 空宿舍也要为走廊、出口和盆栽保留一列空间，不补出空房间。
    const columns = Math.max(1, Math.ceil(destinations.length / 2));
    // 单列时给出口和中央地名各留出一段横向空隙。
    const roomWidth = columns === 1 ? 24 : 18;
    const roomHeight = 13;
    const corridorY = roomHeight + 1;
    const corridorHeight = 8;
    const gridWidth = columns * roomWidth;
    const upper = destinations.slice(0, columns);
    const lower = destinations.slice(columns);
    const doorsFor = ids => ids.flatMap((_, i) => door(i * roomWidth + roomWidth / 2));
    const centerLabel = view.has_dorm === false ? '港区大厅'
        : (isLobby && !view.nodes[centerId].name.endsWith('走廊') ? '宿舍大厅' : '走廊');
    const center = room(centerId, 1, corridorY, gridWidth, corridorHeight, {
        top: doorsFor(upper), bottom: doorsFor(lower), left: [[2, 6]],
    }, {
        label: centerLabel, floor: 'carpet',
        decor: [pot(8, 60), pot(gridWidth * MAP_GRID_SIZE - 26, 60)],
    });
    const rooms = [center];
    // 公共设施按实际用途配置；住宿房间的家具靠远离走廊的一侧，保留中央活动空间。
    const appendRow = (ids, y, side) => ids.forEach((id, i) => {
        const node = view.nodes[id];
        const upperSide = side === 'bottom';
        let decor = [];
        if (id.endsWith('_room')) {
            decor = [bed(18, upperSide ? 18 : 118), desk(132, upperSide ? 12 : 112)];
        } else if (id === 'common_kitchen') {
            decor = [counter(32, upperSide ? 12 : 130), table(24, upperSide ? 118 : 18)];
        } else if (id === 'lounge' || id === 'common_hall') {
            decor = [sofa(18, upperSide ? 12 : 118), table(145, upperSide ? 18 : 118)];
        } else if (id === 'faction_office') {
            decor = [desk(20, 16), shelf(126, 16), pot(18, 116), locker(126, 116)];
        }
        rooms.push(room(id, 1 + i * roomWidth, y, roomWidth, roomHeight, { [side]: door(roomWidth / 2) }, {
            label: isLobby ? node.name.replace(/走廊$/, '') : node.name,
            floor: id === 'common_kitchen' ? 'paving' : 'wood',
            decor,
        }));
    });
    appendRow(upper, 1, 'bottom');
    appendRow(lower, corridorY + corridorHeight, 'top');
    const noteY = (corridorY + corridorHeight / 2) * MAP_GRID_SIZE;
    return {
        title, theme: view.region, width: (gridWidth + 2) * MAP_GRID_SIZE,
        height: (2 * roomHeight + corridorHeight + 2) * MAP_GRID_SIZE, rooms,
        notes: [centerId === 'corridor'
            ? { x: 63, y: noteY, text: '← 离开', exit: true }
            : { x: 63, y: noteY, text: '← 大厅', node: 'corridor' }],
    };
}

function dormLayout(view) {
    const nodes = view.nodes;
    const connected = nodes.corridor.link_order;
    const zones = connected.filter(id => id.endsWith('_corridor'));
    // 小宿舍和科研房直接连大厅，按实际房主舰种分页，不改既有房间与真实走廊。
    const destinations = connected.filter(id => !nodes[id].ship_type);
    const lobby = { id: 'corridor', entryNode: 'corridor', title: '大厅与公共设施', panels: [
        dormPanel(view, 'corridor', destinations, nodes.corridor.name, true),
    ] };
    const pages = [lobby];
    let defaultPage = lobby.id;
    const sectionNumbers = new Map();
    for (const zone of [...zones, 'corridor']) {
        const byType = new Map();
        for (const id of nodes[zone].link_order) {
            const type = nodes[id].ship_type;
            if (id === 'corridor' || (zone === 'corridor' && !type)) continue;
            if (!byType.has(type)) byType.set(type, []);
            byType.get(type).push(id);
        }
        // 无人入住的走廊只在公共区显示，不再开空页。旧地图无舰种信息时沿用原分区名。
        for (const [type, rooms] of byType) {
            const count = (sectionNumbers.get(type) || 0) + 1;
            sectionNumbers.set(type, count);
            const title = type ? type + '宿舍' + (count > 1 ? '·' + count : '') : nodes[zone].name.replace(/走廊$/, '');
            const id = type ? zone + '-' + type : zone;
            pages.push({ id, entryNode: zone, title, panels: [dormPanel(view, zone, rooms, title, false)] });
            if (rooms.includes(view.current_node) ||
                    (zone !== 'corridor' && zone === view.current_node && defaultPage === lobby.id)) defaultPage = id;
        }
    }
    return { defaultPage, pages };
}

// 指挥室：办公桌居中，会客室与档案室分居下方；出口开在办公桌左侧外墙。
function officeLayout() {
    return {
        defaultPage: 'office',
        pages: [{ id: 'office', title: '指挥室', panels: [{
            title: '指挥室', theme: 'office', width: 504, height: 444,
            rooms: [
                // 办公桌底部双门通下方会客室与档案室，左侧门为区域出口；桌面靠上排开，下方留空。
                room('desk', 1, 1, 40, 19, { bottom: [...door(11), ...door(31)], left: door(10) }, {
                    label: '办公桌', floor: 'wood', decor: [
                        desk(155, 20), desk(300, 20),
                        sofa(55, 164), table(140, 164), shelf(348, 192),
                    ],
                }),
                // 会客室：沙发对茶桌成组，中央留出落座空间。
                room('reception', 1, 20, 22, 16, { top: door(11) }, {
                    label: '会客室', floor: 'carpet', decor: [
                        sofa(30, 24), sofa(184, 24), table(116, 30), bench(40, 156),
                    ],
                }),
                // 档案室：书架沿边成组，中间保持通行。
                room('archives', 23, 20, 18, 16, { top: door(9) }, {
                    label: '档案室', floor: 'wood', decor: [
                        shelf(16, 24), shelf(100, 24), shelf(16, 156), shelf(100, 156),
                    ],
                }),
            ],
            notes: [{ x: 55, y: 132, text: '← 离开', exit: true }],
        }] }],
    };
}

// 科研基地：中庭沿墙陈列舰船模型，东侧两间实验室各自独立开门。
function researchBaseLayout() {
    return {
        defaultPage: 'research_base',
        pages: [{ id: 'research_base', title: '科研基地', panels: [{
            title: '科研基地', theme: 'research_base', width: 720, height: 408,
            rooms: [
                room('lab', 1, 1, 30, 32, { left: door(16), right: [...door(8), ...door(24)] }, {
                    floor: 'paving', decor: [
                        shelf(22, 22), shelf(104, 22), pot(318, 20), ship(126, 84),
                        desk(34, 290), desk(112, 290), sofa(260, 314), table(270, 278),
                    ],
                }),
                room('ship_lab', 31, 1, 28, 16, { left: door(8) }, {
                    floor: 'wood', decor: [ship(34, 18), ship(196, 18), desk(28, 136), locker(242, 138)],
                }),
                room('weapon_lab', 31, 17, 28, 16, { left: door(8) }, {
                    floor: 'paving', decor: [
                        locker(32, 20), locker(114, 20), cargo(256, 22), cargo(290, 22),
                        desk(28, 142), desk(106, 142), stack(262, 136),
                    ],
                }),
            ],
            notes: [{ x: 55, y: 204, text: '← 离开', exit: true }],
        }] }],
    };
}

// 军事学院：讲台前留出授课空间，南侧分别通往模拟训练室和研习室。
function academyLayout() {
    return {
        defaultPage: 'military_academy',
        pages: [{ id: 'military_academy', title: '军事学院', panels: [{
            title: '军事学院', theme: 'military_academy', width: 672, height: 432,
            rooms: [
                room('classroom', 1, 1, 54, 18, { left: door(9), bottom: [...door(14), ...door(41)] }, {
                    floor: 'wood', decor: [
                        screen(270, 16), desk(292, 44), pot(26, 20), pot(600, 20),
                        ...[102, 184, 396, 478].flatMap(x => [desk(x, 80), desk(x, 132)]),
                    ],
                }),
                room('training_hall', 1, 19, 28, 16, { top: door(14) }, {
                    floor: 'paving', decor: [locker(24, 20), locker(234, 20), screen(114, 142), speaker(30, 128), speaker(276, 128)],
                }),
                room('study', 29, 19, 26, 16, { top: door(13) }, {
                    floor: 'carpet', decor: [shelf(22, 20), shelf(212, 20), desk(22, 140), desk(212, 140), pot(146, 146)],
                }),
            ],
            notes: [{ x: 55, y: 120, text: '← 离开', exit: true }],
        }] }],
    };
}

// 图书室：阅览室居左，自习室与藏书区上下排列于右侧。
function libraryLayout() {
    return {
        defaultPage: 'library',
        pages: [{ id: 'library', title: '图书室', panels: [{
            title: '图书室', theme: 'library', width: 744, height: 456,
            rooms: [
                // 阅览室右侧双门通自习室与藏书区，左侧门为区域出口；桌椅分列两侧，中央留宽通道。
                room('reading_room', 1, 1, 34, 36, {
                    right: [...door(9), ...door(27)], left: door(18),
                }, {
                    label: '阅览室', floor: 'carpet', decor: [
                        table(50, 28), table(120, 28), table(260, 28), table(330, 28),
                        table(50, 92), table(120, 92), table(260, 92), table(330, 92),
                        table(50, 288), table(120, 288), table(260, 288), table(330, 288),
                        table(50, 352), table(120, 352), table(260, 352), table(330, 352),
                    ],
                }),
                // 自习室：自习桌成排，右侧留空通行。
                room('study_room', 35, 1, 26, 18, { left: door(9) }, {
                    label: '自习室', floor: 'wood', decor: [
                        table(24, 20), table(104, 20), table(184, 20),
                        table(24, 156), table(104, 156), table(184, 156),
                    ],
                }),
                // 藏书区：书柜成排靠边，中间过道。
                room('stacks', 35, 19, 26, 18, { left: door(9) }, {
                    label: '藏书区', floor: 'wood', decor: [
                        shelf(20, 20), shelf(104, 20), shelf(188, 20),
                        shelf(20, 156), shelf(104, 156), shelf(188, 156),
                    ],
                }),
            ],
            notes: [{ x: 55, y: 228, text: '← 离开', exit: true }],
        }] }],
    };
}

// 商店街：露天街道横贯左侧，两侧店铺朝街开门，右端接街心广场。
function shopStreetLayout(view) {
    const layout = {
        defaultPage: 'shop_street',
        pages: [{ id: 'shop_street', title: '商店街', panels: [{
            title: '商店街', theme: 'shop_street', width: 1008, height: 516,
            // 街道与广场地面由地形铺出，西端留出口道路。
            terrain: [
                terrain('paving', 1, 15, 64, 12),
                terrain('road', 1, 19, 5, 4),
                terrain('plaza', 65, 11, 18, 21), terrain('grass', 49, 27, 16, 14),
            ],
            rooms: [
                // 街道是区域入口，沿用原有编号顺序。
                zone('street', 1, 15, 64, 12, {
                    label: '街道',
                    decor: [lamp(30, 12), lamp(390, 12), lamp(746, 12), bench(180, 120), bench(520, 120),
                        tree(66, 12), tree(700, 12), flowerbed(280, 118), bin(104, 12)],
                }),
                // 上排四店底边开门朝街，下排三店顶边开门朝街。
                room('shop', 1, 1, 16, 14, { bottom: door(8) }, {
                    label: '茗的超市', floor: 'paving', decor: [shelf(16, 12), shelf(104, 12), counter(26, 132)],
                }),
                room('gift_shop', 17, 1, 16, 14, { bottom: door(8) }, {
                    label: '礼品店', floor: 'paving', decor: [shelf(16, 12), planter(144, 12), counter(26, 132)],
                }),
                room('flower_shop', 33, 1, 16, 14, { bottom: door(8) }, {
                    label: '花店', floor: 'paving', decor: [planter(30, 12), planter(150, 12), counter(26, 132)],
                }),
                room('clothing_shop', 49, 1, 16, 14, { bottom: door(8) }, {
                    label: '服装店', floor: 'paving', decor: [shelf(16, 12), shelf(104, 12), counter(26, 132)],
                }),
                room('cafe', 1, 27, 16, 14, { top: door(8) }, {
                    label: '咖啡馆', floor: 'wood', decor: [table(20, 20), table(140, 20), counter(26, 132)],
                }),
                room('snack_shop', 17, 27, 16, 14, { top: door(8) }, {
                    label: '小吃店', floor: 'paving', decor: [bench(16, 18), table(140, 20), counter(26, 132)],
                }),
                room('dessert_shop', 33, 27, 16, 14, { top: door(8) }, {
                    label: '甜品店', floor: 'paving', decor: [table(20, 20), planter(146, 18), counter(26, 132)],
                }),
                // 广场：喷泉靠上满足 y<60，灯、长椅沿边。
                zone('plaza', 65, 11, 18, 21, {
                    label: '街心广场',
                    decor: [fountain(74, 18), lamp(30, 12), lamp(174, 12), bench(30, 198), planter(150, 198), tree(30, 60)],
                }),
            ],
            // 店铺南侧的绿化带只是环境景物，不属于可进入地点。
            decor: [tree(620, 360), tree(708, 402), bush(650, 445)],
            notes: [{ x: 55, y: 252, text: '← 离开', exit: true }],
        }] }],
    };
    // 有员工房时在超市背后增建一间卧室，不占用街面或其他店铺。
    if (view.nodes.akashi_quarters) {
        const panel = layout.pages[0].panels[0];
        const height = 13;
        panel.height += height * MAP_GRID_SIZE;
        for (const item of [...panel.terrain, ...panel.rooms]) item.y += height;
        for (const item of [...panel.decor, ...panel.notes]) item.y += height * MAP_GRID_SIZE;
        panel.rooms.find(item => item.node === 'shop').openings.top = door(8);
        panel.rooms.push(room('akashi_quarters', 1, 1, 16, height, { bottom: door(8) }, {
            floor: 'wood', decor: [bed(18, 18), desk(108, 12), pot(154, 113)],
        }));
        panel.terrain.push(terrain('grass', 17, 1, 48, height));
        panel.decor.push(tree(234, 36), pine(320, 90), tree(480, 30), tree(560, 84), bush(730, 64));
    }
    return layout;
}

// 娱乐中心：大厅居中，四间娱乐场所分列上下；左门为区域出口。
function entertainmentCenterLayout() {
    return {
        defaultPage: 'entertainment_center',
        pages: [{ id: 'entertainment_center', title: '娱乐中心', panels: [{
            title: '娱乐中心', theme: 'entertainment_center', width: 648, height: 516,
            rooms: [
                // 大厅：长凳靠边，中央保持通道畅通。
                room('lobby', 1, 17, 52, 9, {
                    top: [...door(11), ...door(37)], bottom: [...door(14), ...door(40)],
                    left: door(4),
                }, {
                    label: '大厅', floor: 'carpet', decor: [bench(24, 16), bench(492, 16), bench(24, 76), bench(492, 76)],
                }),
                // 游戏厅：街机靠边成组，中间留活动空间。
                room('arcade', 1, 1, 22, 16, { bottom: door(11) }, {
                    label: '游戏厅', floor: 'carpet', decor: [
                        gameConsole(24, 20), gameConsole(84, 20), gameConsole(192, 20),
                        gameConsole(24, 132), gameConsole(192, 132),
                    ],
                }),
                // 电影院：银幕居上，座位分三排，门前留空。
                room('cinema', 23, 1, 30, 16, { bottom: door(15) }, {
                    label: '电影院', labelAt: [180, 72], floor: 'carpet', decor: [
                        screen(125, 14), bench(40, 108), bench(246, 108), bench(40, 136), bench(246, 136),
                        bench(40, 164), bench(246, 164),
                    ],
                }),
                // 桌游室：方桌成组分布。
                room('tabletop', 1, 26, 28, 16, { top: door(14) }, {
                    label: '桌游室', floor: 'wood', decor: [
                        table(30, 20), table(132, 20), table(252, 20),
                        table(30, 136), table(132, 136), table(252, 136),
                    ],
                }),
                // KTV：沙发与音响成组，留出舞池空间。
                room('karaoke', 29, 26, 24, 16, { top: door(12) }, {
                    label: 'KTV', floor: 'carpet', decor: [
                        sofa(30, 20), speaker(120, 20), speaker(228, 20), sofa(30, 136), rug(110, 136),
                    ],
                }),
            ],
            notes: [{ x: 55, y: 252, text: '← 离开', exit: true }],
        }] }],
    };
}

// 公共浴场：前厅与休息室居左，更衣间居中，大浴池在右；前厅左门为区域出口。
function publicBathLayout() {
    return {
        defaultPage: 'public_bath',
        pages: [{ id: 'public_bath', title: '公共浴场', panels: [{
            title: '公共浴场', theme: 'public_bath', width: 840, height: 432,
            rooms: [
                room('lobby', 1, 1, 18, 17, {
                    bottom: door(9), right: door(8), left: door(8),
                }, {
                    label: '前厅', floor: 'paving', decor: [bench(24, 24), bench(132, 24), table(86, 140)],
                }),
                room('rest_area', 1, 18, 18, 17, { top: door(9), right: door(8) }, {
                    label: '休息室', floor: 'wood', decor: [sofa(24, 24), bench(24, 150), table(150, 146)],
                }),
                // 更衣间柜子集中靠上下边与侧边，中间留出通道。
                room('changing_room', 19, 1, 18, 34, {
                    left: [...door(8), ...door(25)], right: door(17),
                }, {
                    label: '更衣间', floor: 'paving', decor: [
                        locker(24, 18), locker(108, 18),
                        locker(24, 336), locker(108, 336),
                    ],
                }),
                // 大浴池扩大：池居中，热气水纹贴边，池边走道留空。
                room('bath_pool', 37, 4, 32, 28, { left: door(14) }, {
                    label: '大浴池', floor: 'paving', decor: [pool(32, 46), steam(72, 30), steam(296, 36), wave(66, 198), wave(292, 198),
                        bench(24, 288), planter(330, 288)],
                }),
            ],
            notes: [{ x: 55, y: 108, text: '← 离开', exit: true }],
        }] }],
    };
}

// 医疗中心：医务室居左，休养室在右；医务室左门为区域出口。
function medicalCenterLayout() {
    return {
        defaultPage: 'medical_center',
        pages: [{ id: 'medical_center', title: '医疗中心', panels: [{
            title: '医疗中心', theme: 'medical_center', width: 648, height: 324,
            rooms: [
                // 医务室：诊疗床与十字标记靠边，工作台贴墙，中间留诊疗通道。
                room('clinic', 1, 1, 21, 25, { right: door(12), left: door(12) }, {
                    label: '医务室', floor: 'paving', decor: [
                        bed(16, 20), bed(112, 20), medicalCross(196, 20), counter(16, 252),
                    ],
                }),
                // 休养室：床位沿墙分布，中央通道保持宽敞。
                room('recovery_room', 22, 1, 31, 25, { left: door(12) }, {
                    label: '休养室', floor: 'paving', decor: [
                        bed(24, 20), bed(128, 20), bed(232, 20),
                        bed(24, 256), bed(128, 256), bed(232, 256),
                    ],
                }),
            ],
            notes: [{ x: 50, y: 156, text: '← 离开', exit: true }],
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

// 港区公园：以实地铺装串联花圃、草坪、凉亭及湖畔。
function parkLayout() {
    return {
        defaultPage: 'park',
        pages: [{ id: 'park', title: '港区公园', panels: [{
            title: '港区公园', theme: 'park', width: 1008, height: 600,
            terrain: [
                // 底图：草地、湖（东南）、湖心岛；广场在西门内侧。
                terrain('grass', 1, 1, 82, 48),
                terrain('plaza', 1, 12, 8, 4),            // 出入口广场，出口(55,168)在此
                terrain('lawn', 43, 3, 38, 16, '28px'),   // 右上连续草坪，中下方无物件
                terrain('plaza', 12, 28, 22, 8, '12px'), // 凉亭与喷泉共用广场
                terrain('lake', 51, 30, 30, 18, '45%'),
                terrain('grass', 65, 38, 4, 3, '50%'),   // 湖心岛

                // 花园地形花圃：两色交替，不再用小型花坛景物。
                terrain('park_flowerbed', 4, 3, 10, 4, '6px'),
                terrain('park_flowerbed_gold', 17, 3, 10, 4, '6px'),
                terrain('park_flowerbed', 30, 3, 8, 4, '6px'),
                terrain('park_flowerbed_gold', 17, 16, 10, 4, '6px'),
                terrain('park_flowerbed', 30, 16, 8, 4, '6px'),

                // 主步道：灰褐色实心铺装，各段互相接触。
                terrain('park_path', 7, 16, 2, 5),       // 广场向下接主步道
                terrain('park_path', 7, 21, 56, 2),      // 水平主步道，东端接草坪
                terrain('park_path', 14, 8, 2, 13),      // 北段：连花园北侧步道
                terrain('park_path', 7, 8, 30, 2),       // 花园北侧步道
                terrain('park_path', 61, 19, 2, 2),      // 主步道向上进草坪
                terrain('park_path', 15, 23, 2, 5),      // 主步道向下接凉亭广场
                terrain('park_path', 47, 23, 2, 11),     // 湖岸纵向步道（西岸，不跨湖）
                terrain('park_path', 49, 32, 2, 2),      // 伸向湖畔的短堤

                // 树篱围合：北、西（留西门缺口）、南、东。
                terrain('hedge', 1, 1, 82, 1),
                terrain('hedge', 1, 2, 1, 10),
                terrain('hedge', 1, 16, 1, 32),
                terrain('hedge', 1, 48, 82, 1),
                terrain('hedge', 83, 1, 1, 48),
            ],
            rooms: [
                // 花园：灯与长椅沿边，避开步道和花圃。
                zone('garden', 1, 1, 39, 23, {
                    label: '花园',
                    decor: [bench(16, 170), lamp(36, 108), lamp(348, 108)],
                }),
                // 草坪保留开阔空间，以零散的小草丛作为低矮点缀。
                zone('lawn', 40, 1, 43, 23, {
                    label: '草坪',
                    decor: [grassTuft(78, 54), grassTuft(102, 69), grassTuft(170, 40),
                        grassTuft(350, 51), grassTuft(378, 67), grassTuft(438, 104),
                        grassTuft(112, 157), grassTuft(141, 186), grassTuft(320, 191),
                        grassTuft(358, 174), grassTuft(414, 194)],
                }),
                // 凉亭：亭、桌椅与右侧喷泉形成一组景观。
                zone('pavilion', 1, 24, 39, 25, {
                    label: '凉亭',
                    decor: [pavilion(140, 60), table(236, 84), fountain(328, 76), bench(120, 172)],
                }),
                // 湖畔：标签在西岸；莲叶、鸭在湖面，岛上保留一棵树。
                zone('lakefront', 40, 24, 43, 25, {
                    label: '湖畔', labelAt: [50, 96],
                    decor: [reeds(132, 76), lantern(78, 132), bench(8, 48),
                        lotus(200, 132), lotus(252, 168), duck(300, 144), duck(228, 204),
                        tree(300, 172)], // 湖心岛上的树
                }),
            ],
            // 西侧及南侧的空地形成稀疏林带，彼此留空。
            decor: [
                tree(55, 348), pine(96, 386), bush(52, 420),
                tree(140, 536), pine(200, 540), bush(260, 536),
            ],
            notes: [
                { x: 55, y: 168, text: '← 离开', exit: true },
                { x: 360, y: 420, text: '喷泉' },
                { x: 874, y: 538, text: '湖' },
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
            title: '港区码头', theme: 'harbor', width: 1008, height: 600,
            terrain: [
                // 底图：海面、西北草地、广场；栈桥接停泊区，窄码头与两条停靠平台伸向东侧。
                terrain('sea', 1, 1, 82, 48),
                terrain('grass', 1, 1, 36, 16),
                terrain('plaza', 1, 17, 40, 24),
                terrain('wood', 41, 23, 16, 11),
                terrain('wood', 57, 8, 3, 36),
                terrain('wood', 60, 14, 14, 4),
                terrain('wood', 60, 32, 14, 4),
                // 岸沿：草地与广场朝水一侧、南缘，以及东侧防波堤。
                terrain('quay', 36, 1, 1, 15),
                terrain('quay', 1, 16, 37, 1),
                terrain('quay', 41, 17, 1, 6), terrain('quay', 41, 34, 1, 7),
                terrain('quay', 1, 41, 40, 1),
                terrain('quay', 82, 2, 1, 20),
                // 西侧公路，出口在其旁。
                terrain('road', 1, 27, 6, 4),
            ],
            rooms: [
                // 委托中心：柜、桌、书架与小桌靠边摆放，中间留空。
                room('commission_office', 7, 4, 21, 13, { bottom: door(10) }, {
                    label: '委托中心', floor: 'carpet',
                    decor: [locker(16, 12), desk(166, 12), shelf(16, 124), table(208, 128)],
                }),
                // 广场：西侧入口与休息设施清晰，货物成组集中在东侧。
                zone('plaza', 1, 17, 40, 24, {
                    label: '码头广场',
                    decor: [kiosk(32, 198), bench(32, 242), lamp(42, 30), lamp(450, 30), planter(82, 24),
                        stack(348, 30), stack(402, 30), cargo(348, 64), barrel(394, 64),
                        cargo(348, 220), stack(402, 220), barrel(356, 252)],
                }),
                // 栈桥：吊机与少量货物、系缆桩。
                zone('pier', 41, 23, 16, 11, {
                    label: '栈桥',
                    decor: [crane(12, 12), cargo(142, 16), barrel(142, 100), bollard(12, 108), bollard(164, 108)],
                }),
                // 停泊区：两艘轮船靠平台，少量浮标。
                zone('berths', 57, 8, 26, 36, {
                    label: '停泊区',
                    decor: [ship(56, 38), ship(56, 338), buoy(232, 42), buoy(252, 368)],
                }),
            ],
            // 面板级景物：陆地成组树木、灯塔、防波堤端灯塔旁的浪、海鸥与海豚。
            decor: [
                tree(44, 48), pine(40, 100), bush(44, 148), tree(368, 44),
                lighthouse(974, 28),
                wave(700, 60), wave(780, 96), wave(860, 60), wave(730, 280), wave(850, 260), wave(760, 480),
                gull(720, 140), gull(880, 200), gull(900, 448),
                dolphin(900, 360), dolphin(660, 520),
            ],
            notes: [
                { x: 55, y: 348, text: '← 离开', exit: true },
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

// 住宅西侧为卫浴和玄关，两间卧室各自通向客厅，餐厨连通。
function residenceLayout() {
    return { defaultPage: 'home', pages: [{ id: 'home', title: '指挥官的家', panels: [{
        title: '指挥官的家', theme: 'office', width: 672, height: 624,
        rooms: [
            room('bathroom', 1, 1, 15, 21, {right:door(17)}, {
                label:'浴室', floor:'paving', decor:[shower(28,28), locker(110,24), bench(26,192)] }),
            room('toilet', 1, 22, 15, 8, {right:door(4)}, {label:'厕所', floor:'paving'}),
            room('foyer', 1, 30, 15, 21, {right:door(4), bottom:door(7)}, {
                label:'玄关', floor:'wood', decor:[shelf(18,24), planter(130,158)] }),
            room('bedroom', 16, 1, 19, 13, {bottom:door(9)}, {
                label:'指挥官卧室', floor:'wood', decor:[bed(16,14), desk(142,17)] }),
            room('secretary_room', 35, 1, 19, 13, {bottom:door(9)}, {
                label:'秘书舰卧室', floor:'carpet', decor:[desk(18,17), bed(142,14)] }),
            room('living_room', 16, 14, 38, 24, {
                top:[...door(9),...door(28)], left:[...door(4),...door(12),...door(20)],
                bottom:[...door(9),...door(28)] }, {
                label:'客厅', floor:'carpet', decor:[sofa(182,44), table(190,91), shelf(360,220), planter(400,26), lamp(42,216)] }),
            room('dining_room', 16, 38, 19, 13, {top:door(9),right:door(6)}, {
                label:'餐厅', floor:'wood', decor:[table(28,20), bench(25,112)] }),
            room('kitchen', 35, 38, 19, 13, {top:door(9),left:door(6)}, {
                label:'厨房', floor:'paving', decor:[counter(30,22), shelf(88,111)] }),
        ],
        notes:[{x:74,y:550,text:'↓ 离开',exit:true}],
    }] }] };
}

export function getMapLayout(view) {
    if (!view?.nodes) return null;
    if (view.region === 'home') return residenceLayout();
    if (view.region === 'canteen') return canteenLayout();
    // 新增三个单页区域：指挥室、图书室与商店街。
    if (view.region === 'office') return officeLayout();
    if (view.region === 'research_base') return researchBaseLayout();
    if (view.region === 'military_academy') return academyLayout();
    if (view.region === 'library') return libraryLayout();
    if (view.region === 'shop_street') return shopStreetLayout(view);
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
