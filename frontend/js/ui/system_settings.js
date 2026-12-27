import { call } from '../api.js';
import { action, node } from './port_controls.js';
import { applyImageSetting } from './game_media.js';

let config;
let loading;
let audio;

export function keepEventHistory() {
    return config?.values.event_history === true;
}

// 按键提示音只在用户操作时合成，无需外部音频文件。
async function playClick(volume) {
    if (!volume) return;
    const Audio = window.AudioContext || window.webkitAudioContext;
    if (!Audio) throw new Error('当前客户端不支持提示音。');
    audio ??= new Audio();
    if (audio.state !== 'running') await audio.resume();
    const tone = audio.createOscillator();
    const gain = audio.createGain();
    const now = audio.currentTime;
    tone.frequency.setValueAtTime(880, now);
    tone.frequency.exponentialRampToValueAtTime(440, now + 0.045);
    gain.gain.setValueAtTime(0, now);
    gain.gain.linearRampToValueAtTime(0.09 * volume / 100, now + 0.003);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.05);
    tone.connect(gain).connect(audio.destination);
    tone.start(now);
    tone.stop(now + 0.055);
}

function loadSettings() {
    if (!loading) {
        loading = call('setting_manager', 'get_system_settings').then(data => {
            config = data;
            applyImageSetting(data.values.images);
        }).catch(() => {
            // 后端尚未就绪时保留默认标题画面，下次打开设置时重试。
            applyImageSetting(true);
        }).finally(() => { loading = null; });
    }
    return loading;
}

export async function openSettings() {
    if (!config) await loadSettings();
    if (document.querySelector('.system-settings')) return;
    const dialog = node('dialog', 'system-settings');
    dialog.setAttribute('aria-label', '游戏设置');
    dialog.onkeydown = event => event.stopPropagation();
    const body = node('div', 'settings-body');
    const status = node('div', 'settings-status');
    status.setAttribute('role', 'status');
    const footer = node('div', 'settings-actions');
    // WebView 隐藏或最小化时可能延迟派发 close 事件，关闭时立即清理旧面板。
    function close() {
        dialog.close();
        dialog.remove();
    }
    dialog.oncancel = event => {
        event.preventDefault();
        if (!body.inert) close();
    };
    const cancel = action('取消', close);
    const heading = node('h2', '', '游戏设置');
    heading.append(node('small', '', '本机所有存档共用，保存后生效'));
    dialog.append(heading, body, status, footer);
    document.body.append(dialog);
    if (!config) {
        status.textContent = '设置读取失败，请检查连接后重试。';
        footer.append(action('返回', close));
        dialog.showModal();
        return;
    }

    const draft = { ...config.values };
    const inputs = new Map();
    function row(key, name, percent, parent = null) {
        const line = node('div', 'settings-row');
        const label = node('label');
        const toggle = node('input');
        toggle.type = 'checkbox';
        toggle.name = key;
        toggle.onchange = () => { draft[key] = toggle.checked; sync(); };
        label.append(toggle, name);
        line.append(label);
        let slider, output;
        if (percent) {
            slider = node('input');
            slider.type = 'range';
            slider.name = percent;
            slider.min = '0';
            slider.max = '100';
            slider.setAttribute('aria-label', key === 'sound' ? '音量' : name + '触发几率');
            output = node('output');
            slider.oninput = () => {
                draft[percent] = Number(slider.value);
                output.textContent = slider.value + '%';
            };
            line.append(slider, output);
        }
        inputs.set(key, () => {
            toggle.checked = draft[key];
            toggle.disabled = parent !== null && !draft[parent];
            if (slider) {
                slider.disabled = toggle.disabled || !toggle.checked;
                slider.value = draft[percent];
                output.textContent = slider.value + '%';
            }
        });
        body.append(line);
    }

    const preview = action('试听', async () => {
        try {
            await playClick(draft.volume);
        } catch {
            status.textContent = '提示音播放失败，请检查客户端的声音权限。';
        }
    });
    function sync() {
        for (const update of inputs.values()) update();
        preview.disabled = !draft.sound || !draft.volume;
    }

    body.append(node('h3', '', '画面与声音'));
    row('images', '显示图片（标题图、头像和立绘）');
    row('sound', '按键提示音', 'volume');
    body.lastElementChild.append(preview);
    body.append(node('h3', '', '事件文字输出'));
    const modes = node('div', 'settings-modes');
    modes.setAttribute('role', 'radiogroup');
    modes.setAttribute('aria-label', '事件文字输出');
    for (const [value, name] of [[false, '直接清空'], [true, '事件内累积']]) {
        const label = node('label');
        const radio = node('input');
        radio.type = 'radio';
        radio.name = 'event_history';
        radio.value = String(value);
        radio.onchange = () => { if (radio.checked) draft.event_history = value; };
        inputs.set(radio, () => { radio.checked = draft.event_history === value; });
        label.append(radio, name);
        modes.append(label);
    }
    body.append(modes, node('p', '', '选择累积后，可向上滚动回看本次事件的对话和已选回答。事件结束后清空。'));
    body.append(node('h3', '', '事件与触发几率'));
    row('events', '开启随机事件');
    body.append(node('p', '', '满足原有条件后，按优先级逐项判定。关闭后仍可正常道别、合影和参加节日活动。'));
    let group;
    for (const event of config.events) {
        if (event.group !== group) {
            group = event.group;
            body.append(node('h4', '', group));
        }
        row(event.key, event.name, event.key + '_chance', 'events');
    }
    status.textContent = config.warning;
    const reset = action('恢复默认', () => { Object.assign(draft, config.defaults); sync(); });
    const save = action('保存设置', async () => {
        if (body.inert) return;
        footer.inert = body.inert = true;
        try {
            const result = await call('setting_manager', 'save_system_settings', draft);
            if (!result.success) {
                status.textContent = result.error;
                return;
            }
            config.values = draft;
            config.warning = '';
            applyImageSetting(draft.images);
            close();
        } catch {
            status.textContent = '设置保存失败，请检查连接后重试。';
        } finally {
            footer.inert = body.inert = false;
        }
    }, 'port-btn port-primary');
    footer.append(reset, cancel, save);
    sync();
    dialog.showModal();
}

for (const button of document.querySelectorAll('.system-settings-open')) {
    button.addEventListener('click', openSettings);
}
document.addEventListener('click', event => {
    if (!event.isTrusted || !config?.values.sound || event.target.closest('.system-settings')) return;
    if (event.target.closest('button:enabled')) playClick(config.values.volume).catch(() => {});
}, true);

// 桌面端等桥接接口准备就绪，浏览器调试服务和安卓端可直接读取。
window.addEventListener('pywebviewready', loadSettings, { once: true });
if (!window.chrome?.webview || window.pywebview?.api?.call || window.eralAndroid?.request) {
    loadSettings();
}
