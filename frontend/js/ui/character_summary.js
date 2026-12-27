// 按当前角色读取摘要，离开页签后忽略已过期的请求。
import { call } from '../api.js';
import { action, node } from './port_controls.js';

async function withSummary(host, npc, render) {
    try {
        const data = await call('world', 'get_character_summary', npc.id);
        if (!host.isConnected) return;
        if (!data) {
            host.textContent = '当前角色已不在港区。';
            return;
        }
        render(data);
    } catch {
        if (!host.isConnected) return;
        const retry = action('重试', () => {
            host.textContent = '正在读取……';
            withSummary(host, npc, render);
        }, 'port-link');
        host.replaceChildren('角色资料读取失败。', retry);
    }
}

export function renderOverviewLinks(content, npc, openTab) {
    const links = node('div', 'sheet-links');
    const social = npc.social || {};
    function add(key, title, text) {
        const line = action('', () => openTab(key), 'sheet-link');
        const detail = node('span', '', text);
        line.append(node('span', 'sheet-label', title), detail);
        links.append(line);
        return detail;
    }
    const activity = npc.activity_desc || npc.participation;
    if (activity) content.append(node('div', 'sheet-activity', activity));
    const count = values => Object.values(values || {}).filter(n => n > 0).length;
    add('ability', '能力&经验', '已掌握 ' + count(npc.abl) + ' 项能力　经验记录 ' + count(npc.exp) + ' 项');
    add('skills', '技能', '战斗技能 · 通用示例　生活技能 · 待开放');
    const gear = add('gear', '战斗与舰装', '—');
    const clothes = add('wardrobe', '日常着装', '—');
    const skin = add('costume', '外观皮肤', '—');
    add('personal', '好友与活动', '已知好友 ' + (social.friends?.length || 0) + ' 人　已记录活动 ' +
        (social.activities?.length || 0) + ' 项');
    content.append(links);
    const status = node('div', 'sheet-note', '正在读取角色资料……');
    status.setAttribute('role', 'status');
    content.append(status);
    withSummary(status, npc, data => {
        status.textContent = '';
        gear.textContent = '已装 ' + data.equipment.length + ' / ' + data.slot_count +
            (data.equipment.length ? '　' + data.equipment.join('、') : '');
        clothes.textContent = data.clothes.join('、') || '默认着装';
        skin.textContent = data.skin || '默认外观';
    });
}

export function renderSkills(content, npc) {
    const list = node('div', 'skill-list', '正在读取……');
    content.append(list);
    withSummary(list, npc, data => {
        list.replaceChildren();
        // 战斗示例是全角色共用的设计说明，生活技能也尚未开放学习。
        function addGroup(title, entries, hint) {
            const section = node('section', 'skill-group');
            const heading = node('div', 'skill-heading');
            heading.append(node('h3', '', title));
            if (entries.length) heading.append(node('span', 'skill-status', entries[0].status));
            section.append(heading, node('p', 'sheet-note', entries.length ? hint : '暂无相关资料。'));
            for (const skill of entries) {
                const row = node('div', 'skill-entry');
                const name = node('strong', '', skill.name);
                if (skill.kind) name.append(node('span', 'skill-kind', skill.kind));
                row.append(name, node('span', '', skill.description));
                section.append(row);
            }
            list.append(section);
        }
        addGroup('战斗技能', data.combat_skills, '全员通用示例，未分配给本舰，暂不参与战斗结算。');
        addGroup('生活技能', data.life_skills, '学习功能尚未开放，下列加成暂不生效。');
    });
}

export function renderPractice(content, npc) {
    const list = node('div', 'practice-list', '正在读取……');
    content.append(node('h3', 'sheet-heading', '练习进度'));
    content.append(list, node('p', 'sheet-note', '日终按累计经验检查升级。歌唱和钓鱼各自累计练习时间。'));
    withSummary(list, npc, data => {
        list.replaceChildren();
        for (const ability of data.skills) {
            const line = node('div', 'practice-row');
            const remaining = ability.next - ability.exp;
            const hint = ability.next == null ? '已满级' :
                (remaining > 0 ? '升级还需 ' + remaining + ' 经验' : '已达到升级门槛');
            line.append(node('strong', '', ability.name),
                node('span', 'practice-level', 'Lv.' + ability.level + ' / ' + ability.max_level),
                node('span', '', '经验 ' + ability.exp + (ability.next == null ? '' : ' / ' + ability.next)),
                node('span', 'practice-next', hint));
            if (ability.per_exp) {
                line.append(node('span', 'practice-minutes', '本轮练习 ' + ability.minutes + ' / ' + ability.per_exp + ' 分钟'));
            }
            list.append(line);
        }
    });
}
