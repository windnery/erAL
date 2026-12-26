// 开局和港区管理共用的控件。显示的数据均作为纯文本处理。
export function node(tag, className = '', text = '') {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== '') el.textContent = text;
    return el;
}

export function action(text, onClick, className = 'port-btn') {
    const btn = node('button', className, text);
    btn.type = 'button';
    btn.onclick = onClick;
    return btn;
}

export function tab(text, selected, onClick) {
    const btn = action(text, onClick);
    btn.setAttribute('aria-pressed', String(selected));
    return btn;
}

export function confirmCost(text, confirmLabel) {
    return new Promise(resolve => {
        const dialog = node('dialog', 'port-confirm');
        dialog.setAttribute('aria-label', '确认操作');
        const controls = node('div', 'port-inline');
        const cancel = action('取消', () => done(false));
        const confirm = action(confirmLabel, () => done(true), 'port-btn port-primary');
        function done(answer) {
            dialog.close();
            dialog.remove();
            resolve(answer);
        }
        controls.append(cancel, confirm);
        dialog.append(node('p', '', text), controls);
        dialog.oncancel = event => { event.preventDefault(); done(false); };
        dialog.onkeydown = event => {
            event.stopPropagation();
            if (event.key === 'Enter' && event.repeat) event.preventDefault();
        };
        document.body.append(dialog);
        dialog.showModal();
        cancel.focus();
    });
}
