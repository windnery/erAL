// 港区战术终端 (Juus Pad) 交互模块
// 特性：平板大视窗、双栏Master-Detail架构、纯文字无Emoji终端风格、通讯录/即时状态雷达

import { call } from '../api.js';
import { showToast } from './daily_shop.js';
import { renderPrivateChat } from './juus_chat.js';
import { renderSocialFeed } from './juus_social.js';

const FACTIONS = [
    { key: 'all', label: '[全部]' },
    { key: '0', label: '[白鹰]' },
    { key: '1', label: '[重樱]' },
    { key: '2', label: '[铁血]' },
    { key: '6', label: '[皇家]' },
    { key: '7', label: '[东煌]' },
    { key: '8', label: '[北方联合]' },
];

let contactsList = [];
let selectedContactId = null;
const emptyFilters = () => ({ faction: 'all', query: '', relation: '', status: '' });
let filters = emptyFilters();
let callbacksRef = null;
let viewMode = 'detail';
let fetchRevision = 0;
let viewRevision = 0;
let socialUnread = {};
const socialTabs = { group: '群聊', moments: '朋友圈', briefing: '晨报' };

function tabLabel(key) {
    return '[' + socialTabs[key] + (socialUnread[key] ? ' ' + socialUnread[key] : '') + ']';
}

export async function openJuus(callbacks) {
    callbacksRef = callbacks;
    filters = emptyFilters();
    viewMode = 'detail';

    const el = document.getElementById('juus_screen');
    const game = document.getElementById('game_screen');
    const menu = document.getElementById('menu_screen');
    const fullscreenOpts = document.getElementById('fullscreen_options');

    if (game) game.style.display = 'none';
    if (menu) menu.style.display = 'none';
    if (fullscreenOpts) fullscreenOpts.style.display = 'none';

    el.style.display = 'flex';
    await fetchAndRenderContacts();
}

export function closeJuus() {
    fetchRevision++;
    viewRevision++;
    const el = document.getElementById('juus_screen');
    el.style.display = 'none';
    el.innerHTML = '';
    if (callbacksRef && callbacksRef.refresh) {
        callbacksRef.refresh();
    }
}

async function fetchAndRenderContacts(preserveSelection = true) {
    const revision = ++fetchRevision;
    let list;
    let unread = {};
    try {
        list = await call('juus_manager', 'get_contacts_list') || [];
        unread = await call('juus_manager', 'get_social_unread').catch(() => ({}));
    } catch (e) {
        console.error('获取通讯录失败:', e);
        list = [];
    }
    if (revision !== fetchRevision || document.getElementById('juus_screen').style.display === 'none') return;
    contactsList = list;
    socialUnread = unread || {};

    if (!preserveSelection) selectedContactId = null;
    renderJuusPad();
}

// 名称和内部代号均可搜索，忽略大小写、全半角和空格。仅处理已经相识的联系人。
export function filterContacts(contacts, { faction = 'all', query = '', relation = '', status = '' }) {
    const normalize = text => text.normalize('NFKC').toLowerCase().replace(/\s+/g, '');
    const keyword = normalize(query);
    return contacts.filter(c =>
        (faction === 'all' || String(c.alignment) === faction) &&
        (!relation || c.relationship_label === relation) &&
        (!status || c.chat_status_type === status) &&
        (!keyword || normalize(c.name).includes(keyword) || normalize(c.id).includes(keyword))
    );
}

function resolveSelection(filtered) {
    if (filtered.some(c => c.id === selectedContactId)) return;
    // 切换私聊筛选条件时，不自动打开其他人的会话，避免误读消息。
    selectedContactId = viewMode === 'detail' ? filtered[0]?.id || null : null;
}

