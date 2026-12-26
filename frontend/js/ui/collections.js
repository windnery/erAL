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
    let place = '';
    let saving = false;
    let error = '';
    data.records ??= [];
    data.pieces ??= [];
    const tabs = [
        ['fish', '渔获图鉴'], ['nature', '自然图鉴'], ['plush', '毛绒收藏'], ['records', '挑战纪录'],
        ['pieces', '演奏曲目'],
    ];

    async function setGoal(kind, id) {
        if (saving) return;
        saving = true;
        try {
            if (!await call('world', 'set_collection_goal', kind, id)) throw new Error('无效目标');
            data.goal = kind ? { kind, id } : null;
            error = '';
        } catch {
            error = '未能保存目标，请重试。';
        } finally {
            saving = false;
        }
        if (panel.querySelector('.collection-wrap')) render();
    }

    function goalButton(item) {
        const chosen = data.goal?.kind === activeTab && data.goal.id === item.id;
        const btn = el('button', chosen ? '取消目标' : '设为目标', 'collection-btn');
        btn.type = 'button';
        btn.onclick = () => chosen ? setGoal('', '') : setGoal(activeTab, item.id);
        return btn;
    }

    const render = () => {
        panel.replaceChildren();
        const wrap = el('div', null, 'collection-wrap');
        panel.scrollTop = 0;

        const buildTable = (items, isNature) => {
            const tableWrap = el('div', null, 'collection-table-wrap');
            const table = document.createElement('table');
            table.classList.add('collection-table');
            const thead = document.createElement('thead');
            const headRow = document.createElement('tr');
            const records = activeTab === 'records';
            const pieces = activeTab === 'pieces';
            const headers = pieces
                ? ['乐器与曲目', '每日开演时段', '累计练习', '进度', '熟练度']
                : records
                ? ['项目', '地点', '最好成绩', '获胜或过关', '首次完成', '纪录时间']
                : isNature
                ? ['编号', '名称', '观察提示', '分类', '次数', '首次地点', '首次时间']
                : ['编号', '名称', '垂钓提示', '最长纪录', '数量', '首次地点', '首次时间'];
            headers.push('收集目标');
            for (const h of headers) {
                const th = document.createElement('th');
                th.textContent = h;
                headRow.appendChild(th);
            }
            thead.appendChild(headRow);
            table.appendChild(thead);
            const tbody = document.createElement('tbody');
            items.forEach(item => {
                const known = item.count > 0;
                const row = document.createElement('tr');
                const fourth = isNature
                    ? item.category
                    : (known && item.max_cm !== null ? `${item.max_cm} cm` : '—');
                const cells = pieces ? [
                    item.name, item.hint, item.minutes + ' 分钟', known ? '已学会' : '学习中', item.level + '%',
                ] : records ? [
                    item.name, item.places.join(' / '), known ? `${item.best} / ${item.max_score}` : '—',
                    `${item.wins} / ${item.count} 局`, formatMinute(item.first_minute), formatMinute(item.best_minute),
                ] : [
                    String(data[activeTab].indexOf(item) + 1),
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
                const goal = el('td');
                goal.appendChild(goalButton(item));
                row.appendChild(goal);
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
            tabBtn.addEventListener('click', () => { activeTab = id; place = ''; render(); });
            tabButtons[id] = tabBtn;
            nav.appendChild(tabBtn);
        }
        const backBtn = el('button', '返回', 'collection-btn');
        backBtn.type = 'button';
        backBtn.addEventListener('click', close);
        nav.appendChild(backBtn);
        header.appendChild(nav);
        wrap.appendChild(header);

        const goal = data.goal;
        const target = goal && data[goal.kind]?.find(item => item.id === goal.id);
        if (target) {
            const title = tabs.find(([key]) => key === goal.kind)[1];
            const number = data[goal.kind].indexOf(target) + 1;
            const name = target.name === '???' ? `第 ${number} 项` : target.name;
            const status = target.count ? '已达成' : '待收集';
            const summary = el('div', `当前目标　${title} · ${name}　${status}`, 'collection-goal');
            const cancel = el('button', '取消目标', 'collection-btn');
            cancel.type = 'button';
            cancel.onclick = () => setGoal('', '');
            summary.appendChild(cancel);
            wrap.appendChild(summary);
        }
        if (error) wrap.appendChild(el('div', error, 'collection-note'));
        const places = [...new Set(data[activeTab].flatMap(item => item.places ?? []))];
        if (places.length > 1) {
            const filters = el('div', '地点', 'collection-filter');
            for (const value of ['', ...places]) {
                const btn = el('button', value || '全部', 'collection-tab');
                btn.type = 'button';
                btn.setAttribute('aria-pressed', String(place === value));
                if (place === value) btn.classList.add('collection-tab-active');
                btn.onclick = () => { place = value; render(); };
                filters.appendChild(btn);
            }
            wrap.appendChild(filters);
        }
        const items = data[activeTab].filter(item => !place || item.places.includes(place));
        if (activeTab === 'fish') {
            const note = el('p', '海滨垂钓区与码头栈桥免费提供普通竿。综合商店的轻量海竿能提高上钩概率。', 'collection-note');
            wrap.appendChild(note);
            wrap.appendChild(buildTable(items, false));
        } else if (activeTab === 'nature') {
            const note = el('p', '在港区公园和海滨休闲区观察鸟类、昆虫和花卉。每次观察中，同一物种只记录一次。', 'collection-note');
            wrap.appendChild(note);
            wrap.appendChild(buildTable(items, true));
        } else if (activeTab === 'pieces') {
            wrap.appendChild(el('p', '在公园凉亭、各阵营活动室或娱乐中心的唱歌房练习。每小时换曲，亲自演奏累计 20 分钟即可学会，100 分钟满熟练度。旁听不计练习。', 'collection-note'));
            wrap.appendChild(buildTable(items, false));
        } else if (activeTab === 'records') {
            wrap.appendChild(el('p', '每项保留首次完成和最高分。单人过关与比赛获胜都计入胜场，中止不计。', 'collection-note'));
            wrap.appendChild(buildTable(items, false));
        } else {
            const note = el('p', '在娱乐中心的游戏厅抓取玩偶。送出玩偶后仍保留收藏记录。', 'collection-note');
            wrap.appendChild(note);
            const grid = el('div', null, 'collection-plush-grid');
            items.forEach((plush, index) => {
                const known = plush.count > 0;
                const card = el('div', null, 'collection-plush-card');
                const iconWrap = el('div', null, 'collection-plush-icon');
                const canvas = plushIcon(plush.id);
                if (!known) canvas.classList.add('collection-plush-silhouette');
                iconWrap.appendChild(canvas);
                card.appendChild(iconWrap);
                card.appendChild(el('div', known ? plush.name : `第 ${index + 1} 项 · ???`, 'collection-plush-name'));
                card.appendChild(el('div', `数量：${plush.count}`, 'collection-plush-meta'));
                card.appendChild(el('div', `首次：${known ? formatMinute(plush.first_minute) : '—'}`, 'collection-plush-meta'));
                card.appendChild(goalButton(plush));
                grid.appendChild(card);
            });
            wrap.appendChild(grid);
        }

        panel.appendChild(wrap);
        tabButtons[activeTab].focus();
    };

    render();
}
