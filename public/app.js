'use strict';
const $ = s => document.querySelector(s);
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = n => n >= 1e6 ? (n / 1e6).toFixed(n >= 1e7 ? 0 : 1) + 'M' : n >= 1e3 ? Math.round(n / 1e3) + 'K' : String(Math.round(n || 0));
const hm = t => new Date(t).toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' });
const store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch {} } };
// 데스크톱·휴대폰 앱이 주소가 바뀐 사무실에 다시 접속할 때 로그인 정보를 주소 끝(#t=)에 붙여 넘겨준다
{ const o = /^#id=(.{6,60})$/.exec(location.hash); if (o) { try { store.set('oid', decodeURIComponent(o[1])); history.replaceState(null, '', location.pathname); } catch {} }
  const h = /^#t=([0-9a-f]{64})$/.exec(location.hash); if (h) { store.set('token', h[1]); try { history.replaceState(null, '', location.pathname); } catch {} } }
const shell = (k, v) => { try { if (window.officeShell && officeShell[k]) officeShell[k](v || ''); else if (window.AndroidOffice && AndroidOffice[k]) AndroidOffice[k](v || ''); } catch {} };
let token = store.get('token') || '', state = null, es = null, lastFeedId = null, settingsDrawn = false, showOld = false, knownDec = null;
const pctMode = () => state.usage && state.usage.unit === 'pct';
// 사용량은 언제나 %로 보여 준다 (Claude 계정 연동이 안 될 때는 예비 한도 대비 %)
const fmtU = n => (Math.round((pctMode() ? (n || 0) : (n || 0) / ((state.settings.dailyBudget || 1)) * 100) * 10) / 10) + '%';
// 알림음 (Web Audio · 파일 없음)
let onboardShown = false, full = null, cur = store.get('company') || '';
// 지금 보고 있는 회사의 직원·업무·보고만 골라 화면 상태로 쓴다
function scope() {
  if (!full.companies.some(c => c.id === cur)) cur = full.companies[0].id;
  const mine = x => x.companyId === cur;
  state = { ...full, theme: full.companies.find(c => c.id === cur).theme, agents: full.agents.filter(mine), tasks: full.tasks.filter(mine), feed: full.feed.filter(x => !x.companyId || mine(x)), decisions: full.decisions.filter(mine) };
}
function pickCompany(id) { cur = id; store.set('company', id); lastFeedId = null; scope(); render(); }
function renderCompanies() {
  const h = full.companies.map(c => `<button type="button" class="co${c.id === cur ? ' on' : ''}" data-id="${c.id}" title="${esc(c.project || '')}"><b>${esc(c.name)}</b>${c.project ? `<span class="pj">${esc(c.project)}</span>` : ''}<span class="sh">${Math.round(c.pct)}%</span>${c.working ? `<span class="wk">🏃${c.working}</span>` : ''}${c.asks ? `<span class="ask">🙋${c.asks}</span>` : ''}</button>`).join('')
    + `<button type="button" class="co add" data-add="1">＋ 회사 추가</button><button type="button" class="co add" data-manage="1">⚙ 회사·사용량 관리</button>`;
  const box = $('#companies'); if (box._h !== h) { box.innerHTML = h; box._h = h; }
}
$('#companies').onclick = e => { const b = e.target.closest('button'); if (!b) return; if (b.dataset.add) openOnboard({ newCompany: true }); else if (b.dataset.manage) openCompanies(); else pickCompany(b.dataset.id); };
function openCompanies() {
  const row = c => `<div class="corow" data-id="${c.id}"><input name="name" maxlength="20" value="${esc(c.name)}" aria-label="회사 이름"><input name="share" type="number" min="0" max="1000" value="${c.share}" aria-label="사용량 몫"><span class="pc"></span><select name="theme" aria-label="사무실 디자인">${Office.THEMES.map(t => `<option value="${t.id}" ${t.id === c.theme ? 'selected' : ''}>${t.name}</option>`).join('')}</select><button type="button" class="btn sm danger" data-del="${c.id}" ${full.companies.length < 2 ? 'disabled' : ''}>삭제</button></div>`;
  dlg.innerHTML = `<form method="dialog" id="cof"><h3>🏢 회사 · Claude 사용량 나누기</h3>
    <p class="mute">회사마다 전체 Claude 사용량 중 몇 %를 쓸지 적으세요. 합이 100이 아니어도 비율대로 나눕니다(예: 70 과 30). 회사 안에서는 다시 직원별 배분대로 나뉩니다.</p>
    <div class="corow head"><span>회사 이름</span><span>사용량 몫</span><span>실제 비율</span><span>사무실 디자인</span><span></span></div>
    ${full.companies.map(row).join('')}
    <div class="split" id="coSplit" style="margin-top:8px"></div>
    <div class="actions"><button type="button" class="btn" id="coAdd">＋ 회사 추가</button><button type="button" class="btn" data-close>취소</button><button class="btn primary" value="ok">저장</button></div></form>`;
  if (!dlg.open) dlg.showModal(); const f = $('#cof');
  const paint = () => { const rows = [...f.querySelectorAll('.corow[data-id]')], sum = rows.reduce((s, r) => s + Math.max(0, +r.querySelector('[name=share]').value || 0), 0) || 1;
    rows.forEach(r => r.querySelector('.pc').textContent = Math.round(Math.max(0, +r.querySelector('[name=share]').value || 0) / sum * 100) + '%');
    $('#coSplit').innerHTML = rows.map((r, i) => { const p = Math.max(0, +r.querySelector('[name=share]').value || 0) / sum * 100; return p ? `<span style="width:${p}%;background:${Office.CLOTH[i % 8]}">${esc(r.querySelector('[name=name]').value)} ${Math.round(p)}%</span>` : ''; }).join(''); };
  f.oninput = paint; paint();
  $('#coAdd').onclick = () => openOnboard({ newCompany: true });
  f.onclick = async e => { const id = e.target.dataset.del; if (!id) return; const c = full.companies.find(c => c.id === id);
    if (confirm(`${c.name} 회사를 삭제할까요? 이 회사의 직원 ${c.agents}명과 업무가 모두 지워집니다.`)) { await api('DELETE', '/api/companies/' + id); dlg.close(); } };
  f.onsubmit = async e => { if (e.submitter && e.submitter.value !== 'ok') return; e.preventDefault();
    await api('PATCH', '/api/companies', { companies: [...f.querySelectorAll('.corow[data-id]')].map(r => ({ id: r.dataset.id, name: r.querySelector('[name=name]').value, share: +r.querySelector('[name=share]').value, theme: r.querySelector('[name=theme]').value })) }); dlg.close(); toast('회사별 사용량을 저장했어요'); };
}
let actx = null;
function chime(kind) {
  if (store.get('sound') === '0') return;
  try {
    actx = actx || new (window.AudioContext || window.webkitAudioContext)(); if (actx.state === 'suspended') actx.resume();
    const notes = kind === 'done' ? [[659.25, 0], [1318.51, 0.12]] : [[440, 0], [554.37, 0.11], [659.25, 0.22]];
    for (const [hz, at] of notes) { const o = actx.createOscillator(), g = actx.createGain(), t = actx.currentTime + at; o.type = kind === 'done' ? 'sine' : 'square'; o.frequency.value = hz;
      g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(kind === 'done' ? 0.12 : 0.05, t + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.35); o.connect(g).connect(actx.destination); o.start(t); o.stop(t + 0.4); }
  } catch {}
}
const avatars = new Map();
const avatar = look => { const k = JSON.stringify(look || {}); if (!avatars.has(k)) avatars.set(k, Office.avatarURL(look || { hair: 0, cloth: 0, style: 0 })); return avatars.get(k); };

function toast(msg) { const t = $('#toast'); t.textContent = msg; t.classList.add('on'); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove('on'), 2600); }
async function api(method, url, body) {
  const r = await fetch(url, { method, headers: { 'Content-Type': 'application/json', 'x-token': token }, body: body ? JSON.stringify(body) : undefined });
  const j = await r.json().catch(() => ({}));
  if (r.status === 401 && url !== '/api/login') { showLogin(); throw new Error('로그인이 필요합니다'); }
  if (!r.ok) { toast(j.error || '요청 실패'); throw new Error(j.error || r.status); }
  return j;
}

