// 到达以后，主界面与本地地图用同一组设施入口。跨区预览不能远程办理业务。
import { node, action } from './port_controls.js';
import { openResearch } from './research.js';
import { openFleetDrill } from './fleet_drill.js';
import { openPort } from './port_operations.js';
import { openCommissionPreview } from './commission_preview.js';

// 海图在第一次打开时加载，独立于开局、读档和港区日常。
export async function openSea(refresh, tab) {
    const {openSeaMap} = await import('./sea_map.js');
    return openSeaMap(refresh, tab);
}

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
        add('安排扩建', () => openPort('buildings', refresh, region));
        hint(duty ? (duty.acting ? '代班 · ' : '旗舰 · ') + duty.name + '　排班 ' + duty.hours : '暂无值班安排');
    } else if (region === 'research_base') {
        add('科研船', lab('ships'));
        add('武器研发', lab('weapons'));
    } else if (region === 'military_academy') {
        add('战斗训练', lab('training'));
        const drill = document.getElementById('open_drill');
        if (drill) add('演习与战术', () => openFleetDrill(refresh));
    } else if (region === 'harbor' && room === 'plaza') {
        add('造船', () => openPort('shipyard', refresh));
    } else if (region === 'harbor' && room === 'berths') {
        // 沿用已安装的编队入口，未装演习模块的客户端不显示无效按钮。
        const drill = document.getElementById('open_drill');
        if (drill) add('调整编队', () => openFleetDrill(refresh));
        if (document.getElementById('open_sea')) add('海域开拓', () => openSea(refresh));
    } else if (region === 'office' && room === 'desk') {
        if (document.getElementById('open_sea')) add('护航委托', () => openSea(refresh, 'escort'));
        add('委托试算', openCommissionPreview);
        hint('通关后可带队护航。委托试算只核对等级，不派遣舰娘。');
    } else if (region === 'shop_street' && room === 'shop') {
        add('委托茗开发 APP', async () => {
            const { openWorkshop } = await import('./juus_phone.js');
            return openWorkshop(refresh);
        });
        hint('营业时间 08:30–19:30。选明石购买皮肤，选不知火购买道具。不知火未入港时可自助购买。');
    }
    return links.children.length ? links : null;
}
