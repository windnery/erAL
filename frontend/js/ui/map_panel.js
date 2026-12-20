import { getMapView, doCmd } from '../api.js';
import { getMapLayout } from './map_layouts.js';

/**
 * 移动指令的双模式入口（由 commands.js 的 move 指令触发）
 * - 有字符画的区域：在全屏面板（fullscreen_options 容器）中渲染 eratw 风格 ASCII 地图，
 *   点击 [记号] 移动 / [离开] 切换区域，底部 [返回] 关闭
 * - 无字符画的区域：回退到旧版文字列表（地图补全后移除）
 */

export async function openMap(callbacks, pageId = null) {
    const view = await getMapView(null);
    const layout = getMapLayout(view);
    if (layout) {
        renderVisualMap(layout, view, callbacks, pageId);
        return;
    }
    if (!view || !Array.isArray(view.lines) || view.lines.length === 0) {
        // 回退：无字符画的区域沿用旧列表（地图补全后移除）
        const options = await callbacks.getCmdOptions('move');
        callbacks.showFullscreenOptions(options, async (opt) => {
            // 取消：showFullscreenOptions 打开时隐藏了主界面，必须 refresh 恢复，否则空屏
            if (opt.key === 'return') {
                callbacks.refresh();
                return;
            }
            const result = await doCmd('move', opt.key);
            showMoveResult(result, callbacks);
        }, '前往哪里？');
        return;
    }
    renderMap(view, callbacks);
}

function closeMap() {
    const el = document.getElementById('fullscreen_options');
    el.style.display = 'none';
    el.innerHTML = '';
    visualMapState = null;
}

function showMoveResult(result, callbacks) {
    closeMap();
    if (!callbacks.showFullscreenText(result) && callbacks.refresh) {
        callbacks.refresh();
    }
}

function renderMap(view, callbacks) {
    // 旧版字符画分支：逐行扫描，记号包成可点击 span。
    const el = document.getElementById('fullscreen_options');
    el.innerHTML = '';

    const pre = document.createElement('div');
    pre.className = 'map-art';
    for (const line of view.lines) {
        pre.appendChild(renderLine(line, view, callbacks));
    }
    el.appendChild(pre);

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

/* ==================== 可视化地图（layout 优先分支） ==================== */

// 面板渲染状态：切页只重绘面板区，头部与近处 NPC 保持不变
let visualMapState = null;

/**
 * 渲染可视化地图页面（.visual-map）
 * layout 契约：{defaultPage, pages:[{id,title,panels:[{title,width,height,rooms,notes}]}]}
 */
function renderVisualMap(layout, view, callbacks, pageId) {
    const el = document.getElementById('fullscreen_options');
    el.innerHTML = '';

    // 当前页面 id：优先 defaultPage，找不到则退回第一页
    const pages = Array.isArray(layout.pages) ? layout.pages : [];
    if (pages.length === 0) return;
    let activeId = pageId || layout.defaultPage;
    if (!pages.some((p) => p.id === activeId)) {
        activeId = pages[0].id;
    }

    // 根容器
    const root = document.createElement('div');
    root.className = 'visual-map';
    el.appendChild(root);

    // 头部：标题 + 当前位置，右侧 [离开区域] / [返回] 动作按钮
    const header = document.createElement('div');
    header.className = 'visual-map-header';
    const titleEl = document.createElement('span');
    titleEl.className = 'visual-map-title';
    titleEl.textContent = view.region_name;
    const location = document.createElement('span');
    location.className = 'visual-map-location';
    location.textContent = `当前位置：${view.current_location_name}`;
    titleEl.appendChild(location);
    header.appendChild(titleEl);

    const actions = document.createElement('span');
    actions.className = 'visual-map-actions';
    // [离开区域]：打开 leave 指令的区域选择列表
    const leaveBtn = document.createElement('button');
    leaveBtn.type = 'button';
    leaveBtn.className = 'visual-map-action';
    leaveBtn.textContent = '[离开区域]';
    leaveBtn.onclick = () => openLeaveSelector(callbacks);
    actions.appendChild(leaveBtn);
    // [返回]：关闭全屏地图并刷新主界面
    const backBtn = document.createElement('button');
    backBtn.type = 'button';
    backBtn.className = 'visual-map-action';
    backBtn.textContent = '[返回]';
    backBtn.onclick = () => {
        if (visualMapState?.busy) return;
        closeMap();
        if (callbacks.refresh) callbacks.refresh();
    };
    actions.appendChild(backBtn);
    header.appendChild(actions);
    root.appendChild(header);

    // 大型区域在左侧提供页导航，切页不调用后端。
    const content = document.createElement('div');
    content.className = 'visual-map-content';
    root.appendChild(content);
    const nav = document.createElement('div');
    nav.className = 'visual-map-pages';
    for (const page of pages) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'visual-map-page-tab';
        btn.dataset.pageId = page.id;
        btn.textContent = `[${page.title || page.id}]`;
        btn.onclick = () => switchVisualMapPage(page.id);
        nav.appendChild(btn);
    }
    if (pages.length > 1) content.appendChild(nav);

    // 面板容器：宽高固定，房间/注释绝对定位
    const panelsEl = document.createElement('div');
    panelsEl.className = 'visual-map-panels';
    content.appendChild(panelsEl);

    // 近处 NPC 头像条：保持用户当前房间（点击不做任何移动）
    const nearbyEl = renderNearbyNpcs(view);
    if (nearbyEl) root.appendChild(nearbyEl);

    // 同一地点在各页中的编号保持一致。
    const nodeNumbers = new Map();
    for (const page of pages) {
        for (const panel of page.panels) {
            for (const room of panel.rooms) {
                if (!nodeNumbers.has(room.node)) nodeNumbers.set(room.node, nodeNumbers.size + 1);
            }
        }
    }
    visualMapState = { layout, view, callbacks, activeId, panelsEl, nodeNumbers, busy: false };
    switchVisualMapPage(activeId);

    // 与 showFullscreenOptions 同款行为：隐藏主界面，显示全屏容器
    document.getElementById('game_screen').style.display = 'none';
    el.style.display = 'block';
    el.scrollTop = 0;
}

