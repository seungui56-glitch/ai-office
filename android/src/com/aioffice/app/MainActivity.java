package com.aioffice.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.DialogInterface;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Bundle;
import android.text.InputType;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * AI 오피스 서버 화면을 보여주는 가벼운 WebView 앱.
 * 사무실 코드(인터넷 어디서나) 또는 서버 주소(같은 와이파이)를 처음 한 번 입력한다.
 */
public class MainActivity extends Activity {
    private static final Pattern CODE = Pattern.compile("^[a-z2-9]{12}$");
    private static final Pattern TUNNEL = Pattern.compile("\"message\":\"(https://[a-z0-9-]+\\.trycloudflare\\.com)\"");
    private WebView web;
    private SharedPreferences prefs;
    private boolean resolving = false, retried = false;
    private long lastLost = 0;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = getSharedPreferences("office", MODE_PRIVATE);
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#ffe9ee"));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        web.addJavascriptInterface(new Bridge(), "AndroidOffice");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedError(WebView v, WebResourceRequest req, WebResourceError err) {
                if (!req.isForMainFrame()) return;
                // 코드로 접속 중이면 주소가 바뀌었을 수 있으니 한 번 더 찾아본다
                if (code().length() > 0 && !retried) { retried = true; connect(true); return; }
                ask("사무실에 연결할 수 없어요. 본사 PC가 켜져 있는지, 코드(또는 주소)가 맞는지 확인하세요.");
            }
            @Override
            public void onPageFinished(WebView v, String url) { if (url != null && url.startsWith("http")) retried = false; }
        });
        setContentView(web);
        if (prefs.getString("code", "").length() == 0 && prefs.getString("url", "").length() == 0)
            ask("본사 PC의 설정 → \"인터넷 어디서나 접속\"에 나오는 사무실 코드를 입력하세요.\n(같은 와이파이라면 http://PC주소:8787 도 됩니다)");
        else connect(false);
    }

    private String code() { return prefs.getString("code", ""); }

    /** 화면이 알려 주는 것: 로그인 정보 저장, 연결 끊김 */
    private class Bridge {
        @JavascriptInterface
        public void token(String t) { if (t != null && t.matches("[0-9a-f]{64}")) prefs.edit().putString("token", t).apply(); }
        @JavascriptInterface
        public void lost(String x) {
            if (code().length() == 0 || System.currentTimeMillis() - lastLost < 30000) return;
            lastLost = System.currentTimeMillis();
            runOnUiThread(new Runnable() { public void run() { connect(true); } });
        }
    }

    private void load(String url) {
        String t = prefs.getString("token", "");
        web.loadUrl(url + (url.endsWith("/") ? "" : "/") + (t.length() > 0 ? "#t=" + t : ""));
    }

    /** 코드가 있으면 지금 주소를 찾아 접속하고, 없으면 저장된 주소로 접속한다. again: 이미 열려 있는 화면에서 다시 찾는 경우 */
    private void connect(final boolean again) {
        final String code = code();
        if (code.length() == 0) { load(prefs.getString("url", "")); return; }
        if (resolving) return;
        resolving = true;
        new Thread(new Runnable() { public void run() {
            String found = "", err = "";
            try {
                HttpURLConnection c = (HttpURLConnection) new URL("https://ntfy.sh/aioffice-" + code + "/json?poll=1&since=12h").openConnection();
                c.setConnectTimeout(15000); c.setReadTimeout(15000);
                BufferedReader r = new BufferedReader(new InputStreamReader(c.getInputStream(), "UTF-8"));
                String line;
                while ((line = r.readLine()) != null) { Matcher m = TUNNEL.matcher(line); if (m.find()) found = m.group(1); }
                r.close();
            } catch (Exception e) { err = String.valueOf(e.getMessage()); }
            final String url = found, error = err;
            runOnUiThread(new Runnable() { public void run() {
                resolving = false;
                if (url.length() == 0) {
                    ask(error.length() > 0 ? "코드 확인에 실패했어요. 인터넷 연결을 확인하세요." : "이 코드의 사무실을 찾지 못했어요. 본사 PC가 켜져 있고 \"인터넷 어디서나 접속\"이 켜져 있는지 확인하세요.");
                    return;
                }
                String cur = web.getUrl();
                if (again && !retried && cur != null && cur.startsWith(url)) return; // 주소는 그대로 — 화면이 알아서 다시 잇는다
                prefs.edit().putString("url", url).apply();
                load(url);
            } });
        } }).start();
    }

    private void ask(String message) {
        final EditText input = new EditText(this);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setHint("abcd-efgh-jkmn 또는 http://PC주소:8787");
        String saved = prefs.getString("codeShown", "");
        input.setText(saved.length() > 0 ? saved : (code().length() > 0 ? code() : prefs.getString("url", "")));
        new AlertDialog.Builder(this).setTitle("사무실 접속").setMessage(message).setView(input).setCancelable(false)
            .setPositiveButton("접속", new DialogInterface.OnClickListener() {
                public void onClick(DialogInterface d, int w) {
                    String u = input.getText().toString().trim();
                    if (u.length() == 0) { ask("코드나 주소를 입력하세요."); return; }
                    String c = u.toLowerCase().replaceAll("[^a-z0-9]", "");
                    retried = false;
                    if (!u.contains(".") && !u.contains(":") && CODE.matcher(c).matches()) {
                        prefs.edit().putString("code", c).putString("codeShown", u).putString("url", "").apply();
                    } else {
                        if (!u.startsWith("http://") && !u.startsWith("https://")) u = "http://" + u;
                        prefs.edit().putString("code", "").putString("codeShown", "").putString("url", u).apply();
                    }
                    connect(false);
                }
            })
            .setNegativeButton("닫기", new DialogInterface.OnClickListener() {
                public void onClick(DialogInterface d, int w) { if (code().length() == 0 && prefs.getString("url", "").length() == 0) finish(); }
            }).show();
    }

    @Override
    protected void onResume() {
        super.onResume();
        // 앱으로 돌아왔을 때 주소가 바뀌었는지 조용히 확인한다
        if (web != null && code().length() > 0 && web.getUrl() != null && System.currentTimeMillis() - lastLost > 30000) { lastLost = System.currentTimeMillis(); connect(true); }
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) { web.goBack(); return; }
        new AlertDialog.Builder(this).setTitle("AI 오피스")
            .setItems(new String[]{"새로고침", "사무실 코드·주소 변경", "앱 종료"}, new DialogInterface.OnClickListener() {
                public void onClick(DialogInterface d, int w) {
                    if (w == 0) web.reload(); else if (w == 1) ask("새 사무실 코드나 주소를 입력하세요."); else finish();
                }
            }).show();
    }
}