// ── 로그인 ──
// 기기 연결: 비밀번호 대신, 본사 화면에서 "허용"을 한 번 누르면 이 기기가 등록된다
const rnd = n => [...crypto.getRandomValues(new Uint8Array(n))].map(b => b.toString(16).padStart(2, '0')).join('');
const devName = () => { const u = navigator.userAgent; return /Android/i.test(u) ? '안드로이드 휴대폰' : /iPhone|iPad/i.test(u) ? '아이폰' : /Windows/i.test(u) ? '윈도우 PC' : /Mac/i.test(u) ? '맥' : '다른 기기'; };
let pairTimer = null;
function showLogin() {
  if (es) es.close(); polling = false; $('#app').hidden = true; $('#login').hidden = false; $('#loginIcon').src = avatar({ hair: 3, cloth: 0, style: 1 });
  $('#pairBox').hidden = false; $('#pwBox').hidden = true; clearInterval(pairTimer);
  let id = store.get('devId'), secret = store.get('devSecret'); if (!id || !secret) { id = rnd(10); secret = rnd(24); store.set('devId', id); store.set('devSecret', secret); }
  const ask = async () => {
    if ($('#login').hidden) return clearInterval(pairTimer);
    try {
      const r = await fetch('/api/pair', { method: 'POST', body: JSON.stringify({ id, secret, name: devName(), ...(store.get('oid') ? { oid: store.get('oid') } : {}) }) }), j = await r.json();
      if (j.token) { clearInterval(pairTimer); token = j.token; store.set('token', token); return start(); }
      if (j.pending) { $('#pairMsg').textContent = store.get('oid') ? '사무실 아이디가 맞지 않아요. 다시 입력해 주세요.' : '사무실 아이디를 입력하면 바로 연결돼요.'; $('#pairTag').textContent = ''; $('#pairId').hidden = false; }
      else $('#pairMsg').textContent = j.error || '연결 요청에 실패했어요.';
    } catch { $('#pairMsg').textContent = '본사 PC에 연결할 수 없어요. 잠시 뒤 다시 시도합니다…'; }
  };
  ask(); pairTimer = setInterval(ask, 2500);
}
const pairGo = () => { const v = $('#pairOid').value.trim().toLowerCase(); if (!v) return; store.set('oid', v); $('#pairMsg').textContent = '연결하는 중…'; showLogin(); };
$('#pairGo').onclick = pairGo; $('#pairOid').onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); pairGo(); } };
$('#usePw').onclick = () => { clearInterval(pairTimer); $('#pairBox').hidden = true; $('#pwBox').hidden = false; $('#pw').focus(); };
$('#loginForm').onsubmit = async e => {
  e.preventDefault(); $('#loginErr').textContent = '';
  try { const j = await api('POST', '/api/login', { password: $('#pw').value }); token = j.token; store.set('token', token); start(); }
  catch (err) { $('#loginErr').textContent = err.message; }
};
let lastSeen = 0, watch = null, polling = false, gotSse = false, lostTold = 0;
const apply = d => { lastSeen = Date.now(); $('#conn').classList.add('on'); full = d; scope(); render(); };
function connect() {
  if (es) es.close();
  lastSeen = Date.now(); gotSse = false;
  es = new EventSource('/api/events?t=' + encodeURIComponent(token));
  es.onmessage = ev => { gotSse = true; apply(JSON.parse(ev.data)); };
  es.addEventListener('ping', () => { lastSeen = Date.now(); });
  es.onerror = () => { $('#conn').classList.remove('on'); fetch('/api/state', { headers: { 'x-token': token } }).then(r => { if (r.status === 401) showLogin(); }).catch(() => {}); };
  // 인터넷 터널처럼 실시간 연결이 막히는 통로에서는 몇 초 기다려 보고 대기형 조회로 바꾼다
  setTimeout(() => { if (!gotSse && !polling && !$('#app').hidden) pollLoop(); }, 5000);
}
async function pollLoop() {
  polling = true; if (es) es.close(); let rev = 0, fails = 0;
  while (polling && !$('#app').hidden) {
    try {
      const r = await fetch('/api/poll?rev=' + rev, { headers: { 'x-token': token }, signal: AbortSignal.timeout(40000) });
      if (r.status === 401) { polling = false; return showLogin(); }
      const j = await r.json(); fails = 0; if (j.rev !== rev) { rev = j.rev; apply(j.state); } else lastSeen = Date.now();
    } catch { $('#conn').classList.remove('on'); if (++fails >= 3 && Date.now() - lostTold > 30000) { lostTold = Date.now(); shell('lost'); } await new Promise(r => setTimeout(r, 3000)); }
  }
  polling = false;
}
function start() {
  $('#login').hidden = true; $('#app').hidden = false; shell('token', token);
  polling = false; connect();
  // 휴대폰이 화면을 껐다 켜거나 와이파이가 바뀌면 실시간 연결이 조용히 끊길 수 있어, 끊긴 걸 알아채고 다시 잇는다
  if (!watch) {
    watch = setInterval(() => { if ($('#app').hidden || polling) return; const gap = Date.now() - lastSeen; if (gap > 60000) connect(); if (gap > 45000 && Date.now() - lostTold > 30000) { lostTold = Date.now(); shell('lost'); } }, 10000);
    const wake = () => { if (!$('#app').hidden && !polling && !document.hidden && (es.readyState !== 1 || Date.now() - lastSeen > 30000)) connect(); };
    document.addEventListener('visibilitychange', wake); addEventListener('online', wake); addEventListener('focus', wake);
  }
}

// ── 렌더 ──
const ST = { running: '진행 중', todo: '대기', review: '검토 중', waiting: '답변 대기', collab: '협업 중', paused: '일시중단', done: '완료', failed: '실패' };
const agentName = id => id === 'auto' ? '자동 배정' : (state.agents.find(a => a.id === id) || {}).name || '?';
function render() {
  Office.setState(state); renderCompanies(); if ($('#ver')) $('#ver').textContent = state.version ? 'v' + state.version : '';
  const bar = $('#hdUsageBar'); let pct;
  if (pctMode()) { const r = state.usage.real; pct = r.fiveHour.pct; $('#hdUsageTxt').textContent = `Claude 5시간 ${Math.round(pct)}% · 주간 ${Math.round(r.week.pct)}% (상한 ${state.settings.realCap}%)`; pct = pct / state.settings.realCap * 100; }
  else { const used = full.agents.reduce((s, a) => s + (a.used || 0), 0), total = state.settings.dailyBudget; pct = used / total * 100; $('#hdUsageTxt').textContent = `${full.companies.length > 1 ? '전체 ' : ''}오늘 사용량 약 ${Math.round(pct)}%`; }
  pct = Math.min(100, pct);
  $('#hdDay').textContent = state.day;
  bar.style.width = pct + '%'; bar.className = pct >= 100 ? 'full' : pct >= 80 ? 'warn' : '';
  $('#hdReset').textContent = state.limitUntil ? `⏳ 한도 대기 ~${hm(state.limitUntil)}` : `🔄 ${hm(state.nextReset)} 초기화`;

  // 담당 선택
  const sel = $('#qAgent'), opts = `<option value="auto">${state.agents.some(a => a.manager && !a.off) ? '📋 관리자가 배치' : '🎲 자동 배정'}</option>` + state.agents.filter(a => !a.off).map(a => `<option value="${a.id}">${esc(a.name)} (${esc(a.role)})</option>`).join('');
  if (sel._h !== opts) { const v = sel.value; sel.innerHTML = opts; sel._h = opts; if (v) sel.value = v; }

  if (state.onboarded === false && !onboardShown && !dlg.open) { onboardShown = true; openOnboard(); }
  renderDevReq(); renderDecisions(); renderTasks(); renderBoard(); renderAgents(); renderFeed();
  if (!settingsDrawn || !$('#settings').contains(document.activeElement)) renderSettings();
}