/**
 * 切换地图页：只重绘面板区并同步导航高亮，不请求后端
 */
function switchVisualMapPage(pageId) {
    if (!visualMapState || visualMapState.busy) return;
    const { layout, view, callbacks, panelsEl } = visualMapState;
    const page = (layout.pages || []).find((p) => p.id === pageId);
    if (!page) return;

    visualMapState.activeId = pageId;
    // 同步导航高亮
    const nav = document.querySelector('.visual-map-pages');
    if (nav) {
        for (const btn of nav.querySelectorAll('.visual-map-page-tab')) {
            btn.classList.toggle('is-active', btn.dataset.pageId === pageId);
        }
    }

    panelsEl.innerHTML = '';
    const panels = Array.isArray(page.panels) ? page.panels : [];
    for (const panel of panels) {
        panelsEl.appendChild(renderPanel(panel, view, callbacks));
    }
}

/**
 * 渲染单个面板：固定宽高容器 + 标题，内部房间/注释绝对定位
 */
function renderPanel(panel, view, callbacks) {
    const panelEl = document.createElement('div');
    panelEl.className = 'visual-map-panel';
    if (panel.width) panelEl.style.width = `${panel.width}px`;

    if (panel.title) {
        const titleEl = document.createElement('div');
        titleEl.className = 'visual-map-panel-title';
        titleEl.textContent = panel.title;
        panelEl.appendChild(titleEl);
    }

    const board = document.createElement('div');
    board.className = 'visual-map-board';
    if (panel.width) board.style.width = `${panel.width}px`;
    if (panel.height) board.style.height = `${panel.height}px`;

    // 房间：绝对定位，墙段按门洞切分渲染
    for (const room of panel.rooms || []) {
        board.appendChild(renderRoom(room, view, callbacks));
    }
    // 注释：面板绝对坐标；带 exit/node 数据时附可点击按钮
    for (const note of panel.notes || []) {
        board.appendChild(renderNote(note, view, callbacks));
    }

    panelEl.appendChild(board);
    return panelEl;
}

/**
 * 渲染房间：.visual-map-room 绝对定位，内含墙段、目的地按钮与装饰
 */
