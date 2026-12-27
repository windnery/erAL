// 聚餐、桌游和同行共用邀请菜单。固定成员（包括指挥官）占位，其他人可勾选和取消。
export function showGuestPicker(callbacks, {
    title, confirm, time, fixed, limit, guests, selected = [], onConfirm, onReturn,
}) {
    const invited = new Set(selected);
    function render() {
        const people = [...fixed, ...guests.filter(g => invited.has(g.id)).map(g => g.name)];
        const remaining = limit - people.length;
        const choices = [
            { key: 'confirm', name: confirm, time, disabled: people.length < 2 || remaining < 0 },
            { key: 'return', name: '返回' },
            ...guests.map(({ id, name }) => ({
                key: 'guest', id, name: (invited.has(id) ? '取消邀请　' : '邀请　') + name,
                disabled: !invited.has(id) && remaining <= 0,
            })),
        ];
        callbacks.showFullscreenOptions(choices, choice => {
            if (choice.disabled) return;
            if (choice.key === 'return') return onReturn();
            if (choice.key === 'confirm') return onConfirm([...invited]);
            if (invited.has(choice.id)) invited.delete(choice.id);
            else if (remaining > 0) invited.add(choice.id);
            render();
        }, title + '　' + people.join('、') + '　共' + people.length + '人，可再邀请' +
            Math.min(remaining, guests.length - invited.size) + '人');
    }
    render();
}

export async function openFollowMenu(cmd, callbacks) {
    const target = callbacks.getSelectedNpc();
    if (!target || target !== cmd.npc_id) return callbacks.refresh();
    const [row] = await callbacks.getCmdOptions(cmd.key, target);
    if (callbacks.getSelectedNpc() !== target) return;
    if (!row) return callbacks.refresh();
    let submitted = false;
    showGuestPicker(callbacks, {
        title: `邀请同行 · 每人 ${row.minutes} 分钟，分别征询意愿`,
        confirm: '确认邀请', fixed: [row.player_name], limit: row.guests.length + 1,
        guests: row.guests, selected: [target], onReturn: callbacks.refresh,
        onConfirm: async ([target_id, ...guest_ids]) => {
            if (submitted || !target_id) return;
            if (callbacks.getSelectedNpc() !== target) return callbacks.refresh();
            submitted = true;
            try {
                const result = await callbacks.doCmd(cmd.key, { target_id, guest_ids });
                if (!callbacks.showFullscreenText(result)) await callbacks.refresh();
            } catch (error) {
                await callbacks.refresh();
                throw error;
            }
        },
    });
}

export async function openTabletopMenu(cmd, callbacks) {
    const target = callbacks.getSelectedTarget();
    if (!target || target.id !== cmd.npc_id) return callbacks.refresh();
    const [row] = await callbacks.getCmdOptions(cmd.key, target.id);
    if (callbacks.getSelectedNpc() !== target.id) return;
    if (!row) return callbacks.refresh();
    const joining = row.seated.length > 0;
    let submitted = false;
    showGuestPicker(callbacks, {
        title: row.name, confirm: joining ? '确认加入' : '确认开局', time: row.value.minutes,
        fixed: [row.player_name, ...row.seated], limit: row.max_players, guests: row.guests,
        selected: joining ? [] : [target.id],
        onReturn: callbacks.refresh,
        onConfirm: async ids => {
            if (submitted) return;
            if (callbacks.getSelectedNpc() !== target.id) return callbacks.refresh();
            submitted = true;
            // 新局可取消最初的预选，按当前名单确定发起对象。已有局始终以原目标定位。
            const targetId = joining ? target.id : ids.shift();
            try {
                const result = await callbacks.doCmd(cmd.key, {
                    ...row.value, target_id: targetId, guest_ids: ids,
                });
                if (!callbacks.showFullscreenText(result)) await callbacks.refresh();
            } catch (error) {
                await callbacks.refresh();
                throw error;
            }
        },
    });
}
