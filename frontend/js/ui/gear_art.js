// 用同一套金属明暗和稀有度底板绘制装备图标。整张图在 96 格内完成，适配不同列表尺寸。
const colors = {
    普通: ['#e5eef4', '#91a6b5', '#44515e'],
    稀有: ['#a3e6ff', '#429de4', '#254176'],
    精锐: ['#e4bcff', '#9c68e5', '#523091'],
    超稀有: ['#fff1a3', '#edaf37', '#8b4913'],
    海上传奇: ['#a1faff', '#d58bff', '#a84676'],
};

const paint = {
    白鹰: '#426f96', 皇家: '#597d78', 重樱: '#467963', 铁血: '#6a7485',
    北方联合: '#6d91a2', 鸢尾教国: '#4c65a1', 撒丁帝国: '#79845a',
};
const ink = '#142236', shade = '#354960', steel = '#758ba0', light = '#cddde7', edge = '#f5fcff';
const red = '#f45b44', yellow = '#ffcf5a', glass = '#50c5e7';
const path = (d, fill, stroke = 'none', width = 1.7) =>
    `<path d="${d}" fill="${fill}" stroke="${stroke}" stroke-width="${width}"/>`;
const line = (d, color, width = 2) => path(d, 'none', color, width);
const oval = (x, y, rx, ry, fill, stroke = 'none', width = 1.6) =>
    `<ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${ry}" fill="${fill}" stroke="${stroke}" stroke-width="${width}"/>`;
const group = (transform, body) => `<g transform="${transform}">${body}</g>`;
const repeat = (count, draw) => Array.from({length: count}, (_, i) => draw(i)).join('');

function frame([shine, tint, dark], id) {
    return `<defs><linearGradient id="${id}" x1="5%" y1="0%" x2="85%" y2="100%">
        <stop stop-color="${dark}"/><stop offset=".7" stop-color="${tint}"/>
        <stop offset="1" stop-color="${shine}"/></linearGradient></defs>
        <rect x="1.5" y="1.5" width="93" height="93" rx="6" fill="url(#${id})"
          stroke="${shine}" stroke-width="3"/>
        <g opacity=".18">${path('M3 61L61 3H86L3 86ZM14 93L93 14V26L26 93Z', edge)}</g>
        <g opacity=".55">${line('M5 26V6H25M71 90H90V71', edge, 1.5)}</g>
        <g opacity=".32">${oval(48, 75, 35, 10, ink)}</g>`;
}

function boxArt(row, [shine, tint, dark]) {
    // 左、右箱壁各用一组斜坐标。品牌徽记压在顶盖，档次直接刻在铭牌上。
    const emblem = {
        克洛希德: 'M27 24L39 23L46 18L52 21L65 21L56 26L49 26L42 31L41 26Z',
        威斯克: 'M28 22L39 25L45 18L49 22L63 19L54 28L39 30Z',
        藏王重工: 'M26 27L42 19L46 23L54 19L65 24L51 23L42 28L39 25Z',
        伯鲁克: 'M39 19L49 18L49 22L61 20L58 25L48 26L47 30L37 31L40 27L30 28L33 23L42 23Z',
    }[row.brand];
    const left = group('matrix(1 .31 0 1 8 34)',
        path('M0 0H46V40H0Z', dark) +
        path('M4 8H42V33H4Z', tint, ink) +
        path('M9 14H37V29H9Z', shade, ink) +
        line('M12 18H33M12 23H27', light, 2.5) +
        repeat(2, i => group(`translate(${i * 31 + 3} 0)`,
            path('M0 0H9V40H0Z', steel, ink) +
            path('M1 0H5V39H1Z', light) +
            path('M-1 4H10V17L7 20H2L-1 17Z', shade, ink) +
            path('M1 6H8V12H1Z', shine) + line('M2 15H7', edge))));
    const right = group('matrix(1 -.43 0 1 54 48)',
        path('M0 0H34V40H0Z', shade) +
        path('M3 6H31V34H3Z', dark, ink) +
        path('M5 9H29V31H5Z', ink) +
        `<text x="17" y="26" fill="${shine}" font-family="Arial,sans-serif" font-weight="900"
          font-size="17" text-anchor="middle">T${Number(row.tier)}</text>` +
        line('M3 35H30', tint));
    return left + right +
        path('M8 34L54 48L88 33V73L54 88L8 74Z', 'none', ink, 3) +
        path('M7 26L40 11L89 25V36L54 51L7 37Z', tint, ink, 3) +
        path('M54 40L89 25V36L54 51Z', dark, ink) +
        path('M7 26L40 11L89 25L54 40Z', shine, ink) +
        path('M15 26L40 15L80 25L54 36Z', tint) +
        path(emblem || 'M39 18L59 23L47 29L28 24Z', dark) +
        line('M9 27L54 41L87 27M12 31L49 42', edge, 1.6) +
        repeat(2, i => group(`translate(${i * 31} ${i * 9.6})`,
            path('M10 27L20 30V43L10 40Z', shade, ink) +
            line('M12 30L17 32V39', light, 2.5))) +
        line('M8 69L55 83L87 69', ink, 3);
}