function renderRoom(room, view, callbacks) {
    const roomEl = document.createElement('div');
    roomEl.className = 'visual-map-room';
    roomEl.style.left = `${room.x}px`;
    roomEl.style.top = `${room.y}px`;
    if (room.w) roomEl.style.width = `${room.w}px`;
    if (room.h) roomEl.style.height = `${room.h}px`;
    if (room.tone) roomEl.classList.add(`tone-${room.tone}`);

    // 墙段：四条边按 openings 切分为多个 segment，门洞处不渲染
    const w = room.w || 0;
    const h = room.h || 0;
    renderWallSegments(roomEl, 'top', 'horizontal', w, (room.openings && room.openings.top) || []);
    renderWallSegments(roomEl, 'bottom', 'horizontal', w, (room.openings && room.openings.bottom) || []);
    renderWallSegments(roomEl, 'left', 'vertical', h, (room.openings && room.openings.left) || []);
    renderWallSegments(roomEl, 'right', 'vertical', h, (room.openings && room.openings.right) || []);

    // 目的地按钮：居中显示，data-node 为节点 id
    const nodeInfo = view.nodes ? view.nodes[room.node] : null;
    if (room.node) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'visual-map-destination';
        btn.dataset.node = room.node;
        // 编号按 view.nodes key 生成，label/title 用节点名或房间自带 label
        const label = room.label || (nodeInfo && nodeInfo.name) || room.node;
        const index = document.createElement('span');
        index.className = 'visual-map-dest-index';
        index.textContent = `[${String(visualMapState.nodeNumbers.get(room.node)).padStart(2, '0')}]`;
        const name = document.createElement('span');
        name.className = 'visual-map-dest-name';
        name.textContent = label;
        btn.append(index, name);
        btn.title = `${nodeInfo.name}（${nodeInfo.time}分钟）${nodeInfo.locked ? ' · 已锁门' : ''}`;

        const isCurrent = room.node === view.current_node;
        const isLocked = !!(nodeInfo && nodeInfo.locked);
        if (isCurrent) btn.classList.add('is-current');
        if (isLocked) {
            btn.classList.add('is-locked');
            name.textContent += '（锁）';
        }

        // current/locked 禁止点击；提交期间锁定防止重复提交，异常时释放
        if (!isCurrent && !isLocked) {
            btn.onclick = () => handleDestinationClick(btn, room.node, callbacks);
        } else {
            btn.disabled = true;
        }
        roomEl.appendChild(btn);
    }

    // 装饰物：房间相对坐标，类名 .decor-{kind}
    for (const decor of room.decor || []) {
        const decorEl = document.createElement('span');
        decorEl.className = `visual-map-decor decor-${decor.kind}`;
        decorEl.style.left = `${decor.x}px`;
        decorEl.style.top = `${decor.y}px`;
        roomEl.appendChild(decorEl);
    }

    return roomEl;
}

/**
 * 渲染一条边的墙段：按 openings（横边为 x、竖边为 y 的相对门洞）切分，
 * 每段一个绝对定位的 .visual-map-wall.horizontal / .vertical，门洞处留空
 */
function renderWallSegments(roomEl, side, orientation, length, openings) {
    // 归一化并排序门洞区间 [from, to]
    const gaps = (openings || [])
        .map(([from, to]) => [Math.max(0, from), Math.min(length, to)])
        .filter((g) => g[1] > g[0])
        .sort((a, b) => a[0] - b[0]);

    // 从 0 开始扫描，跳过门洞区间生成墙段
    let cursor = 0;
    const segments = [];
    for (const [from, to] of gaps) {
        if (from > cursor) segments.push([cursor, from]);
        cursor = Math.max(cursor, to);
    }
    if (cursor < length) segments.push([cursor, length]);

    for (const [from, to] of segments) {
        const wallEl = document.createElement('span');
        wallEl.className = `visual-map-wall ${orientation}`;
        // 相邻房间的共用墙线采用同一基准，避免砖缝在接合处错位。
        const origin = Number.parseInt(orientation === 'horizontal' ? roomEl.style.left : roomEl.style.top, 10);
        const shift = -((origin + from) % 12);
        wallEl.style.backgroundPosition = orientation === 'horizontal' ? `${shift}px 0` : `0 ${shift}px`;
        // 墙根绝对定位：top/bottom 定纵向位置，left/right 定横向位置与长度
        if (side === 'top') {
            wallEl.style.top = '-4px';
            wallEl.style.left = `${from}px`;
            wallEl.style.width = `${to - from}px`;
            wallEl.style.height = '8px';
        } else if (side === 'bottom') {
            wallEl.style.bottom = '-4px';
            wallEl.style.left = `${from}px`;
            wallEl.style.width = `${to - from}px`;
            wallEl.style.height = '8px';
        } else if (side === 'left') {
            wallEl.style.left = '-4px';
            wallEl.style.top = `${from}px`;
            wallEl.style.height = `${to - from}px`;
            wallEl.style.width = '8px';
        } else {
            wallEl.style.right = '-4px';
            wallEl.style.top = `${from}px`;
            wallEl.style.height = `${to - from}px`;
            wallEl.style.width = '8px';
        }
        roomEl.appendChild(wallEl);
    }
}

