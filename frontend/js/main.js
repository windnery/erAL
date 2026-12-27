import { getState, getCmdOptions, doCmd, getSaveList, doLoad, toggleActor, toggleTarget, toggleLeader, setSoleActor, setSoleTarget, swapTrainSides, resetPlayerCommand, cancelContinuousCmd, chooseOption, reportFrontendError } from './api.js';
import { renderStatusBar } from './ui/status_bar.js';
import { keepEventHistory } from './ui/system_settings.js';
import { imagesEnabled } from './ui/game_media.js';
import { renderCommands, updateCommandLine } from './ui/commands.js';
import { renderPortrait, renderCharaPanel, renderActivitiesStatus } from './ui/chara_panel.js';
import { renderTrainAvatars, renderTrainMembers, renderContinuousStatus } from './ui/train_panel.js';
import { showCharacterInfo, hideCharacterInfo } from './ui/chara_info.js';
import { openSkinShop } from './ui/skin_shop.js';
import { openDailyShop } from './ui/daily_shop.js';
import { openInventory } from './ui/inventory.js';
import { showPlayerInfo } from './ui/player_info.js';
import { openJuus, updatePhone } from './ui/juus_phone.js';
import { openMap } from './ui/map_panel.js';
import { facilityActions, openSea } from './ui/map_facilities.js';
import { beginEventHistory, normalizePresentation, createPresentationBlock, appendPresentationText } from './ui/presentation.js';
import { showNewGameSetup } from './ui/new_game_setup.js';

// 当前选中的舰娘 id（前端 UI 态，不进后端）
let selectedNpcId = null;

// 将未处理的前端异常送回后端，和 Python 崩溃使用同一份报告文件。
window.addEventListener('error', (event) => {
    void reportFrontendError({
        message: event.error?.message || event.message || 'Unknown frontend error',
        source: event.filename || '',
        line: event.lineno,
        column: event.colno,
        stack: event.error?.stack || '',
    });
});

window.addEventListener('unhandledrejection', (event) => {
    const reason = event.reason;
    void reportFrontendError({
        message: reason?.message || String(reason || 'Unhandled promise rejection'),
        source: 'unhandledrejection',
        stack: reason?.stack || '',
    });
});

// 全屏文字区展示状态：按分区块追加展示
let textBlocks = [];
let currentBlock = 0;

// 在全屏文字区追加渲染第 idx 个块的消息
function appendBlock(el, idx) {
    const block = textBlocks[idx];
    if (!block) return;

    el.querySelector('.fullscreen_text_hint')?.remove();
    el.appendChild(createPresentationBlock(block));

    // 本次所有消息都显示完毕后立即在最下方打印分界线
    if (idx === textBlocks.length - 1) {
        const divider = document.createElement('div');
        divider.className = 'fullscreen-divider';
        el.appendChild(divider);
    }

    const hint = document.createElement('div');
    hint.className = 'fullscreen_text_hint';
    // 末段之后可能还有事件选项，分界线仍表示当前正文已读完。
    hint.textContent = '点击或按 Enter 继续';
    el.appendChild(hint);
    el.scrollTop = el.scrollHeight;
}

// 只在正文与紧接着的事件选择之间传递前文，普通刷新不会带入历史。
function showFullscreenText(result, history = null) {
    const blocks = normalizePresentation(result);
    if (blocks.length === 0) return false;
    textBlocks = blocks;
    currentBlock = 0;
    const el = document.getElementById('fullscreen_text');
    const main_menu = document.getElementById('game_screen');
    document.getElementById('menu_screen').style.display = 'none';
    el.replaceChildren(...(history?.nodes ?? []));
    el.dataset.eventId = history?.eventId ?? '';
    appendBlock(el, 0);

    main_menu.style.display = 'none';
    el.style.display = 'block';
    // 短段落尽量保留上文，长段落从新增内容的开头读起。
    const first = el.children[history?.nodes.length ?? 0];
    el.scrollTop = history ? Math.max(0, first.offsetTop - 30) : 0;
    return true;
}

