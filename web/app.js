/* Fairy 화면 로직: 대화, 음성 인식/합성, 실시간 알림, 레이아웃 전환 */
const $ = (s) => document.querySelector(s);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const LS = (k, v) => v === undefined ? localStorage.getItem('fairy.' + k) : localStorage.setItem('fairy.' + k, v);
// 브라우저 음성 출력이 없는 화면(휴대폰 앱의 웹뷰 등)에서도 아래 코드가 멈추지 않게 빈 대역을 둔다
const HAS_TTS = 'speechSynthesis' in window;
if (!HAS_TTS) window.speechSynthesis = { speaking: false, cancel() {}, speak() {}, getVoices() { return []; }, addEventListener() {} };

// ── 접속 키 (휴대폰 접속용: 주소의 ?key= 를 한 번 저장) ──
const urlKey = new URLSearchParams(location.search).get('key');
if (urlKey) { LS('key', urlKey); history.replaceState(null, '', location.pathname); }
const KEY = LS('key') || '';
// 이 화면이 한 말인지 구별하는 표시 (본체·다른 기기에서 나눈 대화는 여기에도 그대로 보여 준다)
const CID = LS('cid') || (LS('cid', 'w-' + Math.random().toString(36).slice(2, 12)), LS('cid'));
async function api(path, body) {
  const r = await fetch(path, { method: body ? 'POST' : 'GET', headers: { 'Content-Type': 'application/json', 'X-Fairy-Key': KEY, 'X-Fairy-Client': CID }, body: body ? JSON.stringify(body) : undefined });
  if (r.status === 401) throw new Error('접속 키가 필요합니다. PC 터미널에 표시된 휴대폰용 주소로 접속해 주세요.');
  if (!r.ok) throw new Error('서버 오류 ' + r.status);
  return r.json();
}

let state = null, busy = false, msgCount = 0;
const status = (t) => { $('#status').textContent = t; };

// ── 레이아웃: 화면 비율과 상황에 따라 눈을 무대(hero) ↔ 구석(dock)으로 ──
const wide = matchMedia('(min-width: 900px) and (min-height: 561px)');
function layout() {
  const tab = document.body.dataset.tab;
  const typing = document.activeElement === $('#text') && matchMedia('(pointer: coarse)').matches;
  const dock = wide.matches ? tab === 'notes' : (tab !== 'chat' || msgCount >= 3 || typing);
  document.body.classList.toggle('dock', dock);
  document.body.classList.toggle('hero', !dock);
}
wide.addEventListener('change', layout); addEventListener('resize', layout);
$('#text').addEventListener('focus', layout); $('#text').addEventListener('blur', () => setTimeout(layout, 150));

document.querySelectorAll('nav button').forEach((b) => b.addEventListener('click', () => showTab(b.dataset.tab)));
function showTab(tab) {
  document.body.dataset.tab = tab;
  document.querySelectorAll('nav button').forEach((b) => b.classList.toggle('on', b.dataset.tab === tab));
  document.querySelectorAll('main > section').forEach((s) => { s.hidden = s.id !== 'tab-' + tab; });
  if (tab === 'notes' && !$('#note-list').children.length) loadNotes('');
  if (tab === 'office') loadOffice();
  if (tab === 'apps') loadApps();
  watchScreen();
  layout();
}

// ── 대화 ──
function addMsg(who, text, meta, cls) {
  const m = el('div', 'msg ' + who + (cls ? ' ' + cls : ''), text);
  if (meta) m.append(el('small', '', meta));
  $('#log').append(m); msgCount++;
  while ($('#log').children.length > 60) $('#log').firstChild.remove();
  const sec = $('#tab-chat'); sec.scrollTop = sec.scrollHeight;
  layout();
}
const SRC = { local: '로컬 처리 · API 0', learned: '학습한 명령 · API 0', claude: 'Claude' };

async function send(text) {
  text = text.trim();
  if (!text || busy) return;
  busy = true; if (dict) dictReset(); stopListening(); speechSynthesis.cancel();
  addMsg('me', text); $('#text').value = '';
  Eye.set('thinking'); status('생각 중');
  try {
    const r = await api('/api/command', { text });
    const acts = (r.executed || []).map((x) => x.action).join(', ');
    addMsg('fairy', r.say, SRC[r.source] + (acts ? ' · ' + acts : ''));
    if (r.show_note) openNote(r.show_note, wide.matches);
    refresh();
    await speak(r.say);
  } catch (e) {
    addMsg('fairy', e.message || '연결에 실패했습니다.', '오류');
  }
  busy = false; idle();
}
function idle() { if (!dict && !speechSynthesis.speaking) { Eye.set('idle'); status(wake ? '"페어리"라고 불러 주세요' : '대기 중'); } }
$('#bar').addEventListener('submit', (e) => { e.preventDefault(); send($('#text').value); });
$('#chips').addEventListener('click', (e) => { if (e.target.tagName === 'BUTTON') send(e.target.textContent); });

