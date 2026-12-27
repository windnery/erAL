// 脱下与换装都经过服务端库存校验，待选清单也只接收当前栏位确实能用的型号。
import { call } from '../api.js';
import { action, node } from './port_controls.js';
import { openResearch } from './research.js';
import { gearStats } from './gear_stats.js';
import { openBlueprints } from './blueprints.js';
import { ARMOR } from './talent_badges.js';
import { gearArt } from './gear_art.js';
import { openGearUpgrade } from './gear_upgrade.js';

const signed = value => value > 0 ? '+' + value : String(value);

// 展示模板和实装的加成来源，不使用武器资料中的单发伤害冒充实战结果。
function displayAttributes(host, rows) {
    const grid = node('div', 'combat-grid');
    const details = node('details', 'combat-details');
    details.open = Boolean(host.querySelector('details')?.open);
    details.append(node('summary', '', '查看属性成长与加成明细'));
    const scroll = node('div', 'combat-scroll');
    const table = node('table', 'combat-breakdown');
    const header = node('tr');
    const extra = rows.some(row => row.extra);
    const columns = ['属性', '满破基础', '每级成长', ...(extra ? ['百级后额外'] : []), '等级加成', '改造', '舰装', '参考值'];
    for (const title of columns) header.append(node('th', '', title));
    table.append(header);
    for (const row of rows) {
        const cell = node('span', 'combat-value');
        cell.append(node('span', '', row.name), node('strong', row.gear ? 'gear-bonus' : '', row.estimate));
        grid.append(cell);
        const line = node('tr');
        line.append(node('th', '', row.name));
        for (const value of [row.base, row.per_level, ...(extra ? [row.extra] : []), signed(row.gained),
            signed(row.refit), signed(row.gear), row.estimate]) {
            line.append(node('td', '', value));
        }
        table.append(line);
    }
    scroll.append(table);
    details.append(scroll, node('p', 'sheet-note',
        '按当前舰型的满破模板，从 1 级起累计成长，再加已完成的改造和已穿戴舰装的属性。未计入舰船强化、好感或战斗技能。'));
    host.replaceChildren(node('h3', 'sheet-heading', '战斗属性 · 等级参考值'), grid, details);
    if (!rows.length) host.replaceChildren(node('p', 'sheet-note', '该舰暂缺战斗属性资料。'));
}

