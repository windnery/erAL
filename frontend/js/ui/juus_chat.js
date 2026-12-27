import { call } from '../api.js';
import { showToast } from './daily_shop.js';

export function getTimeLabel(totalMinutes) {
    const day = Math.floor(totalMinutes / 1440) + 1;
    const hour = Math.floor(totalMinutes % 1440 / 60);
    const minute = totalMinutes % 60;
    return `第${day}日 ${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}`;
}

export function makeAction(label, handler, disabled = false) {
    const action = document.createElement('button');
    action.type = 'button';
    action.className = 'juus-chat-action';
    action.textContent = label;
    action.disabled = disabled;
    if (!disabled) action.onclick = handler;
    return action;
}

export async function renderPrivateChat(container, contact, callbacks) {
    container.innerHTML = '';
    let thread;
    try {
        thread = await call('juus_manager', 'get_chat_thread', contact.id);
    } catch (error) {
        if (callbacks.isCurrent()) container.textContent = '消息读取失败';
        return;
    }
    if (!thread || !callbacks.isCurrent()) return;
    callbacks.onRead(contact.id);

    const panel = document.createElement('div');
    panel.className = 'juus-chat-panel';
    const header = document.createElement('div');
    header.className = 'juus-chat-header';
    const name = document.createElement('span');
    name.textContent = contact.name;
    header.append(name, makeAction('舰娘状态', callbacks.onBack));
    panel.appendChild(header);

    const log = document.createElement('div');
    log.className = 'juus-chat-log';
    if (thread.messages.length === 0) {
        const empty = document.createElement('p');
        empty.className = 'juus-chat-empty';
        empty.textContent = '暂无消息';
        log.appendChild(empty);
    }
    for (const message of thread.messages) {
        const row = document.createElement('div');
        row.className = 'juus-chat-message';
        row.classList.toggle('juus-outgoing', message.sender !== 'npc');
        const meta = document.createElement('div');
        meta.className = 'juus-chat-meta';
        const sender = message.sender === 'npc' ? contact.name : thread.player_name || '指挥官';
        meta.textContent = `${getTimeLabel(message.time)}  ${sender}`;
        const text = document.createElement('div');
        text.className = 'juus-chat-text';
        text.textContent = message.text;
        if (message.sender === 'npc' && /^#[0-9a-f]{6}$/i.test(contact.color || '')) {
            text.style.color = contact.color;
        }
        row.append(meta, text);
        if (message.office_route) {
            const route = message.office_route;
            const go = async () => {
                if (row.inert) return;
                row.inert = true;
                try {
                    await callbacks.onOfficeGuide(contact.id, message.id);
                } finally {
                    row.inert = false;
                }
            };
            const index = message.text.lastIndexOf('指挥室');
            if (index >= 0 && !route.disabled) {
                const link = makeAction('指挥室', go);
                link.className = 'juus-place-link';
                link.setAttribute('aria-label', '指挥室，' + route.label);
                text.replaceChildren(message.text.slice(0, index), link, message.text.slice(index + 3));
            }
            const note = document.createElement('div');
            note.className = 'juus-guide-note';
            note.append('到港指引 · 在指挥室处理今日工作', makeAction(route.label, go, route.disabled));
            row.appendChild(note);
        }
        if (message.invitation) {
            const valid = message.invitation_available;
            const label = !valid ? '邀约已结束' : thread.is_current_location ? '已在场' : '前往活动地点';
            row.appendChild(makeAction(label, () => callbacks.onNavigate(contact.id, message.id),
                !valid || thread.is_current_location));
        }
        log.appendChild(row);
    }
    panel.appendChild(log);

    const footer = document.createElement('div');
    footer.className = 'juus-chat-footer';
    const hint = document.createElement('div');
    hint.className = 'juus-chat-hint';
    hint.textContent = thread.pending ? '等待舰娘有空回复' : thread.cooldown > 0
        ? `还需${thread.cooldown}游戏分钟才能再次发送消息` : '';
    if (hint.textContent) footer.appendChild(hint);
    const options = document.createElement('div');
    options.className = 'juus-chat-options';
    for (const option of thread.options) {
        options.appendChild(makeAction(option.label, async () => {
            options.querySelectorAll('button').forEach(button => button.disabled = true);
            try {
                const result = await call('juus_manager', 'send_chat_message', contact.id, option.key);
                if (!result?.success) showToast(result?.message || '消息发送失败');
            } catch (error) {
                showToast('消息发送失败');
            }
            await callbacks.refresh();
        }, option.disabled));
    }
    footer.appendChild(options);
    panel.appendChild(footer);
    container.appendChild(panel);
    log.scrollTop = log.scrollHeight;
}