const whoOf = t => state.agents.find(a => a.id === (['running', 'review', 'waiting', 'paused', 'done'].includes(t.status) && t.runBy ? t.runBy : t.agentId)) || state.agents.find(a => a.id === t.runBy);
function taskCard(t) {
  const a = whoOf(t), who = a ? a.name : agentName(t.agentId);
  const btn = ['running', 'todo', 'review'].includes(t.status) ? `<button class="btn sm" data-act="pause" title="일시정지">⏸</button>`
    : ['done', 'collab', 'waiting'].includes(t.status) ? '' : `<button class="btn sm" data-act="${t.status === 'failed' ? 'restart' : 'resume'}" title="다시 진행">▶</button>`;
  const sub = t.status === 'running' ? (t.activity || '') : (t.note || '');
  const rv = t.reviewing ? ` · 🔍 ${esc(agentName(t.reviewing))} 검토 중` : '';
  return `<div class="task ${t.status}${t.parentId ? ' child' : ''}" data-id="${t.id}">
    <div class="top">${a ? `<img src="${avatar(a.look)}" width="28" height="28" alt="">` : ''}<div class="title">${t.parentId ? '↳ ' : t.meeting ? '🗣️ ' : ''}${esc(t.title)}</div>${btn}</div>
    <div class="meta"><span class="badge ${t.status}">${ST[t.status]}</span><span>${esc(who)}${rv}</span>${t.date > state.day ? `<span>📅 ${t.date}</span>` : ''}${t.reportCount ? `<span>보고 ${t.reportCount}건</span>` : ''}</div>
    ${sub ? `<div class="mute">${esc(sub)}</div>` : ''}
    ${t.lastReport && t.status !== 'todo' ? `<div class="last">${esc(t.lastReport.text)}</div>` : ''}
  </div>`;
}
const isOld = t => t.status === 'done' && budgetDayOf(t.doneAt) < state.day;
function renderTasks() {
  const order = { waiting: 0, running: 1, review: 2, collab: 3, paused: 4, failed: 5, todo: 6, done: 7 };
  const kidsOf = id => state.tasks.filter(k => k.parentId === id).sort((a, b) => a.createdAt - b.createdAt);
  const tops = state.tasks.filter(t => !t.parentId || !state.tasks.some(p => p.id === t.parentId));
  const withKids = l => l.map(t => taskCard(t) + kidsOf(t.id).map(taskCard).join('')).join('');
  const today = tops.filter(t => t.date <= state.day && !isOld(t)), future = tops.filter(t => t.date > state.day), old = tops.filter(isOld);
  today.sort((a, b) => order[a.status] - order[b.status] || a.createdAt - b.createdAt);
  let h = today.length ? withKids(today) : `<div class="empty panel">오늘 할 일이 없어요.<br>위에서 업무를 지시해 보세요 ✏️</div>`;
  if (future.length) h += `<div class="grp">📅 예정된 업무</div>` + withKids(future);
  if (old.length) h += `<button class="btn sm" id="oldToggle">지난 완료 업무 ${old.length}건 ${showOld ? '숨기기' : '보기'}</button>` + (showOld ? withKids(old.slice(-30).reverse()) : '');
  const box = $('#tasks'); if (box._h !== h) { box.innerHTML = h; box._h = h; }
}
// ── 칸반 보드 ──
const COLS = [['todo', '📥 대기', ['todo']], ['running', '🏃 진행 중', ['running', 'collab']], ['check', '🔍 검토·확인', ['review', 'waiting']], ['paused', '⏸ 중단', ['paused', 'failed']], ['done', '✅ 오늘 완료', ['done']]];
function renderBoard() {
  const list = state.tasks.filter(t => !isOld(t));
  const h = COLS.map(([key, label, sts]) => {
    const items = list.filter(t => sts.includes(t.status)).sort((a, b) => (b.updatedAt || 0) - (a.updatedAt || 0));
    return `<div class="col" data-col="${key}"><h4>${label}<i>${items.length}</i></h4>` + items.map(t => { const a = whoOf(t);
      return `<div class="kc ${t.status}${t.parentId ? ' child' : ''}" draggable="true" data-id="${t.id}"><b>${t.parentId ? '↳ ' : t.meeting ? '🗣️ ' : ''}${esc(t.title)}</b>
        <div class="who">${a ? `<img src="${avatar(a.look)}" width="16" height="16" alt="">${esc(a.name)}` : '자동 배정'}${sts.length > 1 || t.status === 'failed' ? ` · ${ST[t.status]}` : ''}${t.date > state.day ? ' · 📅' + t.date.slice(5) : ''}</div>
        ${t.status === 'running' && t.activity ? `<div class="mute">${esc(t.activity)}</div>` : ''}</div>`; }).join('') + `</div>`;
  }).join('');
  const box = $('#board'); if (box._h !== h) { box.innerHTML = h; box._h = h; }
}
$('#board').onclick = e => { const c = e.target.closest('.kc'); if (c) openTask(c.dataset.id); };
$('#board').addEventListener('dragstart', e => { const c = e.target.closest('.kc'); if (c) e.dataTransfer.setData('text/plain', c.dataset.id); });
$('#board').addEventListener('dragover', e => { const c = e.target.closest('.col'); if (c && ['todo', 'paused'].includes(c.dataset.col)) { e.preventDefault(); c.classList.add('over'); } });
$('#board').addEventListener('dragleave', e => { const c = e.target.closest('.col'); if (c) c.classList.remove('over'); });
$('#board').addEventListener('drop', async e => {
  const c = e.target.closest('.col'); if (!c) return; e.preventDefault(); c.classList.remove('over');
  const t = state.tasks.find(t => t.id === e.dataTransfer.getData('text/plain')); if (!t) return;
  if (c.dataset.col === 'paused' && ['todo', 'running', 'review'].includes(t.status)) await api('PATCH', '/api/tasks/' + t.id, { action: 'pause' });
  else if (c.dataset.col === 'todo' && ['paused', 'failed'].includes(t.status)) await api('PATCH', '/api/tasks/' + t.id, { action: 'resume' });
  else toast('대기 ↔ 중단 사이로만 옮길 수 있어요. 나머지는 직원들이 옮겨요 🙂');
});
$('#leftTabs').onclick = e => { const b = e.target.closest('button'); if (b) { document.body.dataset.left = b.dataset.left; store.set('left', b.dataset.left); } };
if (store.get('left')) document.body.dataset.left = store.get('left');

