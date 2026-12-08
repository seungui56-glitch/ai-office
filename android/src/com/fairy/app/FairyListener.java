package com.fairy.app;

import android.app.Notification;
import android.os.Bundle;
import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;

/** 휴대폰에 오는 알림 중 카드·토스·문자 결제 알림만 골라 가계부에 적는다. 알림 내용은 휴대폰 밖으로 보내지 않는다. */
public class FairyListener extends NotificationListenerService {
    @Override
    public void onNotificationPosted(StatusBarNotification sbn) {
        try {
            String pkg = sbn.getPackageName();
            if (pkg == null || pkg.equals(getPackageName())) return;
            Notification n = sbn.getNotification();
            if (n == null || n.extras == null || (n.flags & Notification.FLAG_GROUP_SUMMARY) != 0) return;
            Bundle e = n.extras;
            CharSequence title = e.getCharSequence(Notification.EXTRA_TITLE);
            CharSequence text = e.getCharSequence(Notification.EXTRA_BIG_TEXT);
            if (text == null) text = e.getCharSequence(Notification.EXTRA_TEXT);
            Money.Pay p = Money.parse(pkg, title == null ? "" : title.toString(), text == null ? "" : text.toString());
            if (p != null) Budget.record(this, p, pkg);
        } catch (Exception ignored) {}
    }
}
