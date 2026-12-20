import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { getMapLayout, getWallTiles, MAP_GRID_SIZE } from '../frontend/js/ui/map_layouts.js';

function loadNodes(region) {
    const nodes = JSON.parse(readFileSync(new URL(`../data/maps/${region}.json`, import.meta.url), 'utf8'));
    for (const node of Object.values(nodes)) node.link_order = Object.keys(node.links);
    return nodes;
}

const key = (x, y) => `${x},${y}`;

// door(center) 的测试内镜像，用于校验门洞半开区间。
const door = center => [[center - 2, center + 3]];
// 检查房间之间共用的边，排除交点处的角砖。
function sharedEdge(a, b) {
    if (a.x + a.w === b.x || b.x + b.w === a.x) {
        const x = Math.max(a.x, b.x);
        const first = Math.max(a.y, b.y) + 1;
        const last = Math.min(a.y + a.h, b.y + b.h);
        return Array.from({ length: Math.max(0, last - first) }, (_, i) => key(x, first + i));
    }
    if (a.y + a.h === b.y || b.y + b.h === a.y) {
        const y = Math.max(a.y, b.y);
        const first = Math.max(a.x, b.x) + 1;
        const last = Math.min(a.x + a.w, b.x + b.w);
        return Array.from({ length: Math.max(0, last - first) }, (_, i) => key(first + i, y));
    }
    return [];
}

// 各区域节点总数与宿舍页数：白鹰/皇家/重樱有分区，其余单页。
const DORM_REGIONS = [
    ['eagle_union_dorm', 59, 7],
    ['royal_dorm', 46, 6],
    ['sakura_dorm', 25, 4],
    ['ironblood_dorm', 10, 1],
    ['dragon_empiry_dorm', 5, 1],
    ['northern_parliament_dorm', 4, 1],
];

for (const [region, count] of [
    ['canteen', 11], ...DORM_REGIONS.map(([r, n]) => [r, n]),
    // 新增三个单页区域也纳入墙体与真实连接校验。
    ['office', 3], ['library', 3], ['shop_street', 9],
    ['entertainment_center', 5], ['public_bath', 4], ['medical_center', 2],
    // 海滨休闲区、港区公园、港区码头与运动区。
    ['seaside', 5], ['park', 4], ['harbor', 4], ['sports_area', 9],
]) {
    test(`${region} 网格墙体、完整门洞与实际地图连接一致`, () => {
        const nodes = loadNodes(region);
        const layout = getMapLayout({ region, nodes, current_node: Object.keys(nodes)[0] });
        const displayed = new Set();
        for (const { panels } of layout.pages) {
            for (const panel of panels) {
                const tiles = getWallTiles(panel.rooms);
                const walls = new Map(tiles.map(tile => [key(tile.x, tile.y), tile]));
                assert.equal(walls.size, tiles.length, '墙格不能重复');
                for (const { x, y } of tiles) {
                    assert.ok(Number.isInteger(x) && Number.isInteger(y));
                    assert.ok(x * MAP_GRID_SIZE >= 5 && x * MAP_GRID_SIZE <= panel.width - 5);
                    assert.ok(y * MAP_GRID_SIZE >= 5 && y * MAP_GRID_SIZE <= panel.height - 5);
                }
                for (const room of panel.rooms) {
                    displayed.add(room.node);
                    const { x, y, w, h, openings } = room;
                    assert.ok([x, y, w, h].every(Number.isInteger));
                    // 所有房间边界上的整格都应当是墙或有意留空的门洞。
                    const edges = [
                        ['top', w, offset => key(x + offset, y)],
                        ['bottom', w, offset => key(x + offset, y + h)],
                        ['left', h, offset => key(x, y + offset)],
                        ['right', h, offset => key(x + w, y + offset)],
                    ];
                    for (const [side, length, cell] of edges) {
                        for (let offset = 0; offset <= length; offset++) {
                            const open = (openings[side] || []).some(([start, end]) => offset >= start && offset < end);
                            assert.equal(walls.has(cell(offset)), !open, `${room.node} ${side} 第${offset}格`);
                        }
                    }
                }
                // 地图上相邻的房间有且只有真实可通行连接才应留门。
                panel.rooms.forEach((a, i) => {
                    for (const b of panel.rooms.slice(i + 1)) {
                        const shared = sharedEdge(a, b);
                        const linked = Object.hasOwn(nodes[a.node].links, b.node);
                        const gap = shared.filter(cell => !walls.has(cell));
                        assert.equal(gap.length > 0, linked, `${a.node} ↔ ${b.node}`);
                        if (linked) assert.equal(gap.length, 5, '内部通行门洞应完整留出五格');
                    }
                });
            }
        }
        assert.equal(displayed.size, count);
        assert.deepEqual([...displayed].sort(), Object.keys(nodes).sort());
    });
}

