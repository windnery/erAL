// 海域弹窗只提交选择与已经看过的油耗，资格、奖励和时间都取自服务端。
import { call } from '../api.js';
import { action, confirmCost, node } from './port_controls.js';
import { setGameImage } from './game_media.js';
import { appendPresentationText } from './presentation.js';
import { seaChart } from './sea_chart.js';
import { openSeaBattle } from './fleet_drill.js';
import { openBlueprints } from './blueprints.js';
import { openFleetLoadout } from './fleet_loadout.js';

const btn = (label, fn, primary = false) => action(label, fn, 'port-btn' + (primary ? ' port-primary' : ''));
const heading = text => node('h3', '', text);
const hint = text => node('p', 'sr-hint', text);
const pad = n => String(n).padStart(2, '0');
function gameTime(now) {
    return '第 ' + (Math.floor(now / 1440) + 1) + ' 天　' + pad(Math.floor(now / 60) % 24) + ':' + pad(now % 60);
}
function resource(label, id, amount) {
    const part = node('span', 'sr-wallet sr-' + id);
    const symbol = document.getElementById(id)?.parentElement?.querySelector('svg');
    if (symbol) part.append(symbol.cloneNode(true));
    part.append(node('span', '', label + ' ' + amount));
    return part;
}
function stat(name, value, tone = '') {
    const row = node('div', 'sr-stat');
    row.append(node('span', '', name), node('b', tone, value));
    return row;
}
function victoryLoot(state) {
    const {min, max} = state.victory_money;
    const funds = min === max ? String(min) : min + '～' + max;
    return '资金 ' + funds + '　' + (state.random_design ? '随机蓝色图纸 ×1' : '装备图纸 ×3');
}
function firstClearLoot({money, oil, cubes}) {
    return '资金 ' + money + '　石油 ' + oil + '　心智魔方 ' + cubes;
}
function gauge(label, amount, max, tone) {
    const track = node('div', 'sr-track ' + tone);
    const fill = node('div');
    fill.style.width = (amount / max * 100) + '%';
    track.setAttribute('role', 'meter');
    track.setAttribute('aria-label', label);
    track.setAttribute('aria-valuemin', '0');
    track.setAttribute('aria-valuemax', String(max));
    track.setAttribute('aria-valuenow', String(amount));
    track.append(fill);
    return track;
}

function fleetLine(state, change, editGear) {
    const team = node('section', 'sr-team');
    const title = node('div', 'sr-team-title');
    title.append(heading('出击编队'),
        node('span', 'sr-hint', state.quote.cost ? state.formation.length + ' 艘 · ' + state.quote.cost + ' 石油 · 点舰娘换装' : '编队待补齐'),
        btn('调整编队', change));
    team.append(title);
    for (const row of state.rows) {
        const units = node('div', 'sr-units');
        units.append(node('span', 'sr-label', row));
        const ships = state.formation.map(k => state.roster.find(s => s.id === k)).filter(s => s?.row === row);
        for (let i = 0; i < state.capacity; i++) {
            const ship = ships[i];
            const card = action('', ship ? () => editGear(ship.id) : change, 'sr-unit');
            if (ship) {
                const image = node('span', 'fd-symbol', ship.type);
                if (ship.avatar) {
                    const avatar = node('img');
                    avatar.alt = '';
                    avatar.onerror = () => avatar.remove();
                    setGameImage(avatar, ship.avatar);
                    image.append(avatar);
                }
                const desc = node('span', 'sr-unit-name', ship.name);
                desc.append(node('small', '', ship.type + ' · Lv.' + ship.level));
                card.append(image, desc);
                card.title = ship.name + ' · ' + ship.type + ' Lv.' + ship.level + ' · 油耗 ' + ship.oil + ' · 更换舰装';
                card.setAttribute('aria-label', card.title);
                card.setAttribute('aria-haspopup', 'dialog');
            } else {
                card.classList.add('sr-empty');
                card.textContent = '＋';
                card.setAttribute('aria-label', '选择' + row + '舰娘');
            }
            units.append(card);
        }
        team.append(units);
    }
    return team;
}