// ── 결정함: 직원이 물어본 것 / 실패 / 병합 충돌 ──
function renderDevReq() {
  const box = $('#devreq'), list = (full.devices || []).filter(d => !d.approved), n = full.internet || {}, sid = (full.settings || {}).officeId || '';
  // 본사 화면(이 PC)에서 아직 아이디를 안 정했으면 맨 위에 바로 정할 수 있게 보여 준다
  // 아이디는 처음 화면에서 이미 정했으므로 여기서는 문제가 있을 때만 알린다
  const host = ['localhost', '127.0.0.1'].includes(location.hostname), bad = host && sid && n.error ? n.error : '';
  // Claude 연결: 설치 → 로그인 두 단계를 버튼으로. 다 되면 사라진다
  const cl = full.claude || { installed: true, loggedIn: true }, clBox = cl.installed && cl.loggedIn ? '' : `<div class="dec claude"><b>🤖 Claude 연결하기</b><div class="q">직원들이 실제로 일하려면 이 PC에 Claude Code 를 설치하고 Claude 계정으로 로그인해야 해요. 버튼 두 번이면 끝나요.</div>
    <div class="steps"><div class="${cl.installed ? 'done' : 'now'}"><i>${cl.installed ? '✓' : '1'}</i><span>Claude Code 설치</span>${cl.installed ? '<em>완료</em>' : !host ? '<em>본사 PC에서</em>' : cl.busy === 'install' ? '<em>설치하는 중… (1~3분)</em>' : '<button class="btn primary" data-cl="install">설치하기</button>'}</div>
    <div class="${cl.installed ? 'now' : ''}"><i>2</i><span>Claude 계정 로그인</span>${!cl.installed ? '<em>설치 후</em>' : !host ? '<em>본사 PC에서</em>' : cl.busy === 'login' ? '<em>열린 창과 브라우저에서 로그인하세요…</em><button class="btn" data-cl="login">창 다시 열기</button>' : '<button class="btn primary" data-cl="login">로그인하기</button>'}</div></div>
    ${cl.error ? `<div class="okline bad">⚠️ ${esc(cl.error)}</div>` : ''}${cl.installed && host ? '<div class="row"><button class="btn mini2" data-cl="check">이미 로그인했어요 · 다시 확인</button></div>' : ''}</div>`;
  const key = list.map(d => d.id).join() + '|' + bad + '|' + clBox;
  if (box._k === key) return; if (box._k !== undefined && list.some(d => !box._k.includes(d.id))) chime('ask'); box._k = key;
  const idBox = bad ? `<div class="dec"><b>⚠️ 다른 기기 연결에 문제가 있어요</b><div class="q">${esc(bad)}</div></div>` : '';
  box.innerHTML = clBox + idBox + list.map(d => `<div class="dec"><b>📱 새 기기가 연결을 요청했어요</b><div class="q">${esc(d.name)} · ${esc(d.id.slice(0, 4))}\n내 기기가 맞을 때만 허용하세요. 그 기기 화면에도 같은 번호가 보입니다.</div><div class="row"><button class="btn primary" data-dev="${d.id}" data-act="approve">허용</button><button class="btn" data-dev="${d.id}" data-act="reject">거절</button></div></div>`).join('');
}
$('#devreq').addEventListener('click', async e => {
  const b = e.target.closest('[data-dev]'); if (b) return api('POST', '/api/devices/' + b.dataset.dev, { action: b.dataset.act });
  const c = e.target.closest('[data-cl]'); if (c) { c.disabled = true; const r = await api('POST', '/api/claude', { action: c.dataset.cl }); if (c.dataset.cl === 'check') toast(r.loggedIn ? '✅ Claude 연결 완료' : r.installed ? '아직 로그인되지 않았어요' : 'Claude Code 가 아직 설치되지 않았어요'); else if (r && r.error) toast(r.error); c.disabled = false; return; }
  if (e.target.dataset.idhide) { store.set('idHide', '1'); toast('설정 탭의 "아이디로 기기 연동"에서 언제든 정할 수 있어요'); renderDevReq(); }
  if (e.target.dataset.idok) { store.set('idOk', e.target.dataset.idok); renderDevReq(); }
});
$('#devreq').addEventListener('submit', async e => {
  e.preventDefault(); const v = e.target.oid.value.trim().toLowerCase();
  if (!/^[a-z0-9가-힣_-]{6,30}$/.test(v)) return toast('아이디는 6~30자의 영문 소문자·숫자·한글·-·_ 로 정해 주세요');
  await api('PATCH', '/api/settings', { officeId: v }); settingsDrawn = false;
});
function renderDecisions() {
  const box = $('#decisions'), list = state.decisions || [], key = list.map(d => d.id).join();
  if (knownDec !== null && list.some(d => !knownDec.includes(d.id))) chime('ask');
  knownDec = list.map(d => d.id);
  if (box._k === key) return; box._k = key;
  const IC = { answer: '💬 관리자 답변', question: '🙋 직원 질문', failed: '❌ 업무 실패', conflict: '⚠️ 병합 충돌' };
  box.innerHTML = list.map(d => `<form class="dec" data-id="${d.id}"><b>${IC[d.kind] || '🙋'} — ${esc(d.taskTitle)}</b><div class="q">${esc(d.text)}</div>
    <div class="row">${d.options ? d.options.map((o, i) => `<button class="btn ${i ? '' : 'primary'}" value="${i + 1}">${esc(o)}</button>`).join('') : `<input name="text" placeholder="답변을 입력하세요" maxlength="4000" autocomplete="off"><button class="btn primary">답변 ▶</button>`}
    <button type="button" class="btn sm" data-open="${d.taskId}">업무 보기</button></div></form>`).join('');
}
$('#decisions').addEventListener('submit', async e => {
  e.preventDefault(); const f = e.target, body = f.text ? { text: f.text.value } : { choice: +(e.submitter && e.submitter.value) || 1 };
  const r = await api('POST', '/api/decisions/' + f.dataset.id, body); toast(r.message || '확인했어요');
});
$('#decisions').onclick = e => { if (e.target.dataset.open) openTask(e.target.dataset.open); };

// 서버와 같은 기준(초기화 시각)으로 날짜 계산
function budgetDayOf(ts) {
  if (!ts) return '0'; const [hh, mi] = state.settings.resetTime.split(':').map(Number);
  const d = new Date(ts - (hh * 60 + mi) * 60000), p = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}
$('#tasks').onclick = async e => {
  if (e.target.id === 'oldToggle') { showOld = !showOld; return renderTasks(); }
  const card = e.target.closest('.task'); if (!card) return;
  const act = e.target.dataset.act;
  if (act) { await api('PATCH', '/api/tasks/' + card.dataset.id, { action: act }); return; }
  openTask(card.dataset.id);
};

