// 텔레그램 봇 연동 — 휴대폰 메신저로 업무 지시/보고 받기 (롱폴링, 외부에서 PC로 들어오는 포트 불필요)
'use strict';
const API = process.env.TELEGRAM_API || 'https://api.telegram.org';
let cfg = null, offset = 0, loopId = 0, lastErr = '', botName = '';

async function call(token, method, body, timeoutMs = 15000) {
  const r = await fetch(`${API}/bot${token}/${method}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}), signal: AbortSignal.timeout(timeoutMs) });
  const j = await r.json().catch(() => ({}));
  if (!j.ok) throw new Error(j.description || `HTTP ${r.status}`);
  return j.result;
}

/**
 * opts: { getToken(), getChatId(), bind(chatId), checkPassword(pw), onText(text) -> Promise<string|void> }
 * 토큰이 바뀌면 다시 start() 를 부르면 된다.
 */
function start(opts) {
  cfg = opts; const my = ++loopId; lastErr = ''; botName = '';
  const token = cfg.getToken();
  if (!token) return;
  (async () => {
    try { botName = (await call(token, 'getMe')).username || ''; } catch (e) { lastErr = '봇 토큰 확인 실패: ' + e.message; }
    while (my === loopId && cfg.getToken() === token) {
      try {
        const ups = await call(token, 'getUpdates', { offset, timeout: 40, allowed_updates: ['message'] }, 55000);
        lastErr = '';
        for (const u of ups) {
          offset = u.update_id + 1;
          const m = u.message; if (!m || !m.text || m.chat.type !== 'private') continue;
          const chat = String(m.chat.id), text = m.text.trim();
          if (!cfg.getChatId()) { // 아직 주인이 등록되지 않음: "/start 비밀번호" 로 등록
            const pw = text.replace(/^\/start\s*/, '').trim();
            if (pw && cfg.checkPassword(pw)) { cfg.bind(chat); await call(token, 'sendMessage', { chat_id: chat, text: '✅ 등록 완료! 이제 이 채팅으로 업무를 지시하세요.\n/도움말 로 사용법을 볼 수 있어요.' }).catch(() => {}); }
            else await call(token, 'sendMessage', { chat_id: chat, text: 'AI 오피스 비밀번호를 붙여서 보내 주세요.\n예: /start 비밀번호' }).catch(() => {});
            continue;
          }
          if (chat !== String(cfg.getChatId())) continue; // 등록된 주인 외에는 무시
          let reply; try { reply = await cfg.onText(text); } catch (e) { reply = '⚠️ ' + e.message; }
          if (reply) await send(reply);
        }
      } catch (e) {
        if (my !== loopId) return;
        lastErr = e.message; await new Promise(r => setTimeout(r, 10000));
      }
    }
  })();
}
async function send(text) {
  if (!cfg) return; const token = cfg.getToken(), chat = cfg.getChatId();
  if (!token || !chat) return;
  try { await call(token, 'sendMessage', { chat_id: chat, text: String(text).slice(0, 3900), disable_web_page_preview: true }); }
  catch (e) { lastErr = '전송 실패: ' + e.message; }
}
const status = () => ({ botName, error: lastErr, running: !!(cfg && cfg.getToken()) });
module.exports = { start, send, status };
