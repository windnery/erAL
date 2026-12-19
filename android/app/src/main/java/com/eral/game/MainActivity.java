package com.eral.game;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import androidx.core.content.FileProvider;
import androidx.webkit.WebViewAssetLoader;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;

import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.util.Collections;

public class MainActivity extends Activity {
    private static final String ASSET_HOST = "appassets.androidplatform.net";
    private WebView webView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        WebViewAssetLoader loader = new WebViewAssetLoader.Builder()
                .addPathHandler("/assets/", new WebViewAssetLoader.AssetsPathHandler(this))
                .build();

        webView = new WebView(this);
        webView.getSettings().setJavaScriptEnabled(true);
        webView.getSettings().setDomStorageEnabled(true);
        webView.getSettings().setAllowFileAccess(false);
        webView.getSettings().setAllowContentAccess(false);
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return !isGameAsset(request.getUrl());
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                if (isGameAsset(request.getUrl())) {
                    WebResourceResponse response = loader.shouldInterceptRequest(request.getUrl());
                    if (response != null) {
                        return response;
                    }
                }
                // 原生桥只服务安装包内的游戏页面，拒绝外部资源和导航。
                return new WebResourceResponse("text/plain", "UTF-8", 404, "Not Found",
                        Collections.emptyMap(), new ByteArrayInputStream(new byte[0]));
            }
        });
        webView.addJavascriptInterface(new GameBridge(getFilesDir()), "eralAndroid");
        setContentView(webView);
        webView.loadUrl("https://" + ASSET_HOST + "/assets/index.html");
    }

    private static boolean isGameAsset(Uri uri) {
        String path = uri.getPath();
        return "https".equals(uri.getScheme()) && ASSET_HOST.equals(uri.getHost())
                && path != null && path.startsWith("/assets/");
    }

    // 所有请求在原生桥的后台线程串行执行，避免同时修改同一个游戏世界。
    public static final class GameBridge {
        private final File filesDir;
        private PyObject game;

        GameBridge(File filesDir) {
            this.filesDir = filesDir;
        }

        @JavascriptInterface
        public synchronized String request(String payload) {
            try {
                if (game == null) {
                    game = Python.getInstance().getModule("eral_android")
                            .callAttr("AndroidGame", filesDir.getAbsolutePath());
                }
                return game.callAttr("request", payload).toString();
            } catch (Exception error) {
                return "{\"success\":false,\"error\":"
                        + JSONObject.quote(String.valueOf(error.getMessage())) + "}";
            }
        }
    }

    @Override
    public void onBackPressed() {
        new AlertDialog.Builder(this)
                .setMessage("退出游戏前请保存进度。")
                .setNegativeButton("取消", null)
                .setNeutralButton("导出日志", (dialog, which) -> shareCrashLog())
                .setPositiveButton("退出", (dialog, which) -> finish())
                .show();
    }

    private void shareCrashLog() {
        File file = new File(getFilesDir(), "logs/crash.log");
        if (!file.isFile() || file.length() == 0) {
            Toast.makeText(this, "当前没有崩溃日志", Toast.LENGTH_SHORT).show();
            return;
        }
        Uri uri = FileProvider.getUriForFile(this, getPackageName() + ".files", file);
        Intent intent = new Intent(Intent.ACTION_SEND);
        intent.setType("text/plain");
        intent.putExtra(Intent.EXTRA_STREAM, uri);
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        startActivity(Intent.createChooser(intent, "分享崩溃日志"));
    }

    @Override
    protected void onDestroy() {
        if (webView != null) {
            webView.removeJavascriptInterface("eralAndroid");
            webView.destroy();
        }
        super.onDestroy();
    }
}