function renderAgents() {
  const sum = state.agents.reduce((s, a) => s + (a.off ? 0 : a.share), 0) || 1;
  const SL = { working: '🟢 업무 중', review: '🔍 동료 작업 검토 중', meeting: '🗣️ 회의 중', idle: '☕ 대기 중', sleep: '💤 충전 중 (사용량 소진/한도)', off: '🏖️ 휴가' };
  const co = full.companies.find(c => c.id === cur), cp = co.budget ? Math.min(100, co.used / co.budget * 100) : 0;
  let h = `<div class="panel"><div class="row"><b style="flex:1">🏢 ${esc(co.name)}${co.project ? ' · ' + esc(co.project) : ''}</b><button class="btn sm" id="coEdit">사용량 몫 ${Math.round(co.pct)}% 변경</button></div>
    <div class="bar" style="margin:4px 0"><u class="${cp >= 100 ? 'full' : cp >= 80 ? 'warn' : ''}" style="width:${cp}%"></u></div><div class="mute">이 회사 사용: ${fmtU(co.used)} / ${fmtU(co.budget)} (${Math.round(cp)}%)</div>
    <div class="mute" style="margin-top:6px">${pctMode() ? '회사 안 직원별 배분 (Claude 5시간 사용량)' : '회사 안 직원별 배분'}</div><div class="split">` +
    state.agents.filter(a => !a.off && a.share > 0).map(a => `<span style="width:${a.share / sum * 100}%;background:${Office.CLOTH[Math.abs(a.look.cloth) % 8]}">${esc(a.name)} ${Math.round(a.share / sum * 100)}%</span>`).join('') + `</div></div>`;
  h += state.agents.map(a => {
    const pct = a.budget ? Math.min(100, a.used / a.budget * 100) : 0;
    return `<div class="agent" data-id="${a.id}"><img src="${avatar(a.look)}" width="56" height="56" alt="">
      <div><div class="row"><span class="name">${a.manager ? '👔 ' : ''}${esc(a.name)}</span><span class="mute" style="flex:1">${esc(a.role)}</span><button class="btn sm" data-act="edit">편집</button></div>
      <div class="act">${SL[a.status]}${a.taskTitle ? ` — ${esc(a.taskTitle)}` : ''}${a.activity ? `<br><span class="mute">${esc(a.activity)}</span>` : ''}${a.skillState === 'loading' ? '<br><span class="mute">⏳ GitHub에서 관련 기능을 가져오는 중…</span>' : a.skills && a.skills.length ? `<br><span class="mute">📚 기능 ${a.skills.length}개: ${esc(a.skills.map(x => x.name).join(', '))}</span>` : ''}${a.helpers && a.helpers.length ? `<br><span class="mute">🤖 도우미 ${a.helpers.length}: ${esc(a.helpers.join(', '))}</span>` : ''}</div>
      <div class="bar"><u class="${pct >= 100 ? 'full' : pct >= 80 ? 'warn' : ''}" style="width:${pct}%"></u></div>
      <div class="mute">배분 ${Math.round(a.off ? 0 : a.share / sum * 100)}% · ${fmtU(a.used)} / ${fmtU(a.budget)} 사용 (${Math.round(pct)}%)</div></div></div>`;
  }).join('');
  h += `<button class="btn" id="addAgent">＋ 직원 채용</button>`;
  const box = $('#agents'); if (box._h !== h) { box.innerHTML = h; box._h = h; }
}
$('#agents').onclick = e => {
  if (e.target.id === 'addAgent') return editAgent(null);
  if (e.target.id === 'coEdit') return openCompanies();
  const c = e.target.closest('.agent'); if (c) editAgent(state.agents.find(a => a.id === c.dataset.id));
};

function renderFeed() {
  const items = state.feed.slice().reverse();
  const h = items.length ? items.map(f => {
    if (f.kind === 'system' || !f.agentId) return `<div class="fitem system"><div><span class="mute">${hm(f.t)}</span> ${esc(f.text)}</div></div>`;
    const a = state.agents.find(a => a.id === f.agentId);
    return `<div class="fitem ${f.kind}" data-task="${f.taskId || ''}"><img src="${avatar(a && a.look)}" width="32" height="32" alt="">
      <div><span class="who">${esc(f.agentName || '')}</span> <span class="mute">${hm(f.t)} · ${esc(f.taskTitle || '')}</span><div class="txt">${esc(f.text)}</div></div></div>`;
  }).join('') : `<div class="empty">아직 보고가 없어요.</div>`;
  const box = $('#feed'); if (box._h !== h) { box.innerHTML = h; box._h = h; }
  // 새 보고는 사무실 말풍선으로
  const newest = state.feed[state.feed.length - 1];
  if (lastFeedId !== null) { const i = state.feed.findIndex(f => f.id === lastFeedId); for (const f of state.feed.slice(i + 1)) { if (f.agentId && !['start', 'pause', 'question'].includes(f.kind)) Office.say(f.agentId, f.text, f.kind); if (f.kind === 'done') chime('done'); } }
  lastFeedId = newest ? newest.id : '';
}
$('#feed').onclick = e => { const it = e.target.closest('.fitem'); if (it && it.dataset.task) openTask(it.dataset.task); };