function renderJuusPad() {
    const container = document.getElementById('juus_screen');
    container.innerHTML = '';

    const pad = document.createElement('div');
    pad.className = 'juus-pad';

    // 1. 顶部终端标题与Tab栏
    const header = document.createElement('div');
    header.className = 'juus-header';

    const title = document.createElement('div');
    title.className = 'juus-title';
    title.textContent = '☆JUUS·啾信☆';
    header.appendChild(title);

    const tabs = document.createElement('div');
    tabs.className = 'juus-tabs';

    const contactTab = document.createElement('span');
    contactTab.className = 'juus-tab-btn' + (viewMode === 'detail' ? ' active' : '');
    contactTab.textContent = '[通讯录]';
    contactTab.onclick = () => changeView('detail');
    tabs.appendChild(contactTab);

    const chatTab = document.createElement('span');
    chatTab.className = 'juus-tab-btn' + (viewMode === 'chat' ? ' active' : '');
    chatTab.dataset.juusChatTab = '';
    chatTab.textContent = chatTabLabel();
    chatTab.onclick = () => changeView('chat');
    tabs.appendChild(chatTab);

    for (const key of Object.keys(socialTabs)) {
        const tab = document.createElement('button');
        tab.type = 'button';
        tab.className = 'juus-tab-btn' + (viewMode === key ? ' active' : '');
        tab.textContent = tabLabel(key);
        tab.dataset.social = key;
        tab.onclick = () => changeView(key);
        tabs.appendChild(tab);
    }

    header.appendChild(tabs);

    const closeBtn = document.createElement('span');
    closeBtn.className = 'juus-close-btn';
    closeBtn.textContent = '[关闭 (X)]';
    closeBtn.onclick = closeJuus;
    header.appendChild(closeBtn);

    pad.appendChild(header);

    // 2. 主体双栏区域
    const body = document.createElement('div');
    body.className = 'juus-body';
    if (Object.hasOwn(socialTabs, viewMode)) {
        pad.appendChild(body);
        container.appendChild(pad);
        const revision = ++viewRevision;
        renderSocialFeed(body, viewMode, {
            current: () => revision === viewRevision && body.isConnected,
            updateUnread: counts => {
                socialUnread = counts;
                for (const tab of tabs.querySelectorAll('[data-social]')) {
                    tab.textContent = tabLabel(tab.dataset.social);
                }
            },
        });
        return;
    }

    // 左侧通讯录
    const filtered = filterContacts(contactsList, filters);
    resolveSelection(filtered);
    body.appendChild(renderSidebar(filtered));

    // 右侧主展示区（即时监视看板）
    const mainArea = document.createElement('div');
    mainArea.className = 'juus-main';
    mainArea.id = 'juus_main_area';

    body.appendChild(mainArea);
    pad.appendChild(body);
    container.appendChild(pad);
    renderCurrentView(mainArea);
}

function chatTabLabel() {
    const unread = contactsList.reduce((total, contact) => total + (contact.unread_count || 0), 0);
    return unread ? `[私聊 ${unread}条未读]` : '[私聊]';
}

function changeView(mode) {
    viewMode = mode;
    renderJuusPad();
}

function markContactRead(id) {
    const contact = contactsList.find(item => item.id === id);
    if (contact) contact.unread_count = 0;
    const tab = document.querySelector('[data-juus-chat-tab]');
    if (tab) tab.textContent = chatTabLabel();
    document.querySelectorAll('[data-juus-unread]').forEach(badge => {
        if (badge.dataset.juusUnread === id) badge.remove();
    });
}

function renderCurrentView(container) {
    const revision = ++viewRevision;
    if (!selectedContactId) {
        container.textContent = '';
        if (viewMode === 'chat' && filterContacts(contactsList, filters).length) {
            const hint = document.createElement('p');
            hint.className = 'juus-chat-empty';
            hint.textContent = '选择联系人查看消息';
            container.appendChild(hint);
        }
        return;
    }
    if (viewMode === 'detail') {
        renderDetailView(container, revision);
        return;
    }
    const contact = contactsList.find(item => item.id === selectedContactId);
    if (!contact) {
        container.innerHTML = '';
        return;
    }
    renderPrivateChat(container, contact, {
        isCurrent: () => revision === viewRevision && container.isConnected && viewMode === 'chat' && selectedContactId === contact.id,
        onRead: markContactRead,
        onBack: () => changeView('detail'),
        refresh: fetchAndRenderContacts,
        onNavigate: async (id, messageId) => {
            try {
                const result = await call('juus_manager', 'navigate_chat_invitation', id, messageId);
                if (result?.success) {
                    closeJuus();
                    callbacksRef?.showFullscreenText?.(result.messages);
                } else {
                    showToast(result?.message || '活动邀约已失效');
                    await fetchAndRenderContacts();
                }
            } catch (error) {
                showToast('前往失败');
            }
        },
    });
}