// 页数与默认页：有分区的宿舍按 link_order 生成页签，无分区时单页；当前地点决定默认页。
for (const [region, , pageCount] of DORM_REGIONS) {
    test(`${region} 页签数量与默认页正确`, () => {
        const nodes = loadNodes(region);
        const ids = Object.keys(nodes);
        const layout = getMapLayout({ region, nodes, current_node: 'corridor' });
        assert.equal(layout.pages.length, pageCount);
        assert.equal(layout.defaultPage, 'corridor');
        // 大厅页永远存在且排在首位。
        assert.equal(layout.pages[0].id, 'corridor');
        // 分区标题去掉“走廊”后缀，单页宿舍直接用节点名。
        const zones = layout.pages.slice(1);
        for (const page of zones) {
            assert.ok(!page.title.endsWith('走廊'));
        }
        // 每个真实节点作为当前地点时，默认页应包含它（分区内或大厅）。
        for (const id of ids) {
            const view = getMapLayout({ region, nodes, current_node: id });
            const page = view.pages.find(p => p.id === view.defaultPage);
            assert.ok(page.panels.some(panel => panel.rooms.some(r => r.node === id)), `${id} 默认页缺失`);
        }
    });
}

// 大厅/分区出口标记、根节点标题与个人房间床装饰。
for (const [region] of DORM_REGIONS) {
    test(`${region} 出口标记、根标题与床装饰正确`, () => {
        const nodes = loadNodes(region);
        const layout = getMapLayout({ region, nodes, current_node: 'corridor' });
        for (const page of layout.pages) {
            const panel = page.panels[0];
            // 大厅页有“离开”出口，分区页回大厅标记指向 corridor。
            if (page.id === 'corridor') {
                assert.ok(panel.notes.some(n => n.exit === true));
                // 根页标题采用实际节点名称，中央地点使用简短标签。
                assert.equal(panel.title, nodes.corridor.name);
                const center = panel.rooms.find(r => r.node === 'corridor');
                const expectLabel = nodes.corridor.name.endsWith('走廊') ? '走廊' : '宿舍大厅';
                assert.equal(center.label, expectLabel);
            } else {
                assert.ok(panel.notes.some(n => n.node === 'corridor'));
                // 分区中心保持“走廊”标签。
                const center = panel.rooms.find(r => r.node === page.id);
                assert.equal(center.label, '走廊');
            }
            // 个人房间（_room）有床，公共设施无床；小宿舍同样适用。
            for (const room of panel.rooms) {
                if (room.node.endsWith('_room')) {
                    assert.ok(room.decor.some(d => d.kind === 'bed'), `${room.node} 缺少床`);
                } else {
                    assert.equal(room.decor.filter(d => d.kind === 'bed').length, 0, `${room.node} 不应有床`);
                }
            }
        }
    });
}

// 新增三个单页区域：节点数、主题、面板尺寸与出口坐标。
const NEW_REGIONS = [
    ['office', 3, '指挥室', 'office', { width: 360, height: 372 }, { x: 55, y: 132 }],
    ['library', 3, '图书室', 'library', { width: 504, height: 360 }, { x: 55, y: 180 }],
    ['shop_street', 9, '商店街', 'shop_street', { width: 780, height: 408 }, { x: 55, y: 204 }],
];

