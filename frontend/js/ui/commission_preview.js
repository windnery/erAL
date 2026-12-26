// 仅查看本局名单和战斗等级。选人及门槛只保存在这次打开的对话框内。
import { call } from '../api.js';
import { action, node } from './port_controls.js';

export async function openCommissionPreview() {
    if (document.getElementById('commission_preview')) return;
    const dialog = node('dialog', 'port-panel');
    dialog.id = 'commission_preview';
    dialog.setAttribute('aria-label', '委托试算');
    const top = node('header', 'port-top');
    const close = () => { dialog.close(); dialog.remove(); };
    top.append(node('strong', '', '委托试算'), action('[返回]', close, 'port-link'));
    const body = node('section', 'port-content', '正在读取入港名单…');
    dialog.append(top, body);
    dialog.oncancel = e => { e.preventDefault(); close(); };
    dialog.onkeydown = e => e.stopPropagation();
    document.body.append(dialog);
    dialog.showModal();
    let members;
    try {
        ({ members } = await call('research_manager', 'snapshot'));
    } catch {
        body.textContent = '读取入港名单失败，请返回后再试。';
        return;
    }
    if (!dialog.open) return;

    const threshold = node('input');
    threshold.type = 'number';
    threshold.min = 1;
    threshold.value = '10';
    threshold.setAttribute('aria-label', '示例等级门槛');
    const budget = node('div', 'port-budget');
    const result = node('strong');
    result.setAttribute('role', 'status');
    const condition = node('label', 'port-inline');
    condition.append(node('span', '', '队伍总等级 ≥'), threshold);
    budget.append(condition, result);
    const search = node('input');
    search.type = 'search';
    search.placeholder = '搜索舰名、舰种或阵营';
    search.setAttribute('aria-label', search.placeholder);
    const picked = new Map();
    const roster = node('div', 'port-roster');
    const filters = node('div', 'port-roster-head');
    const reset = action('清空选择', () => {
        picked.clear();
        render();
    });
    filters.append(search, reset);
    body.replaceChildren(node('p', 'port-help', '可修改示例门槛，勾选舰娘试算。不会派遣或占用舰娘，不耗时，也不发放奖励。'),
        budget, filters, roster);
    function update() {
        const total = [...picked.values()].reduce((a, b) => a + b, 0);
        const limit = threshold.valueAsNumber;
        const valid = Number.isSafeInteger(limit) && limit >= 1;
        const pass = valid && total >= limit;
        const hint = !valid ? '请输入正整数' : pass ? '已达标' : '还差 ' + (limit - total) + ' 级';
        result.className = pass ? 'port-built' : 'port-cash';
        result.textContent = '已选 ' + picked.size + ' 人　总等级 ' + total + '　' + hint;
        reset.disabled = !picked.size;
    }
    function render() {
        const query = search.value.trim().toLowerCase();
        roster.replaceChildren();
        for (const ship of members) {
            if (![ship.name, ship.faction, ship.ship_type].some(s => s.toLowerCase().includes(query))) continue;
            const row = node('label', 'port-ship');
            const box = node('input');
            box.type = 'checkbox';
            box.checked = picked.has(ship.id);
            box.onchange = () => {
                if (box.checked) picked.set(ship.id, ship.level);
                else picked.delete(ship.id);
                update();
            };
            const caption = node('span', '', ship.name + '　Lv.' + ship.level);
            caption.append(node('small', '', ship.faction + ' · ' + ship.ship_type));
            row.append(box, caption);
            roster.append(row);
        }
        if (!roster.children.length) roster.append(node('span', 'port-help', '没有符合条件的舰娘。'));
        update();
    }
    threshold.oninput = update;
    search.oninput = render;
    render();
}
