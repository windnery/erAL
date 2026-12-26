// 到达以后，主界面与本地地图用同一组设施入口。跨区预览不能远程办理业务。
import { node, action } from './port_controls.js';
import { openResearch } from './research.js';
import { openPort } from './port_operations.js';
import { openCommissionPreview } from './commission_preview.js';

export function facilityActions(location, refresh, duty, beforeOpen) {
    if (!location) return null;
    const { region, node: room } = location;
    const links = node('div', 'map-facilities');
    function add(label, open) {
        links.append(action(label, () => {
            if (beforeOpen?.() === false) return;
            return open();
        }, 'port-btn'));
    }
    const hint = text => links.append(node('span', '', text));
    const lab = page => () => openResearch(refresh, null, null, page);
    if (region.endsWith('_dorm') && room === 'faction_office') {
        add('安排扩建', () => openPort('buildings', refresh, openResearch, region));
        hint(duty ? (duty.acting ? '代班 · ' : '旗舰 · ') + duty.name + '　排班 ' + duty.hours : '暂无值班安排');
    } else if (region === 'research_base') {
        add('科研船', lab('ships'));
        add('武器研发', lab('weapons'));
    } else if (region === 'military_academy') {
        add('战斗训练', lab('training'));
        const drill = document.getElementById('open_drill');
        if (drill) add('演习与战术', () => drill.click());
    } else if (region === 'harbor' && room === 'plaza') {
        add('造船', () => openPort('shipyard', refresh, openResearch));
    } else if (region === 'harbor' && room === 'berths') {
        // 沿用已安装的编队入口，未装演习模块的客户端不显示无效按钮。
        const drill = document.getElementById('open_drill');
        if (drill) add('调整编队', () => drill.click());
    } else if (region === 'office' && room === 'desk') {
        add('委托试算', openCommissionPreview);
        hint('仅试算等级，暂未开放派遣。');
    } else if (region === 'shop_street' && room === 'shop') {
        hint('营业时间 08:30–19:30。选明石购买皮肤，选不知火购买道具。不知火未入港时可自助购买。');
    }
    return links.children.length ? links : null;
}
