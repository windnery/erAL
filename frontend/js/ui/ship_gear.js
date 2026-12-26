// 脱下与换装都经过服务端库存校验，待选清单也只接收当前栏位确实能用的型号。
import { call } from '../api.js';
import { action, node } from './port_controls.js';
import { openResearch, gearStats } from './research.js';

export async function renderShipGearTab(content, npc, onChanged) {
    const pane = node('section', 'gear-pane');
    const head = node('header', 'gear-head'), message = node('div', 'gear-message');
    const layout = node('div', 'gear-layout'), slots = node('div', 'gear-slots');
    const choices = node('section', 'gear-choices');
    message.setAttribute('role', 'status');
    layout.append(slots, choices);
    pane.append(head, layout, message);
    content.append(pane);
    let state, active = 0, busy = false;

    async function reload() {
        state = await call('research_manager', 'snapshot', npc.id);
        if (pane.isConnected) render();
    }

    function render() {
        if (!state) {
            pane.textContent = '当前无法读取这名舰娘的舰装。';
            return;
        }
        const count = state.slots.filter(row => row.item).length;
        const bonus = Object.entries(state.bonus).filter(([, n]) => n).map(([k, n]) => k + ' +' + n);
        head.replaceChildren(node('strong', 'charinfo-name', state.name),
            node('span', '', state.type + (state.retrofitted ? ' · 已改造' : '') + '　已装 ' + count + ' / ' + state.slots.length),
            node('span', 'gear-bonus', bonus.length ? bonus.join('　') : '暂无属性加成'));
        slots.replaceChildren(...state.slots.map((row, i) => {
            const button = action('', () => {
                active = i;
                message.textContent = '';
                for (const slot of slots.children) slot.setAttribute('aria-pressed', String(slot === button));
                renderChoices();
            }, 'gear-slot');
            button.setAttribute('aria-pressed', String(active === i));
            button.append(node('span', 'gear-number', String(i + 1).padStart(2, '0')),
                node('span', 'gear-types', row.types.join(' / ')),
                node('span', row.item ? '' : 'gear-muted', row.item ? state.items[row.item].name : '未装备'));
            return button;
        }));
        renderChoices();
    }

    function renderChoices() {
        const row = state.slots[active];
        const title = node('div', 'gear-choice-head');
        title.append(node('strong', '', (active + 1) + ' 号位 · ' + row.types.join(' / ')),
            node('span', 'gear-muted', '适配 ' + row.choices.length + ' 款'));
        choices.replaceChildren(title);
        const rank = key => key === row.item ? 0 : state.items[key].owned ? 1 : 2;
        const keys = [...row.choices].sort((a, b) => rank(a) - rank(b));
        for (const key of keys) {
            const item = state.items[key], current = key === row.item;
            const block = node('article', 'gear-option' + (current ? ' gear-current' : ''));
            const info = node('div');
            info.append(node('strong', '', item.name), node('span', 'gear-stock', '背包 ' + item.owned),
                node('div', 'gear-muted', item.category + ' · ' + item.rarity + '　' + gearStats(item)));
            if (item.equipped.length) info.append(node('div', 'gear-installed', item.equipped.join('、') + ' 已装'));
            const controls = node('div', 'gear-controls');
            if (current) {
                controls.append(action('卸下', () => equip(null)));
            } else if (item.owned) {
                controls.append(action(row.item ? '替换' : '装上', () => equip(key), 'port-btn port-primary'));
            } else {
                const label = item.price ? '去购买 · ' + item.price + ' 资金' : '去研发';
                controls.append(action(label, () => openResearch(async () => {
                    await reload();
                    await onChanged?.(npc.id, true);
                }, null, key)));
                info.append(node('div', 'gear-muted', item.price ? '科研区 · 材料商店' : '科研区 · 武器研发'));
            }
            block.append(info, controls);
            choices.append(block);
        }
        choices.append(node('p', 'gear-muted', '只列出本栏可装的型号。替换会把原件放回背包，已装舰装需卸下才能用于研发。'));
    }

    async function equip(item) {
        if (busy) return;
        busy = layout.inert = true;
        message.textContent = '';
        try {
            const result = await call('research_manager', 'execute', 'change_gear',
                {id: npc.id, slot: active, item, expected: state.slots[active].item});
            if (!pane.isConnected) return;
            state = result.state;
            render();
            message.textContent = result.message;
            message.classList.toggle('gear-error', !result.ok);
        } catch (err) {
            message.textContent = '舰装操作未能确认，请重新打开核对。' + err.message;
            message.classList.add('gear-error');
        } finally {
            busy = layout.inert = false;
        }
    }

    try {
        await reload();
        if (state) pane.append(node('footer', 'gear-muted',
            '已开放 ' + state.total + ' 款舰装，其余型号与特殊兵装仅供资料查询。基础数值仅作展示，暂不参与战斗。'));
    } catch (err) {
        pane.textContent = '暂时无法读取舰装。' + err.message;
    }
}
