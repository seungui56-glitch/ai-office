package com.aioffice.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.DialogInterface;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Bundle;
import android.text.InputType;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;

/** AI 오피스 서버 화면을 보여주는 가벼운 WebView 앱. 서버 주소는 처음 한 번 입력한다. */
public class MainActivity extends Activity {
    private WebView web;
    private SharedPreferences prefs;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = getSharedPreferences("office", MODE_PRIVATE);
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#ffe9ee"));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedError(WebView v, WebResourceRequest req, WebResourceError err) {
                if (req.isForMainFrame()) askUrl("서버에 연결할 수 없어요. PC가 켜져 있는지, 주소가 맞는지 확인하세요.");
            }
        });
        setContentView(web);
        String url = prefs.getString("url", "");
        if (url.length() == 0) askUrl("AI 오피스 서버 주소를 입력하세요.\n예: http://100.64.0.5:8787");
        else web.loadUrl(url);
    }

    private void askUrl(String message) {
        final EditText input = new EditText(this);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setHint("http://PC주소:8787");
        input.setText(prefs.getString("url", "http://"));
        new AlertDialog.Builder(this).setTitle("서버 주소").setMessage(message).setView(input).setCancelable(false)
            .setPositiveButton("접속", new DialogInterface.OnClickListener() {
                public void onClick(DialogInterface d, int w) {
                    String u = input.getText().toString().trim();
                    if (!u.startsWith("http://") && !u.startsWith("https://")) u = "http://" + u;
                    prefs.edit().putString("url", u).apply();
                    web.loadUrl(u);
                }
            })
            .setNegativeButton("닫기", new DialogInterface.OnClickListener() {
                public void onClick(DialogInterface d, int w) { if (prefs.getString("url", "").length() == 0) finish(); }
            }).show();
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) { web.goBack(); return; }
        new AlertDialog.Builder(this).setTitle("AI 오피스")
            .setItems(new String[]{"새로고침", "서버 주소 변경", "앱 종료"}, new DialogInterface.OnClickListener() {
                public void onClick(DialogInterface d, int w) {
                    if (w == 0) web.reload(); else if (w == 1) askUrl("새 서버 주소를 입력하세요."); else finish();
                }
            }).show();
    }
}