// 全屏选择幕：纯文字选项，悬停变黄，点空白无效（区别于叙事翻页幕）
function showFullscreenOptions(options, onPick, promptText = null, history = null) {
    const el = document.getElementById('fullscreen_options');
    const main_menu = document.getElementById('game_screen');
    document.getElementById('menu_screen').style.display = 'none';
    el.replaceChildren(...(history?.nodes ?? []));

    if (promptText) {
        const prompt = document.createElement('div');
        prompt.className = 'option-prompt';
        appendPresentationText(prompt, promptText);
        el.appendChild(prompt);
    }

    const list = document.createElement('div');
    list.className = 'option-list';
    for (let option of options) {
        const span = document.createElement('button');
        span.type = 'button';
        span.className = 'option-item';
        if (option.disabled === true) {
            // 禁用选项：置灰且不可点击
            span.classList.add('option-disabled');
            span.disabled = true;
            span.setAttribute('aria-disabled', 'true');
        } else {
            span.onclick = async function () {
                if (list.inert) return;
                if (history) {
                    // 等待分支结果期间保留原画面，禁止重复提交。
                    list.inert = true;
                    try {
                        await onPick(option);
                    } finally {
                        list.inert = false;
                    }
                    if (list.parentNode !== el) return;
                }
                el.style.display = 'none';
                el.innerHTML = '';
                if (!history) onPick(option);
            };
        }
        span.textContent = option.name + (option.time ? ` (${option.time}分钟)` : '');
        if (option.detail) {
            // 每人一组消耗，窄屏时整组换行，不拆开属性名和数值。
            span.classList.add('option-with-detail');
            const detail = document.createElement('span');
            detail.className = 'option-detail';
            for (const line of option.detail) {
                const group = document.createElement('span');
                appendPresentationText(group, line);
                detail.appendChild(group);
            }
            span.appendChild(detail);
        }
        list.appendChild(span);
    }
    el.appendChild(list);

    main_menu.style.display = 'none';
    el.style.display = 'block';
    el.focus({ preventScroll: true });
    el.scrollTop = history?.nodes.length ? Math.max(0, el.children[history.nodes.length].offsetTop - 30) : 0;
}

function showEventChoice(pendingChoice, previous) {
    const history = beginEventHistory(keepEventHistory(), pendingChoice.event_id, previous);
    const options = pendingChoice.options.map(opt => ({
        key: opt.key,
        name: opt.text.startsWith('- ') ? opt.text : `- ${opt.text}`,
        desc: opt.desc
    }));

    showFullscreenOptions(options, async (selectedOpt) => {
        const result = await chooseOption(selectedOpt.key);
        if (history) {
            const lines = [pendingChoice.title, '已选回答　' + selectedOpt.name.slice(2)].filter(Boolean);
            history.nodes.push(createPresentationBlock({ kind: 'choice', lines }));
        }
        if (!showFullscreenText(result, history)) {
            await refresh(history);
        }
    }, pendingChoice.title || null, history);
}

async function selectNpc(npcId) {
    if (npcId === selectedNpcId) {
        const npc = currentNearby.find(n => n.id === npcId);
        if (npc) showFullscreenPortrait(npc);
        return;
    }
    selectedNpcId = npcId;
    // 仅重渲头像高亮、面板与指令区（不从后端重新拉取）
    refreshAvatarsPanel();
    renderCharaPanel(currentNearby, selectedNpcId, currentPalamDefs, currentPalamLvMap, currentCflagDefs);
    // 重新请求后端，只获取当前选中 NPC 可执行的指令。
    await refresh();
}

// 头像行渲染：按当前模式选择数据源（日常=附近舰娘 / 训练=参与者）
function refreshAvatarsPanel() {
    if (currentTrainMode) {
        renderTrainAvatars(currentTrainParticipants, selectedNpcId, selectNpc);
    } else {
        renderPortrait(currentNearby, selectedNpcId, selectNpc);
    }
}

function showCharaInfo(npcId) {
    const npc = currentNearby.find(n => n.id === npcId);
    if (npc) showCharacterInfo(npc, refreshCharacterInfo, currentAblDefs, currentExpDefs);
}

