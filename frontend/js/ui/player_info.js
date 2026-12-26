// 全屏玩家信息面板：目前仅「能力&经验」一页
// 指挥官与舰娘共用素质和能力展示。
// 数据来源：showPlayerInfo(player, ablDefs, expDefs)

import { appendTalents } from './talent_badges.js';
import { appendStatsSection } from './chara_info.js';

export function showPlayerInfo(player, ablDefs, expDefs) {
    const el = document.getElementById('fullscreen_playerinfo');
    el.innerHTML = '';

    const content = document.createElement('div');
    content.className = 'charinfo-content';

    const name = document.createElement('div');
    name.className = 'charinfo-info-row';
    name.textContent = player.name || '指挥官';
    content.appendChild(name);
    appendTalents(content, player);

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
    const el = document.getElementById('fullscreen_playerinfo');
    el.style.display = 'none';
    el.innerHTML = '';
    document.getElementById('game_screen').style.display = 'block';
}