function renderSidebar(filtered) {
    const sidebar = document.createElement('div');
    sidebar.className = 'juus-sidebar';
    const list = document.createElement('div');
    list.className = 'juus-contacts-list';
    const filterBar = document.createElement('div');
    filterBar.className = 'juus-filter-bar';

    function updateList() {
        const previous = selectedContactId;
        const matches = filterContacts(contactsList, filters);
        resolveSelection(matches);
        renderContactList(list, matches);
        list.scrollTop = 0;
        for (const tag of filterBar.children) {
            tag.classList.toggle('selected', tag.dataset.faction === filters.faction);
        }
        // 仅在目标变化时更新右栏，避免中断输入、私聊阅读及异步取数。
        if (previous !== selectedContactId || !selectedContactId) {
            renderCurrentView(document.getElementById('juus_main_area'));
        }
    }

    for (const f of FACTIONS) {
        const tag = document.createElement('button');
        tag.type = 'button';
        tag.dataset.faction = f.key;
        tag.className = 'juus-filter-tag' + (filters.faction === f.key ? ' selected' : '');
        tag.textContent = f.label;
        tag.onclick = () => {
            filters.faction = f.key;
            updateList();
        };
        filterBar.appendChild(tag);
    }

    const controls = document.createElement('div');
    controls.className = 'juus-search';
    const search = document.createElement('input');
    search.type = 'search';
    search.placeholder = '搜索舰娘名称';
    search.setAttribute('aria-label', search.placeholder);
    search.autocomplete = 'off';
    search.value = filters.query;
    function applyQuery() {
        if (filters.query === search.value) return;
        filters.query = search.value;
        updateList();
    }
    search.oncompositionend = applyQuery;
    search.oninput = event => { if (!event.isComposing) applyQuery(); };
    search.onkeydown = event => event.stopPropagation();

    function makeSelect(key, label, options) {
        const select = document.createElement('select');
        select.setAttribute('aria-label', label);
        for (const [value, text] of [['', label], ...options]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = text;
            select.appendChild(option);
        }
        select.value = filters[key];
        select.onchange = () => {
            filters[key] = select.value;
            updateList();
        };
        return select;
    }
    const relations = new Set(contactsList.map(c => c.relationship_label).filter(Boolean));
    const relation = makeSelect('relation', '全部关系', [...relations].map(name => [name, name]));
    const status = makeSelect('status', '全部状态', [['online', '在线'], ['busy', '忙碌'], ['offline', '离线']]);
    const clear = document.createElement('button');
    clear.type = 'button';
    clear.textContent = '[重置]';
    clear.onclick = () => {
        filters = emptyFilters();
        search.value = relation.value = status.value = '';
        updateList();
    };
    controls.append(search, clear, relation, status);
    sidebar.append(filterBar, controls, list);
    renderContactList(list, filtered);
    return sidebar;
}