function showRecord(state) {
    const dialog = node('dialog', 'port-panel sr-log');
    dialog.setAttribute('aria-label', '本次行动记录');
    dialog.append(node('h3', '', state.summary.title));
    for (const line of state.summary.lines) dialog.append(node('p', '', line));
    if (state.notices.length) {
        dialog.append(heading('港区动态'));
        for (const text of state.notices) {
            const line = node('p');
            appendPresentationText(line, text);
            dialog.append(line);
        }
    }
    dialog.onkeydown = e => e.stopPropagation();
    const close = () => { dialog.close(); dialog.remove(); };
    dialog.oncancel = e => { e.preventDefault(); close(); };
    dialog.append(btn('返回海图', close));
    document.body.append(dialog);
    dialog.showModal();
}

export async function openSeaMap(refresh, initialTab = 'sortie') {
    if (document.querySelector('.sea-console')) return;
    const dialog = node('dialog', 'sea-console');
    dialog.setAttribute('aria-label', '海域开拓');
    const header = node('header', 'sr-header');
    const body = node('div', 'sr-body');
    const left = node('div', 'sr-left');
    const chart = node('div', 'sr-chart-frame');
    const info = node('section', 'sr-info');
    const foot = node('footer', 'sr-foot');
    const note = node('div', 'sr-note', '正在读取海图……');
    note.setAttribute('role', 'status');
    const tools = node('div', 'sr-tools');
    foot.append(note, tools);
    left.append(chart);
    body.append(left, info);
    dialog.append(header, body, foot);
    document.body.append(dialog);
    dialog.showModal();
    let state, busy = false, tab = initialTab, edited = false;
    // 尚未出击的选择只保留在当前窗口。换编队、切关或合成返回时仍按本关掉落表核对。
    const selectedDesigns = new Map();

    function close() {
        if (busy || !dialog.open || state?.battle) return;
        // WebView 转入后台可能延迟派发 close 事件，直接更新港区状态。
        dialog.close();
        dialog.remove();
        if (edited || state?.port_choice) refresh?.();
    }
    dialog.oncancel = e => { e.preventDefault(); close(); };
    dialog.onkeydown = e => {
        e.stopPropagation();
        if (e.key === 'Enter' && e.repeat) e.preventDefault();
    };

    async function sync(fn, auto = false, focus = '') {
        if (busy || !dialog.open) return;
        busy = true;
        dialog.setAttribute('aria-busy', 'true');
        try {
            const result = await fn();
            if (!result) return;
            state = result.state || result;
            const error = result.ok === false ? result.message : '';
            if (state.battle) {
                edited = true;
                // 只有本窗口刚刚成功发起的出击才自动推进。另一窗口的战斗先停下来确认。
                state = await openSeaBattle(state, {auto: auto && result.ok === true, notice: error})
                    || await call('sea_manager', 'snapshot');
                if (state.battle) throw Error('请重新连接未结束的战斗。');
                selectedDesigns.delete(state.stage.id);
            }
            const pending = selectedDesigns.get(state.stage.id);
            if (!state.random_design && pending && state.designs.some(row => row.id === pending)) state.design_target = pending;
            render(error);
            if (focus) dialog.querySelector(focus)?.focus({preventScroll: true});
        } catch (err) {
            note.textContent = '海图同步失败。' + err.message;
            tools.replaceChildren(btn('重新读取', () => load()), btn('返回港区', close));
        } finally {
            busy = false;
            dialog.removeAttribute('aria-busy');
        }
    }
    function load(id, focus = '') {
        return sync(() => call('sea_manager', 'snapshot', id ?? null), false, focus);
    }
    function select(id, page = tab) {
        if (busy) return;
        tab = page;
        return load(id, '[data-zone-id="' + id + '"]');
    }
    function send(op, args = {}, auto = false) {
        edited = true;
        return sync(() => call('sea_manager', 'execute', op, {
            stage_id: state.stage.id, revision: state.revision, ids: state.formation,
            cost: state.quote.cost, ...args,
        }), auto);
    }
    async function changeFleet() {
        if (busy) return;
        const {pickSeaFleet} = await import('./sea_fleet.js');
        let latest;
        const ids = await pickSeaFleet(state, async () => {
            edited = true;
            latest = null;
            latest = await call('sea_manager', 'snapshot', state.stage.id);
            return latest;
        });
        // 即使取消编队，也要刷新已换上的舰装和护航判定。没有换装时仍用打开时的版本号。
        if (latest === null) return load(state.stage.id);
        if (latest) await sync(() => latest);
        if (ids) await send('formation', {ids});
    }
    async function editGear(shipId) {
        if (busy || !await openFleetLoadout(null, shipId)) return;
        edited = true;
        await load(state.stage.id);
    }
    async function confirm(op, label, text, minutes, args = {}) {
        if (busy) return;
        if (op === 'start' || op === 'sweep') {
            text += '\n\n每次胜利　' + victoryLoot(state);
            const target = !state.random_design && state.designs.find(row => row.id === state.design_target);
            if (target) {
                args.design_target = target.id;
                text += '\n其中' + target.name + '图纸至少 ' + target.target_yield + ' 张。';
            }
            if (state.first_clear) text += '\n首通额外　' + firstClearLoot(state.first_clear);
            if (state.upgrade_parts) text += '\n强化部件　' + state.upgrade_parts.regular;
            if (state.upgrade_parts?.daily) text += '\n今日首胜　' + state.upgrade_parts.daily;
        }
        const tired = state.fatigue[minutes] || 0;
        if (tired) {
            text += '\n疲倦将消耗体力、气力各 ' + tired + '。';
            if (tired >= state.stamina) text += ' 体力将耗尽，随后会强制休息并结算当日工作。';
        }
        if (await confirmCost(text, label)) await send(op, args, op === 'start');
    }
    function fleetWarning(panel) {
        if (state.quote.ok) return;
        panel.append(node('p', 'sr-warn', state.quote.message));
        if (state.can_rescue) {
            const amount = state.quote.cost - state.oil;
            panel.append(btn('近岸救援 · 补 ' + amount + ' 油', () =>
                confirm('rescue', '申请救援', '用时 ' + state.minutes.rescue +
                    ' 分钟，补足这支编队的一次油耗。起步阶段每天限一次。', state.minutes.rescue)));
        } else if (!state.quote.cost) {
            const missing = Object.entries(state.missing_rows);
            if (missing.length) {
                for (const [row, types] of missing) panel.append(hint(row + '可用舰种为' + types.join('、') + '。'));
                panel.append(hint(state.tickets ? '返回港区 → 造船 → 立即建造。剩余 ' + state.tickets
                    + ' 张券，建造结果随机。' : '返回港区 → 造船，可先查看各建造池的舰种。'));
            } else panel.append(hint('每排需要 1～3 艘已入港舰娘。请调整编队，演习教练舰无法出海。'));
        } else {
            panel.append(hint(state.rate ? '前往「资源岛」查看储油，或等待生产。' :
                '先在 1-1 建立开采点。若该海域尚有危险且缺油，每天可申请一次近岸救援。'));
        }
    }
    async function designs(key = null) {
        if (busy || state.port_choice) return;
        const id = state.stage.id;
        let reload = false;
        await openBlueprints(() => { reload = true; }, key);
        if (reload) {
            edited = true;
            await load(id);
        }
    }

    function designSelector(panel) {
        if (state.random_design || !state.designs.length) return;
        const label = node('label', 'sr-design-target');
        const picker = node('select');
        picker.setAttribute('aria-label', '目标图纸');
        for (const row of state.designs) {
            const option = node('option', '', row.name + '　' + row.pieces + '/' + row.count);
            option.value = row.id;
            option.selected = state.design_target === row.id;
            picker.append(option);
        }
        const detail = hint('');
        function describe() {
            const row = state.designs.find(r => r.id === picker.value);
            state.design_target = row.id;
            detail.textContent = row.target_yield === 1
                ? '胜利获得目标金图 1 张，另有普通舰队图纸 2 张。'
                : '胜利获得目标图纸 2 张，另有旗舰图纸 1 张。';
        }
        picker.onchange = () => {
            selectedDesigns.set(state.stage.id, picker.value);
            describe();
        };
        describe();
        label.append(node('span', '', '目标图纸'), picker);
        panel.append(label, detail);
    }

    function showDrops(panel) {
        const supplies = state.drops.filter(row => row.count);
        const title = node('div', 'sr-design-head');
        title.append(heading(state.random_design ? '下列图纸随机掉落一张' : '装备图纸'),
            action('图纸仓库', () => designs(), 'sr-detail'));
        panel.append(title);
        if (state.designs.length) {
            const pool = node('div', 'sr-design-pool');
            for (const row of state.designs) {
                const link = action('', () => designs(row.id), 'sr-design-row');
                link.dataset.rarity = row.rarity;
                link.append(node('span', '', row.name),
                    node('span', row.pieces >= row.count ? 'sr-mint' : '', row.pieces + '/' + row.count));
                link.title = row.rarity + ' · 点击查看合成条件和来源';
                pool.append(link);
            }
            panel.append(pool);
        }
        if (supplies.length) {
            const rewards = node('div', 'sr-drops');
            for (const r of supplies) {
                const item = stat(r.name, '+' + r.count, 'sr-mint');
                item.title = '仓库已有 ' + r.owned;
                rewards.append(item);
            }
            panel.append(heading('今日首胜 · 研发原料'), rewards);
        } else if (state.supplies_claimed) panel.append(hint('本关今日首胜已领，胜利仍可获得资金、图纸和常规强化部件。'));
    }

    function intelligence(panel) {
        const s = state.stage;
        if (!s.open) {
            const first = state.zones.find(z => !z.cleared && z.open);
            panel.append(heading('航路尚未开通'), hint('通关 ' + s.previous + ' 后可在这里出击。'));
            if (first) panel.append(btn('前往 ' + first.id, () => select(first.id, 'sortie'), true));
            return;
        }
        panel.append(stat('每次胜利', victoryLoot(state), 'sr-mint sr-loot'));
        if (state.upgrade_parts) panel.append(stat('强化部件', state.upgrade_parts.regular, 'sr-mint sr-loot'));
        if (state.upgrade_parts?.daily) panel.append(stat('今日首胜', state.upgrade_parts.daily, 'sr-amber sr-loot'));
        if (state.first_clear) panel.append(stat('首通额外', firstClearLoot(state.first_clear), 'sr-amber sr-loot'));
        const waves = node('div', 'sr-waves');
        for (let i = 1; i <= s.waves; i++) {
            waves.append(node('span', i === s.waves ? 'sr-boss' : '', i === s.waves ? '旗舰' : '第 ' + i + ' 波'));
        }
        panel.append(waves, stat('普通舰队', 'Lv.' + s.level + ' × ' + (s.waves - 1) + ' 波'),
            stat('敌方旗舰', s.boss + '　Lv.' + s.boss_level, 'sr-amber'));
        if (s.level_hint) panel.append(hint(s.level_hint));
        if (s.island) panel.append(stat('资源岛', s.island.name, 'sr-mint'));
        designSelector(panel);
        if (s.island && s.danger === 0 && s.island.status !== 'built') {
            panel.append(btn(s.island.status === 'occupied' ? '前往建井' : '前往占领资源岛', () => switchTab('island'), true));
        }
        fleetWarning(panel);
        const minutes = state.minutes.start;
        const cost = state.quote.cost;
        const text = s.id + ' ' + s.name + ' · 用时 ' + minutes + ' 分钟\n出发时先消耗 ' + cost +
            ' 石油，剩余 ' + (state.oil - cost) + '。\n战败或撤退不退还消耗。';
        const commands = node('div', 'sr-actions');
        const start = btn('出击', () => confirm('start', '确认出击', text, minutes), !s.cleared);
        start.disabled = !state.quote.ok;
        commands.append(start);
        if (s.cleared) {
            const sweep = btn('扫荡', () => confirm('sweep', '确认扫荡', text + '\n自动战斗不会使用主动战术。', minutes), true);
            sweep.disabled = !state.quote.ok;
            commands.append(sweep);
        }
        const launch = node('div', 'sr-launch');
        launch.append(hint(cost ? cost + ' 石油 · ' + minutes + ' 分钟' : '编队后核算油耗'), commands);
        if (!s.cleared) panel.append(hint('击破旗舰后开放扫荡、护航与贸易。'));
        else panel.append(hint(s.danger ? '每次胜利继续降低危险度。扫荡按实际战力结算，可能战败。' :
            '海域安全，护航和贸易已享受最高加成。'));
        showDrops(panel);
        panel.append(launch);
    }

    function escorts(panel) {
        const s = state.stage;
        if (!s.cleared) {
            const last = state.zones.filter(z => z.cleared).at(-1);
            panel.append(heading('待开通航线'), hint('击破本海域旗舰后，可护送船团往返于港区和人类都市。'));
            panel.append(last ? btn('前往已开通的 ' + last.id, () => select(last.id), true)
                : btn('查看作战情报', () => switchTab('sortie'), true));
            return;
        }
        panel.append(hint('每天限接一单，按出发日计算。以编队当前属性判定，达标即可完成。计入游戏时间，港内作息照常。'));
        if (state.escort_done) panel.append(node('p', 'sr-mint', '今天已完成护航，明天可再接单。'));
        fleetWarning(panel);
        for (const c of state.contracts) {
            const row = node('div', 'sr-contract');
            const main = node('div');
            const reward = '资金 +' + c.money + (c.diamonds ? '　钻石 +' + c.diamonds : '');
            const clock = c.minutes / 60 + ' 小时';
            main.append(node('strong', '', c.name + ' · ' + c.term),
                node('small', 'sr-hint', c.difficulty + '　' + clock +
                    (state.quote.cost ? '　石油 −' + state.quote.cost : '　待编队')),
                node('small', c.ok ? 'sr-mint' : 'sr-amber', c.label + ' ' + c.current + ' / ' + c.required +
                    (c.ok ? '　达标' : '　差 ' + c.gap)), node('span', '', reward));
            const start = btn('护航', () => confirm('escort', '确认护航',
                s.id + ' · ' + c.name + '，用时 ' + clock + '，消耗 ' + state.quote.cost + ' 石油，获得' +
                reward + '。将使用今天的护航次数。', c.minutes, {contract: c.id}));
            start.disabled = !c.ok || !state.quote.ok || state.escort_done;
            start.setAttribute('aria-label', '承接' + c.name);
            row.append(main, start);
            panel.append(row);
        }
        panel.append(hint('海域越安全，护航资金越多。长期委托另得 1 钻石。'));
    }

    function industry(panel) {
        const s = state.stage, island = s.island;
        if (!island) panel.append(hint(s.known ? '本海域没有资源岛。' : '通关上一海域后可查看资源岛情报。'));
        else {
            panel.append(heading(island.name + ' · 石油开采点'));
            if (island.status === 'built') {
                panel.append(stat('储油', island.stored + ' / ' + island.capacity, 'sr-mint'),
                    gauge('储油', island.stored, island.capacity, 'sr-mint'),
                    hint('每小时产油 ' + island.rate + '，满罐暂停。可在下方收取所有岛屿的储油。'));
            } else if (s.danger > 0) {
                panel.append(hint('先清剿至危险度 0，才可安全登岛。'),
                    btn('前往清剿', () => switchTab('sortie'), true));
            } else if (island.status === 'unclaimed') {
                panel.append(btn('占领资源岛 · ' + state.minutes.occupy + ' 分钟', () =>
                    confirm('occupy', '确认占领', '登上' + island.name + '，用时 ' +
                        state.minutes.occupy + ' 分钟。占领后可以建井。', state.minutes.occupy), true));
            } else {
                const cost = island.cost + ' 资金 · ' + state.minutes.build + ' 分钟';
                const build = btn('建立开采点', () => confirm('build', '确认建设', '在' + island.name +
                    '建立开采点，消耗 ' + cost + '。建成后每小时产油 ' + island.rate + '。', state.minutes.build), true);
                build.disabled = island.cost > state.money;
                panel.append(hint(cost + '，每小时产油 ' + island.rate + '。'), build);
                if (build.disabled) panel.append(hint('资金还差 ' + (island.cost - state.money) + '。'));
            }
        }
        panel.append(heading('已发现的资源岛'));
        const fields = state.zones.filter(z => z.island);
        if (!fields.length) panel.append(hint('从 1-1 开始作战，在海图上寻找油滴标记。'));
        for (const z of fields) {
            const oil = z.island;
            const line = action('', () => select(z.id), 'sr-route');
            line.setAttribute('aria-pressed', String(z.id === s.id));
            line.append(node('span', '', z.id + '　' + oil.name),
                node('span', 'sr-mint', oil.status === 'built' ? oil.stored + ' / ' + oil.capacity :
                    oil.status === 'occupied' ? '可建井' : z.danger ? '待清剿' : '可占领'));
            panel.append(line);
        }
        panel.append(heading('港区与人类都市贸易'), stat('本海域本月预计', '+' + s.income + ' 资金'),
            stat('全部航线合计', '+' + state.monthly + ' 资金', 'sr-amber'),
            hint(state.due + ' 自动入账。通关后开始贸易，危险度越低，收入越高。'));
        if (state.last_trade) panel.append(hint(state.last_trade.date + ' 已到账 ' + state.last_trade.money + ' 资金。'));
    }

    function switchTab(next) {
        if (busy) return;
        tab = next;
        renderInfo();
        info.querySelector('[aria-pressed=true]')?.focus({preventScroll: true});
    }

    function renderInfo() {
        const s = state.stage;
        if (state.port_choice) {
            const page = node('div', 'sr-page');
            page.append(heading('港区事件待处理'), hint('航行期间有事件需要你决定。返港处理后可继续行动。'),
                btn('返回处理事件', close, true));
            info.replaceChildren(page);
            info.scrollTop = 0;
            return;
        }
        const head = node('div', 'sr-place');
        head.append(node('strong', '', s.id + '　' + s.name));
        if (s.known) {
            const tone = s.danger >= 60 ? 'sr-warn' : s.danger ? 'sr-amber' : 'sr-mint';
            head.append(node('span', tone, s.danger ? '危险度 ' + s.danger : '安全海域'),
                gauge('危险度', s.danger, 100, tone));
        } else head.append(node('span', 'sr-hint', '未开放'));
        const tabs = node('nav', 'sr-tabs');
        for (const [id, label] of [['sortie', '作战情报'], ['escort', '护航委托'], ['island', '资源岛与贸易']]) {
            const b = action(label, () => switchTab(id), 'sr-tab');
            b.setAttribute('aria-pressed', String(tab === id));
            tabs.append(b);
        }
        const page = node('div', 'sr-page');
        if (tab === 'escort') escorts(page);
        else if (tab === 'island') industry(page);
        else intelligence(page);
        info.replaceChildren(head, tabs, page);
        info.scrollTop = 0;
    }

    function render(error) {
        header.replaceChildren(node('strong', '', '海域开拓'), node('span', 'sr-time', gameTime(state.now)),
            resource('石油', 'oil', state.oil), resource('资金', 'money', state.money),
            resource('钻石', 'diamonds', state.diamonds), btn('返回港区', close));
        chart.replaceChildren(seaChart(state.zones, state.stage.id, id => select(id)));
        left.querySelector('.sr-team')?.remove();
        left.append(fleetLine(state, changeFleet, editGear));
        left.inert = state.port_choice;
        renderInfo();
        tools.replaceChildren();
        note.replaceChildren();
        if (error) note.append(node('span', 'sr-warn', error));
        else if (state.summary) {
            const outcome = state.summary.outcome ? '　' + state.summary.outcome : '';
            const link = action(state.summary.title + outcome + '　查看记录', () => showRecord(state), 'sr-detail');
            link.title = state.summary.lines.join('　');
            note.append(link);
        } else note.append(node('span', 'sr-hint', '选择航标查看海域，击败旗舰后开通下一段航路。'));
        if (state.port_choice) return;
        const income = action('月贸易 +' + state.monthly + '　产油 ' + state.rate + '/时', () => switchTab('island'), 'sr-detail');
        income.title = '查看资源岛和贸易明细';
        const collect = btn('全部收油 ' + state.stored, () => send('collect'));
        collect.disabled = !state.stored;
        tools.append(income, collect);
    }
    await load();
}
