// 脱下与换装都经过服务端库存校验，待选清单也只接收当前栏位确实能用的型号。
import { call } from '../api.js';
import { action, node } from './port_controls.js';
import { openResearch } from './research.js';
import { gearStats } from './gear_stats.js';
import { openBlueprints } from './blueprints.js';

export async function renderShipGearTab(content, npc, onChanged) {
    const pane = node('section', 'gear-pane');
    const head = node('header', 'gear-head'), message = node('div', 'gear-message');
    const layout = node('div', 'gear-layout'), slots = node('div', 'gear-slots');
    const choices = node('section', 'gear-choices');
    const search = node('input'), stock = node('input');
    search.type = 'search';
    search.placeholder = '搜索装备名称';
    search.setAttribute('aria-label', search.placeholder);
    stock.type = 'checkbox';
    const filter = node('div', 'gear-filter'), label = node('label');
    label.append(stock, node('span', '', '只看库存'));
    filter.append(search, label);
    const title = node('div', 'gear-choice-head'), results = node('div', 'gear-results');
    choices.append(title, filter, results, node('p', 'gear-muted',
        '只列出本栏可装的型号。当前装备始终置顶，替换或卸下后退回背包。'));
    search.oninput = stock.onchange = renderChoices;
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
                if (active !== i) search.value = '';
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
        if (!state) return;
        const row = state.slots[active];
        const text = search.value.trim().toLowerCase();
        const rank = key => key === row.item ? 0 : state.items[key].owned ? 1 : 2;
        const keys = row.choices.filter(key => key === row.item || ((!stock.checked || state.items[key].owned)
            && state.items[key].name.toLowerCase().includes(text))).sort((a, b) => rank(a) - rank(b));
        title.replaceChildren(node('strong', '', (active + 1) + ' 号位 · ' + row.types.join(' / ')),
            node('span', 'gear-muted', '显示 ' + keys.length + ' / ' + row.choices.length + ' 款'));
        results.replaceChildren();
        results.scrollTop = 0;
        if (!keys.length) results.append(node('p', 'gear-muted', '没有符合条件的装备。'));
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
                const updateStock = async () => {
                    await reload();
                    await onChanged?.(npc.id, true);
                };
                const visit = page => openResearch(updateStock, null, key, page);
                if (item.blueprint) {
                    controls.append(action('图纸合成', () => openBlueprints(updateStock, key), 'port-btn port-primary'));
                }
                if (item.researchable) controls.append(action('去研发', () => visit('weapons')));
                if (item.boxes?.length) {
                    controls.append(action('找科技箱', () => visit('boxes')));
                    const sources = item.box_faction === '通用'
                        ? '四个品牌均可开出 · ' + [...new Set(item.boxes.map(name => name.slice(-2)))].join(' / ')
                        : item.boxes.join('、');
                    info.append(node('div', 'gear-muted', '随机获取 · ' + sources));
                } else if (!item.researchable && !item.blueprint) {
                    info.append(node('div', 'gear-muted', '暂未开放获取途径'));
                }
            }
            block.append(info, controls);
            results.append(block);
        }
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