// 玩家信息面板（纯前端指令 show_player_info 的渲染入口）
function showPlayerInfoPanel() {
    showPlayerInfo(currentPlayer, currentAblDefs, currentExpDefs);
}

// 外观更换后重绘角色页。舰装页自行更新，保留已选中的装备槽位。
async function refreshCharacterInfo(npcId, keepTab = false) {
    const state = await getState(selectedNpcId);
    renderStatusBar(state.location, state.time, state.player, state.cflag_defs);
    currentPlayer = state.player || {};
    currentNearby = state.nearby_npcs || [];
    currentActCom = state.act_com || [];
    currentPalamDefs = state.palam_defs || {};
    currentPalamLvMap = state.palam_lv_map || {};
    currentCflagDefs = state.cflag_defs || {};
    currentAblDefs = state.abl_defs || {};
    currentExpDefs = state.exp_defs || {};
    currentTrainMode = state.train_mode || false;
    currentTrainParticipants = state.train_participants || [];
    // 同步刷新游戏界面（头像选择栏/详情面板），换装后的图片立即生效
    refreshAvatarsPanel();
    renderActivitiesStatus(currentNearby);
    renderCharaPanel(currentNearby, selectedNpcId, currentPalamDefs, currentPalamLvMap, currentCflagDefs);
    const npc = currentNearby.find(n => n.id === npcId);
    if (npc) {
        if (!keepTab) showCharacterInfo(npc, refreshCharacterInfo, currentAblDefs, currentExpDefs);
    } else {
        // 舰娘已不在附近：关面板回游戏
        hideCharacterInfo();
    }
}

function showFullscreenPortrait(npc) {
    if (!imagesEnabled()) return;
    const el = document.getElementById('fullscreen_portrait');
    // 优先用后端下发的当前穿戴皮肤立绘；无则按约定拼接默认皮肤
    const portraitPath = npc.portrait || `assets/portraits/${npc.name}/${npc.id}_default.webp`;
    el.innerHTML = `<img src="${portraitPath}" alt="${npc.name}">`;
    document.getElementById('game_screen').style.display = 'none';
    el.style.display = 'flex';
}

function hideFullscreenPortrait() {
    document.getElementById('fullscreen_portrait').style.display = 'none';
    document.getElementById('fullscreen_portrait').innerHTML = '';
    const charinfo = document.getElementById('fullscreen_charinfo');
    if (charinfo.style.display !== 'block') {
        document.getElementById('game_screen').style.display = 'block';
        document.querySelector('#charaPortrait .npc-avatar.selected')?.focus({ preventScroll: true });
    }
}

// 最近一次拉取到的附近舰娘，供 selectNpc 复用
let currentNearby = [];
// 最近一次拉取到的玩家状态，供 showPlayerInfo 复用
let currentPlayer = {};
// 最近一次拉取到的 Act_COM 原始列表（含 needs_target 指令），供 selectNpc 复用
let currentActCom = [];
// palam 名称映射
let currentPalamDefs = {};
// palam 等级阈值映射
let currentPalamLvMap = {};
// cflag 名称映射
let currentCflagDefs = {};
// abl 名称映射
let currentAblDefs = {};
// exp 名称映射
let currentExpDefs = {};
// 调教模式状态与参与者（训练态渲染数据源）
let currentTrainMode = false;
let currentTrainParticipants = [];

