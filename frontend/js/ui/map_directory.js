// 目录只组织后端实际开放的区域。一个地点可有直达入口，不为它另建地图或传送点。
const HEADQUARTERS = ['home', 'office', 'research_base', 'military_academy', 'canteen', 'library', 'medical_center'];
const CITY = ['shop_street', 'sports_area', 'seaside', 'park', 'entertainment_center', 'public_bath'];

export function mapDirectory(options, current) {
    const available = new Map(options.filter(item => item.key !== 'return').map(item => [item.key, { ...item }]));
    available.set(current.region, {
        key: current.region, name: current.region_name || options[0]?.origin_name,
        has_dorm: current.has_dorm, time: current.nodes[current.entry_node]?.time,
    });
    const port = { name: '港区', id: 'port', groups: [] };
    const city = { name: '人类都市', id: 'city', groups: [] };
    const covered = new Set();
    function group(area, title, items, faction = false) {
        const places = items.filter(Boolean);
        if (!places.length) return;
        for (const p of places) covered.add(p.key);
        area.groups.push({ title, places, faction });
    }
    const entries = keys => keys.map(key => available.get(key));
    const shortcut = (key, node, name) => available.has(key) && {
        key, node, name, time: key === current.region ? current.nodes[node]?.time : available.get(key).shortcut_times?.[node],
    };
    group(port, '总部', entries(HEADQUARTERS));
    group(port, '船坞', [available.get('harbor'), shortcut('harbor', 'berths', '停泊区')]);
    group(port, '', [shortcut('shop_street', 'shop', '茗的超市')]);
    // 后端省略当前位置。按固定次序补回当前阵营，换区时同一入口不会挪到末尾。
    const dorms = ['eagle_union_dorm', 'ironblood_dorm', 'royal_dorm', 'sakura_dorm',
        'dragon_empiry_dorm', 'northern_parliament_dorm'];
    for (const key of dorms) {
        const option = available.get(key);
        if (!option) continue;
        const name = option.name.replace(/(?:宿舍区|港区)$/, '');
        group(port, name, [
            { ...option, name: option.has_dorm === false ? '区域大厅' : '宿舍与公共区' },
            shortcut(key, 'faction_office', '阵营办公室'),
        ], true);
    }
    group(city, '', entries(CITY));
    // 后续新增的区域在分组配置更新前仍可正常前往。
    group(port, '其他区域', [...available.values()].filter(p => !covered.has(p.key)));
    return [port, city].filter(area => area.groups.length);
}