for (const [region, count, title, theme, size, exitNote] of NEW_REGIONS) {
    test(`${region} 单页布局、主题唯一且出口标记正确`, () => {
        const nodes = loadNodes(region);
        assert.equal(Object.keys(nodes).length, count);
        const layout = getMapLayout({ region, nodes, current_node: Object.keys(nodes)[0] });
        // 单页结构：默认页与唯一页一致，标题采用真实区域名。
        assert.equal(layout.pages.length, 1);
        assert.equal(layout.defaultPage, layout.pages[0].id);
        const panel = layout.pages[0].panels[0];
        assert.equal(panel.title, title);
        // theme 供渲染层区分配色与装饰，三区域互不重复。
        assert.equal(panel.theme, theme);
        assert.deepEqual(layout.pages.map(p => p.panels[0].theme), [theme]);
        assert.equal(panel.width, size.width);
        assert.equal(panel.height, size.height);
        // 房间覆盖全部节点且坐标为整数网格。
        const ids = panel.rooms.map(r => r.node).sort();
        assert.deepEqual(ids, Object.keys(nodes).sort());
        for (const room of panel.rooms) {
            assert.ok([room.x, room.y, room.w, room.h].every(Number.isInteger));
        }
        // 出口 note：绝对坐标与“离开”文本，标记 exit。
        const exits = panel.notes.filter(n => n.exit === true);
        assert.equal(exits.length, 1);
        assert.deepEqual({ x: exits[0].x, y: exits[0].y }, exitNote);
        assert.ok(exits[0].text.includes('离开'));
    });
}

// 检查不同区域各自有符合用途的装饰。
test('三区域装饰类型符合各自定位', () => {
    const layoutOf = region => getMapLayout({
        region, nodes: loadNodes(region), current_node: Object.keys(loadNodes(region))[0],
    }).pages[0].panels[0];
    const kindsOf = region => new Set(layoutOf(region).rooms.flatMap(r => r.decor.map(d => d.kind)));
    const officeKinds = kindsOf('office');
    const libraryKinds = kindsOf('library');
    const shopKinds = kindsOf('shop_street');
    // 指挥室：办公桌、沙发与书架。
    assert.ok(officeKinds.has('desk') && officeKinds.has('sofa') && officeKinds.has('shelf'));
    assert.ok(!officeKinds.has('fountain') && !officeKinds.has('lamp'));
    // 图书室：成排书架与桌椅，无沙发。
    assert.ok(libraryKinds.has('shelf') && libraryKinds.has('table'));
    assert.ok(!libraryKinds.has('sofa') && !libraryKinds.has('desk'));
    // 商店街：路灯、长椅、喷泉与花盆，露天区域专属。
    assert.ok(shopKinds.has('lamp') && shopKinds.has('bench') && shopKinds.has('fountain') && shopKinds.has('planter'));
    assert.ok(!shopKinds.has('sofa') && shopKinds.has('shelf'));

    // 街道与广场为露天，店铺为室内。
    const street = layoutOf('shop_street');
    assert.equal(street.rooms.find(r => r.node === 'street').tone, 'outdoor');
    assert.equal(street.rooms.find(r => r.node === 'plaza').tone, 'outdoor');
    for (const shop of ['shop', 'gift_shop', 'flower_shop', 'clothing_shop', 'cafe', 'snack_shop', 'dessert_shop']) {
        assert.notEqual(street.rooms.find(r => r.node === shop).tone, 'outdoor');
    }
    // 广场喷泉位于中心文字上方，不遮挡标签。
    const plaza = street.rooms.find(r => r.node === 'plaza');
    const fountainDecor = plaza.decor.find(d => d.kind === 'fountain');
    assert.ok(fountainDecor && fountainDecor.y < 60);
});

