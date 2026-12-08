package com.fairy.app;

import java.util.Calendar;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 가계부 계산 (안드로이드에 기대지 않는 순수 자바 — PC에서도 시험할 수 있다).
 *  · 카드사·토스·문자 알림 한 건 → 결제 금액 (결제가 아니면 null)
 *  · 월급날 기준 이번 기간의 시작·끝
 */
public final class Money {
    private Money() {}

    public static final class Pay {
        public long amount;        // 원
        public boolean cancel;     // 결제 취소(환불)
        public String memo;        // 알림 내용 (어디서 썼는지 보여 주기용)
    }

    private static final Pattern AMT = Pattern.compile("(\\d{1,3}(?:,\\d{3})+|\\d{1,9})\\s*원");
    private static final Pattern SPEND = Pattern.compile("승인|결제|사용|일시불|할부");
    private static final Pattern CARD = Pattern.compile("카드|체크|페이|pay|Pay|PAY");
    private static final Pattern CANCEL = Pattern.compile("취소|환불");
    // 결제가 아닌 금융 알림: 입출금·이체(월급·대출·구독은 따로 셈한다), 예정·청구 안내, 광고 등
    private static final Pattern SKIP = Pattern.compile("입금|출금|이체|송금|예정|청구|명세|광고|혜택|이벤트|적립|거절|실패|한도\\s*초과|미결제|연체|충전|캐시백|쿠폰|보내|받았|납부");
    private static final Pattern CANCEL_SKIP = Pattern.compile("광고|이벤트|예정|거절|실패");
    // 금액 바로 앞에 이 말이 있으면 결제 금액이 아니다 (잔액 123,000원, 누적 450,000원 …)
    private static final Pattern NOT_AMT = Pattern.compile("(잔액|누적|한도|포인트|잔여|합계|총액|이용가능|가능)\\s*[:：]?\\s*$");

    /** 금융 앱인지 (이름으로 넉넉히 본다: 토스, 각 카드사, 은행, ○○페이) */
    static boolean financeApp(String pkg) {
        String p = pkg == null ? "" : pkg.toLowerCase(Locale.ROOT);
        return p.contains("toss") || p.contains("card") || p.contains("pay") || p.contains("bank") || p.contains("shinhan")
            || p.contains("kbstar") || p.contains("wooribank") || p.contains("hana") || p.contains("nonghyup") || p.contains("nh.");
    }

    /** 알림 한 건 → 결제 (아니면 null). 금융 앱이 아닌 곳(문자, 카카오톡 알림톡)은 '카드' 같은 말이 같이 있어야 결제로 본다. */
    public static Pay parse(String pkg, String title, String text) { return parse(pkg, title, text, false); }

    /** trusted: 자동화 앱이 카드사 알림만 골라 넘겨준 것 (앱 이름이 무엇이든 금융 알림으로 본다) */
    public static Pay parse(String pkg, String title, String text, boolean trusted) {
        String all = ((title == null ? "" : title) + " " + (text == null ? "" : text)).replaceAll("\\s+", " ").trim();
        if (all.length() < 4 || !SPEND.matcher(all).find()) return null;
        boolean fin = trusted || financeApp(pkg);
        if (!fin && !CARD.matcher(all).find()) return null;
        boolean cancel = CANCEL.matcher(all).find();
        if (cancel ? CANCEL_SKIP.matcher(all).find() : SKIP.matcher(all).find()) return null;
        long amount = -1;
        Matcher m = AMT.matcher(all);
        while (m.find()) {
            String before = all.substring(Math.max(0, m.start() - 10), m.start());
            if (NOT_AMT.matcher(before).find()) continue;
            try { amount = Long.parseLong(m.group(1).replace(",", "")); } catch (NumberFormatException e) { continue; }
            break;
        }
        if (amount <= 0 || amount >= 100_000_000L) return null;
        Pay p = new Pay();
        p.amount = amount; p.cancel = cancel;
        p.memo = all.length() > 80 ? all.substring(0, 80) + "…" : all;
        return p;
    }

    /** 월급날(1~31) 기준으로 now가 속한 기간 [시작, 다음 월급날). 그 달에 그 날짜가 없으면 그 달 마지막 날. */
    public static long[] period(long now, int payday) {
        payday = Math.max(1, Math.min(31, payday));
        Calendar c = Calendar.getInstance();
        c.setTimeInMillis(now);
        Calendar start = dayOf(c.get(Calendar.YEAR), c.get(Calendar.MONTH), payday);
        if (start.getTimeInMillis() > now) {
            Calendar p = (Calendar) c.clone(); p.add(Calendar.MONTH, -1);
            start = dayOf(p.get(Calendar.YEAR), p.get(Calendar.MONTH), payday);
        }
        Calendar n = (Calendar) start.clone(); n.set(Calendar.DAY_OF_MONTH, 1); n.add(Calendar.MONTH, 1);
        Calendar end = dayOf(n.get(Calendar.YEAR), n.get(Calendar.MONTH), payday);
        return new long[]{start.getTimeInMillis(), end.getTimeInMillis()};
    }

    private static Calendar dayOf(int y, int mon, int day) {
        Calendar c = Calendar.getInstance();
        c.clear(); c.set(y, mon, 1, 0, 0, 0);
        c.set(Calendar.DAY_OF_MONTH, Math.min(day, c.getActualMaximum(Calendar.DAY_OF_MONTH)));
        return c;
    }

    /** 남은 날 (오늘 포함) */
    public static int daysLeft(long now, long end) {
        return (int) Math.max(1, Math.ceil((end - now) / 86_400_000.0));
    }

    public static String won(long v) {
        return (v < 0 ? "-" : "") + String.format(Locale.KOREA, "%,d원", Math.abs(v));
    }
}
