package com.fairy.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.provider.Settings;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * 휴대폰 가계부 (PC 없이 혼자 동작).
 *   쓸 수 있는 돈 = 월급 − 대출 상환 − 구독료 − 비상금(기본 10만원)
 *   남은 돈     = 쓸 수 있는 돈 − 이번 기간(월급날~다음 월급날)에 결제한 돈
 * 결제는 카드사·토스·문자 알림을 읽어 감지하고, 결제마다 남은 돈을 휴대폰 알림으로 알려 준다.
 */
public final class Budget {
    private Budget() {}

    static final String CHANNEL = "budget";
    static Runnable onChange;                 // 화면이 열려 있으면 바로 다시 그린다

    private static SharedPreferences prefs(Context c) { return c.getSharedPreferences("budget", Context.MODE_PRIVATE); }

    static synchronized JSONObject cfg(Context c) {
        try { return new JSONObject(prefs(c).getString("cfg", "{}")); } catch (Exception e) { return new JSONObject(); }
    }

    static synchronized void saveCfg(Context c, String json) throws Exception {
        JSONObject in = new JSONObject(json), out = new JSONObject();
        out.put("salary", Math.max(0, in.optLong("salary")));
        out.put("payday", Math.max(1, Math.min(31, in.optInt("payday", 25))));
        out.put("emergency", Math.max(0, in.optLong("emergency", 100000)));
        out.put("loans", items(in.optJSONArray("loans")));
        out.put("subs", items(in.optJSONArray("subs")));
        prefs(c).edit().putString("cfg", out.toString()).putBoolean("dirty", true).apply();
        changed();
    }

    private static JSONArray items(JSONArray a) throws Exception {
        JSONArray r = new JSONArray();
        for (int i = 0; a != null && i < a.length() && i < 40; i++) {
            JSONObject o = a.optJSONObject(i); if (o == null) continue;
            String n = o.optString("n").trim(); long v = o.optLong("a");
            if (n.length() > 0 && v > 0) r.put(new JSONObject().put("n", n.length() > 30 ? n.substring(0, 30) : n).put("a", v));
        }
        return r;
    }

    private static long sum(JSONArray a) { long s = 0; for (int i = 0; a != null && i < a.length(); i++) s += a.optJSONObject(i).optLong("a"); return s; }

    static synchronized JSONArray pays(Context c) {
        try { return new JSONArray(prefs(c).getString("pays", "[]")); } catch (Exception e) { return new JSONArray(); }
    }

    private static void savePays(Context c, JSONArray a) {
        long old = System.currentTimeMillis() - 100L * 86_400_000L;          // 100일 지난 기록은 버린다
        JSONArray keep = new JSONArray();
        for (int i = Math.max(0, a.length() - 400); i < a.length(); i++) { JSONObject o = a.optJSONObject(i); if (o != null && o.optLong("t") > old) keep.put(o); }
        prefs(c).edit().putString("pays", keep.toString()).putBoolean("dirty", true).apply();
    }

    /** 구독 이름이 들어간 결제는 이미 고정 지출로 뺐으므로 다시 세지 않는다 */
    private static String subOf(JSONObject cfg, String memo) {
        JSONArray s = cfg.optJSONArray("subs");
        String m = memo.toLowerCase();
        for (int i = 0; s != null && i < s.length(); i++) {
            String n = s.optJSONObject(i).optString("n").toLowerCase().replace(" ", "");
            if (n.length() >= 2 && m.replace(" ", "").contains(n)) return s.optJSONObject(i).optString("n");
        }
        return "";
    }

    /** 결제 한 건 기록. 같은 금액이 5분 안에 또 오면(카드 앱 알림 + 문자) 한 번만 센다. 새로 기록했으면 그 기록, 아니면 null. */
    static synchronized JSONObject add(Context c, long amount, boolean cancel, String memo, String src) {
        try {
            JSONArray a = pays(c);
            long now = System.currentTimeMillis();
            for (int i = a.length() - 1; i >= 0; i--) {
                JSONObject o = a.getJSONObject(i);
                if (now - o.optLong("t") > 5 * 60_000L) break;
                if (o.optLong("a") == amount && o.optBoolean("x") == cancel && !"manual".equals(src)) return null;
            }
            String sub = subOf(cfg(c), memo);
            JSONObject e = new JSONObject().put("id", Long.toString(now, 36) + Integer.toString((int) (Math.random() * 1296), 36))
                .put("t", now).put("a", amount).put("x", cancel).put("m", memo).put("src", src).put("sub", sub);
            a.put(e); savePays(c, a);
            return e;
        } catch (Exception ex) { return null; }
    }

    static synchronized void delete(Context c, String id) {
        JSONArray a = pays(c), r = new JSONArray();
        for (int i = 0; i < a.length(); i++) { JSONObject o = a.optJSONObject(i); if (o != null && !id.equals(o.optString("id"))) r.put(o); }
        savePays(c, r); changed();
    }

