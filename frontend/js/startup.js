// 主模块的依赖出错时，它自身的错误处理和菜单事件都还没有绑定。
import('./main.js').then(() => {
    document.getElementById('startup_status').hidden = true;
    document.getElementById('menu_options').hidden = false;
}).catch(error => {
    const localFile = window.location.protocol === 'file:';
    document.getElementById('startup_message').textContent = localFile
        ? '游戏加载失败。请关闭此页，双击项目根目录中的「启动游戏.cmd」。'
        : '游戏加载失败。请重新加载，若仍无法启动，请检查游戏文件是否完整。';
    console.error('游戏加载失败', error);
    if (localFile) {
        // 直接打开网页时浏览器会阻止模块加载，刷新也无法连接游戏。
        document.querySelector('.title-art:not([src])')?.remove();
        return;
    }

    const retry = document.getElementById('startup_retry');
    // 整页重载才能清除本页已失败的模块记录。
    retry.addEventListener('click', () => window.location.reload());
    retry.hidden = false;

    // 只有错误上报需要等桌面接口，接口或上报模块不可用也不影响重试。
    const report = () => import('./api.js').then(({ reportFrontendError }) => reportFrontendError({
        message: error?.message || String(error),
        source: 'js/main.js',
        stack: error?.stack || '',
    })).catch(() => {});
    if (window.chrome?.webview && !window.pywebview?.api?.report_frontend_error && !window.eralAndroid?.request) {
        window.addEventListener('pywebviewready', report, { once: true });
    } else {
        report();
    }
});
