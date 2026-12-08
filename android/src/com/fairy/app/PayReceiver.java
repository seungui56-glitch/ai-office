package com.fairy.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/**
 * 결제 알림 받기: Fairy는 알림 읽기 권한을 갖지 않는다 (금융앱 보안 검사가 악성 앱으로 오인하므로).
 * 대신 Play 스토어의 자동화 앱(MacroDroid·Tasker)이 카드사 알림을 받으면 이 방송을 보낸다:
 *   동작 com.fairy.app.PAY · 패키지 com.fairy.app · 추가 값 text = 알림 제목 + 내용, app = 알림 보낸 앱 이름 (선택)
 */
public class PayReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context c, Intent it) {
        if (it == null || !"com.fairy.app.PAY".equals(it.getAction())) return;
        String text = str(it.getStringExtra("text")), title = str(it.getStringExtra("title")), app = str(it.getStringExtra("app"));
        if (text.length() + title.length() == 0) return;
        Budget.heard(c);
        Money.Pay p = Money.parse(app, title, text.length() > 2000 ? text.substring(0, 2000) : text, true);
        if (p != null) Budget.record(c, p, app.length() > 0 ? app : "자동화 앱");
    }

    private static String str(String s) { return s == null ? "" : s.trim(); }
}
