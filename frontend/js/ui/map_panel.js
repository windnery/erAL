import { getMapView, doCmd } from '../api.js';
import { getMapLayout, MAP_GRID_SIZE, getWallTiles } from './map_layouts.js';

/**
 * 移动指令的双模式入口（由 commands.js 的 move 指令触发）
 * - 有字符画的区域：在全屏面板（fullscreen_options 容器）中渲染 eratw 风格 ASCII 地图，
 *   点击 [记号] 移动 / [离开] 切换区域，底部 [返回] 关闭
 * - 既无布局也无字符画的区域：回退到旧版文字列表（当前各区均已有地图，仅作新增区域未配置布局时的兜底）
 */

export async function openMap(callbacks, pageId = null) {
    const view = await getMapView(null);
    const layout = getMapLayout(view);
    if (layout) {
        renderVisualMap(layout, view, callbacks, pageId);
        return;
    }
    if (!view || !Array.isArray(view.lines) || view.lines.length === 0) {
        // 回退：既无布局也无字符画的区域沿用旧列表（当前仅作兜底）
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

    const pre = createArt(view, callbacks);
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

function createArt(view, callbacks) {
    const pre = document.createElement('div');
    pre.className = 'map-art';
    for (const line of view.lines) {
        pre.appendChild(renderLine(line, view, callbacks));
    }
    return pre;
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

    span.className = 'map-token';
    if (!callbacks) return span;
    if (meta.exit) {
        span.onclick = () => openLeaveSelector(callbacks, true);
        return span;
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

/* ==================== 可视化地图（layout 优先分支） ==================== */

// 面板渲染状态：切页只重绘面板区，近处 NPC 保持不变
let visualMapState = null;

/**
 * 渲染可视化地图页面（.visual-map）
 * layout 契约：{defaultPage, pages:[{id,title,panels:[{title,width,height,rooms,notes,
 *          terrain?,paths?,decor?}}]}
 * terrain 为地形色块层，paths 为示意小径，decor 为面板级景物；房间带 open 时为露天地点，
 * 带 ground 时为地面取自地形层的建筑（如泳池），带 floor 时在室内铺一层同名的地形纹理。
 */
function renderVisualMap(layout, view, callbacks, pageId) {
    const el = document.getElementById('fullscreen_options');
    el.innerHTML = '';

    // 根容器
    const root = document.createElement('div');
    root.className = 'visual-map';
    el.appendChild(root);
    visualMapState = createMapContent(layout, view, callbacks, pageId);
    root.appendChild(visualMapState.content);

    // 底部 [返回]：始终显示（无同室舰娘时也可退出），关闭全屏地图并刷新主界面
    const footer = document.createElement('div');
    footer.className = 'visual-map-footer';
    const backBtn = document.createElement('button');
    backBtn.type = 'button';
    backBtn.className = 'visual-map-action';
    backBtn.textContent = '[返回]';
    backBtn.onclick = () => {
        if (visualMapState?.busy) return;
        closeMap();
        if (callbacks.refresh) callbacks.refresh();
    };
    footer.appendChild(backBtn);
    root.appendChild(footer);

    // 近处 NPC 头像条：保持用户当前房间（点击不做任何移动）
    const nearbyEl = renderNearbyNpcs(view);
    if (nearbyEl) root.appendChild(nearbyEl);

    // 与 showFullscreenOptions 同款行为：隐藏主界面，显示全屏容器
    document.getElementById('game_screen').style.display = 'none';
    el.style.display = 'block';
    el.scrollTop = 0;
}

// 区域移动和只读预览使用同一套布局、页签与编号，各自保留浏览状态。
function createMapContent(layout, view, callbacks, pageId) {
    // 当前页面 id：优先 defaultPage，找不到则退回第一页
    const pages = Array.isArray(layout.pages) ? layout.pages : [];
    if (pages.length === 0) return;
    let activeId = pageId || layout.defaultPage;
    if (!pages.some((p) => p.id === activeId)) {
        activeId = pages[0].id;
    }
    // 地图内容区：左侧页签 + 面板画板
    const content = document.createElement('div');
    content.className = 'visual-map-content';
    const state = { layout, view, callbacks, activeId, content, busy: false };
    const nav = document.createElement('div');
    nav.className = 'visual-map-pages';
    for (const page of pages) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'visual-map-page-tab';
        btn.dataset.pageId = page.id;
        btn.textContent = `[${page.title || page.id}]`;
        btn.onclick = () => switchVisualMapPage(state, page.id);
        nav.appendChild(btn);
    }
    if (pages.length > 1) content.appendChild(nav);

    // 面板容器：宽高固定，房间/注释绝对定位
    const panelsEl = document.createElement('div');
    panelsEl.className = 'visual-map-panels';
    content.appendChild(panelsEl);

    // 同一地点在各页中的编号保持一致。
    const nodeNumbers = new Map();
    for (const page of pages) {
        for (const panel of page.panels) {
            for (const room of panel.rooms) {
                if (!nodeNumbers.has(room.node)) nodeNumbers.set(room.node, nodeNumbers.size + 1);
            }
        }
    }
    Object.assign(state, { nav, panelsEl, nodeNumbers });
    switchVisualMapPage(state, activeId);
    return state;
}

function switchVisualMapPage(state, pageId) {
    if (state.busy) return;
    const { layout, view, callbacks, panelsEl, nav, nodeNumbers } = state;
    const page = layout.pages.find((p) => p.id === pageId);
    if (!page) return;

    state.activeId = pageId;
    if (nav) {
        for (const btn of nav.querySelectorAll('.visual-map-page-tab')) {
            btn.classList.toggle('is-active', btn.dataset.pageId === pageId);
        }
    }

    panelsEl.innerHTML = '';
    const panels = Array.isArray(page.panels) ? page.panels : [];
    for (const panel of panels) {
        panelsEl.appendChild(renderPanel(panel, view, callbacks, nodeNumbers));
    }
    state.onPageChange?.();
}

/**
 * 渲染单个面板：固定宽高容器 + 标题，内部房间/注释绝对定位
 */
function renderPanel(panel, view, callbacks, nodeNumbers) {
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
    // 面板主题：layout 提供 panel.theme（office/library/shop_street）时挂 theme-* 类，作用域限定画板
    if (panel.theme) board.classList.add(`theme-${panel.theme}`);
    if (panel.width) board.style.width = `${panel.width}px`;
    if (panel.height) board.style.height = `${panel.height}px`;

    // 地形层：露天地面（草地、水面、铺装等），先于地点绘制；后画的色块覆盖先画的。
    for (const patch of panel.terrain || []) {
        board.appendChild(renderTerrain(patch));
    }

    // 小径：仅示意通行路线的虚线，不拦截鼠标事件。
    for (const route of panel.paths || []) {
        board.appendChild(renderTrail(route));
    }

    // 房间地面：room.x/y/w/h 为网格单位，乘 MAP_GRID_SIZE 转像素；露天地点不绘制地面。
    for (const room of panel.rooms || []) {
        board.appendChild(renderRoom(room, view, callbacks, nodeNumbers));
    }

    // 面板级景物：不属于任何地点的树木、波浪、船只等，位于墙体层之下。
    for (const item of panel.decor || []) {
        board.appendChild(renderSceneDecor(item));
    }

    // 统一墙体层：覆盖整个画板，逐格渲染墙砖（不拦截鼠标事件）
    const wallLayer = document.createElement('div');
    wallLayer.className = 'visual-map-wall-layer';
    for (const tile of getWallTiles(panel.rooms || [])) {
        const wallEl = document.createElement('span');
        wallEl.className = 'visual-map-wall';
        // x/y 为墙格中心（格网单位），换算像素后以格心锚定
        wallEl.style.left = `${tile.x * MAP_GRID_SIZE}px`;
        wallEl.style.top = `${tile.y * MAP_GRID_SIZE}px`;
        if (tile.tone === 'outdoor') wallEl.classList.add('tone-outdoor');
        wallLayer.appendChild(wallEl);
    }
    board.appendChild(wallLayer);

    // 注释：面板绝对坐标；带 exit/node 数据时附可点击按钮
    for (const note of panel.notes || []) {
        board.appendChild(renderNote(note, view, callbacks));
    }

    panelEl.appendChild(board);
    return panelEl;
}

/**
 * 渲染房间：.visual-map-room 绝对定位，内含目的地按钮与装饰
 */
function renderRoom(room, view, callbacks, nodeNumbers) {
    const roomEl = document.createElement('div');
    roomEl.className = 'visual-map-room';
    // 房间左上角与宽高为网格单位，乘 MAP_GRID_SIZE 转像素
    roomEl.style.left = `${room.x * MAP_GRID_SIZE}px`;
    roomEl.style.top = `${room.y * MAP_GRID_SIZE}px`;
    if (room.w) roomEl.style.width = `${room.w * MAP_GRID_SIZE}px`;
    if (room.h) roomEl.style.height = `${room.h * MAP_GRID_SIZE}px`;
    if (room.tone) roomEl.classList.add(`tone-${room.tone}`);
    // 露天地点：仅有地点标记与装饰，地面由地形层提供。
    if (room.open) roomEl.classList.add('is-open');
    // 地面取自地形层的建筑（如泳池）：不绘制室内地面，墙体照常绘制。
    if (room.ground) roomEl.classList.add('is-ground');
    // 室内地面质感：floor 指定地形样式名，在房间内铺一层只保留纹理的地面，底色仍取主题的室内地面色。
    if (room.floor) {
        const floorEl = document.createElement('div');
        floorEl.className = `visual-map-terrain visual-map-room-floor terrain-${room.floor}`;
        roomEl.appendChild(floorEl);
    }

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
        index.textContent = `[${String(nodeNumbers.get(room.node)).padStart(2, '0')}]`;
        const name = document.createElement('span');
        name.className = 'visual-map-dest-name';
        name.textContent = label;
        btn.append(index, name);
        // 标签默认居中；露天地点可用 labelAt([x, y])（相对房间左上角的像素）把标记放到岸上等位置。
        if (Array.isArray(room.labelAt)) {
            btn.style.left = `${room.labelAt[0]}px`;
            btn.style.top = `${room.labelAt[1]}px`;
        }
        btn.title = `${nodeInfo.name}（${nodeInfo.time}分钟）${nodeInfo.locked ? ' · 已锁门' : ''}`;

        const isCurrent = room.node === view.current_node;
        const isLocked = !!(nodeInfo && nodeInfo.locked);
        if (isCurrent) btn.classList.add('is-current');
        if (isLocked) {
            btn.classList.add('is-locked');
            name.textContent += '（锁）';
        }

        // current/locked 禁止点击；提交期间锁定防止重复提交，异常时释放
        if (callbacks && !isCurrent && !isLocked) {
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
 * 渲染地形色块：格网坐标换算像素；radius 为可选 CSS 圆角，用于湖面等柔和轮廓
 */
function renderTerrain(patch) {
    const el = document.createElement('div');
    el.className = `visual-map-terrain terrain-${patch.kind}`;
    el.style.left = `${patch.x * MAP_GRID_SIZE}px`;
    el.style.top = `${patch.y * MAP_GRID_SIZE}px`;
    el.style.width = `${patch.w * MAP_GRID_SIZE}px`;
    el.style.height = `${patch.h * MAP_GRID_SIZE}px`;
    if (patch.radius) {
        el.style.borderRadius = typeof patch.radius === 'number' ? `${patch.radius}px` : patch.radius;
    }
    return el;
}

/**
 * 渲染小径：折线的每一段为一条按角度旋转的虚线
 */
function renderTrail(route) {
    const el = document.createElement('div');
    el.className = 'visual-map-trail';
    const points = route.points || [];
    for (let i = 1; i < points.length; i++) {
        const [x0, y0] = points[i - 1];
        const [x1, y1] = points[i];
        const dx = (x1 - x0) * MAP_GRID_SIZE;
        const dy = (y1 - y0) * MAP_GRID_SIZE;
        const seg = document.createElement('span');
        seg.className = 'visual-map-trail-seg';
        seg.style.left = `${x0 * MAP_GRID_SIZE}px`;
        seg.style.top = `${y0 * MAP_GRID_SIZE}px`;
        seg.style.width = `${Math.hypot(dx, dy)}px`;
        seg.style.transform = `rotate(${Math.atan2(dy, dx)}rad)`;
        el.appendChild(seg);
    }
    return el;
}

/**
 * 渲染面板级景物：画板像素坐标，与房间装饰共用 .decor-{kind} 样式
 */
function renderSceneDecor(item) {
    const el = document.createElement('span');
    el.className = `visual-map-decor decor-${item.kind}`;
    el.style.left = `${item.x}px`;
    el.style.top = `${item.y}px`;
    return el;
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
        if (callbacks) btn.onclick = () => openLeaveSelector(callbacks, true);
        else btn.disabled = true;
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
        if (callbacks && !isCurrent && !isLocked) {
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

// 只等比缩放完成绘制的画板，不重算各格坐标。窄屏保留可读字号，超出部分可滚动。
function fitPreview(state) {
    const sheet = state.panelsEl;
    const viewport = document.createElement('div');
    const size = document.createElement('div');
    viewport.className = 'leave-viewport';
    size.className = 'leave-map-size';
    state.content.appendChild(viewport);
    viewport.appendChild(size);
    size.appendChild(sheet);
    function resize() {
        const width = sheet.offsetWidth;
        const height = sheet.offsetHeight;
        if (!width || !height) return;
        const scale = Math.max(0.68, Math.min(1, viewport.clientWidth / width, viewport.clientHeight / height));
        size.style.width = Math.floor(width * scale) + 'px';
        size.style.height = Math.floor(height * scale) + 'px';
        sheet.style.transform = 'scale(' + scale + ')';
    }
    state.onPageChange = () => {
        viewport.scrollTop = viewport.scrollLeft = 0;
        resize();
    };
    resize();
    window.addEventListener('resize', resize);
    return () => window.removeEventListener('resize', resize);
}

// 两种地图出口与主界面共用同一个选择器。保留原地图的页签和滚动位置。
export async function openLeaveSelector(callbacks, fromMap = false) {
    const el = document.getElementById('fullscreen_options');
    if (el.querySelector('.leave-browser') || visualMapState?.busy) return;
    const original = fromMap ? Array.from(el.childNodes) : [];
    const scrollTop = el.scrollTop;
    const root = document.createElement('div');
    root.className = 'leave-browser visual-map';
    const list = document.createElement('div');
    list.className = 'leave-regions';
    list.setAttribute('aria-label', '目的地区域');
    const preview = document.createElement('div');
    preview.className = 'leave-preview';
    const footer = document.createElement('div');
    footer.className = 'leave-actions';
    const go = document.createElement('button');
    const back = document.createElement('button');
    go.className = back.className = 'visual-map-action';
    go.type = back.type = 'button';
    go.textContent = '前往';
    back.textContent = '返回';
    go.disabled = true;
    const trip = document.createElement('span');
    trip.setAttribute('aria-live', 'polite');
    const overview = document.createElement('button');
    overview.type = 'button';
    overview.className = 'visual-map-action';
    overview.textContent = '港区总览';
    footer.append(go, back, trip, overview);
    root.append(list, preview, footer);
    el.replaceChildren(root);
    el.scrollTop = 0;
    document.getElementById('game_screen').style.display = 'none';
    el.style.display = 'block';

    let selected = null;
    let releasePreview = null;
    let revision = 0;
    let busy = false;
    back.onclick = () => {
        if (busy) return;
        releasePreview?.();
        if (fromMap) {
            el.replaceChildren(...original);
            el.scrollTop = scrollTop;
        } else {
            closeMap();
            callbacks.refresh();
        }
    };
    go.onclick = async () => {
        if (busy || !selected || go.disabled) return;
        busy = go.disabled = back.disabled = true;
        try {
            const result = await callbacks.doCmd('leave', selected.key);
            releasePreview?.();
            showMoveResult(result, callbacks);
        } catch {
            trip.textContent = '移动失败，请重试';
            busy = go.disabled = back.disabled = false;
        }
    };

    async function selectRegion(option, button) {
        if (busy) return;
        const request = ++revision;
        selected = option;
        for (const item of list.children) {
            item.setAttribute('aria-pressed', String(item === button));
        }
        go.disabled = true;
        trip.textContent = option.name;
        releasePreview?.();
        releasePreview = null;
        preview.textContent = '正在读取地图…';
        try {
            const view = await getMapView(option.key);
            if (!root.isConnected || request !== revision) return;
            const layout = getMapLayout(view);
            if (layout?.pages.length) {
                const state = createMapContent(layout, view, null);
                preview.replaceChildren(state.content);
                releasePreview = fitPreview(state);
            } else if (view?.lines?.length) {
                preview.replaceChildren(createArt(view, null));
            } else {
                preview.textContent = '该区域暂无地图';
            }
            preview.scrollTop = preview.scrollLeft = 0;
            const minutes = view?.nodes?.[view.entry_node]?.time ?? option.time;
            trip.textContent = option.name + ' · ' + minutes + '分钟';
            go.disabled = false;
        } catch {
            if (root.isConnected && request === revision) {
                preview.textContent = '读取失败，点击地名重试';
            }
        }
    }

    try {
        const options = await callbacks.getCmdOptions('leave');
        if (!root.isConnected) return;
        const buttons = new Map();
        for (const option of options) {
            if (option.key === 'return') continue;
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'leave-region';
            button.textContent = '[' + option.name + ']';
            button.dataset.region = option.key;
            button.onclick = () => selectRegion(option, button);
            list.appendChild(button);
            buttons.set(option.key, button);
        }
        overview.onclick = () => {
            if (busy) return;
            ++revision;
            releasePreview?.();
            releasePreview = selected = null;
            go.disabled = true;
            for (const item of list.children) item.setAttribute('aria-pressed', 'false');
            trip.textContent = '选择区域预览，确认后出发';
            preview.replaceChildren(portOverview(options, buttons));
            preview.scrollTop = preview.scrollLeft = 0;
        };
        if (list.firstElementChild) list.firstElementChild.click();
        else preview.textContent = '暂无可前往的区域';
    } catch {
        preview.textContent = '读取区域失败，请返回后重试';
    }
}

// 总览按用途展示相对方位。分钟数来自真实路线，只有选中地名后点击「前往」才能移动。
function portOverview(options, buttons) {
    const map = document.createElement('section');
    map.className = 'port-overview';
    const places = new Map(options.filter(o => o.key !== 'return').map(o => [o.key, o]));
    const origin = options[0]?.origin;
    if (origin) places.set(origin, { name: options[0].origin_name });
    const zones = [
        ['北区 · 宿舍', ['eagle_union_dorm', 'royal_dorm', 'ironblood_dorm',
            'sakura_dorm', 'dragon_empiry_dorm', 'northern_parliament_dorm']],
        ['西区 · 日常', ['home', 'office', 'canteen', 'library']],
        ['东区 · 生活', ['shop_street', 'entertainment_center', 'public_bath', 'medical_center']],
        ['南区 · 沿岸', ['sports_area', 'park', 'seaside', 'harbor']],
    ];
    const assigned = new Set(zones.flatMap(([, keys]) => keys));
    zones.push(['其他区域', [...places.keys()].filter(key => !assigned.has(key))]);
    for (const [title, keys] of zones) {
        if (!keys.some(key => places.has(key))) continue;
        const zone = document.createElement('div');
        const label = document.createElement('h3');
        label.textContent = title;
        zone.appendChild(label);
        for (const key of keys) {
            const option = places.get(key);
            if (!option) continue;
            const place = document.createElement('button');
            place.type = 'button';
            place.dataset.region = key;
            place.className = 'port-place';
            place.disabled = key === origin;
            place.textContent = option.name + (place.disabled ? ' · 当前位置' : ' · ' + option.time + '分');
            place.onclick = () => buttons.get(key)?.click();
            zone.appendChild(place);
        }
        map.appendChild(zone);
    }
    return map;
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