// ── 음성 합성 (TTS) ──
let voices = [], spokeOnce = false, queued = '';
function loadVoices() {
  voices = speechSynthesis.getVoices().filter((v) => v.lang.toLowerCase().startsWith('ko'));
  const sel = $('#s-voice'); sel.replaceChildren();
  if (!voices.length) sel.append(new Option('기기 기본 음성', ''));
  const pref = ['SunHi', 'Seoyeon', 'Yuna', 'Heami', 'Google 한국'];
  voices.sort((a, b) => (pref.findIndex((p) => b.name.includes(p)) >= 0) - (pref.findIndex((p) => a.name.includes(p)) >= 0));
  voices.forEach((v) => sel.append(new Option(v.name.replace(/Microsoft |Online \(Natural\) - /g, ''), v.name)));
  if (LS('voice')) sel.value = LS('voice');
}
if (HAS_TTS) { loadVoices(); speechSynthesis.addEventListener('voiceschanged', loadVoices); }
// Fairy 휴대폰 앱 안에서 열렸으면 말하기·듣기는 휴대폰의 음성 기능을 쓴다 (앱 화면은 웹 음성 기능이 없다)
const APP = window.FairyApp || null;
const clean = (t) => t.replace(/https?:\/\/\S+/g, '링크').replace(/[*_#`\[\]]/g, '');
function speak(text) {
  if (APP) return new Promise((done) => {
    if (!$('#s-tts').checked || !text) return done();
    const end = () => { window.fairySpoke = null; clearTimeout(guard); if (Eye.mode === 'speaking') Eye.set('idle'); done(); };
    const guard = setTimeout(end, 6000 + text.length * 300);
    window.fairySpoke = end; if (queued === text) queued = ''; Eye.set('speaking'); status('말하는 중');
    APP.speak(clean(text), +$('#s-rate').value, +$('#s-pitch').value);
  });
  return new Promise((done) => {
    if (!(HAS_TTS) || !$('#s-tts').checked || !text) return done();
    const u = new SpeechSynthesisUtterance(text.replace(/https?:\/\/\S+/g, '링크').replace(/[*_#`\[\]]/g, ''));
    u.lang = 'ko-KR'; u.rate = +$('#s-rate').value; u.pitch = +$('#s-pitch').value;
    const v = voices.find((x) => x.name === $('#s-voice').value) || voices[0]; if (v) u.voice = v;
    let finished = false;
    const end = () => { if (finished) return; finished = true; clearTimeout(guard); if (Eye.mode === 'speaking') Eye.set('idle'); resumeWake(); done(); };
    const guard = setTimeout(end, 4000 + text.length * 260);   // 일부 브라우저는 onend가 오지 않는다
    u.onstart = () => { spokeOnce = true; if (queued === text) queued = ''; Eye.set('speaking'); status('말하는 중'); };
    u.onend = end; u.onerror = () => { if (!spokeOnce) queued = text; end(); };
    pauseWake(); speechSynthesis.cancel(); speechSynthesis.speak(u);
  });
}
// 브라우저는 첫 터치 전에는 소리를 막는다 → 막혔던 첫 인사를 첫 터치 때 읽어 준다
addEventListener('pointerdown', () => { if (queued) { const t = queued; queued = ''; speak(t).then(idle); } }, { once: false });

// ── 음성 인식 ──
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
let rec = null, wrec = null, listening = false, wake = false, wakePaused = false;
// ── 받아쓰기: 말한 내용은 입력창에 쌓이고, 말하다 잠깐 쉬어도 보내지 않는다.
//    다 말하면 마이크(또는 눈)를 다시 누르거나 ➤ 를 누른다. 설정에서 'N초 쉬면 자동으로 보내기'를 고를 수 있다.
let dict = false, dictBase = '', sendT = null, countT = null;
const autoSec = () => +($('#s-autosend').value || 0);
const NEW_APP = !!(APP && APP.listen2);
function dictShow(interim = '') { $('#text').value = (dictBase + interim).replace(/\s+/g, ' ').trimStart(); }
function dictStatus(left) { status(left ? left + '초 뒤 보냄 · 말하면 계속' : '듣는 중 · 끝나면 마이크'); }
function clearSend() { clearTimeout(sendT); clearInterval(countT); }
function dictStart() {
  if (dict) return;
  speechSynthesis.cancel(); if (APP) APP.stop(); stopListening();
  dict = true; dictBase = $('#text').value.trim(); if (dictBase) dictBase += ' ';
  $('#mic').classList.add('on'); $('#text').classList.add('dict'); Eye.set('listening'); dictStatus();
  recStart();
}
function dictReset() { dict = false; clearSend(); recStop(); $('#mic').classList.remove('on'); $('#text').classList.remove('dict'); }
function dictEnd(sendIt) {
  if (!dict) return;
  dictReset();
  const t = $('#text').value.trim();
  if (sendIt && t) send(t); else idle();
}
function armSend() {                 // 말 한 덩어리가 끝났다 → (설정했으면) 조용한 채로 N초 지나면 보낸다
  clearSend();
  const sec = autoSec(); if (!sec || !$('#text').value.trim()) { dictStatus(); return; }
  let left = sec; dictStatus(left);
  countT = setInterval(() => { left--; if (left > 0 && dict) dictStatus(left); }, 1000);
  sendT = setTimeout(() => dictEnd(true), sec * 1000);
}
function heardPart(t) { clearSend(); dictStatus(); dictShow(t); Eye.pulse(.4); }                    // 말하는 중 (아직 확정 전)
function heardSeg(t) { if (t && t.trim()) dictBase += t.trim() + ' '; dictShow(); armSend(); }    // 한 덩어리 확정
// 휴대폰 앱(새 버전): 화면 안에서 계속 듣는다 (팝업 없음). 휴대폰 인식기는 잠깐 쉬면 끝나므로 다시 켠다
let recErr = 0;
window.fairyPartial = (t) => { recErr = 0; if (dict) heardPart(t); };
window.fairySeg = (t) => { recErr = 0; if (dict) heardSeg(t); };
window.fairyEnded = (code) => {
  listening = false; if (!dict) return;
  if (code && ![5, 6, 7, 8].includes(code) && ++recErr > 4) {   // 조용함·못 알아들음은 정상, 그 밖의 오류가 계속되면 멈춘다
    dictReset(); idle(); return addMsg('fairy', '음성 인식이 계속 실패합니다 (오류 ' + code + '). 휴대폰의 인터넷 연결을 확인해 주십시오.', '안내');
  }
  setTimeout(() => { if (dict && !listening) recStart(); }, code === 8 ? 600 : 200);
};
window.fairyLevel = (v) => { if (dict) Eye.pulse(Math.min(.5, v * .5)); };
window.fairyMicDenied = () => { dictReset(); idle(); addMsg('fairy', '마이크 권한이 필요합니다. 다시 누르면 권한을 묻습니다.', '안내'); };
// 예전 앱: 팝업으로 한 번 듣는다 → 바로 보내지 않고 입력창에 넣어 둔다
window.fairyHeard = (t) => {
  listening = false;
  if (!dict) return;
  heardSeg(t || '');
  if (!autoSec()) { dictReset(); status($('#text').value.trim() ? '확인 후 ➤ 보내기' : '대기 중'); if (!$('#text').value.trim()) idle(); }
};
function recStart() {
  if (APP) { listening = true; if (NEW_APP) APP.listen2(); else APP.listen(); return; }
  if (!SR) { dictReset(); idle(); addMsg('fairy', '이 브라우저는 음성 인식을 지원하지 않습니다. Chrome 또는 Edge를 사용해 주세요.', '안내'); return; }
  try { rec && rec.abort(); } catch {}
  rec = new SR(); rec.lang = 'ko-KR'; rec.interimResults = true; rec.continuous = true;
  rec.onresult = (e) => {
    let interim = '';
    for (let i = e.resultIndex; i < e.results.length; i++) { const t = e.results[i][0].transcript; if (e.results[i].isFinal) heardSeg(t); else interim += t; }
    if (interim) heardPart(interim);
  };
  rec.onerror = (e) => {
    if (e.error === 'not-allowed' || e.error === 'service-not-allowed') { dictReset(); idle(); addMsg('fairy', '마이크 권한이 필요합니다. 주소창의 자물쇠 아이콘에서 마이크를 허용해 주세요. 휴대폰은 https 주소로 접속해야 합니다.', '안내'); }
  };
  rec.onend = () => { listening = false; if (dict) setTimeout(() => { if (dict) recStart(); }, 200); };
  try { rec.start(); listening = true; } catch {}
}
function recStop() {
  listening = false;
  if (APP) { if (APP.stopListen) APP.stopListen(); return; }
  if (rec) { rec.onend = null; try { rec.stop(); } catch {} rec = null; }
}
// ── 항상 듣기 (브라우저): "페어리"를 들으면 받아쓰기로 넘어간다 ──
function startListening() {
  if (!SR || dict || wrec) return;
  wrec = new SR(); wrec.lang = 'ko-KR'; wrec.interimResults = true; wrec.continuous = true;
  wrec.onresult = (e) => {
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const t = e.results[i][0].transcript;
      if (e.results[i].isFinal && /(페어리|패어리|페어 리|fairy)/i.test(t)) return heard(t);
      if (!e.results[i].isFinal && /(페어리|패어리)/.test(t)) { Eye.set('listening'); status('듣는 중'); }
    }
  };
  wrec.onerror = (e) => {
    if (e.error === 'not-allowed' || e.error === 'service-not-allowed') {
      wake = false; $('#s-wake').checked = false; LS('wake', '0');
      addMsg('fairy', '마이크 권한이 필요합니다. 주소창의 자물쇠 아이콘에서 마이크를 허용해 주세요. 휴대폰은 https 주소로 접속해야 합니다.', '안내');
    }
  };
  wrec.onend = () => { wrec = null; if (wake && !wakePaused && !dict) setTimeout(startListening, 300); };
  try { wrec.start(); } catch { wrec = null; }
}
function stopListening() { if (wrec) { wrec.onend = null; try { wrec.stop(); } catch {} wrec = null; } }
function heard(t) {
  const cmd = t.replace(/^.*?(페어리|패어리|페어 리|fairy)[\s,야아]*/i, '').trim();
  stopListening();
  if (cmd.length < 2) { speechSynthesis.cancel(); setTimeout(dictStart, 250); }   // 이름만 불렀으면 이어서 받아쓴다
  else send(cmd);
}
function pauseWake() { wakePaused = true; stopListening(); }
function resumeWake() { wakePaused = false; if (wake && !dict && !busy) setTimeout(() => { if (!dict && !busy) startListening(); }, 400); }
function toggleMic() {
  if (speechSynthesis.speaking) speechSynthesis.cancel();
  if (APP) APP.stop();
  if (dict) {
    if (APP && !NEW_APP && !listening) { clearSend(); dictStatus(); recStart(); return; }   // 예전 앱: 이어서 한 번 더 듣기
    return dictEnd(true);                                                              // 다시 누르면 = 다 말했다 → 보내기
  }
  dictStart();
}
$('#mic').addEventListener('click', toggleMic);
$('#text').addEventListener('input', () => { if (dict) { dictBase = $('#text').value.trim() + ' '; clearSend(); dictStatus(); } });   // 받아쓰는 중 손으로 고치면 그대로 이어 간다
$('#eye').addEventListener('click', toggleMic);
$('#eye').addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggleMic(); } });

// ── 오늘 탭 ──
const fmtMin = (m) => { const h = Math.floor(m / 60), r = m % 60; return (h ? h + '시간 ' : '') + r + '분'; };
const fmtWhen = (iso) => { const d = new Date(iso), n = new Date(); const day = Math.round((new Date(d.toDateString()) - new Date(n.toDateString())) / 864e5);
  const lab = day === 0 ? '오늘' : day === 1 ? '내일' : (d.getMonth() + 1) + '/' + d.getDate() + ' ' + '일월화수목금토'[d.getDay()];
  return lab + ' ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); };
const act = (action, args) => api('/api/action', { action, args }).then((r) => { refresh(); return r; });

async function refresh() {
  try { state = await api('/api/state'); } catch { return; }
  const w = state.work;
  $('#work-time').textContent = fmtMin(w.today_min);
  $('#work-sub').textContent = w.working ? '진행 중 · 이번 세션 ' + fmtMin(w.current_min) : '쉬는 중';
  $('#work-btn').textContent = w.working ? '업무 종료' : '업무 시작'; $('#work-btn').classList.toggle('stop', w.working);

  const now = new Date();
  const evs = state.events.filter((e) => new Date(e.start) > now - 36e5);
  $('#events').replaceChildren(...(evs.length ? evs.slice(0, 8).map((e) => { const li = el('li'); li.append(el('span', 't', e.title), el('span', 'm', fmtWhen(e.start)));
    const x = el('button', 'x', '✕'); x.title = '삭제'; x.onclick = () => act('delete_event', { query: e.id }); li.append(x); return li; }) : [el('li', 'empty', '등록된 일정이 없습니다')]));
  $('#tasks').replaceChildren(...(state.tasks.length ? state.tasks.map((t) => { const li = el('li', t.done ? 'done' : (t.due && new Date(t.due) < now ? 'over' : ''));
    const c = el('input'); c.type = 'checkbox'; c.checked = t.done; c.setAttribute('aria-label', t.title + ' 완료'); c.onchange = () => act('complete_task', { query: t.id, done: c.checked });
    li.append(c, el('span', 't', t.title)); if (t.due) li.append(el('span', 'm', fmtWhen(t.due))); return li; }) : [el('li', 'empty', '할 일이 없습니다')]));

  const u = state.usage, used = u.input + u.output;
  $('#usage-bar').style.width = (state.budget ? Math.min(100, used / state.budget * 100) : 0) + '%';
  $('#usage-text').textContent = ({ app: 'Claude 앱 로그인 연동', api: 'API 키 · ' + state.model }[state.claude.active] || 'Claude 미연결') + ' · 호출 ' + u.calls + '회 · ' + used.toLocaleString() + (state.budget ? ' / ' + state.budget.toLocaleString() : '') + ' 토큰 · 로컬 처리 ' + (u.local || 0) + '회';

  const apps = Object.entries(state.apps);
  $('#apps').replaceChildren(...(apps.length ? apps.map(([name, a]) => { const li = el('li'); li.append(el('span', 't', name), el('span', 'm', a.cmd.length > 28 ? '…' + a.cmd.slice(-27) : a.cmd));
    const x = el('button', 'x', '✕'); x.onclick = () => act('remove_app', { name }); li.append(x); return li; }) : [el('li', 'empty', '등록한 프로그램이 없습니다')]));
  $('#builtin').textContent = '기본 제공: ' + state.builtin.join(', ');
  $('#shortcuts').replaceChildren(...(state.shortcuts.length ? state.shortcuts.map((s) => { const li = el('li'); li.append(el('span', 't', s.phrase), el('span', 'm', s.uses + '회 사용')); return li; }) : [el('li', 'empty', 'Claude가 반복되는 요청을 발견하면 여기에 학습됩니다')]));
  $('#vault-path').textContent = '볼트 위치 (Obsidian에서 폴더 열기): ' + state.vault;
  if (!settingsLoaded) { settingsLoaded = true; for (const k of ['nudges', 'auto_reflect']) $('#s-' + k).checked = state.settings[k];
    for (const k of ['work_start', 'user_title', 'daily_token_budget', 'backend']) $('#s-' + k).value = state.settings[k]; }
  const c = state.claude; $('#conn').textContent = '앱 로그인: ' + (c.app ? '로그인됨' : c.app_installed ? '로그아웃 상태 — 터미널에서 claude 실행 후 /login' : 'Claude Code 미설치') + ' · API 키: ' + (c.api ? '있음' : '없음') + ' · 현재 사용: ' + ({ app: '앱 로그인', api: 'API 키' }[c.active] || '없음');
}
let settingsLoaded = false;
$('#work-btn').addEventListener('click', async () => { const r = await act(state?.work.working ? 'work_stop' : 'work_start', {}); addMsg('fairy', r.say, '버튼'); speak(r.say).then(idle); });
$('#task-form').addEventListener('submit', async (e) => { e.preventDefault(); const v = $('#task-input').value.trim(); if (!v) return; $('#task-input').value = '';
  await api('/api/command', { text: '할 일 추가 ' + v }); refresh(); });
$('#app-form').addEventListener('submit', async (e) => { e.preventDefault(); await act('register_app', { name: $('#app-name').value, cmd: $('#app-cmd').value }); e.target.reset(); });

// ── 설정 ──
for (const k of ['nudges', 'auto_reflect', 'work_start', 'user_title', 'daily_token_budget', 'backend']) {
  $('#s-' + k).addEventListener('change', (e) => { const t = e.target; api('/api/settings', { [k]: t.type === 'checkbox' ? t.checked : t.type === 'number' ? Math.max(0, parseInt(t.value || '0', 10)) : t.value }).then(refresh); });
}
for (const k of ['rate', 'pitch']) { if (LS(k)) $('#s-' + k).value = LS(k); $('#s-' + k).addEventListener('change', (e) => LS(k, e.target.value)); }
$('#s-voice').addEventListener('change', (e) => LS('voice', e.target.value));
$('#s-autosend').value = LS('autosend') ?? '0'; $('#s-autosend').addEventListener('change', (e) => LS('autosend', e.target.value));
$('#s-tts').checked = LS('tts') !== '0'; $('#s-tts').addEventListener('change', (e) => { LS('tts', e.target.checked ? '1' : '0'); if (!e.target.checked) speechSynthesis.cancel(); });
$('#s-test').addEventListener('click', () => speak('음성 출력을 확인합니다. 지시를 기다리겠습니다, ' + (state?.title || '마스터') + '.').then(idle));
$('#s-wake').addEventListener('change', (e) => { wake = e.target.checked; LS('wake', wake ? '1' : '0'); if (wake) { startListening(); if ('Notification' in window && Notification.permission === 'default') Notification.requestPermission(); } else stopListening(); idle(); });
$('#s-reflect').addEventListener('click', async (e) => { e.target.disabled = true; Eye.set('thinking'); status('회고 중');
  try { const r = await api('/api/reflect', {}); addMsg('fairy', r.say, 'Claude · 회고'); if (r.show_note) openNote(r.show_note, true); await speak(r.say); } catch (err) { addMsg('fairy', err.message, '오류'); }
  e.target.disabled = false; idle(); });

// ── 노트 (Obsidian 볼트 보기) ──
let noteTimer;
$('#note-q').addEventListener('input', (e) => { clearTimeout(noteTimer); noteTimer = setTimeout(() => loadNotes(e.target.value), 200); });
$('#note-back').addEventListener('click', () => { $('#note-view').hidden = true; $('#note-list').hidden = false; $('#note-back').hidden = true; });
async function loadNotes(q) {
  const rs = await api('/api/notes?q=' + encodeURIComponent(q));
  $('#note-view').hidden = true; $('#note-list').hidden = false; $('#note-back').hidden = true;
  $('#note-list').replaceChildren(...(rs.length ? rs.map((n) => { const li = el('li', 'link'); li.append(el('span', 't', n.title), el('span', 'sub', (n.folder + (n.snippet ? ' · ' + n.snippet : '')).slice(0, 120))); li.onclick = () => openNote(n.title, true); return li; }) : [el('li', 'empty', q ? '검색 결과가 없습니다' : '아직 노트가 없습니다. "메모: …" 라고 말해 보세요')]));
}
const esc = (s) => s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
function md(src) {   // 최소한의 마크다운 렌더러 (먼저 전부 이스케이프한 뒤 변환)
  src = src.replace(/^---\n[\s\S]*?\n---\n/, '');
  const inline = (s) => esc(s).replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
    .replace(/\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]/g, (m, t) => `<a data-note="${t.trim()}">${t.trim()}</a>`)
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
    .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener noreferrer">$2</a>');
  let html = '', list = false;
  for (const line of src.split('\n')) {
    const h = line.match(/^(#{1,3})\s+(.*)/), li = line.match(/^\s*[-*]\s+(.*)/);
    if (li) { if (!list) { html += '<ul>'; list = true; } html += '<li>' + inline(li[1]) + '</li>'; continue; }
    if (list) { html += '</ul>'; list = false; }
    if (h) html += `<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`; else if (line.trim()) html += '<p>' + inline(line) + '</p>';
  }
  return html + (list ? '</ul>' : '');
}
async function openNote(title, show) {
  let n; try { n = await api('/api/note?title=' + encodeURIComponent(title)); } catch { return; }
  const v = $('#note-view'); v.innerHTML = md(n.content);
  if (n.backlinks.length) { const b = el('div', 'back', '이 노트를 가리키는 노트: '); n.backlinks.forEach((t, i) => { const a = el('a', '', t); a.dataset.note = t; b.append(i ? ', ' : '', a); }); v.append(b); }
  v.hidden = false; $('#note-list').hidden = true; $('#note-back').hidden = false;
  if (show) showTab('notes');
}
$('#note-view').addEventListener('click', (e) => { const t = e.target.closest('a[data-note]'); if (t) openNote(t.dataset.note, false); });

// ── 오피스 (다른 기기에서 지시 → 본체에서 실행) ──
const JOB = { waiting: '확인 필요', running: '진행 중', review: 'CEO 검토', queued: '대기', paused: '한도 대기', failed: '실패', stopped: '중단', done: '완료' };
let office = null, curJob = null;
const officeDo = (body) => api('/api/office', body).then(renderOffice).catch((e) => addMsg('fairy', e.message, '오류'));
async function loadOffice() { try { renderOffice(await api('/api/office')); } catch {} }
function renderOffice(o) {
  office = o;
  $('#o-company').replaceChildren(...o.companies.map((c) => { const op = el('option', '', c.name + ' · Lv.' + c.level + (c.open ? ' · 남은 업무 ' + c.open : '')); op.value = c.id; op.selected = c.id === o.company.id; return op; }));
  $('#o-title').textContent = 'Lv.' + o.level + '  ' + o.title; $('#o-bar').style.width = Math.round(o.progress * 100) + '%';
  $('#o-sub').textContent = '완수 ' + o.done + '건 · 누적 지식 ' + o.lessons + '건 · 직원 ' + o.staff.length + '/' + o.slots + '명' + (o.limit_until ? ' · Claude 한도 대기 중' : '');
  $('#o-staff').replaceChildren(...o.staff.map((x) => { const li = el('li'); li.append(el('span', 't', x.name + ' · ' + x.role + ' Lv.' + x.level), el('span', 'm', x.live || '대기')); return li; }));
  const who = $('#o-who').value; $('#o-who').replaceChildren(el('option', '', '담당 자동'), ...o.staff.map((x) => el('option', '', x.name))); $('#o-who').firstChild.value = ''; $('#o-who').value = who;
  const order = Object.keys(JOB), jobs = [...o.jobs].sort((a, b) => order.indexOf(a.status) - order.indexOf(b.status));
  $('#o-jobs').replaceChildren(...(jobs.length ? jobs.map((j) => { const li = el('li', 'link' + (j.status === 'done' ? ' done' : '')); li.append(el('span', 't', j.title), el('span', 'm', JOB[j.status] || j.status)); li.onclick = () => { curJob = j.id; showJob(); }; return li; }) : [el('li', 'empty', '아직 업무가 없습니다')]));
  showJob();
}
function showJob() {
  const j = office && office.jobs.find((x) => x.id === curJob); $('#o-detail').hidden = !j; if (!j) return;
  $('#o-dtitle').textContent = j.title + ' — ' + (JOB[j.status] || j.status);
  $('#o-reports').replaceChildren(...[j.question && '확인 필요: ' + j.question, j.result && '종합 보고: ' + j.result, ...[...j.reports].reverse().map((r) => r.at + ' ' + r.who + '  ' + r.text)].filter(Boolean).map((t) => el('p', '', t)));
  $('#o-answer').hidden = j.status !== 'waiting'; $('#o-stop').hidden = !['queued', 'running', 'waiting', 'review'].includes(j.status); $('#o-retry').hidden = !['failed', 'stopped', 'paused'].includes(j.status);
}
$('#o-company').addEventListener('change', (e) => officeDo({ op: 'switch', company: e.target.value }));
$('#o-form').addEventListener('submit', (e) => { e.preventDefault(); const t = $('#o-input').value.trim(); if (!t) return; $('#o-input').value = ''; officeDo({ op: 'order', title: t, meeting: $('#o-meet').checked, staff: $('#o-who').value }); $('#o-meet').checked = false; });
$('#o-answer').addEventListener('submit', (e) => { e.preventDefault(); const t = $('#o-atext').value.trim(); if (t) { $('#o-atext').value = ''; officeDo({ op: 'answer', job: curJob, text: t }); } });
$('#o-stop').addEventListener('click', () => officeDo({ op: 'cancel', job: curJob }));
$('#o-retry').addEventListener('click', () => officeDo({ op: 'retry', job: curJob }));

// ── 본체: 연결된 앱 조종, 본체 화면 보기, 처리 기록 ──
let screenTimer = null, logSeeded = false;
// 대화 화면의 "본체 진행 상황": 본체가 지금 무엇을 하는지 실시간으로 (조용해지면 접힌다)
let liveTimer = null;
function liveLine(text) {
  const box = $('#live'), ul = box.querySelector('ul');
  const li = el('li', '', text); ul.append(li); while (ul.children.length > 5) ul.firstChild.remove();
  box.hidden = false; box.classList.add('on');
  clearTimeout(liveTimer); liveTimer = setTimeout(() => { box.classList.remove('on'); liveTimer = setTimeout(() => { box.hidden = true; ul.replaceChildren(); }, 8000); }, 4000);
  const log = $('#log').parentElement; if (log) log.scrollTop = log.scrollHeight;
}
function addLog(m) { const li = el('li'); li.append(el('span', 'm', m.at), el('span', 't', m.text)); $('#a-log').prepend(li); while ($('#a-log').children.length > 40) $('#a-log').lastChild.remove(); }
async function loadApps(light) {
  let d; try { d = await api('/api/apps'); } catch { return; }
  $('#a-list').replaceChildren(...(d.apps.length ? d.apps.map((a) => { const li = el('li'); li.append(el('span', 't', (a.running ? '● ' : '○ ') + a.name), el('span', 'm', a.doing ? '조종 중 — ' + a.doing : a.running ? '실행 중' : '꺼짐')); return li; }) : [el('li', 'empty', '본체의 앱 탭에서 프로그램을 먼저 연결해 주세요')]));
  if (!light) { const cur = $('#a-name').value; $('#a-name').replaceChildren(...d.apps.map((a) => el('option', '', a.name))); if (cur) $('#a-name').value = cur; }
  if (!logSeeded) { logSeeded = true; d.activity.forEach(addLog); }
  $('#a-watch').disabled = !d.screen;
}
const appAct = async (action, args) => { const r = await api('/api/action', { action, args }); addMsg('fairy', r.say, '본체'); addLog({ at: '', text: r.say }); loadApps(true); };
$('#a-launch').addEventListener('click', () => $('#a-name').value && appAct('launch_app', { name: $('#a-name').value }));
$('#a-stop').addEventListener('click', () => appAct('app_stop', {}));
$('#a-form').addEventListener('submit', (e) => { e.preventDefault(); const t = $('#a-task').value.trim(); if (!t || !$('#a-name').value) return; $('#a-task').value = ''; appAct('app_task', { name: $('#a-name').value, task: t }); });
function watchScreen() {
  const on = $('#a-watch').checked && document.body.dataset.tab === 'apps' && !document.hidden;
  $('#a-screen').hidden = !$('#a-watch').checked;
  clearInterval(screenTimer); screenTimer = null;
  const shot = () => { $('#a-screen').src = '/api/screen?key=' + encodeURIComponent(KEY) + '&t=' + Date.now(); };
  if (on) { shot(); screenTimer = setInterval(shot, 2000); }
}
$('#a-watch').addEventListener('change', watchScreen); document.addEventListener('visibilitychange', watchScreen);

// ── 실시간 알림 (Fairy가 먼저 말을 건다) ──
async function nudge(n) {
  addMsg('fairy', n.say, '알림', 'nudge');
  if (document.hidden && 'Notification' in window && Notification.permission === 'granted') new Notification('Fairy', { body: n.say });
  if (busy) return;
  Eye.set('alert'); status('알림');
  setTimeout(async () => { await speak(n.say); idle(); }, 900);
}
// ── 본체와 실시간으로 같은 정보: 대화·알림·진행·뇌·오피스·앱. 끊겼다 다시 붙으면 놓친 것을 채운다 ──
let lastChat = '', opened = false, syncT = null;
function showChat(m, old) {
  if (m.id) lastChat = m.id;
  if (m.cid === CID) return;                                  // 이 화면에서 한 말은 이미 떠 있다
  addMsg('me', m.me, (old ? '이전 대화 · ' : '📡 ') + m.dev + (old ? ' · ' : '에서 · ') + m.at, 'other');
  addMsg('fairy', m.say, SRC[m.src] || '');
  if (old) { msgCount -= 2; layout(); }                       // 지난 대화만으로는 눈을 구석으로 보내지 않는다 (눈 주변 뇌가 보이게)
}
async function catchUp() {                                  // 연결이 끊겼던 사이의 대화·상태를 채운다
  try { (await api('/api/history?after=' + encodeURIComponent(lastChat))).forEach((m) => showChat(m)); } catch {}
  refresh(); Brain.reload();
  const tab = document.body.dataset.tab;
  if (tab === 'office') loadOffice(); if (tab === 'apps') loadApps(true); if (tab === 'notes' && $('#note-view').hidden) loadNotes($('#note-q').value);
}
function soon(fn, ms = 300) { clearTimeout(syncT); syncT = setTimeout(fn, ms); }
function connect() {
  const es = new EventSource('/api/events?key=' + encodeURIComponent(KEY));
  es.onopen = () => { if (opened) catchUp(); opened = true; };
  es.onmessage = (e) => { const m = JSON.parse(e.data); if (m.type === 'nudge') nudge(m); else if (m.type === 'state') soon(refresh);
    else if (m.type === 'chat') showChat(m);
    else if (m.type === 'office') { if (document.body.dataset.tab === 'office') loadOffice(); }
    else if (m.type === 'activity') { addLog(m); liveLine(m.text); if (document.body.dataset.tab === 'apps') loadApps(true); }
    else if (m.type === 'ev') {
      Brain.event(m.kind, m.d, m.live);
      if (m.src === 'office' && ['report', 'state', 'done', 'ask'].includes(m.kind) && document.body.dataset.tab === 'office') loadOffice();
      if (m.src === 'pulse' && ['note', 'action'].includes(m.kind)) { soon(refresh, 600); if (document.body.dataset.tab === 'notes' && $('#note-view').hidden) loadNotes($('#note-q').value); }
      if (m.src === 'pilot' && document.body.dataset.tab === 'apps') loadApps(true);
    } };
  // 휴대폰은 화면이 꺼지면 연결이 끊기기도 한다 → 다시 보면 바로 채운다
  document.addEventListener('visibilitychange', () => { if (!document.hidden && opened) catchUp(); });
}

// ── 휴대폰 앱 업데이트: 본체가 새 앱을 갖고 있으면 알려 주고, 누르면 앱이 직접 받아 설치한다 ──
const APK_CODE = 7;                                           // android/AndroidManifest.xml 의 versionCode 와 같아야 한다
function checkApp() {
  if (!APP) return;
  const have = APP.version ? +APP.version() : 1;
  if (have >= APK_CODE || LS('apk-skip') === String(APK_CODE)) return;
  $('#appupd').hidden = false;
  if (!APP.update) $('#appupd-t').textContent = '앱 새 버전이 있습니다. 이번 한 번만 휴대폰 브라우저(Chrome)에서 ' + location.origin + '/fairy.apk 를 열어 설치해 주세요. 다음부터는 앱 안에서 바로 업데이트됩니다.';
}
$('#appupd-b').addEventListener('click', () => {
  if (APP && APP.update) { APP.update(location.origin + '/fairy.apk'); $('#appupd-t').textContent = '브라우저에서 새 앱을 받습니다. 다 받으면 알림에서 열어 "업데이트"를 누르세요'; }
  else if (navigator.clipboard) navigator.clipboard.writeText(location.origin + '/fairy.apk').then(() => { $('#appupd-t').textContent = '주소를 복사했습니다. Chrome에 붙여 넣어 여세요.'; });
});
$('#appupd-x').addEventListener('click', () => { $('#appupd').hidden = true; LS('apk-skip', String(APK_CODE)); });
// ── 휴대폰 앱 4.0+: 휴대폰 단독 화면(가계부·단독 대화)으로 가는 버튼, 남은 돈을 같이 보여 준다 ──
function phoneChip() {
  if (!APP || !APP.local || !APP.budget) return;
  const b = document.createElement('button');
  b.id = 'phone'; b.title = '휴대폰 가계부·단독 대화';
  const draw = () => {
    try { const s = JSON.parse(APP.budget()); b.textContent = s.level && s.level !== 'unset' ? '💳 ' + Math.round(s.remaining).toLocaleString('ko-KR') + '원' : '💳 가계부'; b.className = s.level || ''; }
    catch { b.textContent = '💳 가계부'; }
  };
  draw(); setInterval(draw, 60000);
  b.addEventListener('click', () => APP.local());
  document.querySelector('header').insertBefore(b, $('#clock'));
}
phoneChip();
window.fairyUpdate = (msg) => { $('#appupd').hidden = false; $('#appupd-t').textContent = msg; };

// ── 시작 ──
setInterval(() => { const d = new Date(); $('#clock').textContent = d.toLocaleDateString('ko-KR', { month: 'short', day: 'numeric', weekday: 'short' }) + '  ' + d.toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit', hour12: false }); }, 1000);
(async () => {
  layout();
  try {
    await refresh();
    try { const hist = await api('/api/history'); hist.slice(-6).forEach((m) => showChat({ ...m, cid: '' }, true)); if (hist.length) lastChat = hist[hist.length - 1].id; } catch {}
    const h = await api('/api/hello');
    if (h.say) { addMsg('fairy', h.say, '브리핑'); queued = h.say; speak(h.say).then(idle); }
    (h.pending || []).forEach((n) => addMsg('fairy', n.say, '놓친 알림', 'nudge'));
    connect(); checkApp();
    if (LS('wake') === '1' && SR && !APP) { $('#s-wake').checked = true; wake = true; startListening(); }
    idle();
  } catch (e) { addMsg('fairy', e.message, '오류'); Eye.set('sleep'); status('연결 안 됨'); }
})();

// ── 안드로이드: 앱 받기 / 앱 안에서는 연결 바꾸기 ──
if (APP) { $('#s-inapp').hidden = false; $('#s-wake-row').hidden = true; $('#s-relink').addEventListener('click', () => APP.setup()); }
else if (/Android/i.test(navigator.userAgent)) $('#s-android').hidden = false;
