import { getMapView, doCmd } from '../api.js';

/**
 * 移动指令的双模式入口（由 commands.js 的 move 指令触发）
 * - 有字符画的区域：在全屏面板（fullscreen_options 容器）中渲染 eratw 风格 ASCII 地图，
 *   点击 [记号] 移动 / [离开] 切换区域，底部 [返回] 关闭
 * - 无字符画的区域：回退到旧版文字列表（地图补全后移除）
 */

export async function openMap(callbacks) {
    const view = await getMapView(null);
    if (!view || !Array.isArray(view.lines) || view.lines.length === 0) {
        // 回退：无字符画的区域沿用旧列表（地图补全后移除）
        const options = await callbacks.getCmdOptions('move');
        // 无字符画回退列表：海伦娜雷达解锁时给实际节点选项追加人数（中文全角）
        if (view?.radar_counts) {
            for (const opt of options) {
                const cnt = view.radar_counts[opt.key];
                if (cnt !== undefined && opt.key !== 'return') {
                    opt.name = `${opt.name}（${cnt}人）`;
                }
            }
        }
        callbacks.showFullscreenOptions(options, async (opt) => {
            // 取消：showFullscreenOptions 打开时隐藏了主界面，必须 refresh 恢复，否则空屏
            if (opt.key === 'return') {
                callbacks.refresh();
                return;
            }
            const result = await doCmd('move', opt.key);
            showMoveResult(result, callbacks);
        }, '前往哪里？');
        // 宿舍房间较多，在移动选项之前显示当前房间的头像，避免长列表遮住在场信息。
        const panel = document.getElementById('fullscreen_options');
        appendNearbyAvatars(panel, view, panel.querySelector('.option-list'));
        return;
    }
    renderMap(view, callbacks);
}

function closeMap() {
    const el = document.getElementById('fullscreen_options');
    el.style.display = 'none';
    el.innerHTML = '';
}

function showMoveResult(result, callbacks) {
    closeMap();
    if (!callbacks.showFullscreenText(result) && callbacks.refresh) {
        callbacks.refresh();
    }
}

function renderMap(view, callbacks) {
    const el = document.getElementById('fullscreen_options');
    el.innerHTML = '';

    // 字符画主体：逐行扫描，记号包成可点击 span（行内元素天然贴在画上，无需定位）
    const pre = document.createElement('div');
    pre.className = 'map-art';
    for (const line of view.lines) {
        pre.appendChild(renderLine(line, view, callbacks));
    }
    el.appendChild(pre);

    // 当前房间在场舰娘头像行（空时省略）
    appendNearbyAvatars(el, view);

    // 底部 [返回]：关闭全屏地图并刷新主界面
    const footer = document.createElement('div');
    footer.className = 'map-footer';
    const backBtn = document.createElement('span');
    backBtn.className = 'map-close';
    backBtn.textContent = '[返回]';
    backBtn.onclick = () => {
        closeMap();
        if (callbacks.refresh) callbacks.refresh();
    };
    footer.appendChild(backBtn);
    el.appendChild(footer);

    // 与 showFullscreenOptions 同款行为：隐藏主界面，显示全屏容器
    document.getElementById('game_screen').style.display = 'none';
    el.style.display = 'block';
}

const TILE_CLASS_MAP = {
    '■': 'map-tile-wall',       // 实体墙壁
    '▣': 'map-tile-window',     // 窗户
    '▤': 'map-tile-floor',      // 地板
    '┃': 'map-tile-pillar',      // 隔墙立柱
    '╂': 'map-tile-door',        // 门
};

function renderLine(line, view, callbacks) {
    const div = document.createElement('div');
    div.className = 'map-line';
    const tokens = view.tokens || {};
    let i = 0;
    while (i < line.length) {
        // 记号约定：[xxx] 方括号包裹，xxx 为区域 JSON tokens 的键
        if (line[i] === '[') {
            const end = line.indexOf(']', i + 1);
            if (end !== -1) {
                const inner = line.slice(i + 1, end);
                const meta = tokens[inner];
                if (meta) {
                    div.appendChild(makeToken(`[${inner}]`, meta, view, callbacks));
                    i = end + 1;
                    continue;
                }
            }
        }

        const char = line[i];
        const tileClass = TILE_CLASS_MAP[char];

        if (tileClass) {
            // 地图元素：包成 span，便于 CSS 定位和样式（如墙壁、地板等）
            const span = document.createElement('span');
            span.className = `map-tile ${tileClass}`;
            span.textContent = char;
            div.appendChild(span);
        } else {
            // 汉字保持原样
            div.appendChild(document.createTextNode(char));
        }
        i += 1;
    }
    return div;
}

// 当前房间小头像行：仅玩家所在区域有 nearby_npcs 数据时渲染，横向排列可换行
function appendNearbyAvatars(container, view, before = null) {
    const npcs = view?.nearby_npcs || [];
    if (npcs.length === 0) return;
    // 简洁标签：与下方小头像行区分（空时整区省略，不会走到这里）
    const label = document.createElement('div');
    label.className = 'map-nearby-label';
    label.textContent = '当前房间的舰娘';
    container.insertBefore(label, before);
    const row = document.createElement('div');
    row.className = 'map-nearby';
    for (const npc of npcs) {
        const item = document.createElement('div');
        item.className = 'map-nearby-item';
        const img = document.createElement('img');
        // 复用头像默认路径规则：后端未下发皮肤头像时按约定拼接
        img.src = npc.avatar || `assets/avatars/${npc.name}/${npc.id}_default.webp`;
        img.alt = npc.name;
        img.className = 'map-nearby-avatar';
        item.appendChild(img);
        const label = document.createElement('div');
        label.className = 'map-nearby-name';
        label.textContent = npc.name;
        item.appendChild(label);
        row.appendChild(item);
    }
    container.insertBefore(row, before);
}

function makeToken(token, meta, view, callbacks) {
    const span = document.createElement('span');
    span.textContent = token;
    span.title = meta.label || '';

    if (meta.exit) {
        // 出口记号：打开区域选择（沿用 leave 指令的选项列表）
        // 注意：区域选择列表与地图共用 fullscreen_options 容器，选择列表会覆盖地图画面
        span.className = 'map-token';
        span.onclick = async () => {
            const options = await callbacks.getCmdOptions('leave');
            callbacks.showFullscreenOptions(options, async (opt) => {
                // 取消：重新拉取视图渲染地图（选择列表已覆盖地图画面）
                if (opt.key === 'return') {
                    await openMap(callbacks);
                    return;
                }
                const result = await doCmd('leave', opt.key);
                showMoveResult(result, callbacks);
            }, '离开到哪里？');
        };
        return span;
    }

    span.className = 'map-token';
    // 海伦娜雷达：记号上显示该节点舰娘人数（含0，三位数可放下），出口不显示
    const counts = view.radar_counts;
    if (counts && counts[meta.node] !== undefined) {
        span.classList.add('map-token-radar');
        span.title = `${meta.label || ''}（${counts[meta.node]}人）`;
        const badge = document.createElement('span');
        badge.className = 'map-radar-count';
        badge.textContent = counts[meta.node];
        span.appendChild(badge);
    }
    // 玩家当前所在节点：高亮且不可点击
    if (view.region === view.current_region && meta.node === view.current_node) {
        span.classList.add('map-token-current');
        return span;
    }
    span.onclick = async () => {
        const result = await doCmd('move', meta.node);
        showMoveResult(result, callbacks);
    };
    return span;
}