let refreshRevision = 0;
async function refresh(history = null) {
    const revision = ++refreshRevision;
    const state = await getState(selectedNpcId);
    if (revision !== refreshRevision) return;
    currentPlayer = state.player || {};
    currentNearby = state.nearby_npcs || [];
    currentActCom = state.act_com || [];
    currentPalamDefs = state.palam_defs || {};
    currentPalamLvMap = state.palam_lv_map || {};
    currentCflagDefs = state.cflag_defs || {};
    currentAblDefs = state.abl_defs || {};
    currentExpDefs = state.exp_defs || {};
    currentTrainMode = state.train_mode || false;
    currentTrainParticipants = state.train_participants || [];
    // 若选中舰娘已不再可用（训练态看参与者、日常看附近），重置选中
    const validIds = currentTrainMode
        ? currentTrainParticipants.map(p => p.id)
        : currentNearby.map(n => n.id);
    if (selectedNpcId && !validIds.includes(selectedNpcId)) {
        selectedNpcId = null;
    }
    const callbacks = { doCmd, getCmdOptions, refresh, showFullscreenText, showFullscreenOptions, getSelectedNpc: () => selectedNpcId, getSelectedTarget: () => { const npc = currentNearby.find(n => n.id === selectedNpcId); return npc ? { id: npc.id, name: npc.name } : null; }, showCharaInfo, showPlayerInfo: showPlayerInfoPanel, openSkinShop, openDailyShop, openInventory, openJuus, openMap, toggleActor, toggleTarget, toggleLeader, setSoleActor, setSoleTarget, swapTrainSides, resetPlayerCommand, cancelContinuousCmd };
    callbacks.clearSelection = () => selectNpc(null);
    callbacks.updateCommandLine = () => updateCommandLine(document.getElementById('game_screen'));
    renderStatusBar(state.location, state.time, state.player, state.cflag_defs);
    updatePhone(state, callbacks);

    // 出海期间约会等事件可能到期。先续完已付费海战，返港后再交给玩家选择。
    if (state.pending_choice && !state.sea_underway) {
        showEventChoice(state.pending_choice, history);
        return;
    }

    const menu_screen = document.getElementById('menu_screen');
    const main_menu = document.getElementById('game_screen');
    if (state.menu_active) {
        // 缓冲菜单：状态区 + 菜单指令区
        menu_screen.style.display = 'block';
        main_menu.style.display = 'none';
        renderActivitiesStatus([]);
        renderCommands(state.menu_com || [], 'menu', callbacks);
        updateCommandLine(menu_screen);
    } else {
        // 正常游戏界面
        menu_screen.style.display = 'none';
        main_menu.style.display = 'block';
        // 训练态布局：头像行 + 调教指令区 + 目标区；日常布局：头像行 + 交互/系统指令区
        document.getElementById('Act_COM').style.display = currentTrainMode ? 'none' : '';
        document.getElementById('Ex_COM').style.display = currentTrainMode ? 'none' : '';
        document.getElementById('TRAIN_COM').style.display = currentTrainMode ? '' : 'none';
        document.getElementById('train_members').style.display = currentTrainMode ? '' : 'none';
        if (currentTrainMode) {
            document.getElementById('command_line').hidden = true;
            renderTrainAvatars(currentTrainParticipants, selectedNpcId, selectNpc);
            renderCommands(state.train_com || [], 'train', callbacks, state.train_action_prompt || '');
            renderTrainMembers(currentTrainParticipants, callbacks, state.train_leader || '');
            renderContinuousStatus(state.continuous_commands || [], callbacks);
            renderActivitiesStatus([]);
        } else {
            // 后端已按当前选中的舰娘过滤交互指令
            renderCommands(state.act_com || [], 'act', callbacks, state.outing_notice);
            const facilities = facilityActions(currentPlayer.location, refresh, state.office_duty);
            if (facilities) document.getElementById('Act_COM').prepend(facilities);
            renderCommands(state.ex_com, 'ex', callbacks);
            callbacks.updateCommandLine();
            renderPortrait(currentNearby, selectedNpcId, selectNpc);
            renderContinuousStatus([], callbacks);
            renderActivitiesStatus(currentNearby);
        }
        renderCharaPanel(currentNearby, selectedNpcId, currentPalamDefs, currentPalamLvMap, currentCflagDefs);
    }
    if (state.sea_underway) await openSea(refresh);
}

function showStatusBar() {
    document.getElementById('status_bar').style.display = 'block';
}

function new_game() {
    document.getElementById('main_menu').style.display = 'none';
    showNewGameSetup(
        () => {
            selectedNpcId = null;
            showStatusBar();
            refresh();
        },
        () => {
            document.getElementById('main_menu').style.display = 'flex';
        }
    );
}