for (const [region, entry, decorKinds] of [
    ['entertainment_center', 'lobby', ['console', 'screen', 'speaker']],
    ['public_bath', 'lobby', ['locker', 'pool']],
    ['medical_center', 'clinic', ['medical_cross', 'bed']],
    ['seaside', 'promenade', ['parasol', 'tree', 'lamp']],
    ['park', 'garden', ['tree', 'planter', 'bench']],
    ['harbor', 'plaza', ['crane', 'bench', 'lamp']],
    ['sports_area', 'entrance', ['hoop', 'net', 'goal', 'dumbbell', 'lanes', 'shower']],
]) {
    test(`${region} 特色主题、入口与设施装饰`, () => {
        const nodes = loadNodes(region);
        const layout = getMapLayout({ region, nodes, current_node: entry });
        assert.equal(layout.pages.length, 1);
        const panel = layout.pages[0].panels[0];
        assert.equal(panel.theme, region);
        const exits = panel.notes.filter(note => note.exit);
        assert.equal(exits.length, 1);
        const rootRoom = panel.rooms.find(room => room.node === entry);
        assert.ok(rootRoom.openings.left.length > 0);
        const kinds = new Set(panel.rooms.flatMap(room => room.decor.map(decor => decor.kind)));
        for (const kind of decorKinds) assert.ok(kinds.has(kind), kind);
    });
}

// 各区域真实入口/出口：门洞与地图 links 一一对应，出口开在区域外墙。
test('三区域门洞与地图连接一致且出口在外墙', () => {
    const office = getMapLayout({ region: 'office', nodes: loadNodes('office'), current_node: 'desk' })
        .pages[0].panels[0];
    // 办公桌底部门通会客室与档案室，左侧门为出口（外墙无房间）。
    const deskRoom = office.rooms.find(r => r.node === 'desk');
    assert.deepEqual(deskRoom.openings.bottom, [...door(8), ...door(22)]);
    assert.deepEqual(deskRoom.openings.left, door(10));
    // 会客室与档案室顶部门分别对准办公桌底部两门。
    assert.deepEqual(office.rooms.find(r => r.node === 'reception').openings.top, door(8));
    assert.deepEqual(office.rooms.find(r => r.node === 'archives').openings.top, door(6));

    const library = getMapLayout({ region: 'library', nodes: loadNodes('library'), current_node: 'reading_room' })
        .pages[0].panels[0];
    // 阅览室右侧双门通自习室与藏书区，左侧门为出口。
    const reading = library.rooms.find(r => r.node === 'reading_room');
    assert.deepEqual(reading.openings.right, [...door(7), ...door(21)]);
    assert.deepEqual(reading.openings.left, door(14));
    assert.deepEqual(library.rooms.find(r => r.node === 'study_room').openings.left, door(7));
    assert.deepEqual(library.rooms.find(r => r.node === 'stacks').openings.left, door(7));

    const street = getMapLayout({ region: 'shop_street', nodes: loadNodes('shop_street'), current_node: 'street' })
        .pages[0].panels[0];
    // 街道顶部四门对上排四店，底部三门对应下排三店。
    const road = street.rooms.find(r => r.node === 'street');
    assert.deepEqual(road.openings.top, [...door(6), ...door(18), ...door(30), ...door(42)]);
    assert.deepEqual(road.openings.bottom, [...door(6), ...door(18), ...door(30)]);
    // 左侧门为区域出口，右侧门通广场；广场左门与街道右门对齐。
    assert.deepEqual(road.openings.left, door(5));
    assert.deepEqual(road.openings.right, door(5));
    assert.deepEqual(street.rooms.find(r => r.node === 'plaza').openings.left, door(8));
    // 店铺底部门对准街道顶部四门，下排店铺顶部门对准街道底部三门。
    const topShops = ['shop', 'gift_shop', 'flower_shop', 'clothing_shop'];
    for (const id of topShops) {
        assert.deepEqual(street.rooms.find(r => r.node === id).openings.bottom, door(6));
    }
    const bottomShops = ['cafe', 'snack_shop', 'dessert_shop'];
    for (const id of bottomShops) {
        assert.deepEqual(street.rooms.find(r => r.node === id).openings.top, door(6));
    }
});