// 炮管从炮塔正面伸向右上方，每根保留炮口、套管和左侧反光。
function barrelCount(name) {
    const mark = name.match(/([双二三四五六八234568])[连联管]/)?.[1];
    if (!mark) return name.includes('连装') ? 2 : 1;
    return Number(mark) || ({双: 2, 二: 2, 三: 3, 四: 4, 五: 5, 六: 6, 八: 8})[mark];
}

function turret({name, type_id: type}, color) {
    const aa = type === 6 || type === 21;
    const heavy = [3, 4, 11].includes(type);
    const count = barrelCount(name);
    const width = Math.min(heavy ? 10 : aa ? 5.5 : 7.5, 32 / count);
    const gap = Math.min(15, 31 / Math.max(1, count - 1));
    const length = heavy ? (count >= 3 ? 46 : 51) : aa ? 43 : 39;
    const mount = path('M10 63Q11 46 41 46L70 59V72Q63 87 36 86Q13 84 10 73Z', shade, ink, 3) +
        oval(40, 64, 30, 14, steel, ink) +
        line('M14 72Q27 84 54 78M17 77L21 79M56 81L62 78', light) +
        path('M9 51L15 39L34 31L59 39L70 52L66 69L39 78L11 67Z', shade, ink, 3) +
        path('M9 51L15 39L34 31L59 39L40 49Z', light, ink) +
        path('M9 51L40 49L39 78L11 67Z', steel, ink) +
        path('M40 49L59 39L70 52L65 69L39 78Z', color, ink) +
        path('M11 51L34 51L22 57L11 56Z', light) +
        path('M13 60L37 68V74L13 66Z', color) +
        line('M15 39L34 32L56 39M11 51L39 49', edge, 2) +
        oval(30, 40, 9, 4, steel, shade) +
        line('M24 40L30 38L35 40', edge) +
        line('M16 60L28 64M16 64L25 67', ink, 2) +
        path('M36 48L48 42L67 50L60 65L44 71L35 59Z', ink, ink);
    const barrels = repeat(count, i => {
        const span = (i - (count - 1) / 2) * gap;
        const baseX = 46 + span * .77, baseY = 54 + span * .46;
        return group(`translate(${baseX} ${baseY}) rotate(${aa ? -54 : -44}) scale(${length / 50} ${width / 8})`,
            path('M-4 -6H14L17 -4H50V4H17L14 6H-4Z', steel, ink, 2.4) +
            path('M-3 1H15L18 2H50V4H17L14 6H-3Z', shade) +
            line('M-2 -4H12M17 -2H48', edge, 2) +
            line('M12 -5V5M17 -4V4M44 -4V4', ink, 1.5) +
            line('M39 -3V3', aa ? yellow : color, 3) +
            oval(50, 0, 2.4, 4, ink, light, 1.2));
    });
    return mount + barrels;
}

function torpedoes(row) {
    const count = Math.min(5, barrelCount(row.name));
    const gap = Math.min(16, 54 / count);
    const rack = path('M16 37H80V61H16Z', ink, ink, 3) + line('M18 40H78M18 57H78', steel, 3);
    const tubes = repeat(count, i => group(`translate(${48 + (i - (count - 1) / 2) * gap} 49) scale(${gap / 15} 1)`,
        path('M-6 28V-26Q-5 -35 0 -38Q5 -35 6 -26V28L2 33H-2Z', light, ink, 2) +
        path('M1 -27L6 -24V28L1 33Z', steel) +
        path('M-6 -23Q-5 -35 0 -38Q5 -35 6 -23Z', row.name.includes('磁性') ? glass : red, ink, 1.5) +
        line('M-3 -29L-1 -33M-3 -20V24', edge, 1.7) +
        path('M-7 -7H7V24L4 28H-4L-7 24Z', shade, ink, 2) +
        line('M-4 -5V22', steel, 3) + line('M-6 -13H6M-6 20H6', yellow, 3) +
        line('M-6 -5H6M-5 26H5', light, 2)));
    return group('rotate(39 48 48)', rack + tubes);
}