function renderSettings() {
  settingsDrawn = true; const s = state.settings, u = state.usage || {}, tg = state.telegram || {}, real = u.real;
  const realLine = s.usageMode !== 'real' ? '' : real && real.ok ? `<div class="okline">✅ 연동됨 — 5시간 ${Math.round(real.fiveHour.pct)}% · 주간 ${Math.round(real.week.pct)}%${real.fiveHour.resetsAt ? ` · ${hm(real.fiveHour.resetsAt)} 초기화` : ''}</div>` : `<div class="okline bad">⚠️ ${esc(real ? real.error : '조회 중…')} — 지금은 추정 방식으로 동작해요.</div>`;
  const n0 = full.internet || {};
  const tgLine = !s.telegramSet ? '' : tg.error ? `<div class="okline bad">⚠️ ${esc(tg.error)}</div>` : s.telegramChatId ? `<div class="okline">✅ 연결됨${tg.botName ? ' — @' + esc(tg.botName) : ''}</div>` : `<div class="okline bad">봇${tg.botName ? ' @' + esc(tg.botName) : ''}에게 텔레그램에서 <b>/start 사무실비밀번호</b> 를 보내 등록하세요.</div>`;
  $('#settings').innerHTML = `
    <div class="sgrp">📊 Claude 사용량 (계정 연동)</div>
    <input type="hidden" name="usageMode" value="real">
    ${real && real.ok ? `<div class="okline">✅ Claude 계정과 연동됨 — 5시간 ${Math.round(real.fiveHour.pct)}% · 주간 ${Math.round(real.week.pct)}% 사용${real.fiveHour.resetsAt ? ` · ${hm(real.fiveHour.resetsAt)} 초기화` : ''}</div>` : `<div class="okline bad">⚠️ Claude 계정 사용량을 아직 읽지 못했어요: ${esc(real ? real.error : '조회 중…')}<br>읽을 수 있게 되면 자동으로 연동됩니다. 그동안은 어림값으로 표시해요.</div>`}
    <label>5시간 사용량을 몇 %까지 쓸까요 (넘으면 쉬었다가 초기화되면 이어서)</label><input name="realCap" type="number" min="5" max="100" value="${s.realCap}">
    <label>주간 사용량을 몇 %까지 쓸까요</label><input name="weekCap" type="number" min="5" max="100" value="${s.weekCap}">
    <input type="hidden" name="dailyBudget" value="${s.dailyBudget}">
    <label>하루가 바뀌는 시각 (할 일 넘기기 · 일일 요약)</label><input name="resetTime" type="time" value="${esc(s.resetTime.padStart(5, '0'))}">
    <div class="sgrp">🧑‍💻 일하는 방식</div>
    <input type="hidden" name="engine">
    <label>Claude 계정</label>${(c => `<div class="okline${c.installed && c.loggedIn ? '' : ' bad'}">${c.installed && c.loggedIn ? '✅ 연결됨 — 직원들이 이 PC의 Claude 로 일해요' : !c.installed ? '⚠️ Claude Code 가 설치되지 않았어요 — 사무실 화면 위의 "Claude 연결하기"에서 설치하세요' : '⚠️ 로그인이 필요해요'} ${c.installed && ['localhost', '127.0.0.1'].includes(location.hostname) ? `<button type="button" class="mini" id="clRelogin">${c.loggedIn ? '다른 계정으로 로그인' : '로그인하기'}</button>` : ''}</div>`)(full.claude || { installed: true, loggedIn: true })}
    <label>작업 권한</label><select name="permissionMode"><option value="bypassPermissions">허용을 묻지 않고 바로 작업 (모든 권한)</option><option value="acceptEdits">파일 수정만 자동 허용</option><option value="default">기본 (허용 목록만)</option><option value="plan">계획만 세우기</option></select>
    <label class="chk" style="margin-top:8px"><input type="checkbox" name="autoReview" ${s.autoReview ? 'checked' : ''}>완료 전에 다른 직원이 검토 (직원 2명 이상일 때)</label>
    <label>작업 폴더가 git 저장소일 때</label><select name="gitMode"><option value="merge">별도 공간에서 작업 후 자동 병합 (권장)</option><option value="branch">별도 브랜치에만 남기기 (내가 직접 병합)</option><option value="off">폴더에서 바로 작업</option></select>
    <div class="sgrp">📱 텔레그램으로 지시·보고</div>
    <div class="mute">텔레그램에서 @BotFather → /newbot 으로 봇을 만들고 받은 토큰을 붙여넣으세요.</div>
    <label>봇 토큰 ${s.telegramSet ? '(저장됨 · 바꾸려면 새로 입력)' : ''}</label><input name="telegramToken" type="password" autocomplete="off" placeholder="${s.telegramSet ? '••••••••' : '123456:ABC...'}">
    ${tgLine}
    <label class="chk" style="margin-top:8px"><input type="checkbox" name="telegramVerbose" ${s.telegramVerbose ? 'checked' : ''}>중간보고도 전부 텔레그램으로 받기 (기본: 완료·질문·중단만)</label>
    <div class="sgrp">🔗 사무실 아이디</div>
    ${s.officeId ? `<div class="okline${n0.status === 'error' || n0.error ? ' bad' : ''}"><b>${esc(s.officeId)}</b> — ${n0.status === 'on' && !n0.error ? '✅ 다른 기기에서 이 아이디로 들어올 수 있어요' : n0.error ? '⚠️ ' + esc(n0.error) : '⏳ 연결하는 중…'}</div>` : `<input name="officeId" placeholder="아이디를 정하면 다른 PC·휴대폰에서 들어올 수 있어요 (6자 이상)" autocomplete="off" spellcheck="false">${n0.idError ? `<div class="okline bad">⚠️ ${esc(n0.idError)}</div>` : ''}`}
    ${(full.devices || []).filter(d => d.approved).length ? `<div class="devlist">${full.devices.filter(d => d.approved).map(d => `<div>📱 ${esc(d.name)} · ${esc(d.id.slice(0, 4))} <span class="mute">${d.seen ? '최근 접속 ' + new Date(d.seen).toLocaleDateString('ko-KR') : ''}</span><button type="button" class="mini" data-undev="${d.id}">연결 끊기</button></div>`).join('')}</div>` : ''}
    <div class="sgrp">⬆️ 자동 업데이트 <span class="mute">현재 버전 ${esc(state.version || '')}</span></div>
    ${(u2 => u2.status === 'error' ? `<div class="okline bad">⚠️ ${esc(u2.error)}</div>` : u2.pending || u2.status === 'downloaded' ? `<div class="okline">⬆️ 새 버전 ${esc(u2.latest)} 받음 — 업무가 끝나면 자동으로 다시 시작해 적용해요.</div>` : u2.status === 'latest' ? `<div class="okline">✅ 최신 버전이에요 (${hm(u2.at)} 확인)</div>` : '<div class="mute">새 버전이 나오면 인터넷으로 자동으로 받아 적용합니다. 파일을 다시 내려받을 필요가 없어요.</div>')(state.update || {})}
    <label class="chk" style="margin-top:8px"><input type="checkbox" name="autoUpdate" ${s.autoUpdate ? 'checked' : ''}>자동 업데이트 (일하는 중에는 끝날 때까지 기다림)</label>
    <div class="sgrp">🔔 알림</div>
    <label class="chk"><input type="checkbox" name="sound" ${store.get('sound') === '0' ? '' : 'checked'}>완료·질문 알림음 (이 기기)</label>
    <label>알림 주소 (선택 · ntfy 등, 완료/중단 시 POST)</label><input name="notifyUrl" placeholder="https://ntfy.sh/내-비밀-토픽" value="${esc(s.notifyUrl)}">
    <div class="actions row" style="margin-top:12px;flex-wrap:wrap"><button class="btn primary">저장</button><button type="button" class="btn" id="resetUsage">지금 사용량 초기화</button>${s.telegramSet ? '<button type="button" class="btn" id="tgClear">텔레그램 연결 해제</button>' : ''}<button type="button" class="btn" id="updNow">⬆️ 지금 업데이트 확인</button><button type="button" class="btn" id="reTeam">🏢 업무 다시 선택 (팀 새로 꾸리기)</button><button type="button" class="btn" id="logout">로그아웃</button></div>`;
  const f = $('#settings'); f.engine.value = s.engine; f.permissionMode.value = s.permissionMode; f.usageMode.value = s.usageMode; f.gitMode.value = s.gitMode;
  const sync = () => f.querySelectorAll('[data-if]').forEach(n => n.hidden = n.dataset.if !== f.usageMode.value); sync(); f.usageMode.onchange = sync;
}
$('#settings').onsubmit = async e => {
  e.preventDefault(); const f = e.target; store.set('sound', f.sound.checked ? '1' : '0');
  await api('PATCH', '/api/settings', { dailyBudget: +f.dailyBudget.value, resetTime: f.resetTime.value, engine: f.engine.value, permissionMode: f.permissionMode.value, notifyUrl: f.notifyUrl.value,
    usageMode: f.usageMode.value, realCap: +f.realCap.value, weekCap: +f.weekCap.value, autoReview: f.autoReview.checked, gitMode: f.gitMode.value, telegramVerbose: f.telegramVerbose.checked, telegramToken: f.telegramToken.value, updateRepo: f.updateRepo.value, autoUpdate: f.autoUpdate.checked, officeId: f.officeId.value });
  document.activeElement.blur(); settingsDrawn = false; toast('설정을 저장했어요'); if (f.sound.checked) chime('done');
};
$('#settings').onclick = async e => {
  if (e.target.id === 'resetUsage' && confirm('사용량을 0으로 되돌리고 중단된 업무를 다시 진행할까요?')) { await api('POST', '/api/reset-usage'); toast('초기화했어요'); }
  if (e.target.id === 'tgClear' && confirm('텔레그램 연결을 해제할까요?')) { await api('PATCH', '/api/settings', { telegramClear: true }); settingsDrawn = false; toast('해제했어요'); }
  if (e.target.id === 'reTeam') openOnboard();
  if (e.target.id === 'clRelogin') { await api('POST', '/api/claude', { action: 'login' }); toast('로그인 창을 열었어요'); return; }
  if (e.target.id === 'updNow') { toast('확인 중…'); const r = await api('POST', '/api/update'); settingsDrawn = false; toast(r.status === 'latest' ? '이미 최신 버전이에요 (' + r.version + ')' : r.status === 'downloaded' ? '새 버전 ' + r.latest + ' 을 받았어요. 곧 다시 시작합니다.' : r.status === 'off' ? '먼저 업데이트 저장소를 입력하고 저장하세요.' : '확인 실패: ' + (r.error || '')); }
  if (e.target.dataset && e.target.dataset.undev) { if (confirm('이 기기의 연결을 끊을까요?')) { await api('DELETE', '/api/devices/' + e.target.dataset.undev); settingsDrawn = false; } return; }
  if (e.target.dataset && e.target.dataset.copy) { try { navigator.clipboard.writeText(e.target.dataset.copy); toast('복사했어요'); } catch { toast(e.target.dataset.copy); } return; }
  if (e.target.id === 'logout') { token = ''; store.set('token', ''); showLogin(); }
};

// ── 업무 지시 ──
$('#quick').onsubmit = async e => {
  e.preventDefault(); const title = $('#qTitle').value.trim(); if (!title) return $('#qTitle').focus();
  await api('POST', '/api/tasks', { title, agentId: $('#qAgent').value, meeting: $('#qMeet').checked, companyId: cur }); $('#qTitle').value = ''; $('#qMeet').checked = false; toast('업무를 지시했어요 ✅');
};
$('#qMore').onclick = () => openNewTask();
$('#tabs').onclick = e => { const b = e.target.closest('button'); if (b) { document.body.dataset.tab = b.dataset.tab; store.set('tab', b.dataset.tab); } };
if (store.get('tab')) document.body.dataset.tab = store.get('tab');
if (['feed', 'board'].includes(document.body.dataset.tab) && innerWidth > 860) document.body.dataset.tab = 'tasks';

