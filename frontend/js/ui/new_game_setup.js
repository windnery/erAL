// 开局设置向导面板：设置指挥官姓名、初始最大体力与气力 (1800~2500)

import { getInitialSettingDefs, call } from '../api.js';
import { createRegistration } from './port_registration.js';
import { action, node } from './port_controls.js';

export async function showNewGameSetup(onConfirm, onCancel) {
    const el = document.getElementById('new_game_setup');
    el.replaceChildren(node('div','setup-screen','正在读取入港名单…'));
    el.style.display = 'block';
    el.scrollTop = 0;

    // 获取后端配置默认值与范围
    let defs = {
        default_name: '指挥官',
        stamina_min: 1800,
        stamina_max: 2500,
        default_stamina: 2000,
        energy_min: 1800,
        energy_max: 2500,
        default_energy: 2000,
    };
    try {
        const remoteDefs = await getInitialSettingDefs();
        if (remoteDefs && typeof remoteDefs === 'object') {
            defs = { ...defs, ...remoteDefs };
        }
    } catch (_) {
        // 使用前端本地 fallback
    }

    let currentName = defs.default_name;
    let currentStamina = defs.default_stamina;
    let currentEnergy = defs.default_energy;
    let isEditingName = false;
    let registration;
    try {
        registration = await createRegistration();
    } catch (err) {
        const status = node('div', 'setup-screen');
        status.append(node('p', '', '读取入港名单失败。' + (err?.message || err)),
            action('重试', () => showNewGameSetup(onConfirm, onCancel)),
            action('返回主菜单', () => {
                el.style.display = 'none';
                el.replaceChildren();
                onCancel?.();
            }));
        el.replaceChildren(status);
        return;
    }

    function render(focusSelector) {
        el.innerHTML = '';

        const screen = document.createElement('div');
        screen.className = 'setup-screen port-setup';
        // 到达上限或下限后焦点会转移，长按回车时不应误触下一个按钮。
        screen.onkeydown = (event) => {
            if (event.key === 'Enter' && event.repeat && !event.isComposing) event.preventDefault();
        };

        // 顶部提示语
        const header = document.createElement('h1');
        header.className = 'setup-header';
        header.textContent = '指挥官就任登记表';
        screen.appendChild(header);

        const personal = node('section','port-personal');
        screen.appendChild(personal);

        // 名字设置行
        const nameRow = document.createElement('div');
        nameRow.className = 'setup-row';

        if (isEditingName) {
            const promptBox = document.createElement('div');
            promptBox.className = 'setup-name-box';

            const promptText = document.createElement('label');
            promptText.className = 'setup-prompt-text';
            promptText.htmlFor = 'setup-name';
            promptText.textContent = `名字最多 20 字，留空使用「${defs.default_name}」。`;
            promptBox.appendChild(promptText);

            const inputRow = document.createElement('div');
            inputRow.className = 'setup-input-row';

            const input = document.createElement('input');
            input.type = 'text';
            input.id = 'setup-name';
            input.className = 'setup-text-input';
            input.value = currentName;
            input.maxLength = 20;
            inputRow.appendChild(input);

            const okBtn = document.createElement('button');
            okBtn.className = 'setup-btn';
            okBtn.textContent = '确定';
            okBtn.onclick = () => {
                const val = input.value.trim();
                currentName = val || defs.default_name;
                isEditingName = false;
                render('.setup-row button');
            };
            inputRow.appendChild(okBtn);

            const resetBtn = document.createElement('button');
            resetBtn.className = 'setup-btn';
            resetBtn.textContent = '恢复默认';
            resetBtn.onclick = () => {
                currentName = defs.default_name;
                isEditingName = false;
                render('.setup-row button');
            };
            inputRow.appendChild(resetBtn);

            const cancelBtn = document.createElement('button');
            cancelBtn.className = 'setup-btn btn-dim';
            cancelBtn.textContent = '取消';
            cancelBtn.onclick = () => {
                isEditingName = false;
                render('.setup-row button');
            };
            inputRow.appendChild(cancelBtn);

            promptBox.appendChild(inputRow);
            nameRow.appendChild(promptBox);

            input.onkeydown = (event) => {
                if (event.isComposing || event.repeat) return;
                if (event.key === 'Enter') okBtn.click();
                else if (event.key === 'Escape') cancelBtn.click();
                else return;
                event.preventDefault();
            };
        } else {
            const label = document.createElement('span');
            label.textContent = '名字';
            nameRow.appendChild(label);

            const val = document.createElement('span');
            val.className = 'setup-name-val';
            val.textContent = currentName;
            nameRow.appendChild(val);

            const changeBtn = document.createElement('button');
            changeBtn.className = 'setup-btn';
            changeBtn.textContent = '变更';
            changeBtn.onclick = () => {
                isEditingName = true;
                render('.setup-text-input');
            };
            nameRow.appendChild(changeBtn);
        }
        personal.appendChild(nameRow);

        personal.appendChild(createDivider());

        // 体力与气力设置行
        const staRow = createBaseBarRow({
            label: '体力',
            val: currentStamina,
            min: defs.stamina_min,
            max: defs.stamina_max,
            fillColor: 'var(--color-stamina)',
            onChange: (value) => { currentStamina = value; }
        });
        personal.appendChild(staRow);

        const eneRow = createBaseBarRow({
            label: '气力',
            val: currentEnergy,
            min: defs.energy_min,
            max: defs.energy_max,
            fillColor: 'var(--color-energy)',
            onChange: (value) => { currentEnergy = value; }
        });
        personal.appendChild(eneRow);

        personal.appendChild(createDivider());

        // 底部操作按钮
        const bottomBox = document.createElement('div');
        bottomBox.className = 'setup-bottom-box';

        const finishBtn = document.createElement('button');
        finishBtn.className = 'setup-menu-option';
        registration.attach(screen, personal, finishBtn);
        finishBtn.disabled = isEditingName;
        finishBtn.onclick = async () => {
            if (screen.inert) return;
            screen.inert = true;
            finishBtn.textContent = '正在进入港区…';

            const finalName = currentName.trim() || defs.default_name;
            const finalStamina = Math.max(defs.stamina_min, Math.min(defs.stamina_max, Number(currentStamina) || defs.default_stamina));
            const finalEnergy = Math.max(defs.energy_min, Math.min(defs.energy_max, Number(currentEnergy) || defs.default_energy));

            try {
                const result = await call('setting_manager', 'apply_initial_settings',
                    finalName, finalStamina, finalEnergy, registration.payload());
                if (!result?.success) throw new Error(result?.message || '未能保存本次登记。');
                el.style.display = 'none';
                el.innerHTML = '';
                if (onConfirm) onConfirm();
            } catch (err) {
                feedback.textContent = '保存开局设置失败。' + (err?.message || err);
                screen.inert = false;
                registration.updateSelection();
                finishBtn.focus();
            }
        };
        bottomBox.appendChild(finishBtn);

        const backBtn = document.createElement('button');
        backBtn.className = 'setup-menu-option btn-dim';
        backBtn.textContent = '返回主菜单';
        backBtn.onclick = () => {
            el.style.display = 'none';
            el.innerHTML = '';
            if (onCancel) onCancel();
        };
        bottomBox.appendChild(backBtn);
        const feedback = node('div','port-message');
        feedback.setAttribute('role','status');
        bottomBox.appendChild(feedback);

        screen.appendChild(bottomBox);
        el.appendChild(screen);
        el.style.display = 'block';
        if (focusSelector) screen.querySelector(focusSelector)?.focus();
    }

    render();
}

