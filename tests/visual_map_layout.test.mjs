import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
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

// 六区各增设一间办公室。仅用静态地图时仍按物理走廊浏览，有房主资料时再按舰种细分。
const DORM_REGIONS = [
    ['eagle_union_dorm', 60, 7],
    ['royal_dorm', 47, 6],
    ['sakura_dorm', 26, 4],
    ['ironblood_dorm', 11, 1],
    ['dragon_empiry_dorm', 7, 1],
    ['northern_parliament_dorm', 5, 1],
];

for (const [region, count] of [
    ['canteen', 11], ...DORM_REGIONS.map(([r, n]) => [r, n]),
    // 新增三个单页区域也纳入墙体与真实连接校验。
    ['office', 3], ['library', 3], ['shop_street', 9], ['research_base', 3], ['military_academy', 3],
    ['entertainment_center', 5], ['public_bath', 4], ['medical_center', 2],
    // 海滨休闲区、港区公园、港区码头与运动区是露景地图，另行按露景规则校验。
]) {
    test(`${region} 网格墙体、完整门洞与实际地图连接一致`, () => {
        const { terrains } = readMapStyles();
        const nodes = loadNodes(region);
        const layout = getMapLayout({ region, nodes, current_node: Object.keys(nodes)[0] });
        const displayed = new Set();
        for (const { panels } of layout.pages) {
            for (const panel of panels) {
                const tiles = getWallTiles(panel.rooms);
                const walls = new Map(tiles.map(tile => [key(tile.x, tile.y), tile]));
                assert.equal(walls.size, tiles.length, '墙格不能重复');
                // 室内地面纹理须有对应地形样式；露天地点的每个格子都有地面。
                const patches = panel.terrain || [];
                for (const room of panel.rooms) {
                    if (room.floor) assert.ok(terrains.has(room.floor), `缺少地面样式 .terrain-${room.floor}`);
                    if (room.open) assert.ok(coveredBy(patches, room), `${room.node} 有格子没有地面`);
                }
                // 建筑外围的格集合：露天地点边界上只允许出现相邻建筑自己的外墙。
                const buildingEdges = new Set();
                for (const room of panel.rooms) {
                    if (room.open) continue;
                    const { x, y, w, h } = room;
                    for (let offset = 0; offset <= w; offset++) {
                        buildingEdges.add(key(x + offset, y));
                        buildingEdges.add(key(x + offset, y + h));
                    }
                    for (let offset = 0; offset <= h; offset++) {
                        buildingEdges.add(key(x, y + offset));
                        buildingEdges.add(key(x + w, y + offset));
                    }
                }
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
                        if (room.open) {
                            // 露天地点不设墙与门洞，边界上的墙砖只能是相邻建筑自己的外墙。
                            assert.equal((openings[side] || []).length, 0, `${room.node} 露天地点不应有门洞`);
                            for (let offset = 0; offset <= length; offset++) {
                                assert.ok(!walls.has(cell(offset)) || buildingEdges.has(cell(offset)),
                                    `${room.node} ${side} 第${offset}格 露天地点不应有墙`);
                            }
                            continue;
                        }
                        for (let offset = 0; offset <= length; offset++) {
                            const open = (openings[side] || []).some(([start, end]) => offset >= start && offset < end);
                            assert.equal(walls.has(cell(offset)), !open, `${room.node} ${side} 第${offset}格`);
                        }
                    }
                }
                // 相邻两处之间有墙砖相隔时，有且只有真实可通行连接才应留门；两处露天地点之间没有墙砖，相邻即通行。
                panel.rooms.forEach((a, i) => {
                    for (const b of panel.rooms.slice(i + 1)) {
                        const shared = sharedEdge(a, b);
                        const linked = Object.hasOwn(nodes[a.node].links, b.node);
                        const gap = shared.filter(cell => !walls.has(cell));
                        assert.equal(gap.length > 0, linked, `${a.node} ↔ ${b.node}`);
                        if (linked && !a.open && !b.open) {
                            assert.equal(gap.length, 5, '内部通行门洞应完整留出五格');
                        }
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

// 老手开局只建宿舍，未入住的房间与未建配套设施都不出现在地图中。
for (const residents of [0, 1]) {
    test(`每个阵营 ${residents} 人入住时，空宿舍及分区走廊仍能容纳花盆和出口`, () => {
        const { sizes } = readMapStyles();
        for (const [region] of DORM_REGIONS) {
            const nodes = loadNodes(region);
            const homes = Object.keys(nodes).filter(id => id.endsWith('_room')).slice(0, residents);
            for (const id of Object.keys(nodes)) {
                if (!id.endsWith('corridor') && !homes.includes(id)) delete nodes[id];
            }
            for (const node of Object.values(nodes)) {
                node.link_order = node.link_order.filter(id => Object.hasOwn(nodes, id));
            }
            const layout = getMapLayout({ region, nodes, current_node: homes[0] || 'corridor' });
            const activeZones = nodes.corridor.link_order.filter(id => id.endsWith('_corridor')
                && nodes[id].link_order.some(key => homes.includes(key)));
            assert.deepEqual(layout.pages.map(p => p.id), ['corridor', ...activeZones]);
            for (const id of Object.keys(nodes).filter(key => key.endsWith('_corridor'))) {
                assert.ok(layout.pages[0].panels[0].rooms.some(room => room.node === id));
            }
            for (const page of layout.pages) {
                const panel = page.panels[0];
                const center = panel.rooms.find(room => room.node === page.id);
                const area = box(0, 0, center.w * MAP_GRID_SIZE, center.h * MAP_GRID_SIZE);
                const label = region + '/' + page.id;
                assert.ok(center.w > 0, label);
                for (const item of center.decor) {
                    assert.ok(inside(box(item.x, item.y, ...sizes.get(item.kind)), area), label);
                }
                const note = panel.notes[0];
                assert.ok(note.x > 0 && note.x < panel.width && note.y > 0 && note.y < panel.height, label);
                const rooms = panel.rooms.slice(1).map(room => room.node);
                assert.deepEqual(rooms, nodes[page.id].link_order.filter(id => id !== 'corridor'), label);
            }
        }
    });
}

test('按实际舰种查看六阵营小地图，房号、门洞和默认页与后端走廊一致', () => {
    const folder = new URL('../data/characters/', import.meta.url);
    const types = JSON.parse(readFileSync(new URL('../data/attr_defs.json', import.meta.url), 'utf8')).talent.ship_type.value;
    const roster = readdirSync(folder).filter(file => file.endsWith('.json') && !file.startsWith('_'))
        .map(file => JSON.parse(readFileSync(new URL(file, folder), 'utf8')));
    let count = 0;
    for (const [region] of DORM_REGIONS) {
        const nodes = loadNodes(region);
        for (const ship of roster.filter(s => s.location?.region === region)) {
            nodes[ship.location.node].ship_type = types[ship.talent.ship_type];
        }
        const view = { region, nodes, current_node: 'faction_office', has_dorm: true };
        const layout = getMapLayout(view);
        assert.equal(layout.defaultPage, 'corridor');
        const lobby = layout.pages[0].panels[0];
        assert.ok(lobby.rooms.some(r => r.node === 'faction_office' && r.decor.some(d => d.kind === 'desk')));
        assert.ok(!lobby.rooms.some(r => r.node.endsWith('_room')));
        const bedrooms = [];
        for (const page of layout.pages.slice(1)) {
            const panel = page.panels[0];
            assert.equal(panel.rooms[0].node, page.entryNode);
            const walls = new Set(getWallTiles(panel.rooms).map(tile => key(tile.x, tile.y)));
            const typesHere = new Set();
            for (const room of panel.rooms.slice(1)) {
                const id = room.node;
                bedrooms.push(id);
                assert.ok(nodes[id].ship_type);
                typesHere.add(nodes[id].ship_type);
                assert.ok(page.title.startsWith(nodes[id].ship_type + '宿舍'));
                assert.ok(nodes[id].links[page.entryNode]);
                assert.equal(sharedEdge(panel.rooms[0], room).filter(cell => !walls.has(cell)).length, 5);
                assert.equal(getMapLayout({ ...view, current_node: id }).defaultPage, page.id);
            }
            assert.equal(typesHere.size, 1);
        }
        assert.deepEqual(bedrooms.sort(), Object.keys(nodes).filter(id => id.endsWith('_room')).sort());
        count += bedrooms.length;
    }
    assert.equal(count, 115);
});

test('员工房只在本局地图中出现并与茗的超市共用一道门', () => {
    const nodes = loadNodes('shop_street');
    const panel = () => getMapLayout({ region: 'shop_street', nodes }).pages[0].panels[0];
    assert.ok(!panel().rooms.some(room => room.node === 'akashi_quarters'));
    nodes.akashi_quarters = { name: '明石的房间', links: { shop: 1 }, link_order: ['shop'] };
    const map = panel();
    const walls = new Set(getWallTiles(map.rooms).map(tile => key(tile.x, tile.y)));
    const staff = map.rooms.find(r => r.node === 'akashi_quarters');
    const shop = map.rooms.find(r => r.node === 'shop');
    assert.equal(shop.label, '茗的超市');
    assert.equal(sharedEdge(staff, shop).filter(cell => !walls.has(cell)).length, 5);
    assert.ok(staff.decor.some(item => item.kind === 'bed'));
    assert.ok(map.notes[0].y > map.rooms[0].y * MAP_GRID_SIZE);
    for (const item of map.rooms.filter(r => r.node !== 'shop' && r.node !== staff.node)) {
        assert.ok(!sharedEdge(staff, item).some(cell => !walls.has(cell)));
    }
});

// 单页区域：节点数、主题、面板尺寸与出口坐标。
const NEW_REGIONS = [
    ['research_base', 3, '科研基地', 'research_base', { width: 720, height: 408 }, { x: 55, y: 204 }],
    ['military_academy', 3, '军事学院', 'military_academy', { width: 672, height: 432 }, { x: 55, y: 120 }],
    ['office', 3, '指挥室', 'office', { width: 504, height: 444 }, { x: 55, y: 132 }],
    ['library', 3, '图书室', 'library', { width: 744, height: 456 }, { x: 55, y: 228 }],
    ['shop_street', 9, '商店街', 'shop_street', { width: 1008, height: 516 }, { x: 55, y: 252 }],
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

    // 街道与广场为露天地点（没有墙），店铺为室内建筑。
    const street = layoutOf('shop_street');
    assert.equal(street.rooms[0].node, 'street', '入口编号应保持第一位');
    assert.equal(street.rooms.find(r => r.node === 'street').open, true);
    assert.equal(street.rooms.find(r => r.node === 'plaza').open, true);
    for (const shop of ['shop', 'gift_shop', 'flower_shop', 'clothing_shop', 'cafe', 'snack_shop', 'dessert_shop']) {
        assert.notEqual(street.rooms.find(r => r.node === shop).tone, 'outdoor');
    }
    // 广场喷泉位于中心文字上方，不遮挡标签。
    const plaza = street.rooms.find(r => r.node === 'plaza');
    const fountainDecor = plaza.decor.find(d => d.kind === 'fountain');
    assert.ok(fountainDecor && fountainDecor.y < 60);
});

// 各区域入口与设施装饰：露景区域的入口是露天地点（没有门洞），装饰分散在露天地点与面板上。
const THEME_REGIONS = [
    ['research_base', 'lab', 'indoor', ['ship', 'shelf', 'locker', 'cargo']],
    ['military_academy', 'classroom', 'indoor', ['desk', 'screen', 'speaker', 'shelf']],
    ['entertainment_center', 'lobby', 'indoor', ['console', 'screen', 'speaker']],
    ['public_bath', 'lobby', 'indoor', ['locker', 'pool']],
    ['medical_center', 'clinic', 'indoor', ['medical_cross', 'bed']],
    ['seaside', 'promenade', 'landscape', ['parasol', 'tree', 'lamp', 'palm', 'wave', 'boat', 'gull']],
    ['park', 'garden', 'landscape', ['fountain', 'lantern', 'duck', 'lotus']],
    ['harbor', 'plaza', 'landscape', ['crane', 'bench', 'lamp', 'stack', 'ship', 'lighthouse', 'dolphin', 'kiosk']],
    ['sports_area', 'entrance', 'landscape',
        ['hoop', 'net', 'goal', 'dumbbell', 'shower', 'treadmill', 'rack', 'banner', 'bleacher']],
];

for (const [region, entry, style, decorKinds] of THEME_REGIONS) {
    test(`${region} 特色主题、入口与设施装饰`, () => {
        const nodes = loadNodes(region);
        const layout = getMapLayout({ region, nodes, current_node: entry });
        assert.equal(layout.pages.length, 1);
        const panel = layout.pages[0].panels[0];
        assert.equal(panel.theme, region);
        if (region === 'entertainment_center') assert.equal(panel.rooms[0].node, 'lobby');
        const exits = panel.notes.filter(note => note.exit);
        assert.equal(exits.length, 1);
        const rootRoom = panel.rooms.find(room => room.node === entry);
        const kinds = new Set([
            ...panel.rooms.flatMap(room => room.decor.map(decor => decor.kind)),
            ...(panel.decor || []).map(decor => decor.kind),
        ]);
        if (style === 'landscape') {
            // 露景地图：入口是露天地点，出口是地面道路而不是外墙门洞。
            assert.equal(rootRoom.open, true);
        } else {
            assert.ok(rootRoom.openings.left.length > 0);
        }
        for (const kind of decorKinds) assert.ok(kinds.has(kind), kind);
    });
}

// 各区域真实入口/出口：门洞与地图 links 一一对应，出口开在区域外墙。
test('三区域门洞与地图连接一致且出口在外墙', () => {
    const office = getMapLayout({ region: 'office', nodes: loadNodes('office'), current_node: 'desk' })
        .pages[0].panels[0];
    // 办公桌底部门通会客室与档案室，左侧门为出口（外墙无房间）。
    const deskRoom = office.rooms.find(r => r.node === 'desk');
    assert.deepEqual(deskRoom.openings.bottom, [...door(11), ...door(31)]);
    assert.deepEqual(deskRoom.openings.left, door(10));
    // 会客室与档案室顶部门分别对准办公桌底部两门。
    assert.deepEqual(office.rooms.find(r => r.node === 'reception').openings.top, door(11));
    assert.deepEqual(office.rooms.find(r => r.node === 'archives').openings.top, door(9));

    const library = getMapLayout({ region: 'library', nodes: loadNodes('library'), current_node: 'reading_room' })
        .pages[0].panels[0];
    // 阅览室右侧双门通自习室与藏书区，左侧门为出口。
    const reading = library.rooms.find(r => r.node === 'reading_room');
    assert.deepEqual(reading.openings.right, [...door(9), ...door(27)]);
    assert.deepEqual(reading.openings.left, door(18));
    assert.deepEqual(library.rooms.find(r => r.node === 'study_room').openings.left, door(9));
    assert.deepEqual(library.rooms.find(r => r.node === 'stacks').openings.left, door(9));

    const street = getMapLayout({ region: 'shop_street', nodes: loadNodes('shop_street'), current_node: 'street' })
        .pages[0].panels[0];
    // 上排四店的底部门、下排三店的顶部门开向作为露天地点的街道。
    const road = street.rooms.find(r => r.node === 'street');
    // 街道与街心广场是露天地点，没有墙与门洞，以相邻表示通行；街道西端为区域出口。
    assert.equal(road.open, true);
    assert.deepEqual(road.openings, {});
    assert.equal(street.rooms.find(r => r.node === 'plaza').open, true);
    assert.ok(street.terrain.some(patch => patch.x === road.x && patch.y === road.y && patch.w === road.w && patch.h === road.h),
        '露天街道须有地面');
    // 店铺底部门对准街道顶部四门，下排店铺顶部门对准街道底部三门。
    const topShops = ['shop', 'gift_shop', 'flower_shop', 'clothing_shop'];
    for (const id of topShops) {
        assert.deepEqual(street.rooms.find(r => r.node === id).openings.bottom, door(8));
    }
    const bottomShops = ['cafe', 'snack_shop', 'dessert_shop'];
    for (const id of bottomShops) {
        assert.deepEqual(street.rooms.find(r => r.node === id).openings.top, door(8));
    }
});

// 露景地图：墙砖只表示建筑，露天地点不设墙、以地形为地面、以相邻表示通行。
const LANDSCAPE_REGIONS = [
    // 区域、标题、面板尺寸、出口标记坐标、露天地点。
    ['seaside', '海滨休闲区', { width: 1008, height: 600 }, { x: 55, y: 246 },
        ['promenade', 'beach', 'viewpoint', 'fishing_spot']],
    ['park', '港区公园', { width: 1008, height: 600 }, { x: 55, y: 168 },
        ['garden', 'lawn', 'pavilion', 'lakefront']],
    ['harbor', '港区码头', { width: 1008, height: 600 }, { x: 55, y: 348 },
        ['plaza', 'pier', 'berths']],
    ['sports_area', '运动区', { width: 1056, height: 636 }, { x: 284, y: 390 },
        ['sports_field', 'rest_area', 'basketball_court', 'entrance', 'tennis_court']],
];

// 景物尺寸与地形样式取自样式表，保证布局引用的每种景物和地形都有对应样式。
function readMapStyles() {
    const dir = new URL('../frontend/css/ui/', import.meta.url);
    const sizes = new Map(), terrains = new Set();
    for (const name of readdirSync(dir).filter(file => /^map_.*\.css$/.test(file))) {
        const css = readFileSync(new URL(name, dir), 'utf8');
        for (const [, kind, body] of css.matchAll(/\.decor-([a-z_]+)\s*\{([^}]*)\}/g)) {
            const width = /(?:^|;)\s*width:\s*(\d+)px/.exec(body);
            const height = /(?:^|;)\s*height:\s*(\d+)px/.exec(body);
            if (width && height) sizes.set(kind, [Number(width[1]), Number(height[1])]);
        }
        for (const [, kind] of css.matchAll(/\.terrain-([a-z_]+)/g)) terrains.add(kind);
    }
    return { sizes, terrains };
}

const hit = (a, b) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];
const box = (x, y, w, h) => [x, y, x + w, y + h];
const inside = (inner, outer) => inner[0] >= outer[0] && inner[1] >= outer[1]
    && inner[2] <= outer[2] && inner[3] <= outer[3];
// 地点标记的占位：两行文字高 54px，宽随字数变化，四周留少量余量。
function labelBox(room, name) {
    const width = Math.max(40, name.length * 16) + 8;
    const [cx, cy] = Array.isArray(room.labelAt)
        ? [room.x * MAP_GRID_SIZE + room.labelAt[0], room.y * MAP_GRID_SIZE + room.labelAt[1]]
        : [(room.x + room.w / 2) * MAP_GRID_SIZE, (room.y + room.h / 2) * MAP_GRID_SIZE];
    return box(cx - width / 2 - 4, cy - 27, width + 8, 54);
}
// 地点的每个格子是否都被指定地形覆盖。
function coveredBy(patches, room) {
    for (let cx = room.x; cx < room.x + room.w; cx++) {
        for (let cy = room.y; cy < room.y + room.h; cy++) {
            if (!patches.some(patch => cx >= patch.x && cx < patch.x + patch.w && cy >= patch.y && cy < patch.y + patch.h)) return false;
        }
    }
    return true;
}
// 植被、波浪等环境景物允许交叠；凉亭、遮阳棚是棚顶，地毯、水面是底层，允许标记或桌椅压在上面。
const SOFT_DECOR = new Set(['tree', 'pine', 'bush', 'wave', 'gull', 'lotus', 'reeds']);
const ROOF_DECOR = new Set(['pavilion', 'canopy', 'rug', 'pool']);

for (const region of ['research_base', 'military_academy']) {
    test(region + ' 家具留在室内，不压住地名和出口', () => {
        const { sizes } = readMapStyles();
        const nodes = loadNodes(region);
        const panel = getMapLayout({ region, nodes }).pages[0].panels[0];
        const exit = panel.notes[0];
        for (const room of panel.rooms) {
            const x = room.x * MAP_GRID_SIZE, y = room.y * MAP_GRID_SIZE;
            const area = box(x, y, room.w * MAP_GRID_SIZE, room.h * MAP_GRID_SIZE);
            const reserved = [box(exit.x - 27, exit.y - 11, 54, 22), labelBox(room, nodes[room.node].name)];
            for (const item of room.decor) {
                const r = box(x + item.x, y + item.y, ...sizes.get(item.kind));
                assert.ok(inside(r, area), item.kind + ' 越出 ' + room.node);
                assert.ok(reserved.every(t => !hit(t, r)), item.kind + ' 遮挡 ' + room.node);
                reserved.push(r);
            }
        }
    });
}

for (const [region, title, size, exitNote, openIds] of LANDSCAPE_REGIONS) {
    test(`${region} 露景布局：墙体只在建筑上，露天相邻即连通，地面与景物完整`, () => {
        const { sizes, terrains } = readMapStyles();
        const nodes = loadNodes(region);
        const regions = JSON.parse(readFileSync(new URL('../data/maps/_regions.json', import.meta.url), 'utf8'));
        const entry = regions[region].entry_node;
        const layout = getMapLayout({ region, nodes, current_node: entry });
        assert.equal(layout.pages.length, 1);
        assert.equal(layout.defaultPage, region);
        const panel = layout.pages[0].panels[0];
        assert.equal(panel.title, title);
        assert.equal(panel.width, size.width);
        assert.equal(panel.height, size.height);
        const board = box(0, 0, panel.width, panel.height);
        const rectOf = room => box(room.x * MAP_GRID_SIZE, room.y * MAP_GRID_SIZE,
            room.w * MAP_GRID_SIZE, room.h * MAP_GRID_SIZE);

        // 地点覆盖全部节点；露天标记与预期一致，坐标为整数格网且在画板内。
        assert.deepEqual(panel.rooms.map(room => room.node).sort(), Object.keys(nodes).sort());
        for (const room of panel.rooms) {
            assert.ok([room.x, room.y, room.w, room.h].every(Number.isInteger), room.node);
            assert.equal(room.open === true, openIds.includes(room.node), `${room.node} 露天标记`);
            assert.ok(inside(rectOf(room), board), `${room.node} 越出画板`);
            if (room.ground) assert.notEqual(room.open, true, `${room.node} 的 ground 只用于建筑`);
        }

        // 墙体：全部落在建筑外围；露天地点自身不设墙（相邻建筑的外围可以压在其边界上）；
        // 建筑边界除 5 格门洞外全是墙。
        const tiles = getWallTiles(panel.rooms);
        const walls = new Set(tiles.map(tile => key(tile.x, tile.y)));
        assert.equal(walls.size, tiles.length, '墙格不能重复');
        const buildingEdges = new Set();
        for (const room of panel.rooms) {
            if (room.open) continue;
            const { x, y, w, h } = room;
            for (let offset = 0; offset <= w; offset++) {
                buildingEdges.add(key(x + offset, y));
                buildingEdges.add(key(x + offset, y + h));
            }
            for (let offset = 0; offset <= h; offset++) {
                buildingEdges.add(key(x, y + offset));
                buildingEdges.add(key(x + w, y + offset));
            }
        }
        for (const cell of walls) assert.ok(buildingEdges.has(cell), `墙格 ${cell} 不属于任何建筑`);
        for (const room of panel.rooms) {
            const { x, y, w, h, openings = {} } = room;
            const edges = [
                ['top', w, offset => key(x + offset, y)],
                ['bottom', w, offset => key(x + offset, y + h)],
                ['left', h, offset => key(x, y + offset)],
                ['right', h, offset => key(x + w, y + offset)],
            ];
            for (const [side, length, cell] of edges) {
                const spans = openings[side] || [];
                if (room.open) {
                    assert.equal(spans.length, 0, `${room.node} 露天地点不应有门洞`);
                    for (let offset = 0; offset <= length; offset++) {
                        assert.ok(!walls.has(cell(offset)) || buildingEdges.has(cell(offset)),
                            `${room.node} ${side} 第${offset}格 露天地点不应有墙`);
                    }
                } else {
                    for (let offset = 0; offset <= length; offset++) {
                        const open = spans.some(([start, end]) => offset >= start && offset < end);
                        assert.equal(walls.has(cell(offset)), !open, `${room.node} ${side} 第${offset}格`);
                    }
                }
            }
        }

        // 地图上相邻的地点有且只有真实可通行连接才应相通；两处露天地点之间相邻即通行，建筑相邻时按 5 格门洞判定。
        panel.rooms.forEach((a, i) => {
            for (const b of panel.rooms.slice(i + 1)) {
                const shared = sharedEdge(a, b);
                const linked = Object.hasOwn(nodes[a.node].links, b.node);
                // 有墙砖相隔时按门洞判定；两处露天地点之间没有墙砖，相邻即通行。
                const gap = shared.filter(cell => !walls.has(cell));
                assert.equal(gap.length > 0, linked, `${a.node} ↔ ${b.node}`);
                if (linked && !a.open && !b.open) assert.equal(gap.length, 5, '建筑间通行门洞应完整留出五格');
            }
        });

        // 地形：整数格网、尺寸为正、有样式、在画板内；露天地点与 ground 建筑的每个格子都有地面。
        const patches = panel.terrain || [];
        assert.ok(patches.length > 0, '露景地图需要地形层');
        for (const patch of patches) {
            assert.ok([patch.x, patch.y, patch.w, patch.h].every(Number.isInteger));
            assert.ok(patch.w > 0 && patch.h > 0, `地形 ${patch.kind} 尺寸应为正`);
            assert.ok(terrains.has(patch.kind), `缺少地形样式 .terrain-${patch.kind}`);
            assert.ok(inside(box(patch.x * MAP_GRID_SIZE, patch.y * MAP_GRID_SIZE,
                patch.w * MAP_GRID_SIZE, patch.h * MAP_GRID_SIZE), board), `地形 ${patch.kind} 越出画板`);
        }
        for (const room of panel.rooms) {
            if (room.open || room.ground) assert.ok(coveredBy(patches, room), `${room.node} 有格子没有地面`);
        }
        for (const route of panel.paths || []) {
            assert.ok(route.points.length >= 2, '小径至少需要两个点');
            for (const [x, y] of route.points) {
                assert.ok(Number.isInteger(x) && Number.isInteger(y));
                assert.ok(x * MAP_GRID_SIZE >= 0 && x * MAP_GRID_SIZE <= panel.width
                    && y * MAP_GRID_SIZE >= 0 && y * MAP_GRID_SIZE <= panel.height, '小径越出画板');
            }
        }

        // 地点标记与景物：景物有样式、留在所属地点（或画板）内、不压住地点标记；面板景物不压住建筑。
        const labels = panel.rooms.map(room => ({ node: room.node, r: labelBox(room, room.label || nodes[room.node].name) }));
        for (const label of labels) assert.ok(inside(label.r, board), `${label.node} 标签越出画板`);
        const items = [];
        for (const room of panel.rooms) {
            const rect = rectOf(room);
            for (const decor of room.decor) {
                const size = decor.kind === 'counter' ? [room.w * MAP_GRID_SIZE * 0.7, 8] : sizes.get(decor.kind);
                assert.ok(size, `缺少景物样式或尺寸 .decor-${decor.kind}`);
                const r = box(rect[0] + decor.x, rect[1] + decor.y, size[0], size[1]);
                items.push({ id: `${room.node}.${decor.kind}`, kind: decor.kind, r });
                assert.ok(r[0] >= rect[0] + 6 && r[1] >= rect[1] + 6 && r[2] <= rect[2] - 6 && r[3] <= rect[3] - 6,
                    `${room.node}.${decor.kind} 越出地点`);
            }
        }
        for (const decor of panel.decor || []) {
            const size = sizes.get(decor.kind);
            assert.ok(size, `缺少面板景物样式或尺寸 .decor-${decor.kind}`);
            const r = box(decor.x, decor.y, size[0], size[1]);
            items.push({ id: `面板.${decor.kind}`, kind: decor.kind, r });
            assert.ok(r[0] >= 6 && r[1] >= 6 && r[2] <= panel.width - 6 && r[3] <= panel.height - 6,
                `面板景物 ${decor.kind} 越出画板`);
            for (const room of panel.rooms) {
                if (!room.open) assert.ok(!hit(r, rectOf(room)), `面板景物 ${decor.kind} 压住建筑 ${room.node}`);
            }
        }
        assert.ok(items.length >= 20, '露景地图的景物应足够丰富');
        items.forEach((item, i) => {
            for (const label of labels) assert.ok(!hit(item.r, label.r), `${item.id} 压住标签 ${label.node}`);
            for (const other of items.slice(i + 1)) {
                const allowed = (region !== 'park' && SOFT_DECOR.has(item.kind) && SOFT_DECOR.has(other.kind))
                    || ROOF_DECOR.has(item.kind) || ROOF_DECOR.has(other.kind);
                if (!allowed) assert.ok(!hit(item.r, other.r), `${item.id} 与 ${other.id} 重叠`);
            }
        });

        // 标记：出口唯一、位于入口地点内；所有标记不压住地点标记与景物。
        const exits = panel.notes.filter(note => note.exit === true);
        assert.equal(exits.length, 1);
        assert.deepEqual({ x: exits[0].x, y: exits[0].y }, exitNote);
        assert.ok(exits[0].text.includes('离开'));
        const home = rectOf(panel.rooms.find(room => room.node === entry));
        for (const note of panel.notes) {
            const r = box(note.x - 27, note.y - 11, 54, 22);
            assert.ok(inside(r, board), `标记 ${note.text} 越出画板`);
            if (note.exit) assert.ok(inside(r, home), '出口标记应位于入口地点内');
            for (const label of labels) assert.ok(!hit(r, label.r), `标记 ${note.text} 压住标签 ${label.node}`);
            for (const item of items) assert.ok(!hit(r, item.r), `标记 ${note.text} 与 ${item.id} 重叠`);
        }
    });
}

// 项目所有者试玩反馈：公园湖面没有船；游泳池是整栋建筑的水面，而不是楼里的一条小水槽。
test('露景细节：公园湖中无船，游泳池为水面建筑', () => {
    const panelOf = region => getMapLayout({
        region, nodes: loadNodes(region), current_node: Object.keys(loadNodes(region))[0],
    }).pages[0].panels[0];
    const seaside = panelOf('seaside');
    const beach = seaside.rooms.find(room => room.node === 'beach');
    const restaurant = seaside.rooms.find(room => room.node === 'restaurant');
    assert.ok(beach.w * beach.h >= 3 * restaurant.w * restaurant.h, '沙滩应明显大于餐厅');
    const park = panelOf('park');
    const parkKinds = park.rooms.flatMap(room => room.decor.map(decor => decor.kind))
        .concat(park.decor.map(decor => decor.kind));
    assert.ok(!parkKinds.includes('boat'));
    // 花圃和步道由实际地形表示，草坪保持休闲绿地，避免游乐器材与景物遮叠。
    assert.ok(!parkKinds.includes('swing') && !parkKinds.includes('slide'));
    assert.equal((park.paths || []).length, 0);
    const garden = park.rooms.find(room => room.node === 'garden');
    const lawn = park.rooms.find(room => room.node === 'lawn');
    const flowerbeds = park.terrain.filter(patch => patch.kind.startsWith('park_flowerbed'));
    assert.ok(flowerbeds.length >= 3 && new Set(flowerbeds.map(patch => patch.kind)).size >= 2);
    assert.ok(flowerbeds.every(patch => patch.x >= garden.x && patch.y >= garden.y
        && patch.x + patch.w <= garden.x + garden.w && patch.y + patch.h <= garden.y + garden.h));
    assert.ok(park.terrain.some(patch => patch.kind === 'park_path'));
    assert.ok(park.terrain.some(patch => patch.kind === 'lawn' && patch.x >= lawn.x && patch.y >= lawn.y));
    assert.ok(lawn.decor.some(decor => decor.kind === 'grass_tuft'));
    assert.ok(lawn.decor.every(decor => decor.kind === 'grass_tuft'), '草坪内部只放低矮草丛点缀');
    const lake = park.terrain.find(patch => patch.kind === 'lake');
    assert.ok(lake.w * MAP_GRID_SIZE >= 200 && lake.h * MAP_GRID_SIZE >= 100, '湖面应有足够大小');

    const sports = panelOf('sports_area');
    const pool = sports.rooms.find(room => room.node === 'swimming_pool');
    assert.equal(pool.ground, true);
    assert.ok(coveredBy(sports.terrain.filter(patch => patch.kind === 'poolwater'), pool), '游泳池整栋建筑都应是水面');
});

// 运动区建筑之间的门洞：更衣间底部四门通四间设施、右门通洗浴间；健身房与游泳池上通更衣间、下通入口广场。
test('运动区建筑门洞与地图连接一致', () => {
    const panel = getMapLayout({
        region: 'sports_area', nodes: loadNodes('sports_area'), current_node: 'entrance',
    }).pages[0].panels[0];
    const roomOf = id => panel.rooms.find(item => item.node === id);
    assert.deepEqual(roomOf('changing_room').openings.bottom,
        [...door(3), ...door(16), ...door(30), ...door(42)]);
    assert.deepEqual(roomOf('changing_room').openings.right, door(4));
    assert.deepEqual(roomOf('shower_room').openings.left, door(4));
    assert.deepEqual(roomOf('gym').openings, { top: door(7), bottom: door(7) });
    assert.deepEqual(roomOf('swimming_pool').openings, { top: door(4), bottom: door(4) });
    // 运动设施占用更合理的空间，球场使用横向长方形布局。
    const area = room => room.w * room.h;
    const changing = roomOf('changing_room');
    assert.ok(area(roomOf('sports_field')) > area(changing));
    for (const id of ['basketball_court', 'tennis_court']) {
        const court = roomOf(id);
        assert.ok(area(court) > area(changing));
        assert.ok(court.w / court.h >= 1.5 && court.w / court.h <= 2.5);
    }
    // 露天地点没有门洞，以相邻表示通行。
    for (const id of ['sports_field', 'rest_area', 'entrance', 'basketball_court', 'tennis_court']) {
        assert.equal(roomOf(id).open, true, id);
        assert.deepEqual(Object.keys(roomOf(id).openings), []);
    }
});

// 既有室内地图修缮：房间带 floor 时铺同名的地形纹理；露天地点（食堂露天用餐区、商店街街道与广场）
// 不再画墙；宿舍走廊两端有盆栽；浴场的大浴池是占房间大半的水面。
test('室内地图修缮：地面纹理、露天地点与点缀', () => {
    const { sizes } = readMapStyles();
    const panelOf = (region, node) => getMapLayout({
        region, nodes: loadNodes(region), current_node: node || Object.keys(loadNodes(region))[0],
    }).pages[0].panels[0];
    // 每个室内区域都至少有一间房铺了地面纹理，宿舍每个分区页的走廊与房间都有。
    for (const region of ['office', 'library', 'entertainment_center', 'public_bath', 'medical_center']) {
        assert.ok(panelOf(region).rooms.some(room => room.floor), `${region} 缺少地面纹理`);
    }
    const dorm = getMapLayout({ region: 'eagle_union_dorm', nodes: loadNodes('eagle_union_dorm'), current_node: 'corridor' });
    for (const page of dorm.pages) {
        const rooms = page.panels[0].rooms;
        const center = rooms.find(room => room.node === page.id);
        assert.equal(center.floor, 'carpet', page.id);
        assert.equal(center.decor.filter(decor => decor.kind === 'pot').length, 2, page.id);
        for (const room of rooms.slice(1)) {
            assert.equal(room.floor, room.node === 'common_kitchen' ? 'paving' : 'wood', room.node);
        }
    }
    // 食堂三楼的露天用餐区是露天地点，铺木平台，紧挨着楼梯间。
    const third = getMapLayout({
        region: 'canteen', nodes: loadNodes('canteen'), current_node: 'third_floor',
    }).pages[0].panels[2];
    const terrace = third.rooms.find(room => room.node === 'terrace');
    assert.equal(terrace.open, true);
    assert.ok(third.terrain.some(patch => patch.kind === 'wood' && coveredBy([patch], terrace)));
    // 屋顶三面护栏为地形纹理，不参与墙格与门洞判定。
    assert.deepEqual(third.terrain.filter(patch => patch.kind.startsWith('balustrade_')), [
        { kind: 'balustrade_horizontal', x: terrace.x, y: terrace.y, w: terrace.w, h: 1 },
        { kind: 'balustrade_vertical', x: terrace.x, y: terrace.y + 1, w: 1, h: terrace.h - 1 },
        { kind: 'balustrade_vertical', x: terrace.x + terrace.w - 1, y: terrace.y + 1, w: 1, h: terrace.h - 1 },
    ]);
    for (const id of ['west_dining', 'east_dining']) {
        assert.equal(getMapLayout({ region: 'canteen', nodes: loadNodes('canteen'), current_node: id })
            .pages[0].panels[1].rooms.find(room => room.node === id).floor, 'wood');
    }
    // 商店街的店铺仍是带门洞的建筑，铺地砖；咖啡馆铺木地板。
    const shops = panelOf('shop_street');
    for (const id of ['shop', 'gift_shop', 'flower_shop', 'clothing_shop', 'snack_shop', 'dessert_shop']) {
        assert.equal(shops.rooms.find(room => room.node === id).floor, 'paving', id);
    }
    assert.equal(shops.rooms.find(room => room.node === 'cafe').floor, 'wood');
    // 浴场的大浴池占房间大半，水面上有热气。
    const bath = panelOf('public_bath').rooms.find(room => room.node === 'bath_pool');
    const pool = bath.decor.find(decor => decor.kind === 'pool');
    const [poolW, poolH] = sizes.get('pool');
    assert.ok(poolW >= bath.w * MAP_GRID_SIZE * 0.7 && poolH >= bath.h * MAP_GRID_SIZE * 0.5, '大浴池应有足够大小');
    assert.ok(bath.decor.some(decor => decor.kind === 'steam'));
    for (const kind of ['rug', 'pot']) assert.ok(sizes.has(kind), `缺少景物样式 .decor-${kind}`);
});

// 本地模型的行锚点编辑可能把 read 输出中的“xxx|”前缀写进文件，使之后的规则全部失效；
// 同时校验样式表花括号成对、@import 位于规则之前（否则浏览器会忽略）。
test('地图样式与脚本没有残留行锚点，样式表结构完整', () => {
    const cssDir = new URL('../frontend/css/ui/', import.meta.url);
    for (const name of readdirSync(cssDir).filter(file => /^map_.*\.css$/.test(file))) {
        const css = readFileSync(new URL(name, cssDir), 'utf8');
        const leaked = css.split('\n').findIndex(line => /^[0-9a-f]{3}\|/.test(line));
        assert.equal(leaked, -1, `${name} 第 ${leaked + 1} 行残留行锚点`);
        assert.equal((css.match(/\{/g) || []).length, (css.match(/\}/g) || []).length, `${name} 花括号不成对`);
        const firstRule = css.search(/^[^@\s/*][^{]*\{/m);
        for (const imported of css.matchAll(/@import/g)) {
            assert.ok(firstRule === -1 || imported.index < firstRule, `${name} 的 @import 必须位于规则之前`);
        }
    }
    for (const name of ['map_layouts.js', 'map_panel.js']) {
        const source = readFileSync(new URL(`../frontend/js/ui/${name}`, import.meta.url), 'utf8');
        assert.ok(!/^[0-9a-f]{3}\|/m.test(source), `${name} 残留行锚点`);
    }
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

test('住宅八个房间的实际通路与墙体门洞一致，卧室相邻，餐厨远离厕所', () => {
    const {lines, tokens, ...nodes} = JSON.parse(readFileSync(new URL('../data/maps/home.json', import.meta.url)));
    const panel = getMapLayout({region:'home', nodes}).pages[0].panels[0];
    const walls = new Set(getWallTiles(panel.rooms).map(tile => key(tile.x, tile.y)));
    assert.equal(panel.rooms.length, 8);
    for (const a of panel.rooms) {
        for (const b of panel.rooms) {
            if (a === b) continue;
            const edge = sharedEdge(a,b);
            const linked = Boolean(nodes[a.node].links[b.node]);
            assert.equal(edge.filter(cell => !walls.has(cell)).length, linked ? 5 : 0, a.node + ' → ' + b.node);
            if (a.node === 'bedroom' && b.node === 'secretary_room') assert.ok(edge.length > 0);
            if (a.node === 'toilet' && b.node === 'kitchen') assert.equal(edge.length, 0);
        }
    }
});
