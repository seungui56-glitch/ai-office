package com.fairy.app;

import android.Manifest;
import android.app.Activity;
import android.app.PendingIntent;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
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

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.OutputStream;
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
 * Fairy 휴대폰 앱.
 *  · 혼자 동작 (휴대폰 단독 모드): 가계부·지출 경고(결제 알림 감지), Claude와 대화 — PC가 꺼져 있어도 된다.
 *  · PC(본체)가 켜지면 연동: 본체 화면을 띄우고, 휴대폰에서 나눈 대화와 가계부를 본체로 넘긴다.
 * 연동 아이디로 찾은 주소는 접속 키를 아는 본체인지 확인한 뒤에만 키를 보낸다.
 */
public class MainActivity extends Activity {
    private static final Pattern ID = Pattern.compile("^[a-z0-9가-힣_-]{6,30}$");
    private static final Pattern TUNNEL = Pattern.compile("^https://[a-z0-9-]+\\.(trycloudflare\\.com|lhr\\.life)$");
    private static final int LISTEN = 7, MIC = 8, UNKNOWN = 9, NOTI = 10;
    private static final int APP_VERSION = 4;                 // AndroidManifest.xml 의 versionCode 와 같게
    private static final String INSTALLED = "com.fairy.app.INSTALLED";
    static final String SHOW_BUDGET = "com.fairy.app.BUDGET";
    private static final String LOCAL = "file:///android_asset/local.html";
    private boolean localMode = false, pcUp = false, resumed = false;
    private String pcReason = "";
    private final android.os.Handler ui = new android.os.Handler(android.os.Looper.getMainLooper());
    private final Runnable watch = new Runnable() { public void run() { checkPC(); ui.postDelayed(this, 30000); } };
    private SpeechRecognizer sr;
    private long lastLevel = 0;
    private String pendingUpdate = "";
    private String current = "";                               // 지금 연결하려는 본체 주소
    private String openTab = "";                              // 단독 화면을 열 때 먼저 보여 줄 탭 (지출 알림을 누르면 가계부)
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
                if (!req.isForMainFrame() || localMode) return;
                if (isId(target()) && !retried) { retried = true; connect(); return; }   // 터널 주소가 바뀌었을 수 있다
                pcUp = false;
                showLocal("본체와 연결이 끊겨 휴대폰 단독 모드로 바꿨습니다. 본체가 켜지면 다시 연동합니다.");
            }
            @Override
            public void onPageFinished(WebView v, String url) {
                if (url != null && url.startsWith("http")) { retried = false; localMode = false; pcUp = true; sync(); }
            }
        });
        web.setDownloadListener(new android.webkit.DownloadListener() {     // 화면에서 앱(APK) 받기를 누르면 앱이 직접 설치한다
            public void onDownloadStart(String url, String ua, String cd, String mime, long len) {
                if (url.endsWith(".apk")) installFrom(url);
                else startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
            }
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
        Budget.onChange = new Runnable() { public void run() { if (localMode) js("window.budgetChanged && budgetChanged()"); } };
        if (SHOW_BUDGET.equals(getIntent().getAction())) openTab = "money";
        if (SHOW_BUDGET.equals(getIntent().getAction()) || target().length() == 0) showLocal(target().length() == 0 ? "본체를 아직 연결하지 않았습니다. 설정에서 본체 주소와 접속 키를 넣으면 PC가 켜질 때 연동합니다." : "");
        else tryPC();
    }

    // ── 휴대폰 단독 모드 ↔ 본체 연동 ──
    private void showLocal(String reason) {
        pcReason = reason;
        if (localMode) { js("window.pcChanged && pcChanged()"); return; }
        localMode = true;
        web.loadUrl(LOCAL);
    }

    /** 본체가 켜져 있으면 본체 화면, 아니면 휴대폰 단독 화면 */
    private void tryPC() {
        final String t = target();
        if (t.length() == 0) { showLocal("본체를 아직 연결하지 않았습니다."); return; }
        if (isId(t)) { connect(); return; }
        final String base = address(t);
        new Thread(new Runnable() { public void run() {
            final boolean up = alive(base);
            final String why = up ? "" : reasonFor(base);
            runOnUiThread(new Runnable() { public void run() {
                pcUp = up;
                if (up) { localMode = false; load(base); } else showLocal(why);
            } });
        } }).start();
    }

    private boolean alive(String base) {
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(base + "/health").openConnection();
            c.setConnectTimeout(5000); c.setReadTimeout(5000);
            return new JSONObject(Ai.read(c.getInputStream())).optBoolean("ok");
        } catch (Exception e) { return false; }
    }

    private String base() { String t = target(); return t.length() == 0 || isId(t) ? current : address(t); }

    /** 30초마다: 본체가 켜졌는지 보고, 켜져 있으면 휴대폰에서 생긴 대화·가계부를 넘긴다 */
    private void checkPC() {
        final String base = base();
        if (base == null || base.length() == 0) return;
        new Thread(new Runnable() { public void run() {
            boolean up = alive(base);
            boolean was = pcUp; pcUp = up;
            if (up) syncNow(base); else if (localMode) pcReason = reasonFor(base);
            if (localMode && up != was) js("window.pcChanged && pcChanged()");
        } }).start();
    }

    private void sync() {
        final String base = base();
        if (base == null || base.length() == 0) return;
        new Thread(new Runnable() { public void run() { syncNow(base); } }).start();
    }

    /** 휴대폰 → 본체: 단독 모드에서 나눈 대화, 가계부 요약 */
    private synchronized void syncNow(String base) {
        try {
            JSONArray chats = Ai.unsynced(this);
            if (chats.length() == 0 && !Budget.dirty(this)) return;
            JSONObject s = Budget.summary(this); s.remove("listening");
            JSONObject body = new JSONObject().put("chats", chats).put("budget", s);
            HttpURLConnection c = (HttpURLConnection) new URL(base + "/api/phone/sync").openConnection();
            c.setConnectTimeout(8000); c.setReadTimeout(15000);
            c.setRequestMethod("POST"); c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/json");
            c.setRequestProperty("X-Fairy-Key", key());
            OutputStream o = c.getOutputStream(); o.write(body.toString().getBytes("UTF-8")); o.close();
            if (c.getResponseCode() == 200) { Ai.markSynced(this, chats); Budget.clean(this); }
        } catch (Exception ignored) {}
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
        public int version() { return APP_VERSION; }
        /** 화면 안에서 듣기 (팝업 없음): 말하는 도중 글자가 바로 보이고, 잠깐 쉬어도 보내지 않는다 (언제 보낼지는 화면이 정한다) */
        @JavascriptInterface
        public void listen2() { runOnUiThread(new Runnable() { public void run() { startRec(); } }); }
        @JavascriptInterface
        public void stopListen() { runOnUiThread(new Runnable() { public void run() { if (sr != null) sr.cancel(); } }); }
        @JavascriptInterface
        public void update(final String url) { runOnUiThread(new Runnable() { public void run() { installFrom(url); } }); }
        @JavascriptInterface
        public void speak(String text, float rate, float pitch) {
            if (!ttsReady) { js("window.fairySpoke && window.fairySpoke()"); return; }
            tts.setSpeechRate(rate); tts.setPitch(pitch);
            tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "fairy" + System.nanoTime());
        }
        @JavascriptInterface
        public void stop() { if (tts != null) tts.stop(); }
        // ── 휴대폰 단독 화면이 쓰는 기능 ──
        @JavascriptInterface
        public String budget() { return Budget.summary(MainActivity.this).toString(); }
        @JavascriptInterface
        public String budgetSave(String json) {
            try { Budget.saveCfg(MainActivity.this, json); sync(); return ""; } catch (Exception e) { return "저장하지 못했습니다: " + e.getMessage(); }
        }
        @JavascriptInterface
        public void payAdd(String amount, String memo) {
            try {
                long a = Long.parseLong(amount.replaceAll("[^0-9]", ""));
                if (a > 0) { Money.Pay p = new Money.Pay(); p.amount = a; p.memo = memo.length() > 0 ? memo : "직접 입력"; Budget.add(MainActivity.this, a, false, p.memo, "manual"); }
                js("window.budgetChanged && budgetChanged()");
            } catch (Exception ignored) {}
        }
        @JavascriptInterface
        public void payDel(String id) { Budget.delete(MainActivity.this, id); }
        @JavascriptInterface
        public void notifOpen() {
            runOnUiThread(new Runnable() { public void run() {
                if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED)
                    requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, NOTI);
                try { startActivity(new Intent("android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS")); }
                catch (Exception e) { appInfo(); }
            } });
        }
        @JavascriptInterface
        public void appInfo() {
            runOnUiThread(new Runnable() { public void run() {
                startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())));
            } });
        }
        @JavascriptInterface
        public void testAlert() {
            if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
                runOnUiThread(new Runnable() { public void run() { requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, NOTI); } });
                return;
            }
            JSONObject s = Budget.summary(MainActivity.this);
            Budget.notify(MainActivity.this, "남은 돈 " + Money.won(s.optLong("remaining")), "시험 알림입니다. 결제가 감지되면 이렇게 알려 드립니다.", false);
        }
        @JavascriptInterface
        public String aiState() {
            try { return new JSONObject().put("ready", Ai.ready(MainActivity.this)).put("model", Ai.model(MainActivity.this)).toString(); } catch (Exception e) { return "{}"; }
        }
        @JavascriptInterface
        public void aiSave(String key, String model) { Ai.save(MainActivity.this, key, model); }
        @JavascriptInterface
        public String chatLog() { return Ai.log(MainActivity.this).toString(); }
        @JavascriptInterface
        public void ask(final String text) {
            new Thread(new Runnable() { public void run() {
                String out; boolean ok;
                try { out = Ai.ask(MainActivity.this, text); ok = true; } catch (Exception e) { out = e.getMessage(); ok = false; }
                if (ok && pcUp) sync();
                js("window.onAnswer && onAnswer(" + JSONObject.quote(out) + "," + ok + ")");
            } }).start();
        }
        @JavascriptInterface
        public String pcState() {
            try {
                String tab = openTab; openTab = "";
                return new JSONObject().put("target", target()).put("up", pcUp).put("reason", pcReason).put("version", APP_VERSION).put("tab", tab).toString();
            } catch (Exception e) { return "{}"; }
        }
        @JavascriptInterface
        public void openPC() { runOnUiThread(new Runnable() { public void run() { retried = false; tryPC(); } }); }
        @JavascriptInterface
        public void local() { runOnUiThread(new Runnable() { public void run() { showLocal(""); } }); }
        @JavascriptInterface
        public void setup() {
            runOnUiThread(new Runnable() { public void run() { MainActivity.this.setup("연결할 본체 정보를 바꿉니다."); } });
        }
    }

    // ── 듣기 (화면 안) ──
    private void startRec() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, MIC); return;
        }
        if (!SpeechRecognizer.isRecognitionAvailable(this)) { new Bridge().listen(); return; }   // 인식기가 없으면 예전 팝업 방식
        if (sr == null) {
            sr = SpeechRecognizer.createSpeechRecognizer(this);
            sr.setRecognitionListener(new RecognitionListener() {
                public void onReadyForSpeech(Bundle b) {}
                public void onBeginningOfSpeech() {}
                public void onRmsChanged(float db) {
                    long now = System.currentTimeMillis();
                    if (now - lastLevel > 90) { lastLevel = now; js("window.fairyLevel && window.fairyLevel(" + Math.max(0f, Math.min(1f, (db + 2f) / 12f)) + ")"); }
                }
                public void onBufferReceived(byte[] b) {}
                public void onEndOfSpeech() {}
                public void onError(int e) {
                    if (e == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) js("window.fairyMicDenied && window.fairyMicDenied()");
                    else js("window.fairyEnded && window.fairyEnded(" + e + ")");
                }
                public void onResults(Bundle b) {
                    js("window.fairySeg && window.fairySeg(" + JSONObject.quote(first(b)) + ")");
                    js("window.fairyEnded && window.fairyEnded(0)");
                }
                public void onPartialResults(Bundle b) { js("window.fairyPartial && window.fairyPartial(" + JSONObject.quote(first(b)) + ")"); }
                public void onEvent(int t, Bundle b) {}
            });
        }
        Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ko-KR");
        i.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
        i.putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, getPackageName());
        i.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 3000);          // 지원하는 휴대폰은 더 오래 기다린다
        i.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 3000);
        try { sr.startListening(i); } catch (Exception ex) { js("window.fairyEnded && window.fairyEnded(-1)"); }
    }

    private static String first(Bundle b) {
        ArrayList<String> r = b == null ? null : b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
        return r != null && !r.isEmpty() ? r.get(0) : "";
    }

    @Override
    public void onRequestPermissionsResult(int req, String[] perms, int[] res) {
        if (req == NOTI) { js("window.budgetChanged && budgetChanged()"); return; }
        if (req != MIC) return;
        if (res.length > 0 && res[0] == PackageManager.PERMISSION_GRANTED) startRec();
        else js("window.fairyMicDenied && window.fairyMicDenied()");
    }

    // ── 앱 업데이트: 본체가 가진 새 APK를 받아 휴대폰의 설치 화면을 띄운다 (같은 서명이라 설정은 그대로) ──
    private void installFrom(final String url) {
        if (Build.VERSION.SDK_INT >= 26 && !getPackageManager().canRequestPackageInstalls()) {
            pendingUpdate = url;
            js("window.fairyUpdate && window.fairyUpdate('설정 화면에서 \\'이 출처 허용\\'을 켠 뒤 돌아오면 이어서 설치합니다')");
            startActivityForResult(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getPackageName())), UNKNOWN);
            return;
        }
        new Thread(new Runnable() { public void run() {
            try {
                PackageInstaller pi = getPackageManager().getPackageInstaller();
                PackageInstaller.SessionParams sp = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
                sp.setAppPackageName(getPackageName());
                int id = pi.createSession(sp);
                PackageInstaller.Session ss = pi.openSession(id);
                HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
                c.setConnectTimeout(20000); c.setReadTimeout(60000);
                InputStream in = c.getInputStream();
                OutputStream out = ss.openWrite("fairy.apk", 0, c.getContentLength() > 0 ? c.getContentLength() : -1);
                byte[] buf = new byte[65536]; int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                ss.fsync(out); out.close(); in.close();
                Intent cb = new Intent(MainActivity.this, MainActivity.class).setAction(INSTALLED).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
                int fl = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
                ss.commit(PendingIntent.getActivity(MainActivity.this, 1, cb, fl).getIntentSender());
                ss.close();
            } catch (Exception e) {
                js("window.fairyUpdate && window.fairyUpdate(" + JSONObject.quote("업데이트를 받지 못했습니다: " + e.getMessage()) + ")");
            }
        } }).start();
    }

    @Override
    protected void onNewIntent(Intent it) {
        super.onNewIntent(it);
        if (SHOW_BUDGET.equals(it.getAction())) { openTab = "money"; if (localMode) js("window.showTab && showTab('money')"); else showLocal(""); return; }
        if (!INSTALLED.equals(it.getAction())) return;
        int st = it.getIntExtra(PackageInstaller.EXTRA_STATUS, -999);
        if (st == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent confirm = it.getParcelableExtra(Intent.EXTRA_INTENT);
            if (confirm != null) startActivity(confirm);                  // 휴대폰이 "업데이트할까요?"를 묻는다
        } else if (st != PackageInstaller.STATUS_SUCCESS) {
            js("window.fairyUpdate && window.fairyUpdate(" + JSONObject.quote("설치하지 못했습니다: " + it.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE)) + ")");
        }
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        if (req == UNKNOWN) {
            if (pendingUpdate.length() > 0 && (Build.VERSION.SDK_INT < 26 || getPackageManager().canRequestPackageInstalls())) installFrom(pendingUpdate);
            return;
        }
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
        current = base.replaceAll("/+$", "");
        web.loadUrl(current + "/?key=" + Uri.encode(key()));
    }

    /** 사용자가 적은 본체 주소 → 실제 주소. 포트를 안 적었으면 Fairy 기본 포트(8765). 예: 100.101.2.3 → http://100.101.2.3:8765 */
    static String address(String t) {
        t = t.trim().replaceAll("/+$", "");
        if (t.startsWith("https://")) return t;
        if (!t.startsWith("http://")) t = "http://" + t;
        String hostPart = t.substring(7);
        int slash = hostPart.indexOf('/'); if (slash >= 0) hostPart = hostPart.substring(0, slash);
        return hostPart.contains(":") ? t : t.replaceFirst("^(http://[^/]+)", "$1:8765");
    }

    static boolean tailnetHost(String base) {
        String h = Uri.parse(base).getHost(); if (h == null) return false;
        if (h.endsWith(".ts.net")) return true;
        String[] p = h.split("\\.");
        if (p.length != 4) return false;
        try { int a = Integer.parseInt(p[0]), b = Integer.parseInt(p[1]); return a == 100 && b >= 64 && b <= 127; }
        catch (NumberFormatException e) { return false; }
    }

    private boolean vpnOn() {
        try {
            ConnectivityManager cm = (ConnectivityManager) getSystemService(CONNECTIVITY_SERVICE);
            for (Network n : cm.getAllNetworks()) {
                NetworkCapabilities c = cm.getNetworkCapabilities(n);
                if (c != null && c.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) return true;
            }
        } catch (Exception ignored) {}
        return false;
    }

    /** 본체에 닿지 않는 까닭을 쉬운 말로 (휴대폰 Tailscale 꺼짐 / PC 꺼짐·잠듦 / 같은 와이파이 아님) */
    private String reasonFor(String base) {
        boolean ts = tailnetHost(base), vpn = vpnOn();
        if (ts && !vpn) return "휴대폰의 Tailscale이 꺼져 있어 본체에 닿지 않습니다. Tailscale을 켜면 연동합니다.";
        if (ts) return "본체(PC)가 꺼져 있거나 잠들어 있습니다. PC가 켜지면 자동으로 연동합니다.";
        return "본체에 닿지 않습니다. 같은 와이파이가 아닐 때도 쓰려면 본체의 Tailscale 주소(100.x.x.x:8765)를 넣어 주십시오.";
    }

    @Override
    protected void onResume() {                                  // 돌아오면 바로 본체를 확인하고, 30초마다 다시 본다
        super.onResume();
        resumed = true;
        ui.removeCallbacks(watch); ui.post(watch);
    }

    @Override
    protected void onPause() { resumed = false; ui.removeCallbacks(watch); super.onPause(); }

    private void connect() {
        final String t = target();
        if (!isId(t)) { load(address(t)); return; }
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
                if (url.length() == 0 && msg.startsWith("이 연동 아이디로")) { current = address(t); load(current); }   // 아이디가 아니라 Tailscale 이름(MagicDNS)일 수 있다
                else if (url.length() == 0) showLocal(msg); else load(url);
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
        where.setHint("본체 주소 (Tailscale: 100.x.x.x:8765)");
        where.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        where.setText(target());
        final EditText k = new EditText(this);
        k.setHint("접속 키");
        k.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD);
        k.setText(key());
        box.addView(where, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        box.addView(k, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        new AlertDialog.Builder(this).setTitle("본체 연결").setMessage(message).setView(box)
            .setPositiveButton("연결", new android.content.DialogInterface.OnClickListener() {
                public void onClick(android.content.DialogInterface d, int w) {
                    String t = where.getText().toString().trim(), kk = k.getText().toString().trim();
                    int q = t.indexOf("?key=");                       // 본체가 보여 준 주소를 통째로 붙여 넣은 경우
                    if (q > 0) { if (kk.length() == 0) kk = Uri.decode(t.substring(q + 5)); t = t.substring(0, q); }
                    if (t.length() == 0 || kk.length() == 0) { setup("연동 아이디(또는 주소)와 접속 키를 모두 넣어 주십시오."); return; }
                    prefs.edit().putString("target", t).putString("key", kk).apply();
                    retried = false; current = ""; tryPC();
                }
            }).setNegativeButton("취소", null).show();
    }

    @Override
    public void onBackPressed() { if (!localMode && web.canGoBack()) web.goBack(); else super.onBackPressed(); }

    @Override
    protected void onDestroy() { if (tts != null) tts.shutdown(); if (sr != null) sr.destroy(); super.onDestroy(); }
}