function createDivider() {
    const div = document.createElement('div');
    div.className = 'setup-divider';
    return div;
}

function createBaseBarRow({ label, val, min, max, fillColor, onChange }) {
    const row = document.createElement('div');
    row.className = 'setup-base-row';

    const lbl = document.createElement('span');
    lbl.className = 'setup-base-label';
    lbl.textContent = label;
    row.appendChild(lbl);

    // 开局时资源为满值，条下方标出上限的可选范围。
    const meter = document.createElement('div');
    meter.className = 'setup-base-meter';
    const track = document.createElement('span');
    track.className = 'setup-base-track';

    const fill = document.createElement('span');
    fill.className = 'setup-base-fill';
    fill.style.width = '100%';
    fill.style.backgroundColor = fillColor;
    track.appendChild(fill);
    const range = document.createElement('span');
    range.className = 'setup-base-range';
    range.textContent = `上限可选 ${min}–${max}`;
    meter.append(track, range);
    row.appendChild(meter);

    const valText = document.createElement('span');
    valText.className = 'setup-base-val';
    valText.setAttribute('aria-live', 'polite');
    row.appendChild(valText);

    // 调整时保留当前按钮和姓名输入框，避免丢失键盘焦点或未确认的名字。
    function stepButton(delta) {
        const btn = document.createElement('button');
        btn.className = 'setup-btn';
        btn.textContent = delta > 0 ? '+100' : '−100';
        btn.setAttribute('aria-label', `${label}上限${delta > 0 ? '增加' : '减少'} 100`);
        btn.onclick = () => {
            val = Math.max(min, Math.min(max, val + delta));
            onChange(val);
            const hadFocus = document.activeElement === btn;
            sync();
            if (hadFocus && btn.disabled) (btn === minus ? plus : minus).focus();
        };
        return btn;
    }
    const minus = stepButton(-100);
    const plus = stepButton(100);
    row.append(minus, plus);
    function sync() {
        valText.textContent = `${val} / ${val}`;
        minus.disabled = val <= min;
        plus.disabled = val >= max;
    }
    sync();

    return row;
}
