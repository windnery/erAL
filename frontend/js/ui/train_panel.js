// 调教面板：参与者头像行 + 目标区（侧别调整与情报入口）
import { setGameImage } from './game_media.js';

export function renderTrainAvatars(participants, selectedId, onSelect) {
    const el = document.getElementById('charaPortrait');
    el.innerHTML = '';

    const shipgirls = (participants || []).filter(p => !p.is_player);
    if (shipgirls.length === 0) {
        el.textContent = '（本次调教没有其他参与者）';
        return;
    }

    for (let p of shipgirls) {
        const avatar = document.createElement('div');
        avatar.className = 'npc-avatar' + (p.id === selectedId ? ' selected' : '');
        avatar.title = p.name;

        const img = document.createElement('img');
        setGameImage(img, p.avatar || `assets/avatars/${p.name}/${p.id}_default.webp`);
        img.alt = p.name;
        img.className = 'npc-avatar-img';
        avatar.appendChild(img);

        const label = document.createElement('div');
        label.className = 'npc-avatar-name';
        label.textContent = p.name;
        avatar.appendChild(label);

        avatar.onclick = () => onSelect(p.id);
        el.appendChild(avatar);
    }
}

export function renderTrainMembers(participants, callbacks, trainLeader = '') {
    const el = document.getElementById('train_members');
    el.innerHTML = '';

    // 标题分隔线 + 全局快捷控制（执行/目标反转、让我命令）
    const divider = document.createElement('div');
    divider.className = 'section-divider train-members-divider';

    const span = document.createElement('span');
    span.className = 'section-label';
    span.textContent = '角色控制';
    divider.appendChild(span);

    const modeHint = document.createElement('span');
    modeHint.className = 'train-leader-hint';
    if (!trainLeader) {
        modeHint.textContent = '命令方：顺其自然';
    } else {
        const leaderObj = (participants || []).find(p => p.id === trainLeader);
        modeHint.textContent = `命令方：${leaderObj ? leaderObj.name : trainLeader}`;
    }
    divider.appendChild(modeHint);

    const line = document.createElement('span');
    line.className = 'section-line';
    divider.appendChild(line);

    const quickGroup = document.createElement('div');
    quickGroup.className = 'train-quick-actions';

    const swapBtn = document.createElement('button');
    swapBtn.type = 'button';
    swapBtn.className = 'train-quick-btn';
    swapBtn.textContent = '[执行/目标反转]';
    swapBtn.title = '互换所有执行方与目标方';
    swapBtn.onclick = async () => {
        await callbacks.swapTrainSides();
        callbacks.refresh();
    };
    quickGroup.appendChild(swapBtn);

    const resetBtn = document.createElement('button');
    resetBtn.type = 'button';
    resetBtn.className = 'train-quick-btn';
    resetBtn.textContent = '[让我命令]';
    resetBtn.title = '复位为由指挥官担任命令方与唯一执行方，其余参与者为目标方';
    resetBtn.onclick = async () => {
        await callbacks.resetPlayerCommand();
        callbacks.refresh();
    };
    quickGroup.appendChild(resetBtn);

    divider.appendChild(quickGroup);
    el.appendChild(divider);

    // 列头说明
    const header = document.createElement('div');
    header.className = 'member-row member-header';
    header.innerHTML = `
        <span class="member-col-name">角色</span>
        <span class="member-col-init">主导权</span>
        <span class="member-col-leader">命令方</span>
        <span class="member-col-side">执行方</span>
        <span class="member-col-arrow"></span>
        <span class="member-col-side">目标方</span>
        <span class="member-col-info"></span>
    `;
    el.appendChild(header);

    for (let p of participants || []) {
        const row = document.createElement('div');
        row.className = 'member-row';
        if (p.is_leader) row.classList.add('is-leader');
        if (p.unconscious) row.classList.add('is-unconscious');

        // 角色名（按当前执行/目标侧着色区分）
        const name = document.createElement('span');
        name.className = 'member-name';
        if (p.is_actor) name.classList.add('role-actor');
        if (p.is_target) name.classList.add('role-target');
        name.textContent = p.unconscious ? `${p.name} (失神)` : p.name;
        row.appendChild(name);

        // 主导权数值
        const initiative = document.createElement('span');
        initiative.className = 'member-initiative';
        initiative.textContent = `主导权:${p.initiative}`;
        row.appendChild(initiative);

        // 命令方（主导权所有者）单选切换：[★命令] / [☆命令] / [×失神]
        const leaderWrap = document.createElement('span');
        leaderWrap.className = 'member-role-group';
        const leaderBtn = document.createElement('button');
        leaderBtn.type = 'button';
        leaderBtn.className = 'member-btn member-leader-btn';
        if (p.unconscious) {
            leaderBtn.textContent = '[×失神]';
            leaderBtn.disabled = true;
            leaderBtn.title = '神志不清时无法持有主导权';
        } else if (p.is_leader) {
            leaderBtn.textContent = '[★命令]';
            leaderBtn.classList.add('active');
            leaderBtn.title = '当前命令方（再次点击切换为顺其自然）';
            leaderBtn.onclick = async () => {
                await callbacks.toggleLeader(p.id);
                callbacks.refresh();
            };
        } else {
            leaderBtn.textContent = '[☆命令]';
            leaderBtn.title = '设为主导命令方';
            leaderBtn.onclick = async () => {
                await callbacks.toggleLeader(p.id);
                callbacks.refresh();
            };
        }
        leaderWrap.appendChild(leaderBtn);
        row.appendChild(leaderWrap);

        // 执行方控制：[-]/[+] 与独占切换 [⇔]
        const actorWrap = document.createElement('span');
        actorWrap.className = 'member-role-group';

        const actorBtn = document.createElement('button');
        actorBtn.type = 'button';
        actorBtn.className = 'member-btn' + (p.is_actor ? ' active-actor' : '');
        actorBtn.textContent = p.is_actor ? '[-]' : '[+]';
        actorBtn.title = p.is_actor ? '移出执行方' : '加入执行方';
        actorBtn.onclick = async () => {
            await callbacks.toggleActor(p.id);
            callbacks.refresh();
        };
        actorWrap.appendChild(actorBtn);

        const soleActorBtn = document.createElement('button');
        soleActorBtn.type = 'button';
        soleActorBtn.className = 'member-btn member-sole-btn';
        soleActorBtn.textContent = '[⇔]';
        soleActorBtn.title = '仅设该角色为唯一执行方';
        soleActorBtn.onclick = async () => {
            await callbacks.setSoleActor(p.id);
            callbacks.refresh();
        };
        actorWrap.appendChild(soleActorBtn);
        row.appendChild(actorWrap);

        const arrow = document.createElement('span');
        arrow.className = 'member-arrow';
        arrow.textContent = '=>';
        row.appendChild(arrow);

        // 目标方控制：[-]/[+] 与独占切换 [⇔]
        const targetWrap = document.createElement('span');
        targetWrap.className = 'member-role-group';

        const targetBtn = document.createElement('button');
        targetBtn.type = 'button';
        targetBtn.className = 'member-btn' + (p.is_target ? ' active-target' : '');
        targetBtn.textContent = p.is_target ? '[-]' : '[+]';
        targetBtn.title = p.is_target ? '移出目标方' : '加入目标方';
        targetBtn.onclick = async () => {
            await callbacks.toggleTarget(p.id);
            callbacks.refresh();
        };
        targetWrap.appendChild(targetBtn);

        const soleTargetBtn = document.createElement('button');
        soleTargetBtn.type = 'button';
        soleTargetBtn.className = 'member-btn member-sole-btn';
        soleTargetBtn.textContent = '[⇔]';
        soleTargetBtn.title = '仅设该角色为唯一目标方';
        soleTargetBtn.onclick = async () => {
            await callbacks.setSoleTarget(p.id);
            callbacks.refresh();
        };
        targetWrap.appendChild(soleTargetBtn);
        row.appendChild(targetWrap);

        // 情报：玩家暂时没有，只给舰娘
        const infoWrap = document.createElement('span');
        infoWrap.className = 'member-info-wrap';
        if (!p.is_player) {
            const infoBtn = document.createElement('button');
            infoBtn.type = 'button';
            infoBtn.className = 'member-btn member-info';
            infoBtn.textContent = '[情报]';
            infoBtn.onclick = () => callbacks.showCharaInfo(p.id);
            infoWrap.appendChild(infoBtn);
        }
        row.appendChild(infoWrap);

        el.appendChild(row);
    }
}

export function renderContinuousStatus(continuousCommands, callbacks) {
    const el = document.getElementById('train_continuous_status');
    if (!el) return;
    el.innerHTML = '';
    if (!continuousCommands || continuousCommands.length === 0) {
        el.style.display = 'none';
        return;
    }
    el.style.display = 'flex';

    for (let cmd of continuousCommands) {
        const item = document.createElement('div');
        item.className = 'continuous-cmd-item';

        const textSpan = document.createElement('span');
        textSpan.className = 'continuous-cmd-text';
        textSpan.textContent = cmd.text;
        item.appendChild(textSpan);

        const cancelBtn = document.createElement('span');
        cancelBtn.className = 'continuous-cmd-cancel';
        cancelBtn.textContent = ' [解除]';
        cancelBtn.title = '解除该持续指令并归还身体部位';
        cancelBtn.onclick = async () => {
            await callbacks.cancelContinuousCmd(cmd.id);
            callbacks.refresh();
        };
        item.appendChild(cancelBtn);

        el.appendChild(item);
    }
}
