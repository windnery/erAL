// 全屏玩家信息面板：目前仅「能力&经验」一页
// 指挥官与舰娘共用素质和能力展示。
// 数据来源：showPlayerInfo(player, ablDefs, expDefs)

import { appendTalents, dismissTalentDetail } from './talent_badges.js';
import { appendStatsSection } from './chara_info.js';
import { call } from '../api.js';
import { node } from './port_controls.js';

async function showTactics(section) {
    try {
        const data = await call('battle_manager', 'commander');
        if (!section.isConnected) return;
        const progress = data.rank === data.max_rank ? '满级' : '经验 ' + data.xp + ' / ' + data.step;
        section.append(node('h3', 'sheet-heading', '舰队指挥　Lv.' + data.rank),
            node('div', '', progress + '　全队伤害 +' + data.bonus + '%　战术点 ' + data.points),
            node('div', '', '主动指令　' + data.active_names.join('、')),
            node('div', '', '被动战术　' + (data.passive_names.join('、') || '尚未学习')));
    } catch {
        section.textContent = '暂时无法读取指挥进度。';
    }
}

export function showPlayerInfo(player, ablDefs, expDefs) {
    dismissTalentDetail();
    const el = document.getElementById('fullscreen_playerinfo');
    el.innerHTML = '';

    const content = document.createElement('div');
    content.className = 'charinfo-content';

    appendTalents(content, player.name ? player : { ...player, name: '指挥官' });
    const tactics = node('section');
    content.append(tactics);
    showTactics(tactics);

    // ---- 能力（abl）块 ----
    appendStatsSection(content, '能力', player.abl, ablDefs, true);

    // ---- 经验（exp）块 ----
    appendStatsSection(content, '经验', player.exp, expDefs, false);

    // ---- 底部操作栏：charinfo-bottom 自带 border-top 分隔线 ----
    const bar = document.createElement('div');
    bar.className = 'charinfo-bottom';

    const divider = document.createElement('div');
    divider.className = 'charinfo-bottom-divider';
    bar.appendChild(divider);

    const actions = document.createElement('div');
    actions.className = 'charinfo-bottom-actions';

    const backBtn = document.createElement('button');
    backBtn.type = 'button';
    backBtn.className = 'charinfo-bottom-action';
    backBtn.textContent = '返回';
    backBtn.onclick = function () {
        hidePlayerInfo();
    };
    actions.appendChild(backBtn);

    bar.appendChild(actions);
    el.appendChild(content);
    el.appendChild(bar);

    document.getElementById('game_screen').style.display = 'none';
    el.style.display = 'block';
    el.scrollTop = 0;
}

export function hidePlayerInfo() {
    dismissTalentDetail();
    const el = document.getElementById('fullscreen_playerinfo');
    el.style.display = 'none';
    el.innerHTML = '';
    document.getElementById('game_screen').style.display = 'block';
}