function airplane(row, color) {
    const torpedo = row.type_id === 8, bomber = row.type_id === 9;
    const floats = row.type_id === 12 || row.type_id === 15;
    const twin = /F7F|XF5F|大黄蜂|飞龙|天雷|XF5U/.test(row.name);
    const wingShape = torpedo ? 'M42 31L6 35L5 54L42 56Z'
        : bomber ? 'M43 30L29 36L8 38L4 48L15 54L32 51L43 56Z'
        : 'M42 32L9 39Q4 41 5 50L9 55L44 51Z';
    const wing = path(wingShape + 'M42 68L29 75L29 82L46 79Z', color, ink, 2.6) +
        path('M39 34L10 40L6 45L40 41Z', light) +
        path('M8 49L40 45V51L10 54Z', shade) +
        line('M14 40L15 51M30 38L32 50', ink, 1.3) +
        line('M8 42L39 35M31 76L44 71', edge) +
        oval(21, 45, 4, 4, row.gear_faction === '重樱' ? red : yellow, edge, 1.1) +
        (twin ? path('M26 25Q32 19 38 25V48L32 59L26 48Z', steel, ink, 2.4) +
            line('M20 22H44', ink, 3) + line('M26 26H37', yellow, 4) : '') +
        (bomber ? path('M24 49L29 48V60L26 64L23 60ZM32 49L37 48V60L34 64L31 60Z', steel, ink) : '');
    const underWing = floats ? path('M28 21L35 28V69L29 77L26 69Z', light, ink, 2.5) +
        line('M29 30V64', glass) : '';
    const prop = twin ? '' : line('M32 14L64 14', ink, 4) +
        line('M32 13L64 13', edge, 1.5) + oval(48, 14, 4, 5, red, ink);
    return group('rotate(37 48 48)',
        underWing + wing + group('translate(96 0) scale(-1 1)', underWing + wing) +
        path('M40 23Q48 7 56 23L57 44L52 78L48 86L44 78L39 44Z', color, ink, 3) +
        path('M41 23L47 18L46 77L41 46Z', light) +
        path('M40 22L48 15L56 22L57 29L39 29Z', yellow, ink) +
        prop +
        path('M43 38Q48 25 53 38L52 53L48 57L44 53Z', ink, ink) +
        path('M44 39L48 34L52 39L51 43H44Z', glass) +
        line('M45 40L47 37M46 46V51', edge) +
        line('M43 62H53', yellow, 3) + line('M48 70V82', red, 4) +
        (torpedo ? path('M52 34L56 23L60 34V67L56 73L52 67Z', light, ink) +
            line('M53 35H59', red, 5) + line('M54 40V63', edge) : ''));
}

function helicopter() {
    return path('M18 30L47 42L49 54L14 39L10 25H17Z', steel, ink, 3) +
        line('M40 66L39 74L73 78L82 74M54 67V76', ink, 4) +
        path('M31 48L40 34L64 37Q80 38 84 60L79 68L58 71L33 61Z', light, ink, 3) +
        path('M56 40L70 43L81 57L76 61L55 56Z', glass, ink) +
        path('M33 53L54 57L79 64L76 68L55 69L34 61Z', shade) +
        line('M45 39V55M64 41L67 59M50 41V25M9 15L20 43M6 33L23 23', ink, 3) +
        line('M12 14L88 36M8 34L90 16', ink, 5) +
        line('M12 13L88 35M8 33L90 15', edge, 1.5) + oval(50, 25, 6, 4, yellow, ink);
}

