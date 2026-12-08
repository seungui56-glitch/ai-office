package com.fairy.app;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/**
 * 휴대폰 혼자 하는 Fairy 대화: PC가 꺼져 있어도 휴대폰이 Claude API에 바로 묻는다 (API 키는 이 휴대폰에만 저장).
 * 나눈 대화는 PC가 켜지면 PC의 대화 기록으로 넘어간다.
 */
public final class Ai {
    private Ai() {}

    static final String[] MODELS = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"};

    private static SharedPreferences prefs(Context c) { return c.getSharedPreferences("ai", Context.MODE_PRIVATE); }

    static boolean ready(Context c) { return prefs(c).getString("key", "").length() > 10; }
    static String model(Context c) { return prefs(c).getString("model", MODELS[0]); }

    static void save(Context c, String key, String model) {
        SharedPreferences.Editor e = prefs(c).edit();
        if (key != null && key.trim().length() > 0) e.putString("key", key.trim());
        for (String m : MODELS) if (m.equals(model)) e.putString("model", m);
        e.apply();
    }

    static synchronized JSONArray log(Context c) {
        try { return new JSONArray(prefs(c).getString("log", "[]")); } catch (Exception e) { return new JSONArray(); }
    }

    private static void saveLog(Context c, JSONArray a) {
        JSONArray keep = new JSONArray();
        for (int i = Math.max(0, a.length() - 60); i < a.length(); i++) keep.put(a.opt(i));
        prefs(c).edit().putString("log", keep.toString()).apply();
    }

    /** PC로 아직 안 넘긴 대화 */
    static synchronized JSONArray unsynced(Context c) {
        JSONArray a = log(c), r = new JSONArray();
        for (int i = 0; i < a.length(); i++) { JSONObject o = a.optJSONObject(i); if (o != null && !o.optBoolean("synced")) r.put(o); }
        return r;
    }

    static synchronized void markSynced(Context c, JSONArray done) {
        try {
            java.util.HashSet<String> ids = new java.util.HashSet<>();
            for (int i = 0; i < done.length(); i++) ids.add(done.getJSONObject(i).optString("id"));
            JSONArray a = log(c);
            for (int i = 0; i < a.length(); i++) { JSONObject o = a.getJSONObject(i); if (ids.contains(o.optString("id"))) o.put("synced", true); }
            saveLog(c, a);
        } catch (Exception ignored) {}
    }

    private static String system(Context c) {
        String now = new SimpleDateFormat("yyyy년 M월 d일 (E) HH:mm", Locale.KOREA).format(new Date());
        return "너는 Fairy다. 차분하고 격식 있는 존댓말로 말하고, 사용자를 '마스터'라고 부른다. 대답은 휴대폰 화면과 음성으로 전해지니 짧고 분명하게 한다.\n"
            + "지금은 PC(본체)가 꺼져 있거나 닿지 않아 휴대폰 단독 모드다. PC의 파일·프로그램·일정·오피스 작업은 지금 직접 할 수 없으니, 그런 요청은 내용을 정리해 두고 PC가 켜지면 이어서 하겠다고 말한다. 이 대화는 PC가 켜지면 PC 기록으로 넘어간다.\n"
            + "지금: " + now + "\n"
            + "마스터의 가계부: " + Budget.describe(Budget.summary(c)) + "\n"
            + "지출 질문에는 이 숫자로 답하고, 남은 돈이 적거나 넘었으면 정중하지만 분명하게 경고한다.";
    }

    /** 한 번 묻고 답을 받는다 (네트워크 — 화면 스레드에서 부르지 말 것) */
    static String ask(Context c, String text) throws Exception {
        String key = prefs(c).getString("key", "");
        if (key.length() < 10) throw new Exception("휴대폰 단독 대화를 쓰려면 설정에서 Claude API 키를 넣어 주십시오.");
        JSONArray log = log(c), msgs = new JSONArray();
        for (int i = Math.max(0, log.length() - 12); i < log.length(); i++) {      // 최근 대화 몇 개를 같이 보낸다
            JSONObject o = log.getJSONObject(i);
            if (o.optString("say").length() == 0) continue;
            msgs.put(new JSONObject().put("role", "user").put("content", o.optString("me")));
            msgs.put(new JSONObject().put("role", "assistant").put("content", o.optString("say")));
        }
        msgs.put(new JSONObject().put("role", "user").put("content", text));
        JSONObject body = new JSONObject().put("model", model(c)).put("max_tokens", 2048).put("system", system(c)).put("messages", msgs);

        HttpURLConnection h = (HttpURLConnection) new URL("https://api.anthropic.com/v1/messages").openConnection();
        h.setConnectTimeout(20000); h.setReadTimeout(120000);
        h.setRequestMethod("POST"); h.setDoOutput(true);
        h.setRequestProperty("content-type", "application/json");
        h.setRequestProperty("x-api-key", key);
        h.setRequestProperty("anthropic-version", "2026-10-21");
        OutputStream out = h.getOutputStream(); out.write(body.toString().getBytes("UTF-8")); out.close();
        int code = h.getResponseCode();
        String res = read(code < 400 ? h.getInputStream() : h.getErrorStream());
        if (code >= 400) {
            String why = "";
            try { why = new JSONObject(res).getJSONObject("error").optString("message"); } catch (Exception ignored) {}
            if (code == 401) throw new Exception("Claude API 키가 맞지 않습니다. 설정에서 다시 넣어 주십시오.");
            if (code == 429 || code == 529) throw new Exception("Claude가 지금 바쁩니다. 잠시 뒤 다시 말씀해 주십시오.");
            throw new Exception("Claude 오류 (" + code + ") " + why);
        }
        JSONArray content = new JSONObject(res).optJSONArray("content");
        StringBuilder sb = new StringBuilder();
        for (int i = 0; content != null && i < content.length(); i++) {
            JSONObject b = content.getJSONObject(i);
            if ("text".equals(b.optString("type"))) sb.append(b.optString("text"));
        }
        String say = sb.toString().trim();
        if (say.length() == 0) say = "마스터, 지금은 답을 드리지 못했습니다.";
        synchronized (Ai.class) {
            JSONArray a = log(c);
            a.put(new JSONObject().put("id", "ph-" + Long.toString(System.currentTimeMillis(), 36)).put("t", System.currentTimeMillis())
                .put("me", text).put("say", say).put("synced", false));
            saveLog(c, a);
        }
        return say;
    }

    static String read(InputStream in) throws Exception {
        if (in == null) return "";
        BufferedReader r = new BufferedReader(new InputStreamReader(in, "UTF-8"));
        StringBuilder sb = new StringBuilder(); String line;
        while ((line = r.readLine()) != null) sb.append(line).append('\n');
        r.close(); return sb.toString();
    }
}
