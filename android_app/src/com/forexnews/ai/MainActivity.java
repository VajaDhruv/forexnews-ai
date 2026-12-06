package com.forexnews.ai;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Bundle;
import android.view.Gravity;
import android.view.ViewGroup;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;

public class MainActivity extends Activity {
    private static final String PREFS_NAME = "ForexNewsAIPrefs";
    private static final String KEY_URL = "server_url";
    private static final String DEFAULT_URL = "http://10.0.2.2:8000";

    private WebView webView;
    private SharedPreferences prefs;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences(PREFS_NAME, MODE_PRIVATE);

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#060A13"));

        webView = new WebView(this);
        webView.setBackgroundColor(Color.parseColor("#060A13"));
        webView.clearCache(true);
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setDatabaseEnabled(true);
        ws.setUseWideViewPort(true);
        ws.setLoadWithOverviewMode(true);
        ws.setCacheMode(WebSettings.LOAD_NO_CACHE);
        ws.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request != null && request.isForMainFrame()) {
                    String currentUrl = prefs.getString(KEY_URL, DEFAULT_URL);
                    String html = "<html><body style='background:#060a13;color:#f1f5f9;font-family:sans-serif;padding:28px;'>"
                            + "<h2 style='color:#22d3ee;'>ForexNews AI — Connect to Server</h2>"
                            + "<p>Could not reach <b>" + currentUrl + "</b>.</p>"
                            + "<p>Start <b>start_forexnews.bat</b> on your PC and tap <b>Server URL</b> (top-right) to enter your PC's Wi-Fi IP (e.g. http://192.168.1.5:8000) or your live cloud URL.</p>"
                            + "</body></html>";
                    view.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null);
                }
            }
        });

        root.addView(webView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        Button cfgBtn = new Button(this);
        cfgBtn.setText("URL");
        cfgBtn.setTextSize(10f);
        cfgBtn.setAlpha(0.85f);
        cfgBtn.setTextColor(Color.parseColor("#22D3EE"));
        cfgBtn.setBackgroundColor(Color.parseColor("#11192C"));
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.gravity = Gravity.BOTTOM | Gravity.END;
        lp.setMargins(0, 0, 12, 160);
        cfgBtn.setOnClickListener(v -> showUrlDialog());
        root.addView(cfgBtn, lp);

        setContentView(root);
        webView.loadUrl(prefs.getString(KEY_URL, DEFAULT_URL));
    }

    private void showUrlDialog() {
        EditText input = new EditText(this);
        input.setText(prefs.getString(KEY_URL, DEFAULT_URL));
        new AlertDialog.Builder(this)
                .setTitle("ForexNews AI Server URL")
                .setMessage("Enter your PC Wi-Fi URL (e.g. http://192.168.1.5:8000) or deployed URL. All future edits update automatically:")
                .setView(input)
                .setPositiveButton("Connect", (d, w) -> {
                    String url = input.getText().toString().trim();
                    if (!url.startsWith("http://") && !url.startsWith("https://")) {
                        url = "http://" + url;
                    }
                    prefs.edit().putString(KEY_URL, url).apply();
                    webView.loadUrl(url);
                })
                .setNegativeButton("Cancel", null)
                .show();
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }
}
