import { showGuestPicker } from './guest_picker.js';

// 料理和泡茶共用全屏文字菜单。人数配置只影响自制餐点，普通用餐保持原有行为。
const labels = {
    cook: '选择菜谱', cook_together: '选择菜谱',
    brew_tea: '选择茶饮', brew_tea_together: '选择茶饮',
    eat: '选择餐点', eat_together: '选择餐点',
};

export function hasKitchenMenu(key) {
    return Object.hasOwn(labels, key);
}

export async function openKitchenMenu(cmd, callbacks) {
    const target = cmd.needs_target ? callbacks.getSelectedTarget() : null;
    if (cmd.needs_target && target?.id !== cmd.npc_id) return callbacks.refresh();
    const options = await callbacks.getCmdOptions(cmd.key, target?.id ?? null);
    const current = () => (callbacks.getSelectedNpc() ?? null) === (target?.id ?? null);
    let submitted = false;
    async function submit(value) {
        if (submitted) return;
        if (!current()) return callbacks.refresh();
        submitted = true;
        try {
            const result = await callbacks.doCmd(cmd.key, value);
            if (!callbacks.showFullscreenText(result)) await callbacks.refresh();
        } catch (error) {
            await callbacks.refresh();
            throw error;
        }
    }

    if (!current()) return;
    if (!options?.length) {
        // 没有可用的成品时直接吃饭，已有用餐只加入剩余时长。
        if (cmd.key === 'eat' || cmd.key === 'eat_together') return submit(target?.id ?? null);
        return callbacks.refresh();
    }
    let title = labels[cmd.key] + (target ? '　与' + target.name + '一起' : '');
    if (cmd.key.startsWith('cook') || cmd.key.startsWith('brew_tea')) {
        const lack = options.some(row => row.missing);
        if (lack) title += '　可在不知火商店采购';
    }
    function menu() {
        callbacks.showFullscreenOptions(options, row => {
            if (row.key === 'return') return callbacks.refresh();
            if (row.disabled) return;
            if (target && row.guests?.length) {
                return showGuestPicker(callbacks, {
                    title: row.name, confirm: '确认用餐', time: row.time,
                    fixed: [row.player_name || '指挥官', target.name],
                    limit: row.servings, guests: row.guests, onReturn: menu,
                    onConfirm: ids => submit({ ...row.value, guest_ids: ids }),
                });
            }
            return submit(row.value);
        }, title);
    }
    menu();
}
