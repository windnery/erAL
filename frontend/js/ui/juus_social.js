import { call } from '../api.js';
import { getTimeLabel, makeAction } from './juus_chat.js';

function line(text, className = '') {
    const node = document.createElement('div');
    node.className = className;
    node.textContent = text;
    return node;
}

const empty = {
    group: '和已相识的联系人分享近况。忙碌或离线的成员不会立刻回应。',
    moments: '还没有动态。可以写下当前心情，或稍后看看联系人分享的公开活动。',
    briefing: '选择秘书舰后，每天睁开眼睛时会收到当日日程与天气。',
};

export async function renderSocialFeed(container, mode, callbacks) {
    const panel = line('', 'juus-social');
    panel.dataset.feed = mode;
    container.replaceChildren(panel);
    const group = mode === 'group';
    const log = line('', 'juus-social-log');
    const notice = line('', 'juus-social-notice');
    notice.setAttribute('role', 'status');
    let busy = false;
    let draft = '';

    async function send(action, text = '', id = null) {
        if (busy || !callbacks.current()) return;
        busy = true;
        try {
            const ok = await call('juus_manager', 'send_social_action', mode, action, text, id);
            if (!callbacks.current()) return;
            if (!ok) {
                notice.textContent = '操作未完成，请检查内容和发送条件。';
                return;
            }
            if (action === 'send') draft = '';
            await render(action === 'send');
        } catch {
            notice.textContent = '发送失败，请重试。';
        } finally {
            busy = false;
        }
    }
    function compose(itemId = null) {
        const comment = itemId !== null;
        const row = line('', 'juus-social-compose');
        const input = document.createElement('input');
        input.type = 'text';
        input.placeholder = (comment ? '评论' : group ? '发送群消息' : '分享新动态') + '，限 80 字';
        input.setAttribute('aria-label', input.placeholder);
        input.value = comment ? '' : draft;
        const submit = () => {
            if (!input.value.trim() || [...input.value].length > 80) {
                notice.textContent = '请输入 1～80 字。';
                return;
            }
            return send(comment ? 'comment' : 'send', input.value, itemId);
        };
        input.oninput = () => { if (!comment) draft = input.value; };
        input.onkeydown = event => {
            event.stopPropagation();
            if (event.key === 'Enter' && !event.isComposing && !event.repeat) {
                event.preventDefault();
                submit();
            }
        };
        row.append(input, makeAction(comment ? '提交评论' : group ? '发送' : '发布', submit));
        return row;
    }
    function post(item) {
        const row = line('', 'juus-social-post');
        row.append(line(item.name + '　' + getTimeLabel(item.time), 'juus-chat-meta'),
            line(item.text, 'juus-social-text'));
        if (mode !== 'moments') return row;
        const actions = line('', 'juus-social-buttons');
        const editor = compose(item.id);
        editor.hidden = true;
        actions.append(makeAction(item.liked ? '取消赞' : '点赞', () => send('like', '', item.id)),
            makeAction('评论', () => {
                editor.hidden = !editor.hidden;
                if (!editor.hidden) editor.querySelector('input').focus();
            }));
        row.append(actions);
        if (item.likes.length) row.append(line('赞　' + item.likes.join('、'), 'juus-social-likes'));
        for (const comment of item.comments) {
            row.append(line(comment.name + '　' + comment.text, 'juus-social-comment'));
        }
        row.append(editor);
        return row;
    }
    async function render(resetScroll = true) {
        const data = await call('juus_manager', 'get_social_feed', mode);
        if (!callbacks.current()) return;
        callbacks.updateUnread(data.unread);
        const top = log.scrollTop;
        panel.replaceChildren();
        const header = line('', 'juus-social-title');
        if (group) {
            const n = data.members.length;
            header.append(line(`港区交流群　${n + 1} 人`));
            if (n) {
                const members = document.createElement('details');
                const summary = document.createElement('summary');
                summary.textContent = '查看成员';
                members.append(summary, line(data.members.join('、')));
                header.append(members);
            } else {
                header.append(line('先在港区结识舰娘，再来发消息。'));
            }
        } else {
            header.textContent = mode === 'moments' ? '朋友圈' : '秘书舰晨报';
        }
        const entries = group ? data.items : data.items.slice().reverse();
        log.replaceChildren(...entries.map(post));
        if (!entries.length) log.append(line(empty[mode], 'juus-chat-empty'));
        notice.textContent = '';
        panel.append(header, log, notice);
        if (mode === 'moments' || (group && data.members.length)) {
            const row = compose();
            if (group) {
                const label = data.cooldown ? `还需${data.cooldown}分钟` : '询问近况';
                row.append(makeAction(label, () => send('status'), data.cooldown > 0));
            }
            panel.append(row);
        }
        log.scrollTop = group ? log.scrollHeight : resetScroll ? 0 : top;
    }
    try {
        await render();
    } catch {
        if (callbacks.current()) panel.textContent = '暂时无法读取消息，请重新打开此页。';
    }
}
