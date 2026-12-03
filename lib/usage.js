// Claude 사용 한도 감지 · 초기화 시각 파싱 · 실제 사용량(%) 읽기
// 참고: claude-auto-resume (MIT, terryso) 의 한도 메시지 형식, claw-empire (Apache-2.0, GreenSheep01201) 의 OAuth 사용량 조회 방식.
'use strict';
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFile } = require('child_process');

// ── 한도 메시지 감지 ──
const LIMIT_PATTERNS = [
  /Claude AI usage limit reached\|\d{9,13}/i,                                  // 구형: "...|<epoch>"
  /\b(?:5-hour|five[- ]hour|weekly|opus|sonnet)?\s*limit reached\b/i,           // "5-hour limit reached ∙ resets 3pm"
  /\bhit your (?:usage |weekly |opus |session )?limit\b/i,                      // "You've hit your limit · resets 2am (Europe/Paris)"
  /\busage limit\b/i,
  /out of extra usage/i,
];
const TRANSIENT = /\b(429|overloaded|rate_limit_error|requests per minute|529)\b/i; // 일시적 과부하: 짧게 쉬고 재시도
const isLimit = text => LIMIT_PATTERNS.some(r => r.test(text || ''));
const isTransient = text => TRANSIENT.test(text || '');
const limitKind = text => /weekly|7-day|seven[_ -]day/i.test(text) ? 'weekly' : 'five_hour';

const RESETS_RE = /resets?\s+(?:at\s+)?(?:(?<mon>[A-Za-z]{3,9})\s+(?<day>\d{1,2}),?\s+(?:at\s+)?)?(?<h>\d{1,2})(?::(?<m>\d{2}))?\s*(?<ap>[ap]\.?m\.?)(?:\s*\((?<tz>[A-Za-z_]+(?:\/[A-Za-z0-9_+\-]+)*)\))?/i;

function zoneParts(ts, tz) {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone: tz, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
    .formatToParts(new Date(ts)).map(x => [x.type, x.value]));
  return { y: +p.year, mo: +p.month, d: +p.day, h: +p.hour, mi: +p.minute };
}
function zonedToUtc(y, mo, d, h, mi, tz) {
  const guess = Date.UTC(y, mo - 1, d, h, mi);
  const p = zoneParts(guess, tz);
  return guess - (Date.UTC(p.y, p.mo - 1, p.d, p.h, p.mi) - guess);
}
/** 한도 메시지에서 초기화 시각(epoch ms)을 뽑는다. 못 찾으면 null. */
function parseResetTime(text, now = Date.now()) {
  text = String(text || '');
  const legacy = /Claude AI usage limit reached\|(\d{9,13})/i.exec(text);
  if (legacy) { const n = Number(legacy[1]); return n < 1e12 ? n * 1000 : n; }
  const m = RESETS_RE.exec(text);
  if (!m) return null;
  const g = m.groups;
  let hour = Number(g.h) % 12; if (/^p/i.test(g.ap)) hour += 12;
  const minute = g.m ? Number(g.m) : 0;
  let tz = g.tz || Intl.DateTimeFormat().resolvedOptions().timeZone;
  try { new Intl.DateTimeFormat('en-US', { timeZone: tz }); } catch { tz = Intl.DateTimeFormat().resolvedOptions().timeZone; }
  const n = zoneParts(now, tz);
  let mo = n.mo, d = n.d;
  if (g.mon) { const idx = new Date(`${g.mon} 1, 2000`).getMonth(); if (!Number.isNaN(idx)) { mo = idx + 1; d = Number(g.day); } }
  let ts = zonedToUtc(n.y, mo, d, hour, minute, tz);
  if (!g.mon) { while (ts <= now - 60000) ts += 86400000; }
  else if (ts < now - 86400000) ts = zonedToUtc(n.y + 1, mo, d, hour, minute, tz);
  return ts;
}

// ── 실제 사용량 읽기 (Claude 구독 로그인 정보 사용 · 읽기 전용) ──
function readToken() {
  return new Promise(ok => {
    const fromJson = raw => { try { return JSON.parse(raw).claudeAiOauth.accessToken || null; } catch { return null; } };
    const file = path.join(process.env.CLAUDE_CONFIG_DIR || path.join(os.homedir(), '.claude'), '.credentials.json');
    fs.readFile(file, 'utf8', (err, raw) => {
      const t = err ? null : fromJson(raw);
      if (t || process.platform !== 'darwin') return ok(t);
      execFile('security', ['find-generic-password', '-s', 'Claude Code-credentials', '-w'], { timeout: 5000 }, (e, out) => ok(e ? null : fromJson(out)));
    });
  });
}
const USAGE_URL = process.env.CLAUDE_USAGE_URL || 'https://api.anthropic.com/api/oauth/usage';
/**
 * 반환: { ok:true, fiveHour:{pct,resetsAt}, week:{pct,resetsAt} } 또는 { ok:false, error }
 * pct 는 0~100, resetsAt 는 epoch ms(없으면 0).
 */
async function fetchUsage() {
  const token = process.env.CLAUDE_USAGE_TOKEN || await readToken();
  if (!token) return { ok: false, error: 'Claude 로그인 정보를 찾지 못했어요 (claude 명령으로 구독 로그인 필요)' };
  try {
    const r = await fetch(USAGE_URL, { headers: { Authorization: `Bearer ${token}`, 'anthropic-beta': 'oauth-2025-04-20' }, signal: AbortSignal.timeout(8000) });
    if (!r.ok) return { ok: false, error: r.status === 401 ? '로그인 토큰이 만료됐어요 (업무가 한 번 실행되면 자동 갱신)' : `사용량 조회 실패 (HTTP ${r.status})` };
    const j = await r.json();
    const pick = e => e && typeof e.utilization === 'number' ? { pct: Math.max(0, Math.min(100, e.utilization)), resetsAt: e.resets_at ? Date.parse(e.resets_at) || 0 : 0 } : null;
    const fiveHour = pick(j.five_hour), week = pick(j.seven_day);
    if (!fiveHour && !week) return { ok: false, error: '사용량 응답 형식을 알 수 없어요' };
    return { ok: true, fiveHour: fiveHour || { pct: 0, resetsAt: 0 }, week: week || { pct: 0, resetsAt: 0 }, at: Date.now() };
  } catch (e) { return { ok: false, error: '사용량 조회 실패: ' + (e.name === 'TimeoutError' ? '시간 초과' : e.message) }; }
}

module.exports = { isLimit, isTransient, limitKind, parseResetTime, fetchUsage };