async function load_game() {
    const title = document.getElementById('main_menu');
    title.style.display = 'none';
    const back = { key: 'back', name: '返回主菜单' };
    function returnToTitle() {
        title.style.display = 'flex';
        document.getElementById('continue_game_btn').focus();
    }
    // 先给出反馈，避免读取期间重复点击或切换到新游戏。
    showFullscreenOptions([], null, '正在读取存档列表…');
    let slots;
    try {
        slots = await getSaveList();
        if (!Array.isArray(slots)) throw new Error('存档列表格式异常');
    } catch (error) {
        showFullscreenOptions([{ key: 'retry', name: '重新读取' }, back], opt => {
            if (opt.key === 'retry') return load_game();
            returnToTitle();
        }, '无法读取存档列表，请重试。');
        void reportFrontendError({ source: 'getSaveList', message: String(error), stack: error?.stack });
        return;
    }
    const options = slots.map(s => {
        const timeInfo = s.saved_at ? ` [${s.saved_at}]` : '';
        return {
            key: s.slot,
            disabled: !s.has_save,
            name: s.has_save
                ? `槽位${s.slot}：第${s.day}天 ${String(s.hour).padStart(2, '0')}:${String(s.minute).padStart(2, '0')} ${s.player_name}${timeInfo}`
                : `槽位${s.slot}：空`,
        };
    });
    options.push(back);
    showFullscreenOptions(options, async (opt) => {
        if (opt.key === 'back') return returnToTitle();
        showFullscreenOptions([], null, '正在载入存档…');
        let err;
        try {
            err = await doLoad(opt.key);
        } catch (error) {
            err = '未能载入存档，请返回列表重试。';
            void reportFrontendError({ source: 'doLoad', message: String(error), stack: error?.stack });
        }
        if (err) {
            showFullscreenOptions([{ name: '返回读档列表' }], load_game, String(err));
            return;
        }
        document.getElementById('fullscreen_options').style.display = 'none';
        showStatusBar();
        selectedNpcId = null;
        refresh();
    }, '选择存档');
}

// 全屏文字区追加：每触发一次展示下一个语义分区，到底后关闭。
async function advanceFullscreenText() {
    const el = document.getElementById('fullscreen_text');
    if (el.style.display !== 'block' || el.inert) return;
    if (currentBlock + 1 < textBlocks.length) {
        currentBlock++;
        appendBlock(el, currentBlock);
    } else {
        const history = keepEventHistory() ? {
            eventId: el.dataset.eventId,
            nodes: Array.from(el.querySelectorAll(':scope > .presentation-block')),
        } : null;
        if (history) {
            el.inert = true;
            try {
                await refresh(history);
            } finally {
                el.inert = false;
            }
        }
        el.style.display = 'none';
        el.innerHTML = '';
        textBlocks = [];
        if (!history) refresh();
    }
}

document.getElementById('fullscreen_text').addEventListener('click', advanceFullscreenText);

// Enter 键推进全屏文字区：仅在文字幕打开时生效，忽略长按重复与输入法组合态
document.addEventListener('keydown', (event) => {
    if (event.key !== 'Enter') return;
    if (event.repeat || event.isComposing) return;
    const el = document.getElementById('fullscreen_text');
    if (el.style.display !== 'block') return;
    event.preventDefault();
    advanceFullscreenText();
});

// 全屏立绘点击关闭
document.getElementById('fullscreen_portrait').addEventListener('click', hideFullscreenPortrait);
document.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || event.isComposing || event.repeat) return;
    if (document.getElementById('fullscreen_portrait').style.display === 'flex') {
        event.preventDefault();
        hideFullscreenPortrait();
    }
});

// 全屏角色信息：不再点击空白关闭，改为底部「返回」按钮（chara_info.js renderCharinfoBottomBar）
// 皮肤立绘点击关闭（回到商店）
document.getElementById('skin_shop_portrait').addEventListener('click', function () {
    this.style.display = 'none';
    this.innerHTML = '';
});

// 绑定新游戏和继续游戏按钮的点击事件
document.getElementById('new_game_btn').addEventListener('click', new_game);
document.getElementById('continue_game_btn').addEventListener('click', load_game);
