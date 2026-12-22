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
    if (!data || !Array.isArray(data.fish) || !Array.isArray(data.plush)) {
        renderError();
        return;
    }

    let activeTab = 'fish';

    const render = () => {
        panel.replaceChildren();
        const wrap = el('div', null, 'collection-wrap');

        const fishCount = data.fish.filter((f) => f.count > 0).length;
        const plushCount = data.plush.filter((p) => p.count > 0).length;

        const header = el('div', null, 'collection-header');
        header.appendChild(el('h2', '收藏图鉴', 'collection-title'));
        const nav = el('div', null, 'collection-nav');

        const fishTab = el('button', `渔获图鉴 ${fishCount}/${data.fish.length}`, 'collection-tab');
        fishTab.type = 'button';
        fishTab.setAttribute('aria-pressed', String(activeTab === 'fish'));
        const plushTab = el('button', `毛绒收藏 ${plushCount}/${data.plush.length}`, 'collection-tab');
        plushTab.type = 'button';
        plushTab.setAttribute('aria-pressed', String(activeTab === 'plush'));
        const backBtn = el('button', '返回', 'collection-btn');
        backBtn.type = 'button';
        if (activeTab === 'fish') fishTab.classList.add('collection-tab-active');
        if (activeTab === 'plush') plushTab.classList.add('collection-tab-active');

        fishTab.addEventListener('click', () => { activeTab = 'fish'; render(); });
        plushTab.addEventListener('click', () => { activeTab = 'plush'; render(); });
        backBtn.addEventListener('click', close);
        nav.appendChild(fishTab);
        nav.appendChild(plushTab);
        nav.appendChild(backBtn);
        header.appendChild(nav);
        wrap.appendChild(header);

        if (activeTab === 'fish') {
            const note = el('p', '海滨垂钓区与码头栈桥免费提供普通竿。综合商店的轻量海竿能提高上钩概率。', 'collection-note');
            wrap.appendChild(note);
            const tableWrap = el('div', null, 'collection-table-wrap');
            const table = document.createElement('table');
            table.classList.add('collection-table');
            const thead = document.createElement('thead');
            const headRow = document.createElement('tr');
            for (const h of ['编号', '名称', '垂钓提示', '最长纪录', '数量', '首次地点', '首次时间']) {
                const th = document.createElement('th');
                th.textContent = h;
                headRow.appendChild(th);
            }
            thead.appendChild(headRow);
            table.appendChild(thead);
            const tbody = document.createElement('tbody');
            data.fish.forEach((fish, index) => {
                const known = fish.count > 0;
                const row = document.createElement('tr');
                const cells = [
                    String(index + 1),
                    known ? fish.name : '???',
                    fish.hint || '—',
                    known && fish.max_cm !== null ? `${fish.max_cm} cm` : '—',
                    String(fish.count),
                    known ? fish.first_spot_name : '—',
                    known ? formatMinute(fish.first_minute) : '—',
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
            wrap.appendChild(tableWrap);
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
        const focusBtn = activeTab === 'fish' ? fishTab : plushTab;
        focusBtn.focus();
    };

    render();
}
