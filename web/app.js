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
async function api(path, body) {
  const r = await fetch(path, { method: body ? 'POST' : 'GET', headers: { 'Content-Type': 'application/json', 'X-Fairy-Key': KEY }, body: body ? JSON.stringify(body) : undefined });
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
  busy = true; stopListening(); speechSynthesis.cancel();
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
function idle() { if (!listening && !speechSynthesis.speaking) { Eye.set('idle'); status(wake ? '"페어리"라고 불러 주세요' : '대기 중'); } }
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
let rec = null, listening = false, wake = false, wakePaused = false, finalText = '';
window.fairyHeard = (t) => {
  listening = false; $('#mic').classList.remove('on');
  if (t && t.trim()) send(t.trim()); else idle();
};
function startListening(oneShot = true) {
  if (APP) {                                     // 앱: 한 번 듣기만 (항상 듣기는 앱에서 지원하지 않는다)
    if (!oneShot || listening) return;
    APP.stop(); listening = true; $('#mic').classList.add('on'); Eye.set('listening'); status('듣는 중');
    APP.listen(); return;
  }
  if (!SR) { addMsg('fairy', '이 브라우저는 음성 인식을 지원하지 않습니다. Chrome 또는 Edge를 사용해 주세요.', '안내'); return; }
  if (listening) return;
  rec = new SR(); rec.lang = 'ko-KR'; rec.interimResults = true; rec.continuous = !oneShot; finalText = '';
  rec.onresult = (e) => {
    let interim = '';
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const t = e.results[i][0].transcript;
      if (e.results[i].isFinal) {
        if (oneShot) finalText += t;
        else if (/(페어리|패어리|페어 리|fairy)/i.test(t)) { heard(t); }
      } else interim += t;
    }
    Eye.pulse(.5);
    if (oneShot) $('#text').value = finalText + interim;
    else if (/(페어리|패어리)/.test(interim)) { Eye.set('listening'); status('듣는 중'); }
  };
  rec.onerror = (e) => {
    if (e.error === 'not-allowed' || e.error === 'service-not-allowed') {
      wake = false; $('#s-wake').checked = false; LS('wake', '0');
      addMsg('fairy', '마이크 권한이 필요합니다. 주소창의 자물쇠 아이콘에서 마이크를 허용해 주세요. 휴대폰은 https 주소로 접속해야 합니다.', '안내');
    }
  };
  rec.onend = () => {
    listening = false; $('#mic').classList.remove('on');
    if (oneShot) { const t = finalText.trim() || $('#text').value.trim(); if (t) send(t); else idle(); }
    else if (wake && !wakePaused) setTimeout(() => startListening(false), 300);   // 항상 듣기: 끊기면 다시 시작
  };
  try { rec.start(); } catch { return; }
  listening = true;
  if (oneShot) { $('#mic').classList.add('on'); Eye.set('listening'); status('듣는 중'); }
}
function stopListening() { if (rec && listening) { rec.onend = () => { listening = false; $('#mic').classList.remove('on'); }; try { rec.stop(); } catch {} listening = false; } }
function heard(t) {
  const cmd = t.replace(/^.*?(페어리|패어리|페어 리|fairy)[\s,야아]*/i, '').trim();
  if (cmd.length < 2) { stopListening(); speechSynthesis.cancel(); setTimeout(() => startListening(true), 250); }   // 이름만 불렀으면 이어서 듣는다
  else send(cmd);
}
function pauseWake() { wakePaused = true; stopListening(); }
function resumeWake() { wakePaused = false; if (wake && !listening && !busy) setTimeout(() => { if (!listening && !busy) startListening(false); }, 400); }
function toggleMic() {
  if (APP) { if (!listening) startListening(true); return; }
  if (speechSynthesis.speaking) { speechSynthesis.cancel(); }
  if (listening && rec && !rec.continuous) { try { rec.stop(); } catch {} return; }
  stopListening(); setTimeout(() => startListening(true), 120);
}
$('#mic').addEventListener('click', toggleMic);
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
$('#s-tts').checked = LS('tts') !== '0'; $('#s-tts').addEventListener('change', (e) => { LS('tts', e.target.checked ? '1' : '0'); if (!e.target.checked) speechSynthesis.cancel(); });
$('#s-test').addEventListener('click', () => speak('음성 출력을 확인합니다. 지시를 기다리겠습니다, ' + (state?.title || '마스터') + '.').then(idle));
$('#s-wake').addEventListener('change', (e) => { wake = e.target.checked; LS('wake', wake ? '1' : '0'); if (wake) { startListening(false); if ('Notification' in window && Notification.permission === 'default') Notification.requestPermission(); } else stopListening(); idle(); });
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
function connect() {
  const es = new EventSource('/api/events?key=' + encodeURIComponent(KEY));
  es.onmessage = (e) => { const m = JSON.parse(e.data); if (m.type === 'nudge') nudge(m); else if (m.type === 'state') refresh();
    else if (m.type === 'office') { if (document.body.dataset.tab === 'office') loadOffice(); }
    else if (m.type === 'activity') { addLog(m); liveLine(m.text); if (document.body.dataset.tab === 'apps') loadApps(true); }
    else if (m.type === 'ev' && m.src === 'office' && ['report', 'state', 'done', 'ask'].includes(m.kind) && document.body.dataset.tab === 'office') loadOffice(); };
}

// ── 시작 ──
setInterval(() => { const d = new Date(); $('#clock').textContent = d.toLocaleDateString('ko-KR', { month: 'short', day: 'numeric', weekday: 'short' }) + '  ' + d.toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit', hour12: false }); }, 1000);
(async () => {
  layout();
  try {
    await refresh();
    const h = await api('/api/hello');
    if (h.say) { addMsg('fairy', h.say, '브리핑'); queued = h.say; speak(h.say).then(idle); }
    (h.pending || []).forEach((n) => addMsg('fairy', n.say, '놓친 알림', 'nudge'));
    connect();
    if (LS('wake') === '1' && SR) { $('#s-wake').checked = true; wake = true; startListening(false); }
    idle();
  } catch (e) { addMsg('fairy', e.message, '오류'); Eye.set('sleep'); status('연결 안 됨'); }
})();

// ── 안드로이드: 앱 받기 / 앱 안에서는 연결 바꾸기 ──
if (APP) { $('#s-inapp').hidden = false; $('#s-wake-row').hidden = true; $('#s-relink').addEventListener('click', () => APP.setup()); }
else if (/Android/i.test(navigator.userAgent)) $('#s-android').hidden = false;
