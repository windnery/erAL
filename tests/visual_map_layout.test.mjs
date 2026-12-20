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

for (const [region, count] of [['canteen', 11], ['eagle_union_dorm', 59]]) {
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
