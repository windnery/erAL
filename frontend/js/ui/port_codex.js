// 图鉴记录属于本机档案，档案的成就点仅在登记新开局时消费。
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
    query.placeholder = '舰名或舰种';
    query.setAttribute('aria-label','搜索舰娘');
    const progress = node('select');
    progress.setAttribute('aria-label','解锁进度');
    for (const [label,id] of [['全部进度',''],['已解锁','yes'],['未解锁','no']])
        progress.add(new Option(label,id));
    const list = node('div');
    const count = node('span','port-help');
    count.setAttribute('role','status');
    filters.append(faction,query,progress,count);
    query.oninput = faction.onchange = progress.onchange = renderList;

    function renderList() {
        const keyword = query.value.trim().toLowerCase();
        const rows = (isShips ? data.ships : data.achievements).filter(row =>
            (!progress.value || row.unlocked === (progress.value === 'yes')) &&
            (!isShips || ((!faction.value || row.faction === faction.value) &&
                [row.name,row.ship_type,row.rarity].some(v => v.toLowerCase().includes(keyword)))));
        count.textContent = `共 ${rows.length} 项`;
        list.className = isShips ? 'codex-ships' : 'codex-achievements';
        list.replaceChildren();
        for (const row of rows) {
            const entry = node('div', row.unlocked ? 'codex-record unlocked' : 'codex-record');
            if (isShips) {
                if (row.unlocked && row.avatar) {
                    const img = node('img');
                    img.alt = '';
                    img.src = row.avatar.replace(/^frontend\//, '');
                    img.loading = 'lazy';
                    entry.append(img);
                } else {
                    entry.append(node('span','codex-seal', row.unlocked ? '✓' : '？'));
                }
            }
            const title = node('div');
            title.append(node('strong','',row.name));
            if (isShips) title.append(node('small','',`${row.faction} · ${row.ship_type} · ${row.rarity}`));
            else title.append(node('small','',row.description));
            entry.append(title,node('span','codex-flag', row.unlocked ? '已解锁' : '未解锁'));
            list.append(entry);
        }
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
        const hint = node('p','port-help','本机各存档共享图鉴。每个条目首次解锁获得 1 点，重复解锁不会再次计入。');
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
