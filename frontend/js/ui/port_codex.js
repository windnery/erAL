// 图鉴记录属于本机档案，档案的成就点仅在登记新开局时消费。
import { imagesEnabled } from './game_media.js';
import { call } from '../api.js';
import { node, action, tab } from './port_controls.js';

export async function openPortCodex() {
    if (document.getElementById('port_codex')) return;
    const dialog = node('dialog', 'port-panel port-codex');
    dialog.id = 'port_codex';
    dialog.setAttribute('aria-label','港区图鉴');
    const top = node('header','port-top');
    const tabs = node('div','port-inline');
    const content = node('section','port-content');
    const status = node('div','port-message', '正在读取图鉴…');
    status.setAttribute('role','status');
    let data;
    let isShips = true;

    function close() {
        dialog.close();
        dialog.remove();
    }
    top.append(tabs, action('[返回]',close,'port-link'));
    dialog.onkeydown = event => event.stopPropagation();
    dialog.oncancel = event => { event.preventDefault(); close(); };
    dialog.append(top, status, content);
    document.body.append(dialog);
    dialog.showModal();

    const filters = node('div','codex-filters');
    const faction = node('select');
    faction.setAttribute('aria-label','按阵营筛选');
    faction.add(new Option('全部阵营',''));
    const query = node('input');
    query.type = 'search';
    query.placeholder = '舰名、舰种或稀有度';
    query.setAttribute('aria-label','搜索舰娘');
    const progress = node('select');
    progress.setAttribute('aria-label','解锁进度');
    for (const [label,id] of [['全部进度',''],['已解锁','yes'],['未解锁','no']])
        progress.add(new Option(label,id));
    const list = node('div');
    list.setAttribute('role', 'list');
    list.tabIndex = 0;
    const count = node('span','port-help');
    count.setAttribute('role','status');
    filters.append(faction,query,progress,count);
    query.oninput = faction.onchange = progress.onchange = renderList;

    function shipTile(row) {
        const tile = node('div', 'codex-record codex-tile ' + (row.unlocked ? 'unlocked' : 'locked'));
        tile.dataset.rarity = row.rarity;
        const state = row.unlocked ? '已解锁' : '未解锁';
        const frame = node('div', 'codex-frame');
        const flag = node('span', 'codex-flag', state);
        if (row.avatar && imagesEnabled()) {
            const img = node('img');
            img.alt = '';
            img.loading = 'lazy';
            img.decoding = 'async';
            img.onerror = () => {
                img.onerror = null;
                img.src = 'assets/ship_placeholder.svg';
            };
            img.src = row.avatar.replace(/^frontend\//, '');
            frame.append(img);
        } else {
            frame.classList.add('text-only');
        }
        frame.append(node('span', 'codex-rarity', row.rarity), flag);
        const label = node('div', 'codex-caption');
        label.append(node('strong', '', row.name), node('small', '', row.faction + ' · ' + row.ship_type));
        tile.append(frame, label);
        tile.title = [row.name, row.faction, row.ship_type, row.rarity, state].join(' · ');
        return tile;
    }

    function renderList() {
        const keyword = query.value.trim().toLowerCase();
        const byRarity = data.ships.some(row => row.rarity.toLowerCase() === keyword);
        const rows = (isShips ? data.ships : data.achievements).filter(row =>
            (!progress.value || row.unlocked === (progress.value === 'yes')) &&
            (!isShips || ((!faction.value || row.faction === faction.value) &&
                (byRarity ? row.rarity.toLowerCase() === keyword :
                    [row.name, row.ship_type].some(v => v.toLowerCase().includes(keyword))))));
        count.textContent = `共 ${rows.length} 项`;
        list.className = isShips ? 'codex-ships' : 'codex-achievements';
        list.setAttribute('aria-label', isShips ? '舰娘图鉴' : '成就图鉴');
        list.replaceChildren();
        for (const row of rows) {
            let entry;
            if (isShips) {
                entry = shipTile(row);
            } else {
                entry = node('div', row.unlocked ? 'codex-record unlocked' : 'codex-record');
                const title = node('div');
                title.append(node('strong','',row.name), node('small','',row.description));
                entry.append(title, node('span','codex-flag', row.unlocked ? '已解锁' : '未解锁'));
            }
            entry.setAttribute('role', 'listitem');
            list.append(entry);
        }
        list.scrollTop = 0;
        if (!rows.length) list.append(node('p','port-help','没有符合条件的条目。'));
    }

    function render() {
        const label = (name,rows) => `${name} ${rows.filter(r => r.unlocked).length}/${rows.length}`;
        function switchTo(next) {
            isShips = next;
            progress.value = '';
            render();
            tabs.querySelector('[aria-pressed=true]').focus({preventScroll:true});
        }
        tabs.replaceChildren(
            tab(label('舰娘',data.ships), isShips, () => switchTo(true)),
            tab(label('成就',data.achievements), !isShips, () => switchTo(false)));
        const summary = node('div','port-wallet');
        summary.append(node('strong','port-cash',`成就点 ${data.points}`),
            node('span','',`开局 SSR 名额 ${data.ssr_limit}`),
            node('span','port-help', data.next_cost ? `下次登记可用 ${data.next_cost} 点增加 1 个名额` : '自选名额已全部解锁'));
        const hint = node('p','port-help', (isShips ? '首次相遇点亮舰娘图鉴。' : '') +
            '本机各存档共享图鉴，每个条目首次解锁获得 1 点。');
        faction.hidden = query.hidden = !isShips;
        content.replaceChildren(summary,hint,filters,list);
        renderList();
        dialog.scrollTop = 0;
    }

    try {
        data = await call('codex_manager','get_state');
        if (!dialog.open) return;
        for (const f of new Set(data.ships.map(row => row.faction))) faction.add(new Option(f,f));
        status.textContent = data.warning || '';
        render();
    } catch (error) {
        status.textContent = '图鉴读取失败。' + (error?.message || error);
    }
}
