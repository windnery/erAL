import { call } from '../api.js';

const weekdays = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];
const noteLimit = 80;

function element(tag, className, text = '') {
    const node = document.createElement(tag);
    node.className = className;
    node.textContent = text;
    return node;
}

function button(label, click, className = 'calendar-action') {
    const node = element('button', className, label);
    node.type = 'button';
    node.onclick = click;
    return node;
}

export function renderCalendarButton(trigger, time) {
    const info = time.calendar;
    trigger.disabled = !info;
    trigger.textContent = `第${time.day}天`;
    if (!info) return;
    const refresh = () => {
        trigger.textContent = [
            '[日历]', `第${time.day}天`, info.date.replace(/^\d+年/, ''), info.weekday,
            info.season, info.weather, info.warning && '⚠', info.festival, info.note && '●',
        ].filter(Boolean).join(' ');
        trigger.title = ['查看港区日历', info.date, info.warning, info.note].filter(Boolean).join('　');
    };
    refresh();
    trigger.onclick = () => openCalendar(note => {
        info.note = note;
        refresh();
    });
}

function forecastView(forecast, today) {
    const section = element('section', 'calendar-forecast');
    for (const day of forecast) {
        const column = element('div', 'calendar-weather');
        const label = day.day === today ? '今天' : '明天';
        column.append(element('h3', '', `${label}天气　${day.date}`));
        for (const item of day.periods) {
            const line = element('div', 'calendar-period', `${item.start}–${item.end}　${item.weather}`);
            if (item.warning) line.append(element('span', 'calendar-warning', item.warning));
            column.append(line);
        }
        section.append(column);
    }
    return section;
}

function monthView(data, select) {
    const month = element('section', 'calendar-month');
    const first = data.dates[0];
    const nav = element('div', 'calendar-nav');
    const previous = button('上月', () => select(first.day - 1));
    previous.disabled = first.day === 1;
    const next = button('下月', () => select(first.day + data.dates.length));
    nav.append(element('h3', '', `${first.date.replace(/\d+日$/, '')} · ${first.season}`),
        previous, button('今天', () => select(data.today)), next);
    const grid = element('div', 'calendar-grid');
    for (const weekday of weekdays) grid.append(element('span', 'calendar-weekday', weekday));
    const offset = weekdays.indexOf(first.weekday);
    // 只让选中日期进入 Tab 顺序，方向键可逐日、逐周切换。
    data.dates.forEach((item, index) => {
        const isSelected = item.day === data.selected;
        const cell = button(String(index + 1), () => select(item.day), 'calendar-day');
        if (!index) cell.style.gridColumnStart = String(offset + 1);
        if (item.day === data.today) cell.setAttribute('aria-current', 'date');
        if (item.festival) cell.append(element('span', 'calendar-festival', '◆'));
        if (item.note) cell.append(element('span', 'calendar-marker', '●'));
        if (item.has_records) cell.className += ' has-records';
        cell.title = [item.date, item.weekday, item.day === data.today && '今天',
            item.festival, item.note, item.has_records && '有日记'].filter(Boolean).join('　');
        cell.setAttribute('aria-label', cell.title);
        cell.setAttribute('aria-pressed', String(isSelected));
        cell.tabIndex = isSelected ? 0 : -1;
        cell.onkeydown = event => {
            const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[event.key];
            if (!step || event.isComposing) return;
            event.preventDefault();
            if (item.day + step >= 1) return select(item.day + step);
        };
        grid.append(cell);
    });
    const legend = element('div', 'calendar-legend', '方框为今天　');
    legend.append(element('span', 'calendar-festival', '◆ 节日'), element('span', 'calendar-marker', '● 备忘'),
        element('span', 'calendar-record-key', '蓝线为日记'));
    month.append(nav, grid, legend);
    return month;
}

