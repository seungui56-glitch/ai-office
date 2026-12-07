package com.fairy.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.speech.RecognizerIntent;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.text.InputType;
import android.view.ViewGroup;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/**
 * Fairy 휴대폰 앱: 본체(노트북)의 휴대폰 화면을 앱 창으로 띄우고, 말하기·듣기는 휴대폰의 음성 기능으로 한다.
 * 실행은 전부 본체에서 일어난다. 연동 아이디로 찾은 주소는 접속 키를 아는 본체인지 확인한 뒤에만 키를 보낸다.
 */
public class MainActivity extends Activity {
    private static final Pattern ID = Pattern.compile("^[a-z0-9가-힣_-]{6,30}$");
    private static final Pattern TUNNEL = Pattern.compile("^https://[a-z0-9-]+\\.(trycloudflare\\.com|lhr\\.life)$");
    private static final int LISTEN = 7;
    private WebView web;
    private SharedPreferences prefs;
    private TextToSpeech tts;
    private boolean ttsReady = false, retried = false, finding = false;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = getSharedPreferences("fairy", MODE_PRIVATE);
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#040f33"));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        web.addJavascriptInterface(new Bridge(), "FairyApp");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedError(WebView v, WebResourceRequest req, WebResourceError err) {
                if (!req.isForMainFrame()) return;
                if (isId(target()) && !retried) { retried = true; connect(); return; }   // 터널 주소가 바뀌었을 수 있다
                setup("본체에 연결하지 못했습니다. 노트북에서 Fairy가 켜져 있는지 확인해 주십시오.");
            }
            @Override
            public void onPageFinished(WebView v, String url) { if (url != null && url.startsWith("http")) retried = false; }
        });
        setContentView(web);
        tts = new TextToSpeech(this, new TextToSpeech.OnInitListener() {
            public void onInit(int st) {
                if (st == TextToSpeech.SUCCESS) { tts.setLanguage(Locale.KOREAN); ttsReady = true; }
            }
        });
        tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            public void onStart(String id) {}
            public void onDone(String id) { js("window.fairySpoke && window.fairySpoke()"); }
            public void onError(String id) { js("window.fairySpoke && window.fairySpoke()"); }
        });
        if (target().length() == 0) setup("본체(노트북) Fairy의 설정 → '기기 연결'에 나오는 정보를 넣어 주십시오.");
        else connect();
    }

    private String target() { return prefs.getString("target", ""); }
    private String key() { return prefs.getString("key", ""); }
    private static boolean isId(String t) { return ID.matcher(t.toLowerCase(Locale.ROOT)).matches(); }

    private void js(final String code) {
        runOnUiThread(new Runnable() { public void run() { web.evaluateJavascript(code, null); } });
    }

    /** 화면(JavaScript)이 부르는 휴대폰 기능 */
    private class Bridge {
        @JavascriptInterface
        public void listen() {
            runOnUiThread(new Runnable() { public void run() {
                Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
                i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
                i.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ko-KR");
                i.putExtra(RecognizerIntent.EXTRA_PROMPT, "Fairy에게 말하기");
                try { startActivityForResult(i, LISTEN); }
                catch (ActivityNotFoundException e) {
                    Toast.makeText(MainActivity.this, "이 휴대폰에 음성 인식(Google 앱)이 없습니다", Toast.LENGTH_LONG).show();
                    js("window.fairyHeard && window.fairyHeard('')");
                }
            } });
        }
        @JavascriptInterface
        public void speak(String text, float rate, float pitch) {
            if (!ttsReady) { js("window.fairySpoke && window.fairySpoke()"); return; }
            tts.setSpeechRate(rate); tts.setPitch(pitch);
            tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "fairy" + System.nanoTime());
        }
        @JavascriptInterface
        public void stop() { if (tts != null) tts.stop(); }
        @JavascriptInterface
        public void setup() {
            runOnUiThread(new Runnable() { public void run() { MainActivity.this.setup("연결할 본체 정보를 바꿉니다."); } });
        }
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        if (req != LISTEN) return;
        String text = "";
        if (res == RESULT_OK && data != null) {
            ArrayList<String> r = data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
            if (r != null && !r.isEmpty()) text = r.get(0);
        }
        js("window.fairyHeard && window.fairyHeard(" + JSONObject.quote(text) + ")");
    }

    // ── 연결 ──
    private void load(String base) {
        web.loadUrl(base.replaceAll("/+$", "") + "/?key=" + Uri.encode(key()));
    }

    private void connect() {
        final String t = target();
        if (!isId(t)) { load(t.startsWith("http") ? t : "http://" + t); return; }
        if (finding) return;
        finding = true;
        new Thread(new Runnable() { public void run() {
            String found = "", why = "";
            try {
                found = resolve(t.toLowerCase(Locale.ROOT));
                if (found.length() == 0) why = "이 연동 아이디로 켜져 있는 본체를 찾지 못했습니다. 노트북에서 인터넷 연동이 켜져 있는지 확인해 주십시오.";
                else if (!proven(found, key())) { why = "찾은 주소가 내 본체임을 확인하지 못했습니다. 접속 키가 맞는지 확인해 주십시오."; found = ""; }
            } catch (Exception e) { why = "인터넷 연결을 확인해 주십시오."; }
            final String url = found, msg = why;
            runOnUiThread(new Runnable() { public void run() {
                finding = false;
                if (url.length() == 0) setup(msg); else load(url);
            } });
        } }).start();
    }

    private static String hex(byte[] b) { StringBuilder sb = new StringBuilder(); for (byte x : b) sb.append(String.format("%02x", x & 0xff)); return sb.toString(); }

    private static String get(String u) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(u).openConnection();
        c.setConnectTimeout(15000); c.setReadTimeout(15000);
        BufferedReader r = new BufferedReader(new InputStreamReader(c.getInputStream(), "UTF-8"));
        StringBuilder sb = new StringBuilder(); String line;
        while ((line = r.readLine()) != null) sb.append(line).append('\n');
        r.close(); return sb.toString();
    }

    /** 연동 아이디 → 본체가 ntfy에 올려 둔 지금 주소 (fairy/tunnel.py 의 resolve 와 같은 규칙) */
    private static String resolve(String id) throws Exception {
        String topic = "fairy-" + hex(MessageDigest.getInstance("SHA-256").digest(("fairy-id:" + id).getBytes("UTF-8"))).substring(0, 32);
        String url = "";
        for (String line : get("https://ntfy.sh/" + topic + "/json?poll=1&since=12h").split("\n")) {
            if (line.trim().length() == 0) continue;
            try {
                JSONObject j = new JSONObject(line);
                if (!"message".equals(j.optString("event"))) continue;
                String m = j.optString("message").trim();
                if (m.equals("off")) url = ""; else if (TUNNEL.matcher(m).matches()) url = m;
            } catch (Exception ignored) {}
        }
        return url;
    }

    /** 이 주소의 본체가 접속 키를 아는지: 키는 보내지 않고, 본체가 낸 답을 확인한다 (fairy/tunnel.py 의 verify 와 같은 규칙) */
    private static boolean proven(String url, String key) {
        try {
            byte[] r = new byte[16]; new SecureRandom().nextBytes(r);
            String n = hex(r);
            Mac mac = Mac.getInstance("HmacSHA256"); mac.init(new SecretKeySpec(key.getBytes("UTF-8"), "HmacSHA256"));
            String want = hex(mac.doFinal(("fairy-proof|" + n + "|" + url.replaceAll("/+$", "")).getBytes("UTF-8")));
            String got = new JSONObject(get(url + "/fairy-proof?n=" + n)).optString("proof");
            return MessageDigest.isEqual(want.getBytes("UTF-8"), got.getBytes("UTF-8"));
        } catch (Exception e) { return false; }
    }

    private void setup(String message) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        int pad = (int) (20 * getResources().getDisplayMetrics().density);
        box.setPadding(pad, pad / 2, pad, 0);
        final EditText where = new EditText(this);
        where.setHint("연동 아이디 또는 본체 주소");
        where.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        where.setText(target());
        final EditText k = new EditText(this);
        k.setHint("접속 키");
        k.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD);
        k.setText(key());
        box.addView(where, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        box.addView(k, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        new AlertDialog.Builder(this).setTitle("본체 연결").setMessage(message).setView(box).setCancelable(false)
            .setPositiveButton("연결", new android.content.DialogInterface.OnClickListener() {
                public void onClick(android.content.DialogInterface d, int w) {
                    String t = where.getText().toString().trim(), kk = k.getText().toString().trim();
                    int q = t.indexOf("?key=");                       // 본체가 보여 준 주소를 통째로 붙여 넣은 경우
                    if (q > 0) { if (kk.length() == 0) kk = Uri.decode(t.substring(q + 5)); t = t.substring(0, q); }
                    if (t.length() == 0 || kk.length() == 0) { setup("연동 아이디(또는 주소)와 접속 키를 모두 넣어 주십시오."); return; }
                    prefs.edit().putString("target", t).putString("key", kk).apply();
                    retried = false; connect();
                }
            }).show();
    }

    @Override
    public void onBackPressed() { if (web.canGoBack()) web.goBack(); else super.onBackPressed(); }

    @Override
    protected void onDestroy() { if (tts != null) tts.shutdown(); super.onDestroy(); }
}