// 海滨休闲区、港区公园、港区码头与运动区：单页尺寸、出口标记与露天/室内色调。
const OUTDOOR_REGIONS = [
    ['seaside', '海滨休闲区', { width: 600, height: 408 }, { x: 55, y: 204 },
        ['promenade', 'beach', 'viewpoint', 'fishing_spot']],
    ['park', '港区公园', { width: 552, height: 360 }, { x: 55, y: 60 },
        ['garden', 'lawn', 'pavilion', 'lakefront']],
    ['harbor', '港区码头', { width: 600, height: 312 }, { x: 42, y: 228 },
        ['plaza', 'pier', 'berths']],
    ['sports_area', '运动区', { width: 852, height: 324 }, { x: 55, y: 276 },
        ['entrance', 'basketball_court', 'sports_field', 'tennis_court']],
];

for (const [region, title, size, exitNote, outdoorIds] of OUTDOOR_REGIONS) {
    test(`${region} 单页尺寸、出口标记与露天区域色调`, () => {
        const nodes = loadNodes(region);
        const layout = getMapLayout({ region, nodes, current_node: Object.keys(nodes)[0] });
        assert.equal(layout.pages.length, 1);
        assert.equal(layout.defaultPage, region);
        const panel = layout.pages[0].panels[0];
        assert.equal(panel.title, title);
        assert.equal(panel.width, size.width);
        assert.equal(panel.height, size.height);
        // 出口标记位于入口房间左门旁。
        const exits = panel.notes.filter(note => note.exit === true);
        assert.equal(exits.length, 1);
        assert.deepEqual({ x: exits[0].x, y: exits[0].y }, exitNote);
        assert.ok(exits[0].text.includes('离开'));
        // 露天地点使用室外色调，其余为室内。
        for (const item of panel.rooms) {
            assert.equal(item.tone === 'outdoor', outdoorIds.includes(item.node), `${item.node} 色调`);
        }
    });
}

// 运动区交叉连接：入口通六处，更衣间通五处，四间设施上通更衣间、下通入口。
test('运动区门洞与地图连接一致', () => {
    const panel = getMapLayout({
        region: 'sports_area', nodes: loadNodes('sports_area'), current_node: 'entrance',
    }).pages[0].panels[0];
    const roomOf = id => panel.rooms.find(item => item.node === id);
    // 入口顶部六门自左至右：篮球场、运动场、健身房、休息区、游泳池、网球场。
    assert.deepEqual(roomOf('entrance').openings.top,
        [...door(4), ...door(12), ...door(24), ...door(36), ...door(48), ...door(64)]);
    assert.deepEqual(roomOf('entrance').openings.left, door(4));
    // 更衣间底部四门对准四间设施，左门通洗浴间。
    assert.deepEqual(roomOf('changing_room').openings.bottom,
        [...door(3), ...door(15), ...door(27), ...door(39)]);
    assert.deepEqual(roomOf('changing_room').openings.left, door(4));
    assert.deepEqual(roomOf('shower_room').openings.right, door(4));
    for (const id of ['sports_field', 'gym', 'rest_area', 'swimming_pool']) {
        assert.deepEqual(roomOf(id).openings.top, door(3), id);
        assert.deepEqual(roomOf(id).openings.bottom, door(3), id);
    }
    assert.deepEqual(roomOf('basketball_court').openings.bottom, door(4));
    assert.deepEqual(roomOf('tennis_court').openings.bottom, door(4));
});

// region 为空或缺失时安全返回 null。
test('region 为空时 getMapLayout 安全返回 null', () => {
    const nodes = loadNodes('ironblood_dorm');
    assert.equal(getMapLayout({ region: '', nodes, current_node: 'corridor' }), null);
    assert.equal(getMapLayout({ nodes, current_node: 'corridor' }), null);
});

test('室内与露天共用墙的颜色不受房间绘制顺序影响', () => {
    const rooms = [
        { x: 1, y: 1, w: 5, h: 5, tone: 'outdoor', openings: {} },
        { x: 1, y: 6, w: 5, h: 5, openings: {} },
    ];
    const colors = rs => new Map(getWallTiles(rs).map(tile => [key(tile.x, tile.y), tile.tone]));
    const normal = colors(rooms);
    assert.deepEqual(normal, colors([...rooms].reverse()));
    assert.equal(normal.get(key(3, 1)), 'outdoor');
    assert.equal(normal.get(key(3, 6)), 'indoor');
});