function renderContactList(list, filtered) {
    list.replaceChildren();
    if (!filtered.length) {
        const empty = document.createElement('div');
        empty.className = 'juus-list-empty';
        empty.textContent = contactsList.length ? '没有符合条件的舰娘' : '暂无联系人';
        list.appendChild(empty);
    } else {
        for (const c of filtered) {
            const item = document.createElement('div');
            item.className = 'juus-contact-item' + (c.id === selectedContactId ? ' selected' : '');
            item.onclick = () => {
                if (selectedContactId !== c.id) {
                    selectedContactId = c.id;
                    // 仅在 DOM 中切换选中高亮，不重建侧边栏，避免滚动位置回弹
                    list.querySelectorAll('.juus-contact-item').forEach(el => el.classList.remove('selected'));
                    item.classList.add('selected');

                    const main = document.getElementById('juus_main_area');
                    if (main) renderCurrentView(main);
                }
            };

            const img = document.createElement('img');
            img.src = c.avatar || `assets/avatars/${c.name}/${c.id}_default.webp`;
            img.alt = c.name;
            img.className = 'juus-contact-avatar';
            item.appendChild(img);

            const meta = document.createElement('div');
            meta.className = 'juus-contact-meta';

            const topRow = document.createElement('div');
            topRow.className = 'juus-contact-row-top';

            const name = document.createElement('span');
            name.className = 'juus-contact-name';
            name.textContent = c.name;
            topRow.appendChild(name);
            if (c.unread_count) {
                const unread = document.createElement('span');
                unread.className = 'juus-chat-unread';
                unread.dataset.juusUnread = c.id;
                unread.textContent = `${c.unread_count}条未读`;
                topRow.appendChild(unread);
            }

            meta.appendChild(topRow);

            // 状态标签排（非按钮不使用 []）
            const tags = document.createElement('div');
            tags.className = 'juus-contact-tags';

            // 初遇/关系徽章
            const metBadge = document.createElement('span');
            metBadge.className = 'juus-badge ' + (c.first_met ? 'juus-badge-met' : 'juus-badge-unmet');
            metBadge.textContent = c.first_met_label;
            tags.appendChild(metBadge);

            // 主状态徽章
            for (const t of c.status_tags) {
                const b = document.createElement('span');
                let cls = 'juus-badge-free';
                if (t === '工作中') cls = 'juus-badge-working';
                else if (t === '睡眠中') cls = 'juus-badge-sleeping';
                else if (t === '休息中') cls = 'juus-badge-resting';
                else if (t === '秘书舰') cls = 'juus-badge-sec';
                else if (t === '疲倦') cls = 'juus-badge-tired';
                else if (t === '同行中') cls = 'juus-badge-follow';
                b.className = `juus-badge ${cls}`;
                b.textContent = t;
                tags.appendChild(b);
            }

            meta.appendChild(tags);
            item.appendChild(meta);
            list.appendChild(item);
        }
    }

}

