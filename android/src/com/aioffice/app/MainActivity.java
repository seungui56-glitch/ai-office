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
import java.security.MessageDigest;
import java.util.Locale;
import java.util.regex.Matcher;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.util.regex.Pattern;

/**
 * AI 오피스 서버 화면을 보여주는 가벼운 WebView 앱.
 * 사무실 아이디(또는 같은 와이파이의 서버 주소)를 처음 한 번 입력한다.
 */
public class MainActivity extends Activity {
    private static final Pattern CODE = Pattern.compile("^[a-z0-9가-힣_-]{6,30}$");
    private static final Pattern TUNNEL = Pattern.compile("\"message\":\"(https://[a-z0-9-]+\\.(?:trycloudflare\\.com|lhr\\.life))\"");
    private WebView web;
    private SharedPreferences prefs;
    private boolean resolving = false, retried = false;
    private long lastLost = 0;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = getSharedPreferences("office", MODE_PRIVATE);
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#f3f4f7"));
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
                ask("사무실에 연결할 수 없어요. 본사 PC가 켜져 있는지, 아이디가 맞는지 확인하세요.");
            }
            @Override
            public void onPageFinished(WebView v, String url) { if (url != null && url.startsWith("http")) retried = false; }
        });
        setContentView(web);
        if (prefs.getString("code", "").length() == 0 && prefs.getString("url", "").length() == 0)
            ask("PC에서 정한 사무실 아이디를 입력하세요.\n처음 한 번은 PC 화면에서 \"허용\"을 눌러야 연결됩니다.");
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

    private void load(String url, boolean passToken) {
        String t = prefs.getString("token", "");
        web.loadUrl(url + (url.endsWith("/") ? "" : "/") + (passToken && t.length() > 0 ? "#t=" + t : code().length() > 0 ? "#id=" + android.net.Uri.encode(code()) : ""));
    }

    private static String hex(byte[] b) { StringBuilder sb = new StringBuilder(); for (byte x : b) sb.append(String.format("%02x", x & 0xff)); return sb.toString(); }
    private static String sha256(String s) throws Exception { return hex(MessageDigest.getInstance("SHA-256").digest(s.getBytes("UTF-8"))); }
    private static String get(String u) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(u).openConnection();
        c.setConnectTimeout(15000); c.setReadTimeout(15000);
        BufferedReader r = new BufferedReader(new InputStreamReader(c.getInputStream(), "UTF-8"));
        StringBuilder sb = new StringBuilder(); String line;
        while ((line = r.readLine()) != null) sb.append(line).append('\n');
        r.close(); return sb.toString();
    }
    /** 아이디로 찾은 주소가 진짜 내 사무실인지 확인한다. 로그인 정보를 아는 쪽만 맞는 답을 낼 수 있다. */
    private boolean proven(String url, String token) {
        try {
            String n = sha256("n" + System.nanoTime() + Math.random()).substring(0, 32), k = sha256("k:" + token).substring(0, 16);
            Mac mac = Mac.getInstance("HmacSHA256"); mac.init(new SecretKeySpec(token.getBytes("UTF-8"), "HmacSHA256"));
            String want = hex(mac.doFinal((n + "|" + url).getBytes("UTF-8")));
            return get(url + "/api/proof?k=" + k + "&n=" + n).contains("\"" + want + "\"");
        } catch (Exception e) { return false; }
    }

    /** 코드가 있으면 지금 주소를 찾아 접속하고, 없으면 저장된 주소로 접속한다. again: 이미 열려 있는 화면에서 다시 찾는 경우 */
    private void connect(final boolean again) {
        final String code = code();
        if (code.length() == 0) { load(prefs.getString("url", ""), true); return; }
        if (resolving) return;
        resolving = true;
        new Thread(new Runnable() { public void run() {
            String found = "", err = "";
            try {
                String topic = "aioffice-" + sha256("aioffice-id:" + code).substring(0, 32);
                for (String line : get("https://ntfy.sh/" + topic + "/json?poll=1&since=12h").split("\n")) { Matcher m = TUNNEL.matcher(line); if (m.find()) found = m.group(1); }
            } catch (Exception e) { err = String.valueOf(e.getMessage()); }
            String tk = prefs.getString("token", "");
            final boolean pass = found.length() > 0 && tk.length() > 0 && proven(found, tk);
            final String url = found, error = err;
            runOnUiThread(new Runnable() { public void run() {
                resolving = false;
                if (url.length() == 0) {
                    ask(error.length() > 0 ? "아이디 확인에 실패했어요. 인터넷 연결을 확인하세요." : "이 아이디의 사무실을 찾지 못했어요. 본사 PC가 켜져 있는지, 아이디가 맞는지 확인하세요.");
                    return;
                }
                String cur = web.getUrl();
                if (again && !retried && cur != null && cur.startsWith(url)) return; // 주소는 그대로 — 화면이 알아서 다시 잇는다
                prefs.edit().putString("url", url).apply();
                load(url, pass);
            } });
        } }).start();
    }

    private void ask(String message) {
        final EditText input = new EditText(this);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setHint("사무실 아이디");
        String saved = prefs.getString("codeShown", "");
        input.setText(saved.length() > 0 ? saved : (code().length() > 0 ? code() : prefs.getString("url", "")));
        new AlertDialog.Builder(this).setTitle("사무실 접속").setMessage(message).setView(input).setCancelable(false)
            .setPositiveButton("접속", new DialogInterface.OnClickListener() {
                public void onClick(DialogInterface d, int w) {
                    String u = input.getText().toString().trim();
                    if (u.length() == 0) { ask("아이디를 입력하세요."); return; }
                    String c = u.toLowerCase(Locale.ROOT);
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
            .setItems(new String[]{"새로고침", "사무실 아이디 변경", "앱 종료"}, new DialogInterface.OnClickListener() {
                public void onClick(DialogInterface d, int w) {
                    if (w == 0) web.reload(); else if (w == 1) ask("새 사무실 아이디를 입력하세요."); else finish();
                }
            }).show();
    }
}
