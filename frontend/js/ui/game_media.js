// 关闭图片时保留原始路径，重新开启后无需刷新当前页面。
let showImages = true;

export function imagesEnabled() {
    return showImages;
}

export function setGameImage(img, source) {
    if (!source) {
        delete img.dataset.gameSrc;
        img.removeAttribute('src');
        return;
    }
    img.dataset.gameSrc = source;
    if (showImages) img.src = source;
    else img.removeAttribute('src');
}

export function applyImageSetting(enabled) {
    showImages = enabled;
    document.documentElement.classList.toggle('no-game-images', !enabled);
    for (const img of document.querySelectorAll('img[data-game-src]')) {
        if (!enabled) img.removeAttribute('src');
        else if (img.getAttribute('src') !== img.dataset.gameSrc) img.src = img.dataset.gameSrc;
    }
    for (const card of document.querySelectorAll('#charaPortrait .npc-avatar.selected[data-npc-id]')) {
        const name = card.querySelector('.npc-avatar-name')?.textContent;
        if (name) card.title = enabled ? '查看' + name + '的立绘' : '选择' + name;
    }
}
