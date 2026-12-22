import { call } from '../api.js';
import { plushIcon } from './plush.js';

// 抓娃娃小游戏：复用 #fullscreen_options，扫描锁定列与行后提交。
export async function openClaw(callbacks, targetId = null) {
    const fsEl = document.getElementById('fullscreen_options');
    const gameEl = document.getElementById('game_screen');
    if (!fsEl || !gameEl || fsEl.querySelector('.claw-root')) return;

    const savedDisplay = gameEl.style.display;
    gameEl.style.display = 'none';
    fsEl.style.display = 'block';
    const root = document.createElement('div');
    root.className = 'claw-root';
    fsEl.replaceChildren(root);
    fsEl.scrollTop = 0;
    root.innerHTML = `
        <div class="claw-header">
            <h2 class="claw-title">抓娃娃</h2>
            <button type="button" class="claw-rules-toggle" aria-expanded="false" disabled>规则</button>
        </div>
        <div class="claw-info"></div>
        <p class="claw-status" aria-live="polite">准备中……</p>
        <div class="claw-rules" hidden>先选列，再选行。对准玩偶落爪即可获得它，落爪前返回不扣费。约会时抓到带★的心愿玩偶有额外好感。</div>
        <div class="claw-machine" hidden>
            <div class="claw-rail"><div class="claw-claw" aria-hidden="true"></div></div>
            <div class="claw-grid"></div>
        </div>
        <div class="claw-controls">
            <button type="button" class="claw-lock-btn" disabled>锁定横向</button>
            <button type="button" class="claw-back-btn">返回</button>
        </div>`;
    const find = name => root.querySelector('.claw-' + name);
    const lockBtn = find('lock-btn'), backBtn = find('back-btn');
    const rulesBtn = find('rules-toggle'), rulesEl = find('rules');
    const machineEl = find('machine'), gridEl = find('grid'), clawEl = find('claw');
    const setStatus = text => { find('status').textContent = text; };
    const isStale = () => !root.isConnected || fsEl.style.display === 'none';
    const cells = [];
    let phase = 'loading';
    let paused = false;
    let timerId = null;
    let col = 0, row = 0, direction = 1;
    let board;

    function clearTimer() {
        if (timerId !== null) {
            clearTimeout(timerId);
            timerId = null;
        }
    }

    function cleanup() {
        clearTimer();
        document.removeEventListener('keydown', onKeyDown);
        window.removeEventListener('pagehide', cleanup);
        if (isStale()) return;
        fsEl.style.display = 'none';
        root.remove();
        gameEl.style.display = savedDisplay;
    }

    function updateHighlights() {
        for (let y = 0; y < cells.length; y++) {
            for (let x = 0; x < cells[y].length; x++) {
                const cell = cells[y][x];
                cell.classList.toggle('claw-cell-column-highlight', phase === 'column' && x === col);
                cell.classList.toggle('claw-cell-locked', phase !== 'column' && phase !== 'loading' && x === col);
                cell.classList.toggle('claw-cell-current', phase === 'row' && x === col && y === row);
            }
        }
        clawEl.style.left = `${((col + 0.5) / board.columns) * 100}%`;
    }

    function schedule() {
        clearTimer();
        if (paused || lockBtn.disabled) return;
        timerId = setTimeout(() => {
            if (isStale()) return cleanup();
            if (phase === 'column') {
                if (col === board.columns - 1 || col === 0) direction = col === 0 ? 1 : -1;
                col += direction;
            } else {
                if (row === board.rows - 1 || row === 0) direction = row === 0 ? 1 : -1;
                row += direction;
            }
            updateHighlights();
            schedule();
        }, phase === 'column' ? 320 : 430);
    }

    function lockColumn() {
        phase = 'row';
        lockBtn.textContent = '落爪';
        updateHighlights();
        setStatus('请锁定行，落下抓手。');
        schedule();
    }

    async function drop() {
        phase = 'dropping';
        clearTimer();
        const x = col;
        const y = row;
        const cell = cells[y]?.[x];
        if (cell) {
            cell.classList.remove('claw-cell-current');
            cell.classList.add('claw-cell-dropping');
        }
        setStatus('抓手已落下……');
        backBtn.disabled = rulesBtn.disabled = lockBtn.disabled = true;
        await new Promise(resolve => setTimeout(resolve, 350));
        if (isStale()) return cleanup();
        let result;
        try {
            result = await callbacks.doCmd(targetId ? 'claw_together' : 'claw_machine', {
                round_id: board.round_id,
                target_id: targetId,
                x,
                y,
            });
        } catch {
            if (isStale()) return cleanup();
            setStatus('未能取得结算结果，请返回查看当前状态。');
            backBtn.disabled = false;
            return;
        }
        if (isStale()) return cleanup();
        cleanup();
        if (!callbacks.showFullscreenText(result)) callbacks.refresh();
    }

    function onKeyDown(e) {
        if (isStale()) return cleanup();
        if (e.code !== 'Space' || e.target === rulesBtn || e.target === backBtn) return;
        e.preventDefault();
        if (!e.repeat) lockBtn.click();
    }

    backBtn.onclick = () => {
        cleanup();
        callbacks.refresh();
    };
    lockBtn.onclick = () => {
        if (phase === 'column') lockColumn();
        else if (phase === 'row') drop();
    };
    rulesBtn.onclick = () => {
        paused = !paused;
        rulesEl.hidden = !paused;
        rulesBtn.setAttribute('aria-expanded', String(paused));
        lockBtn.disabled = paused || !!board.reason;
        if (!lockBtn.disabled) lockBtn.focus({ preventScroll: true });
        schedule();
    };

    try {
        board = await call('command_manager', 'get_claw_board', targetId);
    } catch {
        if (!isStale()) setStatus('暂时无法连接游戏机，请返回后再试。');
        return;
    }
    if (isStale()) return;
    if (!board) {
        setStatus('当前状态无法游玩，请返回。');
        return;
    }

    const energy = document.createElement('span');
    energy.className = 'claw-energy-amount';
    energy.textContent = `-${board.energy_cost}`;
    find('info').append(`每局 ${board.cost} 资金 · 持有 ${board.money} · 耗时 ${board.minutes} 分钟 · ${targetId ? '双方各消耗' : ''}气力 `, energy);
    const { columns: cols, rows, prizes } = board;
    const prizeGrid = Array.from({ length: rows }, () => Array(cols).fill(null));
    for (const prize of prizes) prizeGrid[prize.y][prize.x] = prize;

    for (let y = 0; y < rows; y++) {
        const rowCells = [];
        for (let x = 0; x < cols; x++) {
            const cell = document.createElement('div');
            cell.className = 'claw-cell';
            cell.dataset.x = String(x);
            cell.dataset.y = String(y);
            const prize = prizeGrid[y][x];
            if (prize) {
                const icon = plushIcon(prize.id);
                icon.className = 'claw-prize-icon';
                cell.appendChild(icon);
                const nameEl = document.createElement('span');
                nameEl.className = 'claw-prize-name';
                nameEl.textContent = prize.name;
                cell.appendChild(nameEl);
                if (prize.id === board.wish) {
                    const star = document.createElement('span');
                    star.className = 'claw-star';
                    star.textContent = '★';
                    cell.appendChild(star);
                }
            }
            rowCells.push(cell);
            gridEl.appendChild(cell);
        }
        cells.push(rowCells);
    }

    const wish = prizes.find(p => p.id === board.wish);
    if (wish) {
        const partner = document.createElement('div');
        partner.className = 'claw-partner';
        const icon = plushIcon(wish.id);
        icon.className = 'claw-wish-icon';
        partner.append(`${board.target_name} 今天想要`, icon, wish.name);
        machineEl.before(partner);
    }
    machineEl.hidden = false;
    rulesBtn.disabled = false;
    if (board.reason) {
        setStatus(board.reason);
        return;
    }
    setStatus('点击「锁定横向」或按空格选定一列。');
    phase = 'column';
    lockBtn.disabled = false;
    document.addEventListener('keydown', onKeyDown);
    window.addEventListener('pagehide', cleanup);
    updateHighlights();
    schedule();
}
