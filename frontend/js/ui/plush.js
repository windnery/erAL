// 每行从图像的左边缘画到中心，再镜像得到另一半。点号留空。
const PALETTE = {
    K: '#374260', W: '#fffaf2', S: '#bdd5ee', E: '#201b32',
    P: '#ff9ebc', C: '#ff8c95', Y: '#ffe369', y: '#edb33c',
    O: '#ffab4d', o: '#e06b35', G: '#c88855', g: '#915845',
    b: '#5687db', T: '#ffe0af', R: '#f35967', t: '#28aeaa',
};

const PLUSH = {
    rabbit: [
        '...KK....', '..KWWK...', '..KWPK...',
        '..KWPK...', '..KWPKKKK', '..KWWWWWW',
        '.KWWWWWWW', '.KWWWEWWW', '.KWWWEWWP',
        '.KWCCWWWE', '..KSWWWWW', '...KKTTTt',
        '..KWWKTTt', '..KSWWSWW', '...KSSWWW',
        '...KWWKSS', '...KSSKKK', '....KK...',
    ],
    cat: [
        '.........', '..KK.....', '..KOK...K',
        '..KOKKKOO', '..KOPKOOo', '.KOOOOOOo',
        '.KOOoOOOW', '.KOOEOWWW', '.KooEOWWP',
        '.KOCPWWWE', '..KoWWWWW', '...KKoooR',
        '..KOOORRR', '..KoOOKWW', '...KooWWW',
        '...KWWKWW', '...KooKKK', '....KK...',
    ],
    penguin: [
        '.......KK', '.....KKbb', '....Kbbbb',
        '...KbbWWW', '..KbbWWWW', '..KbWWWWW',
        '..KbWEWWW', '..KbWEWWY', '..KbWCCWy',
        '..KbWWWWW', '.KbbWWWWW', '.KbbRRRRR',
        'KbKbWWWWW', 'KKKbWWWWW', '..KbbWWWW',
        '...Kbbbbb', '...KYYKKK', '..KyyyK..',
    ],
    bear: [
        '.........', '...KKK...', '..KGGGKKK',
        '.KGTTTGGG', '.KGTTGGGG', '..KGGGGGG',
        '..KGGGGGG', '.KGGGEGTT', '.KGGGETTE',
        '.KGCCGTTE', '..KgGGTTT', '...KgGGGG',
        '..KGGKRRR', '..KgGGKTT', '...KgGTTT',
        '..KTTKgGG', '..KTTgKKK', '...KKK...',
    ],
    seal: [
        '.........', '.........', '......KKK',
        '....KKWWW', '...KWWWWW', '..KWWWWWW',
        '.KWWWEWWW', '.KWWWEWWS', '.KWCCWSSE',
        'KWKWWKWSE', '.KWWKWWWW', '..KSSWWWW',
        '...KSSWWW', '..KWKWWWW', '.KWSWKSSW',
        '.KSSK.KKK', '..KK.....', '.........',
    ],
    chick: [
        '........K', '.......KY', '......KKY',
        '....KKYYY', '...KYYYYY', '..KYYYYYY',
        '..KYYEYYY', '.KYYYEYYO', '.KYCCYYOO',
        '.KYYYYYYo', '..KYYYYYY', '.KyKKYYYY',
        '.KYYyKYYW', '..KyKYYWW', '...KyYYYY',
        '....Kyyyy', '....KKoKK', '....KoK..',
    ],
};

export function plushIcon(id) {
    const canvas = document.createElement('canvas');
    canvas.width = 18;
    canvas.height = 18;
    canvas.setAttribute('aria-hidden', 'true');


    const pattern = PLUSH[id];
    if (!pattern) return canvas;

    const ctx = canvas.getContext('2d');
    for (let y = 0; y < pattern.length; y++) {
        const row = pattern[y];
        for (let x = 0; x < row.length; x++) {
            const color = PALETTE[row[x]];
            if (!color) continue;
            ctx.fillStyle = color;
            ctx.fillRect(x, y, 1, 1);
            ctx.fillRect(17 - x, y, 1, 1);
        }
    }
    return canvas;
}
