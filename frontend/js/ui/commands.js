import { openSecretarySelector } from './secretary_selector.js';
import { openCallRoster } from './call_roster.js';
import { openFleetLoadout } from './fleet_loadout.js';
import { openClaw } from './claw.js';
import { isChallenge, openChallenge } from './challenges.js';
import { openLeaveSelector } from './map_panel.js';
import { openCollections } from './collections.js';
import { openClothingShop } from './wardrobe.js';
import { hasKitchenMenu, openKitchenMenu } from './kitchen.js';
import { openFollowMenu, openTabletopMenu } from './guest_picker.js';

const CAT_ORDER = ['日常', '亲昵', '性骚扰'];
const TRAIN_CAT_ORDER = ['特殊', '爱抚', '交流', '性交', '道具'];
// 每类指令区独立的分类选中态（act 与 train 互不影响）
const selectedCat = { act: CAT_ORDER[0], train: TRAIN_CAT_ORDER[0] };
function commandButton(className, label) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = className;
    button.textContent = label;
    return button;
}

function makeCommand(cmd, callbacks, type) {
    if (type === 'train' && cmd.continuous) {
        let group = document.createElement('span');
        group.className = 'com-cmd-group';

        const nameSpan = commandButton('com-cmd-name', cmd.name);
        nameSpan.onclick = async function () {
            let result = await callbacks.doCmd(cmd.key, { continuous: false });
            show_text_result(result, callbacks);
        };
        group.appendChild(nameSpan);

        const singleBtn = commandButton('com-cmd-action', '[单次]');
        singleBtn.title = '单次执行';
        singleBtn.onclick = async function () {
            let result = await callbacks.doCmd(cmd.key, { continuous: false });
            show_text_result(result, callbacks);
        };
        group.appendChild(singleBtn);

        const contBtn = commandButton('com-cmd-action', cmd.continuous_active ? '[已持续]' : '[持续]');
        contBtn.disabled = !!cmd.continuous_active;
        contBtn.title = cmd.continuous_active ? '该指令已经在持续执行中' : '持续执行';
        if (!cmd.continuous_active) {
            contBtn.onclick = async function () {
                let result = await callbacks.doCmd(cmd.key, { continuous: true });
                show_text_result(result, callbacks);
            };
        }
        group.appendChild(contBtn);

        return group;
    }

    const span = commandButton('com-cmd', cmd.join?.name ?? cmd.name);
    span.dataset.command = cmd.key;
    if (cmd.name.length > 8) span.classList.add('wide');
    const selected = callbacks.getSelectedNpc?.();
    span.onclick = async function () {
        // 切换头像后，在新指令列表返回前不执行旧指令。
        if (type === 'act' && selected !== callbacks.getSelectedNpc()) return;
        if (cmd.key === 'call_ship') return openCallRoster(callbacks);
        // 纯前端指令优先（不分 needs_target）
        if (cmd.frontend) {
            if (cmd.key === 'fleet_gear') return openFleetLoadout(callbacks.refresh);
            if (cmd.key === 'clothing_shop') return openClothingShop(callbacks.refresh);
            if (isChallenge(cmd.key)) return openChallenge(cmd, callbacks);
            if (cmd.key === 'collections') {
                return openCollections(callbacks);
            }
            if (cmd.key === 'claw_machine' || cmd.key === 'claw_together') {
                return openClaw(callbacks, cmd.needs_target ? callbacks.getSelectedNpc() : null);
            }
            if (cmd.key === 'akashi_shop') {
                callbacks.openSkinShop(callbacks.refresh);
                return;
            }
            if (['shiranui_shop', 'gift_store', 'self_service_shop'].includes(cmd.key)) {
                callbacks.openDailyShop(callbacks.refresh);
                return;
            }
            if (cmd.key === 'items') {
                callbacks.openInventory(callbacks.refresh, callbacks);
                return;
            }
            if (cmd.key === 'juus') {
                callbacks.openJuus(callbacks);
                return;
            }
            if (cmd.key === 'show_player_info') {
                callbacks.showPlayerInfo();
                return;
            }
            if (cmd.needs_target) {
                callbacks.showCharaInfo(callbacks.getSelectedNpc());
                return;
            }
            return;
        }
        if (cmd.join || hasKitchenMenu(cmd.key) || cmd.key === 'tabletop' || cmd.key === 'invite_follow') {
            if (span.getAttribute('aria-busy') === 'true') return;
            span.setAttribute('aria-busy', 'true');
            try {
                if (cmd.join) {
                    if (cmd.join.target_id !== selected) return callbacks.refresh();
                    return show_text_result(await callbacks.doCmd(cmd.key, cmd.join), callbacks);
                }
                if (cmd.key === 'invite_follow') return await openFollowMenu(cmd, callbacks);
                const openMenu = cmd.key === 'tabletop' ? openTabletopMenu : openKitchenMenu;
                return await openMenu(cmd, callbacks);
            } finally {
                span.removeAttribute('aria-busy');
            }
        }
        if (['stroll', 'stroll_together'].includes(cmd.key)) {
            const options = await callbacks.getCmdOptions(cmd.key, cmd.needs_target ? selected : null);
            if (!options?.length || selected !== callbacks.getSelectedNpc()) return callbacks.refresh();
            callbacks.showFullscreenOptions(options, async option => {
                if (option.key === 'return') return callbacks.refresh();
                show_text_result(await callbacks.doCmd(cmd.key, option.value), callbacks);
            }, '选择散步路线');
            return;
        }
        // 餐饮和赠礼指令：拉取商品或礼物后走全屏选项幕
        if (['buy_refreshment', 'treat_refreshment', 'give_gift'].includes(cmd.key)) {
            const targetId = cmd.needs_target ? callbacks.getSelectedNpc() : null;
            const options = await callbacks.getCmdOptions(cmd.key, targetId);
            if (!options || options.length === 0) {
                // 空菜单：直接刷新，避免执行无效指令
                callbacks.refresh();
                return;
            }
            callbacks.showFullscreenOptions(options, async (option) => {
                // 返回键：仅刷新界面
                if (option.key === 'return') {
                    callbacks.refresh();
                    return;
                }
                const result = await callbacks.doCmd(cmd.key, option.value);
                show_text_result(result, callbacks);
            }, cmd.key === 'give_gift' ? '选择礼物' : cmd.key === 'treat_refreshment' ? '选择请客商品' : '选择商品');
            return;
        }
        if (cmd.needs_target) {
            let result = await callbacks.doCmd(cmd.key, callbacks.getSelectedNpc());
            show_text_result(result, callbacks);
            return;
        }
        // 移动指令：双模式入口——有字符画的区域打开地图面板，无字符画回退列表
        if (cmd.key === 'move') {
            callbacks.openMap(callbacks);
            return;
        }
        if (cmd.key === 'leave') {
            return openLeaveSelector(callbacks);
        }
        let options = await callbacks.getCmdOptions(cmd.key);
        if (options.length > 0) {
            show_options(cmd.key, options, callbacks);
        } else {
            let result = await callbacks.doCmd(cmd.key);
            show_text_result(result, callbacks);
        }
    };
    return span;
}