function auxiliary(row, color) {
    if (/雷达|仪|测距|声呐/.test(row.name)) {
        return path('M17 71L46 60L77 70L49 83Z', light, ink, 3) +
            path('M17 71L49 83L77 70V76L49 89L17 77Z', shade, ink) +
            path('M33 68L45 38H54L64 67L50 74Z', steel, ink, 3) +
            line('M50 69V48', edge, 4) +
            group('rotate(-25 48 39)',
                path('M12 21Q48 38 84 21L78 54Q48 74 18 54Z', color, ink, 3) +
                repeat(6, i => line(`M${18 + i * 12} ${i === 0 || i === 5 ? 25 : 30}l${5 - i * 2} 28`, light, 2)) +
                line('M16 33Q48 50 80 33M18 46Q48 65 78 46', light, 2) +
                line('M12 21Q48 38 84 21', edge, 3) +
                line('M48 58L48 13', ink, 4) + oval(48, 12, 5, 5, red, ink));
    }
    if (/维修/.test(row.name)) {
        return group('rotate(-40 48 48)', path('M42 33H54V80L48 87L42 80Z', shade, ink, 3) +
            path('M34 28Q30 10 48 10Q66 10 62 28L58 41H38Z', red, ink, 3) +
            line('M38 28L57 28', yellow, 4)) +
            group('rotate(39 48 48)',
                path('M41 38Q23 23 42 9V25H54V9Q73 23 55 38V78Q48 92 41 78Z', steel, ink, 3) +
                line('M43 40V75M37 20L38 31L43 35', edge, 3) + oval(48, 76, 3, 3, ink));
    }
    if (/隔舱|迷彩|装甲/.test(row.name)) {
        const camo = row.name.includes('迷彩');
        return repeat(3, i => group(`translate(0 ${-10 * i})`,
            path('M10 57L39 34L86 49V55L57 80L10 64Z', shade, ink, 3) +
            path('M10 57L39 34L86 49L57 73Z', camo ? '#659582' : steel, ink) +
            (camo ? path('M25 46L38 36L59 42L48 48L62 53L42 61L34 52ZM63 44L84 50L69 61L58 58L70 51Z', shade) : '') +
            line('M13 57L57 72L84 50M24 50L39 38L55 42', light) +
            oval(43, 42, 3, 2, ink) + oval(58, 64, 3, 2, ink)));
    }
    if (/灭火器|副油箱|滤清器/.test(row.name)) {
        return group('rotate(28 48 48)',
            path('M41 26Q15 24 20 58L24 68', 'none', ink, 6) +
            path('M37 14H65L54 19L61 23L49 22V31H41V18Z', steel, ink, 3) +
            path('M32 39Q32 20 58 28L66 38V75Q50 86 32 75Z', row.name.includes('灭火器') ? red : color, ink, 3) +
            line('M32 43H65M32 62H65', shade, 4) + line('M38 38V72', edge, 3) +
            path('M42 47H62V59H42Z', edge) + line('M46 51H57M46 55H53', shade));
    }
    return group('rotate(27 48 48)',
        path('M19 32H77V75H19Z', steel, ink, 3) +
        repeat(3, i => group(`translate(${27 + i * 21} 0)`,
            path('M-9 25L-6 17H6L9 25V74L5 80H-5L-9 74Z', shade, ink, 2.5) +
            path('M-8 24L-5 17H5L8 24V70H-8Z', color) +
            line('M-5 24V69', light, 3) +
            line('M-8 32H8M-8 64H8', yellow, 4) + oval(0, 18, 7, 4, light, ink))));
}

let serial = 0;
export function gearArt(row) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('class', 'gear-art');
    svg.setAttribute('viewBox', '0 0 96 96');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    svg.setAttribute('stroke-linejoin', 'round');
    svg.setAttribute('stroke-linecap', 'round');
    const palette = colors[row.rarity] || colors.普通;
    const color = paint[row.gear_faction] || '#5d788c';
    const type = row.type_id;
    let body;
    if (row.is_tech_box || row.brand) body = boxArt(row, palette);
    else if ([1, 2, 3, 4, 6, 11, 21].includes(type)) body = turret(row, color);
    else if ([5, 13].includes(type)) body = torpedoes(row);
    else if ([7, 8, 9, 12, 15].includes(type)) body = airplane(row, color);
    else if (type === 17) body = helicopter();
    else body = auxiliary(row, color);
    // 只拼接上方绘制函数产生的固定图元，装备名、描述等外部文本不写入标记。
    svg.innerHTML = frame(palette, 'gear-bg-' + (++serial)) + body;
    return svg;
}