export async function renderShipGearTab(content, npc, onChanged, management = null) {
    const pane = node('section', 'gear-pane');
    const head = node('header', 'gear-head'), message = node('div', 'gear-message');
    head.textContent = '正在读取战斗属性和舰装……';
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
    search.oninput = stock.onchange = () => renderChoices();
    message.setAttribute('role', 'status');
    layout.append(slots, choices);
    const attributes = node('section');
    const preview = node('div', 'combat-preview');
    preview.append(node('strong', '', '伤害预览'), node('span', '', '预留，战斗规则确定后开放。'));
    if (management) {
        const stats = node('details', 'fl-stats');
        stats.append(node('summary', '', '查看战斗属性'), attributes);
        pane.append(head, stats, layout, message);
    } else {
        pane.append(head, attributes, preview, node('h3', 'sheet-heading', '舰装'), layout, message);
    }
    content.append(pane);
    let state, active = 0, busy = false;

    function setBusy(value) {
        busy = layout.inert = value;
        management?.setBusy(value);
    }

    async function reload(upgraded) {
        state = await call('research_manager', 'snapshot', npc.id);
        if (!pane.isConnected) return;
        // 升级后「+1」可能筛掉刚获得的「+2」。仅清除不再匹配的搜索词，不影响合成和开箱。
        const name = upgraded && state?.items[upgraded]?.name;
        if (name && !name.toLowerCase().includes(search.value.trim().toLowerCase())) search.value = '';
        render(upgraded);
    }

    async function updateStock(upgraded) {
        setBusy(true);
        message.textContent = '';
        try {
            try {
                await reload(upgraded);
            } finally {
                await onChanged?.(npc.id, true);
            }
        } catch (err) {
            message.textContent = '舰装信息同步失败，请重新打开核对。' + err.message;
            message.classList.add('gear-error');
        } finally {
            setBusy(false);
        }
    }

    function render(upgraded) {
        if (!state) {
            pane.textContent = '当前无法读取这名舰娘的舰装。';
            return;
        }
        const count = state.slots.filter(row => row.item).length;
        if (active >= state.slots.length) active = 0;
        const bonus = Object.entries(state.bonus).filter(([, n]) => n).map(([k, n]) => k + ' +' + n);
        head.replaceChildren(node('strong', 'charinfo-name', state.name),
            node('span', '', ['Lv.' + state.level, state.type, state.rarity, ARMOR[state.armor],
                state.retrofitted && '已改造'].filter(Boolean).join('　')),
            node('span', '', '已装 ' + count + ' / ' + state.slots.length),
            node('span', 'gear-bonus', bonus.length ? '舰装加成　' + bonus.join('　') : '暂无舰装加成'));
        if (state.effects) head.append(node('span', 'gear-effects', '强化效果　' + state.effects));
        displayAttributes(attributes, state.attributes);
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
        renderChoices(upgraded);
    }

    function renderChoices(upgraded) {
        if (!state) return;
        const row = state.slots[active];
        const text = search.value.trim().toLowerCase();
        const rank = key => key === row.item ? 0 : key === upgraded ? 1 : state.items[key].owned ? 2 : 3;
        const keys = row.choices.filter(key => key === row.item || ((!stock.checked || state.items[key].owned)
            && state.items[key].name.toLowerCase().includes(text))).sort((a, b) => rank(a) - rank(b));
        title.replaceChildren(node('strong', '', (active + 1) + ' 号位 · ' + row.types.join(' / ')),
            node('span', 'gear-muted', '显示 ' + keys.length + ' / ' + row.choices.length + ' 项'));
        results.replaceChildren();
        results.scrollTop = 0;
        if (!keys.length) results.append(node('p', 'gear-muted', '没有符合条件的装备。'));
        for (const key of keys) {
            const item = state.items[key], current = key === row.item;
            const block = node('article', 'gear-option' + (current ? ' gear-current' : ''));
            const info = node('div');
            info.append(node('strong', '', item.name), node('span', 'gear-stock', '背包 ' + item.owned),
                node('div', 'gear-muted', item.category + ' · ' + item.rarity + '　' + gearStats(item)));
            if (item.effect) info.append(node('div', 'gear-effect', item.effect));
            if (item.equipped.length) info.append(node('div', 'gear-installed', item.equipped.join('、') + ' 已装'));
            const controls = node('div', 'gear-controls');
            if (current || item.owned) {
                if (current) controls.append(action('卸下', () => equip(null)));
                else controls.append(action(row.item ? '替换' : '装上', () => equip(key), 'port-btn port-primary'));
                if (item.max_level > 0) {
                    const upgrade = action(item.level >= item.max_level ? '已满级' : '强化',
                        () => openGearUpgrade({shipId: npc.id, slot: current ? active : null, item: key}, updateStock));
                    upgrade.setAttribute('aria-haspopup', 'dialog');
                    controls.append(upgrade);
                }
                const icon = node('div', 'gear-installed-art');
                icon.append(gearArt(item), info);
                block.append(icon);
            } else if (!item.level) {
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
            if (!current && !item.owned) block.append(info);
            block.append(controls);
            results.append(block);
        }
    }

    async function equip(item) {
        if (busy) return;
        setBusy(true);
        message.textContent = '';
        try {
            const result = await call('research_manager', 'execute', 'change_gear',
                {id: npc.id, slot: active, item, expected: state.slots[active].item});
            if (!pane.isConnected) return;
            if (result.state) {
                state = result.state;
                render();
                management?.equipped(state);
            }
            message.textContent = result.message;
            message.classList.toggle('gear-error', !result.ok);
        } catch (err) {
            management?.equipped(null);
            message.textContent = '舰装操作未能确认，请重新打开核对。' + err.message;
            message.classList.add('gear-error');
        } finally {
            setBusy(false);
        }
    }

    try {
        await reload();
        if (state && !management) pane.append(node('footer', 'gear-muted',
            '已开放 ' + state.total + ' 款舰装，其余型号与特殊兵装仅供资料查询。'));
    } catch (err) {
        pane.textContent = '暂时无法读取舰装。' + err.message;
    }
}
