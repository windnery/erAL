import { call } from '../api.js';
import { plushIcon } from './plush.js';

// 绝对分钟（第1天0时起）转“第X日 HH:mm”
function formatMinute(minute) {
    if (minute === null || minute === undefined) return '—';
    const day = Math.floor(minute / 1440) + 1;
    const rest = minute % 1440;
    const hh = String(Math.floor(rest / 60)).padStart(2, '0');
    const mm = String(rest % 60).padStart(2, '0');
    return `第${day}日 ${hh}:${mm}`;
}

function el(tag, text, className) {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (className) node.classList.add(className);
    return node;
}

// 打开收藏图鉴
export async function openCollections(callbacks) {
    const gameScreen = document.getElementById('game_screen');
    const panel = document.getElementById('fullscreen_options');
    if (!gameScreen || !panel) return;
    const previous = gameScreen.style.display;
    gameScreen.style.display = 'none';
    panel.style.display = 'block';
    panel.replaceChildren();

    const close = () => {
        panel.style.display = 'none';
        panel.replaceChildren();
        panel.scrollTop = 0;
        gameScreen.style.display = previous;
        callbacks.refresh();
    };

    const renderError = () => {
        const wrap = el('div', null, 'collection-wrap');
        wrap.appendChild(el('h2', '收藏图鉴', 'collection-title'));
        wrap.appendChild(el('p', '图鉴加载失败。', 'collection-note'));
        const back = el('button', '返回', 'collection-btn');
        back.type = 'button';
        back.addEventListener('click', close);
        wrap.appendChild(back);
        panel.appendChild(wrap);
        back.focus();
    };

    let data;
    try {
        data = await call('world', 'get_collections');
    } catch {
        renderError();
        return;
    }
    if (!data || !Array.isArray(data.fish) || !Array.isArray(data.plush) || !Array.isArray(data.nature)) {
        renderError();
        return;
    }

    let activeTab = 'fish';

    const render = () => {
        panel.replaceChildren();
        const wrap = el('div', null, 'collection-wrap');
        panel.scrollTop = 0;

        const tabs = [
            ['fish', '渔获图鉴'],
            ['nature', '自然图鉴'],
            ['plush', '毛绒收藏'],
        ];

        const buildTable = (items, isNature) => {
            const tableWrap = el('div', null, 'collection-table-wrap');
            const table = document.createElement('table');
            table.classList.add('collection-table');
            const thead = document.createElement('thead');
            const headRow = document.createElement('tr');
            const headers = isNature
                ? ['编号', '名称', '观察提示', '分类', '次数', '首次地点', '首次时间']
                : ['编号', '名称', '垂钓提示', '最长纪录', '数量', '首次地点', '首次时间'];
            for (const h of headers) {
                const th = document.createElement('th');
                th.textContent = h;
                headRow.appendChild(th);
            }
            thead.appendChild(headRow);
            table.appendChild(thead);
            const tbody = document.createElement('tbody');
            items.forEach((item, index) => {
                const known = item.count > 0;
                const row = document.createElement('tr');
                const fourth = isNature
                    ? item.category
                    : (known && item.max_cm !== null ? `${item.max_cm} cm` : '—');
                const cells = [
                    String(index + 1),
                    known ? item.name : '???',
                    item.hint || '—',
                    fourth,
                    String(item.count),
                    known ? item.first_spot_name : '—',
                    known ? formatMinute(item.first_minute) : '—',
                ];
                cells.forEach((text) => {
                    const td = document.createElement('td');
                    td.textContent = text;
                    if (!known && text === '???') td.classList.add('collection-unknown');
                    row.appendChild(td);
                });
                tbody.appendChild(row);
            });
            table.appendChild(tbody);
            tableWrap.appendChild(table);
            return tableWrap;
        };

        const header = el('div', null, 'collection-header');
        header.appendChild(el('h2', '收藏图鉴', 'collection-title'));
        const nav = el('div', null, 'collection-nav');
        const tabButtons = {};
        for (const [id, title] of tabs) {
            const count = data[id].filter(item => item.count > 0).length;
            const tabBtn = el('button', `${title} ${count}/${data[id].length}`, 'collection-tab');
            tabBtn.type = 'button';
            tabBtn.setAttribute('aria-pressed', String(activeTab === id));
            if (activeTab === id) tabBtn.classList.add('collection-tab-active');
            tabBtn.addEventListener('click', () => { activeTab = id; render(); });
            tabButtons[id] = tabBtn;
            nav.appendChild(tabBtn);
        }
        const backBtn = el('button', '返回', 'collection-btn');
        backBtn.type = 'button';
        backBtn.addEventListener('click', close);
        nav.appendChild(backBtn);
        header.appendChild(nav);
        wrap.appendChild(header);

        if (activeTab === 'fish') {
            const note = el('p', '海滨垂钓区与码头栈桥免费提供普通竿。综合商店的轻量海竿能提高上钩概率。', 'collection-note');
            wrap.appendChild(note);
            wrap.appendChild(buildTable(data.fish, false));
        } else if (activeTab === 'nature') {
            const note = el('p', '在港区公园和海滨休闲区观察鸟类、昆虫和花卉。每次观察中，同一物种只记录一次。', 'collection-note');
            wrap.appendChild(note);
            wrap.appendChild(buildTable(data.nature, true));
        } else {
            const note = el('p', '在娱乐中心的游戏厅抓取玩偶。送出玩偶后仍保留收藏记录。', 'collection-note');
            wrap.appendChild(note);
            const grid = el('div', null, 'collection-plush-grid');
            data.plush.forEach((plush) => {
                const known = plush.count > 0;
                const card = el('div', null, 'collection-plush-card');
                const iconWrap = el('div', null, 'collection-plush-icon');
                const canvas = plushIcon(plush.id);
                if (!known) canvas.classList.add('collection-plush-silhouette');
                iconWrap.appendChild(canvas);
                card.appendChild(iconWrap);
                card.appendChild(el('div', known ? plush.name : '???', 'collection-plush-name'));
                card.appendChild(el('div', `数量：${plush.count}`, 'collection-plush-meta'));
                card.appendChild(el('div', `首次：${known ? formatMinute(plush.first_minute) : '—'}`, 'collection-plush-meta'));
                grid.appendChild(card);
            });
            wrap.appendChild(grid);
        }

        panel.appendChild(wrap);
        tabButtons[activeTab].focus();
    };

    render();
}