function renderSectionDivider(label) {
    const divider = document.createElement('div');
    divider.className = 'section-divider';
    const span = document.createElement('span');
    span.className = 'section-label';
    span.textContent = label;
    const line = document.createElement('span');
    line.className = 'section-line';
    divider.appendChild(span);
    divider.appendChild(line);
    return divider;
}

function renderActDivider(allCats, cmdPanel, groups, callbacks, type) {
    const divider = document.createElement('div');
    divider.className = 'section-divider';

    const prefix = document.createElement('span');
    prefix.className = 'section-label';
    prefix.textContent = type === 'train' ? '训练指令' : '行动指令';
    divider.appendChild(prefix);

    for (let cat of allCats) {
        const catSpan = commandButton('act-cat-link', cat);
        catSpan.dataset.cat = cat;
        catSpan.ariaPressed = String(cat === selectedCat[type]);
        if (cat === selectedCat[type]) {
            catSpan.classList.add('selected');
        }
        catSpan.onclick = function () {
            selectedCat[type] = cat;
            divider.querySelectorAll('.act-cat-link').forEach(el => {
                el.classList.toggle('selected', el.dataset.cat === selectedCat[type]);
                el.ariaPressed = String(el.dataset.cat === selectedCat[type]);
            });
            cmdPanel.innerHTML = '';
            renderActiveCategory(cmdPanel, groups, callbacks, type);
            if (type === 'act') callbacks.updateCommandLine?.();
        };
        divider.appendChild(catSpan);
    }

    const line = document.createElement('span');
    line.className = 'section-line';
    divider.appendChild(line);

    if (type === 'act' && callbacks.getSelectedNpc()) {
        const clear = document.createElement('button');
        clear.type = 'button';
        clear.className = 'act-clear-selection';
        clear.textContent = '[取消选择]';
        clear.onclick = callbacks.clearSelection;
        divider.appendChild(clear);
    }
    return divider;
}

export function renderCommands(commands, type, callbacks, outingNotice = '') {
    const actDiv = document.getElementById('Act_COM');
    const exDiv = document.getElementById('Ex_COM');
    const menuDiv = document.getElementById('MENU_COM');
    const trainDiv = document.getElementById('TRAIN_COM');

    if (type === 'act') {
        actDiv.innerHTML = '';
        renderActCommands(actDiv, commands, callbacks, 'act');
        if (outingNotice) {
            const note = document.createElement('div');
            note.className = 'outing-notice';
            note.textContent = outingNotice;
            actDiv.appendChild(note);
        }
    } else if (type === 'train') {
        trainDiv.innerHTML = '';
        if (outingNotice) {
            const prompt = document.createElement('div');
            prompt.className = 'train-action-prompt';
            prompt.textContent = outingNotice;
            trainDiv.appendChild(prompt);
        }
        renderActCommands(trainDiv, commands, callbacks, 'train');
    } else if (type === 'ex') {
        exDiv.innerHTML = '';
        renderExCommands(exDiv, commands, callbacks, '系统指令');
    } else if (type === 'menu') {
        menuDiv.innerHTML = '';
        renderExCommands(menuDiv, commands, callbacks, '每日准备');
    }
}

