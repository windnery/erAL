import { call } from '../api.js';

const games = ['card_game', 'signal_game', 'ring_toss', 'stone_stack'];
const lights = ['◆', '●', '▲', '■'];

export function isChallenge(key) {
    return games.includes(key.replace(/_together$/, ''));
}

function el(tag, text = '', className = '') {
    const node = document.createElement(tag);
    node.textContent = text;
    node.className = className;
    return node;
}

function button(text, action, className = '') {
    const node = el('button', text, className);
    node.type = 'button';
    node.onclick = action;
    return node;
}

// 用原生模态框隔开底层快捷键。前端提交选牌、按键、落点，成绩和耗时均以后端为准。
export async function openChallenge(cmd, callbacks) {
    if (document.getElementById('challenge_game')) return;
    const target = cmd.needs_target ? callbacks.getSelectedNpc() : null;
    if (cmd.needs_target && (!target || target !== cmd.npc_id)) return callbacks.refresh();
    const modal = el('dialog', '', 'challenge-game');
    modal.id = 'challenge_game';
    modal.setAttribute('aria-label', cmd.name);
    const header = el('header');
    const back = button('返回', requestExit);
    header.append(el('h2', cmd.name), back);
    const help = el('details', '', 'challenge-rules');
    const rules = el('p');
    help.append(el('summary', '规则与计分'), rules);
    const info = el('div', '准备中…', 'challenge-info');
    const board = el('div', '', 'challenge-board');
    const controls = el('div', '', 'challenge-actions');
    const history = el('div', '', 'challenge-history');
    const confirm = el('div', '', 'challenge-confirm');
    confirm.hidden = true;
    modal.append(header, info, help, confirm, board, controls, history);
    document.body.append(modal);
    modal.showModal();
    let round, timer, pressNumber;
    let busy = true;

    function close() {
        clearInterval(timer);
        modal.close();
        modal.remove();
    }
    function requestExit() {
        if (busy && round) return;
        if (!round?.started) {
            close();
            return callbacks.refresh();
        }
        confirm.hidden = !confirm.hidden;
        board.inert = controls.inert = !confirm.hidden;
        if (!confirm.hidden) confirm.querySelector('button').focus();
        else {
            help.open = false;
            controls.querySelector('button:not(:disabled)')?.focus();
        }
    }
    confirm.append(el('span', '中止仍消耗本局时间和体力、气力，不计成绩。'),
        button('继续挑战', requestExit), button('确认中止', () => submit('quit')));
    modal.oncancel = event => { event.preventDefault(); requestExit(); };
    modal.onkeydown = event => {
        event.stopPropagation();
        if (busy || event.isComposing || !confirm.hidden || help.open) return;
        if (event.repeat && ['Enter', ' '].includes(event.key)) event.preventDefault();
        if (!event.repeat && /^[1-4]$/.test(event.key)) pressNumber?.(Number(event.key));
    };
    help.ontoggle = () => {
        if (round?.started && !busy && confirm.hidden) {
            controls.inert = help.open;
            if (!help.open) controls.querySelector('button:not(:disabled)')?.focus({ preventScroll: true });
        }
    };
    function failed() {
        clearInterval(timer);
        round = null;
        busy = false;
        back.textContent = '返回';
        back.disabled = false;
        info.textContent = '未能继续本局，请返回查看角色状态和地点。';
        help.hidden = confirm.hidden = true;
        board.replaceChildren();
        controls.replaceChildren();
        back.focus();
    }
    async function submit(action, value = null) {
        if (busy || !modal.open) return;
        busy = true;
        clearInterval(timer);
        back.disabled = true;
        controls.inert = confirm.inert = true;
        try {
            const result = await callbacks.doCmd(cmd.key, { action, value, token: round.token, target_id: target });
            if (result?.token) return render(result);
            if (!result?.blocks?.length) return failed();
            close();
            if (!callbacks.showFullscreenText(result)) await callbacks.refresh();
        } catch {
            if (modal.open) failed();
        }
    }
    function render(data) {
        round = data;
        busy = false;
        pressNumber = null;
        back.disabled = controls.inert = confirm.inert = false;
        back.textContent = data.started ? '中止本局' : '返回';
        rules.textContent = data.rules;
        help.open = !data.started;
        info.replaceChildren(el('span', `每局 ${data.minutes} 分钟　${data.opponent ? '双方各' : ''}`));
        for (const [key, label] of [['stamina', '体力'], ['energy', '气力']]) {
            if (data[key]) info.append(el('span', label), el('span', '-' + data[key], 'challenge-cost'));
        }
        info.append(el('span', `　个人最好 ${data.best ?? '—'}`));
        board.replaceChildren();
        controls.replaceChildren();
        history.replaceChildren(...data.history.map(line => el('div', line)));
        if (!data.started) {
            board.append(el('div', data.opponent ? '与' + data.opponent + '比赛' : '单人挑战', 'challenge-prompt'),
                el('div', '开局前返回不耗时。开局后中止仍消耗本局时间和体力、气力。'));
            controls.append(button('开始挑战', () => submit('start')));
        } else if (data.game === 'card_game') {
            const cards = (title, hand) => {
                const row = el('div', '', 'challenge-cards');
                row.append(el('span', title), ...hand.map(rank => el('span', rank, 'challenge-card')));
                return row;
            };
            board.append(cards('陪练', [...data.dealer, '?']), cards(`你 · ${data.points} 点`, data.hand));
            const hit = button('抽牌', () => submit('hit'));
            hit.disabled = data.points >= 21;
            controls.append(hit, button('停牌', () => submit('stand')));
        } else if (data.game === 'signal_game') {
            renderSignal(data);
        } else {
            renderGauge(data);
        }
        controls.querySelector('button:not(:disabled)')?.focus({ preventScroll: true });
    }

    function renderSignal(data) {
        const sequence = el('div', '', 'challenge-lights');
        const light = n => el('span', `${lights[n - 1]} ${n}`, 'challenge-light light-' + n);
        sequence.append(...data.sequence.map(light));
        const label = el('div', '记住这些灯号', 'challenge-prompt');
        board.append(el('div', `第 ${data.history.length + 1}/3 轮　累计 ${data.score} 分`), label, sequence);
        controls.append(button('开始输入', () => {
            const input = [];
            label.textContent = '按顺序选择灯号，也可使用数字键 1–4';
            sequence.replaceChildren();
            pressNumber = n => {
                if (busy || input.length >= data.sequence.length) return;
                input.push(n);
                sequence.append(light(n));
                if (input.length === data.sequence.length) return submit('repeat', input);
            };
            controls.replaceChildren(...lights.map((symbol, i) =>
                button(`${symbol} ${i + 1}`, () => pressNumber(i + 1), 'light-' + (i + 1))));
            controls.firstElementChild.focus({ preventScroll: true });
        }));
    }

    function renderGauge(data) {
        const ring = data.game === 'ring_toss';
        const summary = `第 ${data.history.length + 1}/5 次　你 ${data.score} 分` +
            (data.opponent ? `　${data.opponent} ${data.opponent_score} 分` : '');
        const wind = data.wind > 0 ? '+1' : String(data.wind);
        const prompt = ring ? `目标 ${data.target}　风力 ${wind}　落点＝当前格＋风力` : `石堆中心在第 ${data.target} 格`;
        const gauge = el('div', '', 'challenge-gauge');
        const cells = Array.from({ length: 9 }, (_, i) => el('span', String(i + 1),
            i + 1 === data.target ? 'gauge-target' : ''));
        gauge.append(...cells);
        board.append(el('div', summary), el('div', prompt, 'challenge-prompt'), gauge);
        let pos = 0, step = 1;
        cells[pos].classList.add('gauge-current');
        controls.append(button(ring ? '投环' : '落石', () => submit('place', pos + 1)));
        timer = setInterval(() => {
            if (!modal.open) return clearInterval(timer);
            if (!confirm.hidden || help.open || document.hidden) return;
            cells[pos].classList.remove('gauge-current');
            if (pos === 8 || pos === 0) step = pos === 8 ? -1 : 1;
            pos += step;
            cells[pos].classList.add('gauge-current');
        }, 270 - data.history.length * 20);
    }

    try {
        const data = await call('command_manager', 'open_challenge', cmd.key, target);
        if (!modal.open) return;
        if (!data?.token) return failed();
        render(data);
    } catch {
        if (modal.open) failed();
    }
}