export async function openCalendar(onTodayNote) {
    if (document.getElementById('port_calendar')) return;
    const dialog = element('dialog', 'port-calendar');
    dialog.id = 'port_calendar';
    dialog.setAttribute('aria-label', '港区日历');
    const header = element('header', 'calendar-header');
    const content = element('div', 'calendar-content');
    const message = element('div', 'calendar-message');
    message.setAttribute('role', 'status');
    let loading = false;
    let saving = false;
    let unsaved = () => false;

    function close() {
        if (saving || unsaved()) return;
        dialog.close();
        dialog.remove();
    }
    header.append(element('h2', '', '港区日历'), button('[返回]', close));
    dialog.append(header, message, content);
    // 原生模态框限制键盘焦点，避免日期选择或备忘输入触发底层指令。
    dialog.onkeydown = event => event.stopPropagation();
    dialog.oncancel = event => {
        event.preventDefault();
        close();
    };
    document.body.append(dialog);
    dialog.showModal();

    async function select(day) {
        if (loading || saving || unsaved()) return;
        loading = true;
        message.textContent = '正在读取日历…';
        content.inert = true;
        try {
            const data = await call('time_manager', 'get_calendar', day);
            if (!dialog.open) return;
            message.textContent = '';
            content.inert = false;
            render(data);
            content.querySelector('[aria-pressed="true"]').focus({ preventScroll: true });
        } catch {
            message.textContent = '日历读取失败，请重试。';
            message.append(button('[重试]', () => select(day)));
        } finally {
            loading = false;
            content.inert = false;
        }
    }

    function render(data) {
        const selected = data.dates.find(item => item.day === data.selected);
        const details = element('section', 'calendar-details');
        const title = element('h3', '', `${selected.date}　${selected.weekday}　第${selected.day}天`);
        if (selected.festival) title.append(element('span', 'calendar-festival', selected.festival));
        const schedule = element('div', 'calendar-schedule');
        schedule.append(element('h3', '', '固定日程'));
        for (const line of data.schedule) schedule.append(element('div', '', line));

        const note = element('textarea', 'calendar-note');
        note.rows = 2;
        note.value = selected.note;
        note.placeholder = '写下这一天的安排…';
        note.setAttribute('aria-label', '当日备忘');
        const actions = element('div', 'calendar-actions');
        const counter = element('span', 'calendar-count');
        const save = button('保存', () => persist(note.value));
        const clear = button('清空', () => persist(''));
        const undo = button('撤销', () => {
            note.value = selected.note;
            update();
            note.focus();
        });
        function update() {
            // 与后端一样按 Unicode 字符计数，不把一个表情当成两个字符。
            const length = [...note.value].length;
            counter.textContent = `${length}/${noteLimit}`;
            save.disabled = note.value === selected.note || length > noteLimit;
            clear.disabled = !selected.note && !note.value;
            undo.disabled = note.value === selected.note;
            message.textContent = length > noteLimit ? '备忘最多可写 80 字。' : '';
        }
        unsaved = () => {
            if (note.value === selected.note) return false;
            message.textContent = '备忘还没保存，请先保存或撤销修改。';
            note.focus();
            return true;
        };
        async function persist(text) {
            if (saving || loading || [...text].length > noteLimit) return;
            saving = true;
            note.readOnly = true;
            save.disabled = clear.disabled = undo.disabled = true;
            message.textContent = '正在保存…';
            try {
                if (!await call('time_manager', 'set_calendar_note', selected.day, text)) {
                    throw new Error('保存失败');
                }
                selected.note = text.trim();
                if (selected.day === data.today) onTodayNote(selected.note);
                render(data);
                message.textContent = selected.note ? '备忘已保存。' : '备忘已清空。';
                content.querySelector('textarea').focus({ preventScroll: true });
            } catch {
                note.readOnly = false;
                update();
                message.textContent = '保存失败，修改已保留，请重试。';
            } finally {
                saving = false;
            }
        }
        note.oninput = update;
        note.onkeydown = event => {
            if (!event.isComposing && event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
                event.preventDefault();
                if (!save.disabled) return persist(note.value);
            }
        };
        update();
        actions.append(counter, save, undo, clear);
        details.append(title, note, actions, schedule);
        if (data.journal?.length) {
            const diary = element('section', 'calendar-schedule calendar-journal');
            diary.append(element('h3', '', '指挥官日记'));
            for (const line of data.journal) diary.append(element('div', '', line));
            details.append(diary);
        }
        content.replaceChildren(monthView(data, select), details, forecastView(data.forecast, data.today));
    }
    await select(0);
}