const dlg = $('#dlg');
dlg.addEventListener('click', e => { if (e.target === dlg || e.target.dataset.close != null) dlg.close(); });
function openNewTask() {
  dlg.innerHTML = `<form method="dialog" id="ntf"><h3>✏️ 업무 지시</h3>
    <label>제목</label><input name="title" maxlength="200" value="${esc($('#qTitle').value)}" required>
    <label>상세 내용 (선택)</label><textarea name="desc" placeholder="원하는 결과, 참고할 파일, 주의사항 등을 적어 주세요"></textarea>
    <label>담당</label><select name="agentId">${$('#qAgent').innerHTML}</select>
    <label class="chk" style="margin-top:8px"><input type="checkbox" name="meeting" ${$('#qMeet').checked ? 'checked' : ''}>🗣️ 회의 먼저 — 직원들이 의논해 일을 나눠 맡고, 끝나면 종합 보고</label>
    <label>작업 폴더 (선택 · 서버 PC의 경로, 비우면 전용 폴더 생성)</label><input name="cwd" placeholder="예: C:\\projects\\my-app">
    <label>시작 날짜 (선택 · 비우면 오늘)</label><input name="date" type="date" min="${state.day}">
    <div class="actions"><button type="button" class="btn" data-close>취소</button><button class="btn primary" value="ok">지시 ▶</button></div></form>`;
  dlg.showModal(); const f = $('#ntf'); f.agentId.value = $('#qAgent').value;
  f.onsubmit = async e => {
    if (e.submitter && e.submitter.value !== 'ok') return; e.preventDefault();
    await api('POST', '/api/tasks', { title: f.title.value, desc: f.desc.value, agentId: f.agentId.value, cwd: f.cwd.value, date: f.date.value, meeting: f.meeting.checked, companyId: cur });
    $('#qTitle').value = ''; $('#qMeet').checked = false; dlg.close(); toast('업무를 지시했어요 ✅');
  };
}
async function openTask(id) {
  let t; try { t = await api('GET', '/api/tasks/' + id); } catch { return; }
  const KIND = { progress: '📢', done: '🎉', pause: '💤', review: '🔍', meeting: '🗣️' };
  const busy = state.agents.some(a => a.taskId === id), dec = (state.decisions || []).find(d => d.taskId === id);
  const parent = t.parentId && state.tasks.find(p => p.id === t.parentId);
  dlg.innerHTML = `<h3>${esc(t.title)}</h3>
    <div class="row" style="flex-wrap:wrap"><span class="badge ${t.status}">${ST[t.status]}</span><span class="mute">담당 ${esc(agentName(t.agentId))} · ${t.date}</span></div>
    ${t.note ? `<p class="mute">${esc(t.note)}</p>` : ''}
    ${parent ? `<p class="mute">↳ 상위 업무: <a href="#" data-go="${parent.id}">${esc(parent.title)}</a></p>` : ''}
    ${dec ? `<div class="dec" style="animation:none"><b>🙋 답변이 필요해요</b><div class="q">${esc(dec.text)}</div><div class="mute">화면 오른쪽 위 노란 상자에서 답하면 이어서 진행해요.</div></div>` : ''}
    ${t.children && t.children.length ? `<label>하위 업무 (${t.children.filter(k => k.status === 'done').length}/${t.children.length} 완료)</label><div class="log">${t.children.map(k => `<div data-go="${k.id}" style="cursor:pointer"><span class="badge ${k.status}">${ST[k.status]}</span> ${esc(k.title)}</div>`).join('')}</div>` : ''}
    ${t.wt ? `<p class="mute">🌿 격리 작업 중 — 브랜치 ${esc(t.wt.branch)}</p>` : ''}
    ${t.desc ? `<label>상세</label><div class="log"><div>${esc(t.desc)}</div></div>` : ''}
    ${t.cwd ? `<p class="mute">📁 ${esc(t.cwd)}</p>` : ''}
    <label>보고 기록 (${(t.reports || []).length}건)</label>
    <div class="log" id="tlog">${(t.reports || []).map(r => `<div><time>${KIND[r.kind] || ''} ${new Date(r.t).toLocaleString('ko-KR')} · ${esc(r.agent)}</time>${esc(r.text)}</div>`).join('') || '<div class="mute">아직 보고가 없어요.</div>'}</div>
    <div class="actions">
      <button class="btn danger" data-a="delete">삭제</button>
      ${!busy && t.status !== 'collab' ? `<button class="btn" data-a="restart">처음부터 다시</button>` : ''}
      ${busy || ['todo', 'review'].includes(t.status) ? `<button class="btn" data-a="pause">⏸ 일시정지</button>` : ['paused', 'failed'].includes(t.status) ? `<button class="btn" data-a="resume">▶ 이어서 진행</button>` : ''}
      <button class="btn primary" data-close>닫기</button></div>`;
  if (!dlg.open) dlg.showModal(); const log = $('#tlog'); log.scrollTop = log.scrollHeight;
  dlg.querySelectorAll('[data-go]').forEach(n => n.onclick = e => { e.preventDefault(); openTask(n.dataset.go); });
  dlg.querySelector('.actions').onclick = async e => {
    const a = e.target.dataset.a; if (!a) return;
    if (a === 'delete') { if (!confirm(t.children && t.children.length ? '이 업무와 하위 업무를 모두 삭제할까요?' : '이 업무를 삭제할까요?')) return; await api('DELETE', '/api/tasks/' + id); }
    else await api('PATCH', '/api/tasks/' + id, { action: a });
    dlg.close();
  };
}
// ── 처음 시작: 원하는 업무를 선택하세요 ──
async function openOnboard(opt = {}) {
  let data; try { data = await api('GET', '/api/teams'); } catch { return; }
  const isNew = !!opt.newCompany, first = state.onboarded === false && !isNew, co = full.companies.find(c => c.id === cur);
  dlg.innerHTML = `<form method="dialog" id="obf"><h3>🏢 ${isNew ? '새 회사 만들기 — ' : first ? '' : esc(co.name) + ' — '}원하는 업무를 선택하세요</h3>
    ${isNew ? `<div class="row"><div style="flex:2"><label>회사 이름</label><input name="coName" maxlength="20" value="회사${full.companies.length + 1}"></div><div style="flex:1"><label>Claude 사용량 몫</label><input name="coShare" type="number" min="0" max="1000" value="${Math.round(100 / (full.companies.length + 1))}"></div></div><p class="mute">사용량 몫은 다른 회사들과의 비율입니다. 나중에 "회사·사용량 관리"에서 바꿀 수 있어요.</p>` : ''}
    <p class="mute">고른 업무에 맞는 AI 직원 팀을 꾸리고, GitHub 공개 에이전트 모음(${data.catalog.count}종 · MIT)에서 각 직원에게 맞는 기능을 자동으로 가져와 저장합니다.${first || isNew ? '' : ` <b>${esc(co.name)}의 지금 직원들은 새 팀으로 교체됩니다.</b>`}</p>
    <div class="teams">${data.teams.map(t => `<button type="button" class="team" data-id="${t.id}"><span class="em">${t.emoji}</span><b>${esc(t.title)}</b><span class="mute">${esc(t.desc)}</span><span class="roles">${t.roles.map(esc).join(' · ')}</span></button>`).join('')}</div>
    <label>목록에 없으면 직접 입력</label><div class="row"><input name="custom" maxlength="100" placeholder="예: 웹툰 제작, 논문 작성, 카페 창업 준비"><button class="btn primary" value="ok">이 업무로 시작</button></div>
    <div class="actions"><button type="button" class="btn" id="obSkip">${first ? '건너뛰기 (기본 직원으로 시작)' : '취소'}</button></div></form>`;
  if (!dlg.open) dlg.showModal();
  const go = async body => { const f = $('#obf'); if (isNew) Object.assign(body, { newCompany: true, name: f.coName.value, share: +f.coShare.value }); else body.companyId = cur;
    dlg.querySelectorAll('button').forEach(b => b.disabled = true); toast('팀을 꾸리는 중이에요…');
    try { const r = await api('POST', '/api/onboard', body); dlg.close(); document.body.dataset.tab = 'agents'; if (r.companyId) { cur = r.companyId; store.set('company', cur); lastFeedId = null; } toast(r.message); } catch { dlg.querySelectorAll('button').forEach(b => b.disabled = false); } };
  dlg.querySelector('.teams').onclick = e => { const b = e.target.closest('.team'); if (b) go({ teamId: b.dataset.id }); };
  $('#obf').onsubmit = e => { e.preventDefault(); const v = $('#obf').custom.value.trim(); if (v) go({ custom: v }); };
  $('#obSkip').onclick = async () => { if (first) await api('POST', '/api/onboard', { skip: true }); dlg.close(); };
}
function editAgent(a) {
  const look = { ...(a ? a.look : { hair: state.agents.length % 8, cloth: (state.agents.length + 3) % 8, style: state.agents.length % 5 }) };
  const sw = (key, list, isTxt) => `<div class="looks" data-key="${key}">${list.map((c, i) => `<button type="button" data-i="${i}" class="${isTxt ? 'txt' : ''}" style="${isTxt ? '' : 'background:' + c}">${isTxt ? c : ''}</button>`).join('')}</div>`;
  dlg.innerHTML = `<form method="dialog" id="af"><h3>${a ? '직원 편집' : '직원 채용'}</h3>
    <div class="row"><img id="aPrev" width="72" height="72" style="image-rendering:pixelated" alt=""><div style="flex:1"><label>이름</label><input name="name" maxlength="20" value="${esc(a ? a.name : '')}" required></div></div>
    <label>역할</label><input name="role" maxlength="60" value="${esc(a ? a.role : '')}" placeholder="예: 프론트엔드 개발">
    <label>어떤 에이전트인가요? (하는 일을 적어 주세요)</label><textarea name="about" maxlength="500" style="min-height:56px" placeholder="예: 영화 시나리오를 쓰는 작가 / 쇼핑몰 상세페이지 카피 담당 / 파이썬 데이터 분석가">${esc(a ? a.about || '' : '')}</textarea>
    ${a ? `<label>📚 GitHub에서 가져온 기능 (${(a.skills || []).length}개)</label><div class="log" id="skl" style="max-height:150px">${a.skillState === 'loading' ? '<div class="mute">⏳ 가져오는 중…</div>' : (a.skills || []).map(k => `<div><b>${esc(k.name)}</b> <span class="mute">${esc(k.repo)} · ${esc(k.license || '')}</span><br><span class="mute">${esc((k.desc || '').slice(0, 110))}</span><br><button type="button" class="btn sm" data-view="${k.file}">내용 보기</button> <button type="button" class="btn sm" data-del="${k.file}">삭제</button></div>`).join('') || '<div class="mute">저장된 기능이 없어요.</div>'}</div>
    ${a.skillNote ? `<div class="mute">${esc(a.skillNote)}</div>` : ''}<button type="button" class="btn sm" id="aLearn" style="margin-top:6px">🔄 위 설명으로 GitHub에서 다시 찾기</button>`
    : `<label class="chk" style="margin-top:6px"><input type="checkbox" name="learn" checked>GitHub 공개 에이전트 모음에서 관련 기능을 찾아 자동으로 저장</label>`}
    <label>일일 사용량 배분 (비율 · 예: A 70, B 30)</label><input name="share" type="number" min="0" max="1000" value="${a ? a.share : 20}">
    ${(full.workers || []).length ? `<label>일하는 컴퓨터</label><select name="device"><option value="">본사 PC</option>${full.workers.map(w => `<option value="${w.id}" ${a && a.device === w.id ? 'selected' : ''}>${esc(w.name)}${!w.online ? ' (꺼져 있음)' : !w.claude ? ' (Claude 미설치)' : ''}</option>`).join('')}</select>` : ''}
    <label>모델 (선택 · 비우면 기본값)</label><input name="model" maxlength="60" value="${esc(a ? a.model : '')}" placeholder="예: sonnet, opus, haiku">
    <label>무늬</label>${sw('style', Office.STYLES, true)}<label>털 색</label>${sw('hair', Office.HAIR)}
    <div class="actions">${a ? `<button type="button" class="btn danger" id="aDel">퇴사</button><button type="button" class="btn" id="aOff">${a.off ? '복귀시키기' : '휴가 보내기'}</button>` : ''}
      <button type="button" class="btn" data-close>취소</button><button class="btn primary" value="ok">저장</button></div></form>`;
  const paint = () => { $('#aPrev').src = avatar(look); dlg.querySelectorAll('.looks').forEach(g => g.querySelectorAll('button').forEach(b => b.classList.toggle('on', +b.dataset.i === look[g.dataset.key]))); };
  dlg.querySelectorAll('.looks').forEach(g => g.onclick = e => { const b = e.target.closest('button'); if (b) { look[g.dataset.key] = +b.dataset.i; paint(); } });
  paint(); dlg.showModal(); const f = $('#af');
  f.onsubmit = async e => {
    if (e.submitter && e.submitter.value !== 'ok') return; e.preventDefault();
    const body = { name: f.name.value, role: f.role.value, about: f.about.value, share: +f.share.value, model: f.model.value, look }; if (f.device) body.device = f.device.value; if (!a) { body.learn = f.learn.checked; body.companyId = cur; }
    await (a ? api('PATCH', '/api/agents/' + a.id, body) : api('POST', '/api/agents', body)); dlg.close(); if (!a && body.learn) toast('채용했어요. GitHub에서 관련 기능을 가져옵니다 📚');
  };
  if (a) {
    $('#aLearn').onclick = async () => { await api('PATCH', '/api/agents/' + a.id, { role: f.role.value, about: f.about.value }); await api('POST', '/api/agents/' + a.id + '/skills'); dlg.close(); toast('GitHub에서 관련 기능을 찾는 중이에요 📚'); };
    $('#skl').onclick = async e => {
      const v = e.target.dataset.view, d = e.target.dataset.del;
      if (v) { const k = await api('GET', '/api/agents/' + a.id + '/skills/' + v); dlg.innerHTML = `<h3>📚 ${esc(k.name)}</h3><p class="mute">출처: github.com/${esc(k.repo)} (${esc(k.license || '')}) · ${esc(k.path)}</p><div class="log"><div>${esc(k.text)}</div></div><div class="actions"><button class="btn primary" data-close>닫기</button></div>`; }
      if (d && confirm('이 기능을 삭제할까요?')) { await api('DELETE', '/api/agents/' + a.id + '/skills/' + d); e.target.closest('div').remove(); }
    };
    $('#aDel').onclick = async () => { if (confirm(`${a.name}을(를) 퇴사 처리할까요?`)) { await api('DELETE', '/api/agents/' + a.id); dlg.close(); } };
    $('#aOff').onclick = async () => { await api('PATCH', '/api/agents/' + a.id, { off: !a.off }); dlg.close(); };
  }
}

Office.init($('#office'), $('#overlay'), a => { if (a.taskId) openTask(a.taskId); else { document.body.dataset.tab = 'agents'; } });
if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});
token ? start() : showLogin();