async function renderDetailView(container, revision) {
    container.innerHTML = '';

    const contactId = selectedContactId;
    let detail = null;

    if (selectedContactId) {
        detail = await call('juus_manager', 'get_contact_detail', contactId);
    } else {
        return;
    }

    if (!detail || revision !== viewRevision || !container.isConnected || viewMode !== 'detail' || selectedContactId !== contactId) {
        return;
    }

    const wrap = document.createElement('div');
    wrap.className = 'juus-detail-container';

    // 1. 实时监视看板 (Radar & Status)
    const statusSec = document.createElement('div');
    statusSec.className = 'juus-detail-status-section';

    const secTitle = document.createElement('div');
    secTitle.className = 'juus-section-title';
    secTitle.textContent = '舰娘状态';
    const privateButton = document.createElement('span');
    privateButton.className = 'juus-goto-btn';
    privateButton.textContent = '[私聊]';
    privateButton.onclick = () => changeView('chat');
    secTitle.appendChild(privateButton);
    statusSec.appendChild(secTitle);

    const locRow = document.createElement('div');
    locRow.className = 'juus-info-row';
    locRow.innerHTML = `<span class="juus-info-label">当前位置：</span><span class="juus-info-val" style="font-weight: bold;">${detail.location_text}</span>`;

    const gotoBtn = document.createElement('span');
    if (detail.is_current_location) {
        gotoBtn.className = 'juus-goto-btn disabled';
        gotoBtn.textContent = '[当前地点]';
    } else {
        gotoBtn.className = 'juus-goto-btn';
        gotoBtn.textContent = '[前往]';
        gotoBtn.onclick = async () => {
            try {
                const res = await call('juus_manager', 'navigate_to_contact', detail.id);
                closeJuus();
                if (res && res.success) {
                    if (callbacksRef) {
                        if (!callbacksRef.showFullscreenText?.(res.messages) && callbacksRef.refresh) {
                            callbacksRef.refresh();
                        }
                    }
                }
            } catch (err) {
                console.error('前往失败:', err);
            }
        };
    }
    locRow.appendChild(gotoBtn);
    statusSec.appendChild(locRow);

    // 呼叫沿用游戏中的实际时间推进，通讯面板本身不推进时间。
    const callRow = document.createElement('div');
    callRow.className = 'juus-info-row';
    const callLabel = document.createElement('span');
    callLabel.className = 'juus-info-label';
    callLabel.textContent = '赴约状态：';
    callRow.appendChild(callLabel);
    const callStatus = document.createElement('span');
    callStatus.className = 'juus-info-val';
    const hasCall = detail.call_status === 'travel' || detail.call_status === 'arrived';
    callStatus.textContent = detail.call_status === 'travel'
        ? `赴约途中（预计${detail.call_eta}分钟）`
        : detail.call_status === 'arrived' ? '已到达约定地点' : detail.call_reason || '可以呼叫';
    callRow.appendChild(callStatus);
    const callBtn = document.createElement('span');
    const enabled = hasCall || detail.call_available;
    callBtn.className = 'juus-goto-btn' + (enabled ? '' : ' disabled');
    callBtn.textContent = hasCall ? '[取消呼叫]' : '[呼叫]';
    if (enabled) {
        callBtn.onclick = async () => {
            callBtn.onclick = null;
            try {
                const result = await call('juus_manager', hasCall ? 'cancel_call' : 'call_contact', detail.id);
                showToast(result?.message || '呼叫失败');
            } catch (err) {
                console.error('呼叫操作失败:', err);
                showToast('呼叫操作失败');
            }
            await fetchAndRenderContacts();
        };
    }
    callRow.appendChild(callBtn);
    statusSec.appendChild(callRow);

    const actRow = document.createElement('div');
    actRow.className = 'juus-info-row';
    const tagHtml = detail.status_tags.map(t => `<span class="juus-badge juus-badge-loc" style="margin-right: 6px;">${t}</span>`).join('');
    actRow.innerHTML = `<span class="juus-info-label">行为状态：</span><span class="juus-info-val">${tagHtml || '自由行动'}</span>`;
    statusSec.appendChild(actRow);

    const chatStatusRow = document.createElement('div');
    chatStatusRow.className = 'juus-info-row';
    chatStatusRow.innerHTML = `<span class="juus-info-label">通讯状态：</span><span class="juus-info-val">${detail.chat_status}</span>`;
    statusSec.appendChild(chatStatusRow);

    wrap.appendChild(statusSec);

    // 2. 日程概况（统一为与舰娘状态相同的标签+值列格式）
    const schedSec = document.createElement('div');
    schedSec.className = 'juus-detail-status-section';

    const schedTitle = document.createElement('div');
    schedTitle.className = 'juus-section-title';
    schedTitle.textContent = '日程概况';
    schedSec.appendChild(schedTitle);

    const sleepRow = document.createElement('div');
    sleepRow.className = 'juus-info-row';
    sleepRow.innerHTML = `<span class="juus-info-label">睡眠作息：</span><span class="juus-info-val">${detail.sleep_schedule || '无'}</span>`;
    schedSec.appendChild(sleepRow);

    const workRow = document.createElement('div');
    workRow.className = 'juus-info-row';
    workRow.innerHTML = `<span class="juus-info-label">工作安排：</span><span class="juus-info-val">${detail.work_schedule || '无'}</span>`;
    schedSec.appendChild(workRow);

    wrap.appendChild(schedSec);

    container.appendChild(wrap);
}
