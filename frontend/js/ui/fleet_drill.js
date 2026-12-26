// 港区演习独立运行。客户端只控制推进节奏，不计算伤害或判定胜负。
import { call } from '../api.js';
import { action, node } from './port_controls.js';
import { setGameImage } from './game_media.js';

const button = (text, fn, primary = false) => action(text, fn, primary ? 'port-btn port-primary' : 'port-btn');
const metric = (label, value) => {
    const part = node('span', 'fd-metric', label + ' ');
    part.append(node('b', '', value));
    return part;
};
function description(skill) {
    return skill.effect + (skill.effect.endsWith('的') ? ' ' : skill.value > 0 ? ' +' : ' ') + skill.value + '%' +
        (skill.duration ? ' · 持续 ' + skill.duration + ' 秒' : '') +
        (skill.cooldown ? ' · 冷却 ' + skill.cooldown + ' 秒' : '');
}
function portrait(ship, lazy = false) {
    const el = node('span', 'fd-symbol', ship.type);
    if (ship.avatar) {
        const img = node('img');
        img.alt = '';
        if (lazy) img.loading = 'lazy';
        img.onerror = () => img.remove();
        setGameImage(img, ship.avatar);
        el.append(img);
    }
    return el;
}

async function openDrill() {
    if (document.querySelector('.fleet-drill')) return;
    const dialog = node('dialog', 'fleet-drill');
    dialog.setAttribute('aria-label', '舰队演习');
    const top = node('header', 'fd-top');
    const body = node('div', 'fd-body', '正在读取编队……');
    const note = node('div', 'fd-note');
    note.setAttribute('role', 'status');
    const foot = node('footer', 'fd-foot');
    dialog.append(top, body, note, foot);
    document.body.append(dialog);
    dialog.showModal();
    let state, ids = [], drill, roster, section = 'fleet', keyword = '', filter = '全部';
    let timer, auto = false, speed = 2, busy = false, confirmLeave = false;
    let arena;

    function stop() {
        clearTimeout(timer);
        auto = false;
    }
    function close() {
        stop();
        dialog.close();
        dialog.remove();
    }
    function schedule() {
        clearTimeout(timer);
        if (auto && !busy && dialog.open && state.battle && !state.battle.result) {
            timer = setTimeout(() => send('tick'), 1000 / speed);
        }
    }
    function quit() {
        if (busy) return;
        if (!state?.battle) return close();
        if (state.battle.result) return send('leave', {}, '关闭');
        stop();
        confirmLeave = true;
        render();
    }
    dialog.oncancel = e => {
        e.preventDefault();
        if (confirmLeave) {
            confirmLeave = false;
            render();
        } else if (auto) {
            stop();
            render();
        } else quit();
    };
    dialog.onkeydown = e => {
        e.stopPropagation();
        if (e.key === 'Enter' && e.repeat) e.preventDefault();
    };

    function readState(data, keepDraft = false) {
        state = data;
        if (!state.battle) {
            roster = new Map(state.roster.map(s => [s.id, s]));
            if (!keepDraft) {
                ids = [...state.formation];
                drill = state.drill;
            }
        }
    }
    async function send(operation, args = {}, mode = '') {
        if (busy || !dialog.open) return;
        clearTimeout(timer);
        busy = true;
        note.textContent = '';
        try {
            const reply = await call('battle_manager', 'execute', operation, { ...args, revision: state.revision });
            readState(reply.state, ['learn', 'reset'].includes(operation));
            if (!reply.ok) {
                stop();
                note.textContent = reply.message;
            } else if (operation === 'start') {
                auto = mode === '自动';
                body.scrollTop = 0;
            } else if (operation === 'leave') {
                stop();
                confirmLeave = false;
                if (mode === '关闭') return close();
                section = 'fleet';
            } else if (operation === 'formation') note.textContent = '编队已记录，将随游戏存档保存。';
            else if (operation === 'learn') note.textContent = '已学会「' + state.skills[args.key].name + '」。';
            else if (operation === 'reset') note.textContent = '已退回战术点，保留两项初始指令。';
            if (state.battle?.result) stop();
            render();
        } catch (err) {
            stop();
            note.textContent = '演习同步失败，请重新读取。' + err.message;
            foot.replaceChildren(button('重新读取', load), button('关闭窗口', close));
        } finally {
            busy = false;
            schedule();
        }
    }
    async function load() {
        if (busy) return;
        busy = true;
        try {
            readState(await call('battle_manager', 'snapshot'));
            note.textContent = '';
            render();
        } catch (err) {
            body.textContent = '暂时无法读取演习。' + err.message;
            foot.replaceChildren(button('重试', load), button('返回港区', close));
        } finally { busy = false; }
    }

    function render() {
        const active = state.battle;
        const xp = state.rank >= state.max_rank ? '满级' : state.xp + ' / ' + state.step;
        top.replaceChildren(node('strong', 'fd-title', '舰队演习'),
            node('span', 'fd-commander', state.name + '　指挥 Lv.' + state.rank),
            metric('经验', xp), metric('全队伤害', '+' + state.bonus + '%'), metric('战术点', state.points));
        if (active) return renderBattle(active);
        arena = null;
        const nav = node('div', 'fd-tabs');
        for (const [key, label] of [['fleet', '舰队编成'], ['skills', '指挥战术']]) {
            const t = button(label, () => {
                if (busy) return;
                section = key;
                note.textContent = '';
                render();
                body.scrollTop = 0;
            });
            t.setAttribute('aria-pressed', String(section === key));
            nav.append(t);
        }
        top.append(nav);
        body.replaceChildren();
        foot.replaceChildren(button('返回港区', quit));
        if (section === 'skills') renderSchool();
        else renderFleet();
    }

    function renderSchool() {
        body.append(node('p', 'fd-tip', '每场胜利获得 3 点指挥经验，平局 2 点，战败 1 点。每升一级，全队伤害增加 ' +
            state.per_rank + '%，获得 1 战术点。初始指令免费，其余各需 1 点。'));
        for (const active of [true, false]) {
            body.append(node('h3', '', active ? '主动指令 · 战斗中手动发动' : '被动战术 · 学习后自动生效'));
            const list = node('div', 'fd-school');
            for (const [key, skill] of Object.entries(state.skills)) {
                if (Boolean(skill.cooldown) !== active) continue;
                const known = state.learned.includes(key), locked = state.rank < skill.rank;
                const row = node('div', 'fd-lesson');
                const info = node('div');
                info.append(node('strong', '', skill.name), node('small', '', description(skill)));
                const learn = button(known ? '已习得' : locked ? 'Lv.' + skill.rank + ' 解锁' : '学习 · 1 点',
                    () => send('learn', {key}));
                learn.disabled = known || locked || !state.points;
                row.append(info, learn);
                list.append(row);
            }
            body.append(list);
        }
        const reset = button('重置并退回战术点', () => send('reset'));
        reset.disabled = state.learned.length <= 2;
        foot.append(reset, button('返回编队', () => { section = 'fleet'; render(); }, true));
    }

    function renderFleet() {
        const options = node('div', 'fd-line');
        const select = node('select');
        select.setAttribute('aria-label', '演习难度');
        for (const [key, entry] of Object.entries(state.drills)) select.add(new Option(entry.name, key));
        select.value = drill;
        const info = node('span', 'fd-tip', state.drills[drill].level);
        select.onchange = () => { drill = select.value; info.textContent = state.drills[drill].level; };
        options.append(select, info);
        const formation = node('div', 'fd-fleet');
        const tools = node('div', 'fd-line');
        const search = node('input');
        search.type = 'search';
        search.placeholder = '搜索舰名或舰种';
        search.setAttribute('aria-label', search.placeholder);
        search.value = keyword;
        search.oninput = () => { keyword = search.value; refresh(); };
        const filters = node('div', 'fd-tabs');
        const list = node('div', 'fd-list');
        const count = node('span', 'fd-tip');
        tools.append(search, filters, count);
        const assign = next => { if (!busy) { ids = next; note.textContent = ''; refresh(); } };
        tools.append(button('推荐编队', () => assign([...state.recommended])), button('清空', () => assign([])));
        const rowIds = row => ids.filter(id => roster.get(id).row === row);
        const submit = (op, mode) => send(op, {ids, drill}, mode);
        const save = button('保存编队', () => submit('formation'));
        const manual = button('单步开战', () => submit('start', '单步'));
        const start = button('自动交战', () => submit('start', '自动'), true);
        foot.append(save, manual, start);
        body.append(options, formation, tools, list, node('p', 'fd-tip',
            '每排 1～3 艘，按选择顺序站位。点已选舰娘可移除。缺少整排舰种时临时借用教练舰。演习免费，不消耗石油、体力或港区时间。'));
        function refresh() {
            const rows = Object.keys(state.rows);
            formation.replaceChildren();
            for (const row of rows) {
                const selected = rowIds(row);
                const group = node('div', 'fd-group');
                const title = node('div', 'fd-row-title', row);
                title.append(node('small', '', selected.length + ' / ' + state.capacity));
                group.append(title);
                const slots = node('div', 'fd-slots');
                for (let i = 0; i < state.capacity; i++) {
                    const ship = roster.get(selected[i]);
                    if (!ship) {
                        slots.append(node('span', 'fd-empty', '空位 ' + (i + 1)));
                        continue;
                    }
                    const slot = action('', () => assign(ids.filter(id => id !== ship.id)), 'fd-pick');
                    slot.title = '移除' + ship.name;
                    slot.append(portrait(ship), shipLabel(ship));
                    slots.append(slot);
                }
                group.append(slots);
                formation.append(group);
            }
            filters.replaceChildren(...['全部', ...rows].map(row => {
                const btn = button(row, () => { filter = row; refresh(); });
                btn.setAttribute('aria-pressed', String(row === filter));
                return btn;
            }));
            const shown = [...roster.values()].filter(ship => (filter === '全部' || filter === ship.row) &&
                (ship.name + ship.type).toLowerCase().includes(keyword.trim().toLowerCase()));
            count.textContent = shown.length + ' 艘';
            const scroll = list.scrollTop;
            list.replaceChildren();
            for (const ship of shown) {
                const picked = ids.includes(ship.id);
                const btn = action('', () => assign(picked ? ids.filter(id => id !== ship.id) : [...ids, ship.id]), 'fd-pick');
                btn.setAttribute('aria-pressed', String(picked));
                btn.disabled = !picked && rowIds(ship.row).length >= state.capacity;
                btn.title = btn.disabled ? ship.row + '已满，请先移除一艘' : ship.name;
                btn.append(portrait(ship, true), shipLabel(ship), node('small', '', picked ? '已选' : ship.row));
                list.append(btn);
            }
            if (!shown.length) list.append(node('span', 'fd-tip', '没有匹配的舰娘。'));
            list.scrollTop = scroll;
            save.disabled = start.disabled = manual.disabled = rows.some(row => !rowIds(row).length);
        }
        refresh();
    }

    function shipLabel(ship) {
        const label = node('span', 'fd-ship-name', ship.name);
        label.append(node('small', '', ship.type + '　Lv.' + ship.level));
        return label;
    }

    function renderBattle(b) {
        if (!arena) {
            arena = createArena();
            body.replaceChildren(arena.root);
        }
        arena.update(b);
    }

    function createArena() {
        const root = node('div', 'fd-arena');
        const status = node('div', 'fd-line fd-status');
        const foes = node('div', 'fd-fleet fd-foes');
        const allies = node('div', 'fd-fleet');
        const commands = node('div', 'fd-orders');
        const log = node('div', 'fd-log');
        log.setAttribute('aria-label', '交战记录，最新在前');
        const totals = node('div', 'fd-line');
        const cells = new Map(), orders = new Map();
        function mount(team, host, hostile) {
            // 敌方后排在最上方，两队前排隔着中线相对。
            for (const row of hostile ? ['后排', '前排'] : ['前排', '后排']) {
                const group = node('div', 'fd-group');
                const label = (hostile ? '敌' : '我') + row[0];
                group.append(node('div', 'fd-row-title', label));
                group.setAttribute('role', 'group');
                group.setAttribute('aria-label', label);
                const slots = node('div', 'fd-slots');
                for (const ship of team.filter(s => s.row === row)) {
                    const cell = hostile ? action('', () => send('aim', {key: state.battle.focus === ship.id ? null : ship.id}), 'fd-unit')
                        : node('div', 'fd-unit');
                    const name = node('strong', '', ship.name);
                    const meta = node('small', '', (hostile ? '' : ship.type + ' ') + 'Lv.' + ship.level + ' · ' + ship.kind);
                    const hp = node('span', 'fd-hp'), hpBar = node('meter'), reload = node('progress');
                    hpBar.max = ship.max_hp;
                    hpBar.setAttribute('aria-label', ship.name + '耐久');
                    reload.max = 100;
                    reload.setAttribute('aria-label', ship.name + '装填');
                    const effect = node('span', 'fd-effect');
                    const info = node('div', 'fd-vitals');
                    const identity = node('div', 'fd-identity');
                    const values = node('div', 'fd-values');
                    identity.append(name, meta);
                    values.append(hp, effect);
                    info.append(identity, values, hpBar, reload);
                    const icon = hostile ? node('span', 'fd-enemy-symbol') : portrait(ship);
                    icon.setAttribute('aria-hidden', 'true');
                    cell.append(icon, info);
                    cell.title = ship.name + ' · ' + meta.textContent + ' · 每秒装填 ' + Number(ship.rate.toFixed(1)) + '%';
                    cells.set(ship.id, {cell, hp, hpBar, reload, effect, hostile});
                    slots.append(cell);
                }
                group.append(slots);
                host.append(group);
            }
        }
        mount(state.battle.enemies, foes, true);
        mount(state.battle.allies, allies, false);
        for (const key of state.learned.filter(k => state.battle.active[k])) {
            const skill = state.skills[key];
            const btn = button('', () => send('cast', {key}));
            const label = node('small');
            btn.append(node('strong', '', skill.name), label);
            btn.title = description(skill);
            btn.dataset.order = key;
            orders.set(key, {btn, label});
            commands.append(btn);
        }
        const pause = button('', () => {
            auto = !auto;
            note.textContent = '';
            render();
            schedule();
        }, true);
        const step = button('推进 1 秒', () => send('tick'));
        const rate = button('', () => { speed = speed === 4 ? 1 : speed * 2; render(); schedule(); });
        const withdraw = button('撤退', quit);
        const help = node('p', 'fd-tip', '点选敌舰集火，再点取消。先击破前排。蓝条为装填，每秒可下达一次指令，自动交战时也可下令。');
        const divide = node('div', 'fd-midline');
        root.append(status, foes, divide, allies, commands, help, totals, log);
        foot.replaceChildren(withdraw, rate, step, pause);
        function update(b) {
            root.inert = confirmLeave;
            status.replaceChildren(node('strong', 'fd-title', b.result || (auto ? '自动交战' : '已暂停')),
                node('span', '', state.drills[state.drill].name),
                metric('演习时间', b.elapsed + ' / ' + b.limit + ' 秒'),
                b.result ? metric('我方存活', b.allies.filter(s => s.hp).length + ' / ' + b.allies.length) :
                    metric('集火', b.enemies.find(s => s.id === b.focus)?.name || '自动选敌'));
            for (const ship of [...b.allies, ...b.enemies]) {
                const {cell, hp, hpBar, reload, effect, hostile} = cells.get(ship.id);
                cell.classList.toggle('fd-out', !ship.hp);
                if (hostile) {
                    cell.disabled = Boolean(b.result) || !b.targets.includes(ship.id);
                    cell.setAttribute('aria-pressed', String(ship.id === b.focus));
                }
                hp.textContent = ship.hp ? ship.hp + ' / ' + ship.max_hp : '已退场';
                hpBar.value = ship.hp;
                reload.value = ship.hp ? ship.meter : 0;
                effect.className = 'fd-effect' + (ship.healed ? ' fd-repaired' : '');
                effect.textContent = b.result ? '伤害 ' + ship.damage : ship.healed ? '+' + ship.healed :
                    ship.hit ? '−' + ship.hit : ship.id === b.focus ? '集火' : '';
            }
            for (const [key, order] of Object.entries(b.active)) {
                const {btn, label} = orders.get(key);
                btn.disabled = Boolean(order.reason) || Boolean(b.result);
                const skill = state.skills[key];
                label.textContent = order.duration ? '生效 ' + order.duration + ' 秒' :
                    order.remaining ? '冷却 ' + order.remaining + ' 秒' : order.reason ||
                    (skill.value > 0 ? '+' : '') + skill.value + '%' + (skill.duration ? ' · ' + skill.duration + ' 秒' : ' · 即时');
            }
            const sum = team => team.reduce((total, s) => total + s.damage, 0);
            totals.replaceChildren(metric('造成伤害', sum(b.allies)), metric('承受伤害', sum(b.enemies)), metric('实际恢复', b.recovery));
            log.replaceChildren(...[...b.log].reverse().map(text => node('div', '', text)));
            pause.textContent = auto ? '暂停' : '自动交战';
            step.disabled = auto;
            rate.textContent = '速度 ×' + speed;
            if (b.result) {
                commands.hidden = help.hidden = true;
                foot.replaceChildren(button('返回港区', quit), button('返回编队', () => send('leave'), true));
            } else if (confirmLeave) {
                foot.replaceChildren(node('span', '', '撤退不获得指挥经验。'),
                    button('确认撤退', () => send('leave')),
                    button('继续演习', () => { confirmLeave = false; render(); }, true));
            } else if (!foot.contains(pause)) {
                foot.replaceChildren(withdraw, rate, step, pause);
            }
        }
        return {root, update};
    }
    await load();
}

document.getElementById('open_drill').addEventListener('click', openDrill);