    /** 지금 상태 (화면·알림·AI·PC 동기화가 모두 이것을 쓴다) */
    static synchronized JSONObject summary(Context c) {
        JSONObject r = new JSONObject();
        try {
            JSONObject cfg = cfg(c);
            long now = System.currentTimeMillis();
            long salary = cfg.optLong("salary"), loans = sum(cfg.optJSONArray("loans")), subs = sum(cfg.optJSONArray("subs"));
            long emergency = cfg.has("emergency") ? cfg.optLong("emergency") : 100000;
            long[] p = Money.period(now, cfg.optInt("payday", 25));
            long usable = salary - loans - subs - emergency, spent = 0;
            JSONArray list = new JSONArray(), a = pays(c);
            for (int i = a.length() - 1; i >= 0; i--) {
                JSONObject o = a.getJSONObject(i);
                if (o.optLong("t") < p[0]) continue;
                if (o.optString("sub").length() == 0) spent += o.optBoolean("x") ? -o.optLong("a") : o.optLong("a");
                if (list.length() < 60) list.put(o);
            }
            long remaining = usable - spent;
            int days = Money.daysLeft(now, p[1]);
            String level = salary <= 0 ? "unset" : remaining + emergency < 0 ? "broke" : remaining < 0 ? "over" : remaining < usable * 0.2 ? "low" : "ok";
            r.put("cfg", cfg).put("salary", salary).put("loans", loans).put("subs", subs).put("emergency", emergency)
             .put("usable", usable).put("spent", spent).put("remaining", remaining).put("perDay", remaining > 0 ? remaining / days : 0)
             .put("days", days).put("start", p[0]).put("end", p[1]).put("level", level).put("pays", list)
             .put("listening", listening(c));
        } catch (Exception ignored) {}
        return r;
    }

    /** AI·메시지용 한 줄 설명 */
    static String describe(JSONObject s) {
        if ("unset".equals(s.optString("level"))) return "가계부가 아직 설정되지 않았습니다 (월급 미입력).";
        return "이번 기간(" + s.optInt("days") + "일 남음) 쓸 수 있는 돈 " + Money.won(s.optLong("usable")) + " 중 " + Money.won(s.optLong("spent"))
            + " 사용, 남은 돈 " + Money.won(s.optLong("remaining")) + (s.optLong("perDay") > 0 ? " (하루 " + Money.won(s.optLong("perDay")) + ")" : "")
            + ". 월급 " + Money.won(s.optLong("salary")) + ", 대출 상환 " + Money.won(s.optLong("loans")) + ", 구독 " + Money.won(s.optLong("subs"))
            + ", 비상금 " + Money.won(s.optLong("emergency")) + " 제외.";
    }

    static boolean listening(Context c) {
        String on = Settings.Secure.getString(c.getContentResolver(), "enabled_notification_listeners");
        return on != null && on.contains(c.getPackageName());
    }

    static boolean dirty(Context c) { return prefs(c).getBoolean("dirty", false); }
    static void clean(Context c) { prefs(c).edit().putBoolean("dirty", false).apply(); }

    private static void changed() { Runnable r = onChange; if (r != null) r.run(); }

    /** 알림에서 결제를 찾았을 때: 기록 → 남은 돈 알림 */
    static void record(Context c, Money.Pay p, String pkg) {
        JSONObject e = add(c, p.amount, p.cancel, p.memo, pkg);
        if (e == null) return;
        changed();
        JSONObject s = summary(c);
        String lv = s.optString("level");
        if ("unset".equals(lv)) return;                                   // 월급을 넣기 전에는 기록만 한다
        String head;
        if (p.cancel) head = Money.won(p.amount) + " 결제 취소가 확인되었습니다.";
        else if (e.optString("sub").length() > 0) head = e.optString("sub") + " 구독 " + Money.won(p.amount) + " 결제 — 고정 지출로 이미 빼 두었습니다.";
        else head = Money.won(p.amount) + " 결제가 확인되었습니다.";
        long rem = s.optLong("remaining"), em = s.optLong("emergency");
        String body, title;
        if ("broke".equals(lv)) { title = "⚠ 비상금까지 모두 넘었습니다"; body = head + " 이번 기간 " + Money.won(-rem - em) + " 초과입니다. 마스터, 더 이상의 지출은 멈추셔야 합니다."; }
        else if ("over".equals(lv)) { title = "⚠ 쓸 수 있는 돈을 넘었습니다"; body = head + " 지금부터는 비상금에서 나갑니다 (비상금 " + Money.won(rem + em) + " 남음)."; }
        else if ("low".equals(lv)) { title = "주의 — 남은 돈 " + Money.won(rem); body = head + " " + s.optInt("days") + "일 동안 하루 " + Money.won(s.optLong("perDay")) + " 이내로 써 주십시오."; }
        else { title = "남은 돈 " + Money.won(rem); body = head + " " + s.optInt("days") + "일 남음 · 하루 " + Money.won(s.optLong("perDay")) + "."; }
        notify(c, title, body, !"ok".equals(lv));
    }

    static void notify(Context c, String title, String body, boolean warn) {
        try {
            NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
            Notification.Builder b;
            if (Build.VERSION.SDK_INT >= 26) {
                nm.createNotificationChannel(new NotificationChannel(CHANNEL, "지출 경고", NotificationManager.IMPORTANCE_HIGH));
                b = new Notification.Builder(c, CHANNEL);
            } else {
                b = new Notification.Builder(c).setPriority(Notification.PRIORITY_HIGH);
            }
            Intent open = new Intent(c, MainActivity.class).setAction(MainActivity.SHOW_BUDGET).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_NEW_TASK);
            PendingIntent pi = PendingIntent.getActivity(c, 2, open, PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0));
            b.setSmallIcon(warn ? android.R.drawable.stat_sys_warning : android.R.drawable.ic_dialog_info)
             .setContentTitle(title).setContentText(body).setStyle(new Notification.BigTextStyle().bigText(body))
             .setAutoCancel(true).setContentIntent(pi);
            if (warn && Build.VERSION.SDK_INT >= 21) b.setColor(0xFFE0533D);
            nm.notify((int) (System.currentTimeMillis() % 100000), b.build());
        } catch (Exception ignored) {}           // 알림 권한이 없으면 조용히 넘어간다 (화면에는 남는다)
    }
}