/**
 * 渲染注释：面板绝对坐标；数据带 exit 时按钮打开 leave 区域选择，
 * 带 node 时按钮直接移动，都没有则仅显示文本
 */
function renderNote(note, view, callbacks) {
    const noteEl = document.createElement('div');
    noteEl.className = 'visual-map-note';
    noteEl.style.left = `${note.x}px`;
    noteEl.style.top = `${note.y}px`;

    if (note.exit) {
        // 出口注释：打开 leave 区域选择，取消时返回原页
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'visual-map-note-action';
        btn.textContent = note.text || '[离开]';
        btn.onclick = () => openLeaveSelector(callbacks);
        noteEl.appendChild(btn);
    } else if (note.node) {
        // 节点注释：直接移动，current/locked 禁止点击
        const nodeInfo = view.nodes ? view.nodes[note.node] : null;
        const isCurrent = note.node === view.current_node;
        const isLocked = !!(nodeInfo && nodeInfo.locked);
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'visual-map-note-action';
        btn.dataset.node = note.node;
        btn.textContent = note.text || (nodeInfo && nodeInfo.name) || note.node;
        btn.title = `${nodeInfo.name}（${nodeInfo.time}分钟）${nodeInfo.locked ? ' · 已锁门' : ''}`;
        if (isCurrent) btn.classList.add('is-current');
        if (isLocked) btn.classList.add('is-locked');
        if (!isCurrent && !isLocked) {
            btn.onclick = () => handleDestinationClick(btn, note.node, callbacks);
        } else {
            btn.disabled = true;
        }
        noteEl.appendChild(btn);
    } else {
        noteEl.textContent = note.text || '';
    }

    return noteEl;
}

/**
 * 目的地按钮统一点击处理：提交期间禁用防重复，异常时释放按钮恢复可点
 */
async function handleDestinationClick(btn, node, callbacks) {
    const state = visualMapState;
    if (!state || state.busy) return;
    state.busy = true;
    btn.disabled = true;
    try {
        const result = await doCmd('move', node);
        showMoveResult(result, callbacks);
    } catch (err) {
        // 释放异常：恢复按钮可点击，避免卡死在禁用态
        btn.disabled = false;
        state.busy = false;
        throw err;
    }
}

/**
 * 打开 leave 区域选择列表（覆盖当前地图画面），取消时重新拉取视图回到原页
 */
async function openLeaveSelector(callbacks) {
    const state = visualMapState;
    if (!state || state.busy) return;
    state.busy = true;
    const pageId = state.activeId;
    let options;
    try {
        options = await callbacks.getCmdOptions('leave');
    } catch (err) {
        state.busy = false;
        throw err;
    }
    callbacks.showFullscreenOptions(options, async (opt) => {
        // 取消：重新拉取视图渲染地图（选择列表已覆盖地图画面）
        if (opt.key === 'return') {
            await openMap(callbacks, pageId);
            return;
        }
        const result = await doCmd('leave', opt.key);
        showMoveResult(result, callbacks);
    }, '离开到哪里？');
}

/**
 * 近处 NPC 头像条：展示 nearby_npcs，仅做展示不做移动（保持用户当前房间）
 */
function renderNearbyNpcs(view) {
    const npcs = Array.isArray(view.nearby_npcs) ? view.nearby_npcs : [];
    if (npcs.length === 0) return null;

    const bar = document.createElement('div');
    bar.className = 'visual-map-nearby';
    const heading = document.createElement('div');
    heading.className = 'visual-map-nearby-label';
    heading.textContent = '当前房间的舰娘';
    bar.appendChild(heading);
    for (const npc of npcs) {
        const item = document.createElement('span');
        item.className = 'visual-map-nearby-item';
        // 头像：有 avatar 数据时显示图片，否则用名字首字占位
        if (npc.avatar) {
            const img = document.createElement('img');
            img.className = 'visual-map-nearby-avatar';
            img.src = npc.avatar;
            img.alt = npc.name || '';
            item.appendChild(img);
        } else {
            const fallback = document.createElement('span');
            fallback.className = 'visual-map-nearby-avatar';
            fallback.textContent = (npc.name || '?').slice(0, 1);
            item.appendChild(fallback);
        }
        const nameEl = document.createElement('span');
        nameEl.className = 'visual-map-nearby-name';
        nameEl.textContent = npc.name || '';
        item.appendChild(nameEl);
        bar.appendChild(item);
    }
    return bar;
}
