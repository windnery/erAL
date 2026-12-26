// 只在海战暂停时手动选槽，写入前由后端复核战况和玩家刚看到的槽位版本。
import { call, getSaveList } from '../api.js';
import { action, confirmCost, node } from './port_controls.js';

function slotInfo(row) {
    if (typeof row.version !== 'string') return '无法核实槽位，暂不可写';
    if (!row.version) return '空槽';
    if (!row.has_save) return '已有文件，存档不可读';
    const pad = n => String(n).padStart(2, '0');
    const time = [row.day, row.hour, row.minute].every(Number.isInteger)
        ? '第 ' + row.day + ' 天 ' + pad(row.hour) + ':' + pad(row.minute) : '';
    return [row.player_name, time].filter(Boolean).join('　') || '已有存档';
}

export function savePausedBattle({revision, stage, battle}) {
    const dialog = node('dialog', 'port-panel fd-save');
    dialog.setAttribute('aria-label', '战中存档');
    const header = node('header', 'fd-save-header');
    const back = action('返回战斗', () => { if (!writing) close(); });
    back.autofocus = true;
    header.append(node('strong', 'fd-title', '战中存档'), back);
    const point = battle.stage_id + '　' + stage.name + ' · 第 ' + battle.wave + '/' + battle.waves +
        ' 波 · ' + battle.elapsed + ' 秒';
    const status = node('div', 'port-message');
    status.setAttribute('role', 'status');
    const list = node('div', 'fd-save-slots');
    dialog.append(header, node('div', 'fd-tip', point), status, list);
    let writing = false, result = null;

    function close() {
        dialog.close();
        // 隐藏的 WebView 可能延后派发 close，先释放上层战斗窗口的操作锁。
        dialog.onclose?.();
    }

    async function choose(row) {
        if (writing || !dialog.open || typeof row.version !== 'string') return;
        writing = true;
        const name = '槽位 ' + row.slot;
        // 非空版本也包括无法解析的文件。取消确认后保留原来的选择位置。
        if (row.version && !await confirmCost(name + '　' + slotInfo(row) +
            '。覆盖后将用本次海战进度替换原文件，无法撤销。', '确认覆盖')) {
            writing = false;
            return;
        }
        back.disabled = list.inert = true;
        status.textContent = '正在写入' + name + '……';
        try {
            result = await call('sea_manager', 'save_paused', revision, row.slot, row.version);
            if (result?.ok === true) return close();
            status.textContent = result?.message || '未能保存，请返回战斗后重试。';
        } catch {
            status.textContent = '未收到存档结果。请返回战斗，重新打开列表核对槽位。';
        }
        // 失败或回执丢失时不能直接重试旧版本，也不再使用旧战况。
        result = {ok: false, message: status.textContent};
        list.replaceChildren();
        back.disabled = writing = false;
        back.textContent = '返回并刷新战况';
        back.focus();
    }

    async function read() {
        list.replaceChildren();
        status.textContent = '正在读取存档列表……';
        try {
            const rows = await getSaveList();
            if (!dialog.open) return;
            if (!Array.isArray(rows) || !rows.length) throw Error();
            for (const row of rows) {
                const item = action('', () => choose(row), 'port-btn fd-save-slot');
                item.disabled = typeof row.version !== 'string';
                item.append(node('strong', '', '槽位 ' + row.slot), node('span', '', slotInfo(row)));
                if (row.saved_at) item.append(node('small', '', row.saved_at));
                list.append(item);
            }
            status.textContent = '选择空槽直接存档，覆盖已有文件前会再次确认。';
        } catch {
            status.textContent = '无法读取存档列表。';
            list.replaceChildren(action('重新读取', read));
        }
    }

    dialog.oncancel = event => {
        event.preventDefault();
        if (!writing) close();
    };
    dialog.onkeydown = event => {
        event.stopPropagation();
        if (event.key === 'Enter' && event.repeat) event.preventDefault();
    };
    return new Promise(resolve => {
        dialog.onclose = () => {
            dialog.onclose = null;
            dialog.remove();
            resolve(result);
        };
        document.body.append(dialog);
        dialog.showModal();
        read();
    });
}