function renderActCommands(container, commands, callbacks, type) {
    const groups = {};
    for (let cmd of commands) {
        const cat = cmd.cat || (type === 'train' ? TRAIN_CAT_ORDER[0] : '日常');
        (groups[cat] = groups[cat] || []).push(cmd);
    }

    const catOrder = type === 'train' ? TRAIN_CAT_ORDER : CAT_ORDER;
    const allCats = [
        ...catOrder,
        ...Object.keys(groups).filter(cat => !catOrder.includes(cat)),
    ];

    // 更换场景或角色时优先回到有可用指令的分类。
    if (!groups[selectedCat[type]]?.length && commands.length) {
        selectedCat[type] = allCats.find(cat => groups[cat]?.length);
    }
    const cmdPanel = document.createElement('div');
    cmdPanel.className = 'act-commands';
    container.appendChild(renderActDivider(allCats, cmdPanel, groups, callbacks, type));
    container.appendChild(cmdPanel);
    renderActiveCategory(cmdPanel, groups, callbacks, type);
}

function renderActiveCategory(container, groups, callbacks, type) {
    const cmds = groups[selectedCat[type]] || [];
    for (let cmd of cmds) {
        container.appendChild(makeCommand(cmd, callbacks, type));
    }
    if (!cmds.length) {
        const empty = document.createElement('span');
        empty.className = 'command-empty';
        empty.textContent = '当前分类暂无可用指令';
        container.appendChild(empty);
    }
}

function renderExCommands(container, commands, callbacks, label) {
    container.appendChild(renderSectionDivider(label));

    const list = document.createElement('div');
    list.className = 'ex-command-list';
    for (let cmd of commands) {
        list.appendChild(makeCommand(cmd, callbacks));
    }
    container.appendChild(list);
}

// 编号严格对应当前可见列表，切换分类或角色时清空尚未提交的编号。
// 复用原按钮点击路径，保留选人、二次确认、消耗及结算的所有判定。
export function updateCommandLine(screen) {
    const form = document.getElementById('command_line');
    const input = document.getElementById('command_number');
    const feedback = document.getElementById('command_feedback');
    const buttons = screen.querySelectorAll('#Act_COM .com-cmd, #Ex_COM .com-cmd, #MENU_COM .com-cmd');
    buttons.forEach((button, index) => {
        button.dataset.number = String(index + 1).padStart(2, '0');
    });
    if (form.parentElement !== screen) screen.appendChild(form);
    form.hidden = !buttons.length;
    input.value = '';
    feedback.textContent = '';
    input.oninput = () => { feedback.textContent = ''; };
    form.onsubmit = event => {
        event.preventDefault();
        const number = input.value.trim();
        const button = /^\d+$/.test(number) && buttons[Number(number) - 1];
        if (!button || button.disabled || !button.isConnected) {
            feedback.textContent = '请输入 1 至 ' + buttons.length + ' 之间的编号';
            input.focus();
            input.select();
            return;
        }
        input.value = '';
        input.blur();
        button.click();
    };
}

function show_options(command, options, callbacks) {
    if (command === 'set_secretary_ship') {
        openSecretarySelector(options, callbacks);
        return;
    }

    callbacks.showFullscreenOptions(options, async (option) => {
        // 如果是存档指令且选择的槽位已有存档，弹出二次确认
        if (command === 'save' && option.has_save) {
            const confirmOptions = [
                { key: 'confirm', name: '- 确认' },
                { key: 'cancel', name: '- 取消' },
            ];
            callbacks.showFullscreenOptions(confirmOptions, async (confirmOpt) => {
                if (confirmOpt.key === 'confirm') {
                    let result = await callbacks.doCmd(command, option.key);
                    show_text_result(result, callbacks);
                } else {
                    if (callbacks.refresh) callbacks.refresh();
                }
            }, `${option.name} 已存在存档，确定覆盖吗？`);
            return;
        }

        // 若选项带 value（结构化数据），传整个 option；否则回退传 option.key
        let payload = (option && option.value !== undefined) ? option.value : option.key;
        let result = await callbacks.doCmd(command, payload);
        show_text_result(result, callbacks);
    });
}

function show_text_result(result, callbacks) {
    if (!callbacks.showFullscreenText(result)) {
        if (callbacks.refresh) callbacks.refresh();
    }
}
