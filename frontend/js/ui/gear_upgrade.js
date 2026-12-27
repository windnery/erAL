// 强化只操作选定的那一件。切换目标等级只预览，实际扣款由服务端按当前库存重新核算。
import { call } from '../api.js';
import { action, node } from './port_controls.js';
import { gearArt } from './gear_art.js';

function properties(row) {
    const fields = {...row.stats};
    for (const [name, value] of Object.entries(row.weapon)) {
        if (name !== '弹种' && !name.includes('对轻')) fields[name] = value;
    }
    if (row.salvo) fields['齐射威力'] = '+' + row.salvo + '%';
    if (row.aa) fields['作战防空'] = '+' + row.aa;
    return fields;
}

function comparison(current, target) {
    const before = properties(current), after = properties(target);
    const box = node('section', 'gu-values');
    const same = current.level === target.level;
    const names = [...new Set([...Object.keys(after), ...Object.keys(before)])];
    const changed = name => before[name] !== after[name];
    names.sort((a, b) => Number(changed(b)) - Number(changed(a)));
    for (const key of names) {
        const row = node('div', 'gu-row');
        row.append(node('span', '', key), node('span', '', before[key] ?? 0));
        if (!same) row.append(node('span', '', '→'), node('b', changed(key) ? 'gu-good' : '', after[key] ?? 0));
        box.append(row);
    }
    if (!same && !names.some(changed)) box.append(node('p', 'gu-muted', '这一级面板数值不变，可选择更高等级查看提升。'));
    return box;
}

export async function openGearUpgrade({shipId, slot, item}, onChanged) {
    const dialog = node('dialog', 'gu-dialog');
    dialog.setAttribute('aria-label', '装备强化');
    const top = node('header', 'gu-top'), body = node('div', 'gu-body');
    const status = node('div', 'gu-status');
    status.setAttribute('role', 'status');
    const footer = node('footer', 'gu-footer');
    const close = action('返回', () => { if (!busy) dialog.close(); });
    const submit = action('确认强化', apply, 'port-btn port-primary');
    submit.disabled = true;
    top.append(node('strong', '', '装备强化'), close);
    footer.append(status, submit);
    dialog.append(top, body, footer);
    document.body.append(dialog);
    let busy = false, state, target;
    dialog.onkeydown = e => {
        e.stopPropagation();
        if (e.key === 'Enter' && e.repeat) e.preventDefault();
    };
    dialog.oncancel = e => { if (busy) e.preventDefault(); };
    dialog.onclose = () => dialog.remove();
    dialog.showModal();
    close.focus();

    function say(text, error = false) {
        status.textContent = text;
        status.classList.toggle('gu-low', error);
    }

    function render() {
        body.replaceChildren();
        const current = state.steps[0];
        const maxed = state.level === state.max_level;
        const head = node('section', 'gu-info'), copy = node('div');
        copy.append(node('strong', '', state.name),
            node('div', 'gu-muted', state.rarity + ' · ' + state.category + '　' + state.location));
        head.append(gearArt(state), copy, node('strong', 'gu-rank',
            '+' + state.level + ' / +' + state.max_level));
        body.append(head);
        const selection = node('div', 'gu-steps');
        selection.setAttribute('role', 'group');
        selection.setAttribute('aria-label', '目标强化等级');
        const detail = node('div', 'gu-detail');
        const choose = step => {
            target = step.level;
            for (const b of selection.children) b.setAttribute('aria-pressed', String(Number(b.value) === target));
            const costs = node('section', 'gu-costs');
            const add = (name, needed, owned, source) => {
                const line = node('div', 'gu-cost');
                line.append(node('span', '', name), node('b', needed > owned ? 'gu-low' : '', owned + ' / ' + needed));
                costs.append(line);
                if (source) {
                    const hint = node('div', 'gu-source', source);
                    hint.dataset.part = name;
                    costs.append(hint);
                }
            };
            if (!maxed) {
                const label = node('div', 'gu-muted gu-needed', '所需资源 · 持有 / 消耗');
                label.append(action('查看来源', () => {
                    costs.querySelector('.gu-source')?.scrollIntoView({block: 'start'});
                }, 'gu-source-link'));
                costs.append(label);
                add('资金', step.money, state.money);
                for (const [key, needed] of Object.entries(step.parts)) {
                    const part = state.materials[key];
                    add(part.name, needed, part.owned, part.source);
                }
            }
            const stats = node('section');
            stats.append(node('div', 'gu-muted', maxed ? '当前性能' : '强化前　→　强化后'),
                comparison(current, step));
            if (state.rule) stats.append(node('p', 'gu-source', state.rule));
            detail.replaceChildren(stats);
            if (!maxed) detail.append(costs);
            submit.hidden = maxed;
            submit.disabled = maxed || !step.affordable;
            submit.textContent = step.affordable ? '强化至 +' + step.level + ' · ' + step.money + ' 资金' : '资源不足';
            say(maxed ? '这件装备已达到强化上限。' : '只强化一件，费用已合计。强化后不能作为研发材料。');
        };
        if (!maxed) {
            for (const step of state.steps.slice(1)) {
                const b = action('+' + step.level, () => choose(step), 'port-btn gu-step');
                b.value = String(step.level);
                if (!step.affordable) b.classList.add('gu-short');
                selection.append(b);
            }
            body.append(node('div', 'gu-muted gu-target', '选择目标等级'), selection);
        }
        body.append(detail);
        choose(state.steps[1] || current);
    }

    async function apply() {
        if (busy || submit.disabled || !state) return;
        busy = body.inert = close.disabled = submit.disabled = true;
        try {
            const result = await call('research_manager', 'execute', 'enhance_gear', {
                id: shipId, slot, item: state.item, revision: state.revision, target,
            });
            if (!dialog.isConnected) return;
            if (result.state?.steps) {
                state = result.state;
                render();
            }
            say(result.message, !result.ok);
            if (result.ok || !result.state) await onChanged?.(state.item);
        } catch (err) {
            say('强化结果未能确认，请返回核对库存。' + err.message, true);
        } finally {
            busy = body.inert = close.disabled = false;
        }
    }

    say('正在读取装备和部件……');
    try {
        const result = await call('research_manager', 'upgrade_preview', shipId, slot, item);
        if (!dialog.isConnected) return;
        if (!result.ok) return say(result.message, true);
        state = result.state;
        render();
    } catch (err) {
        say('无法读取装备。' + err.message, true);
    }
}
