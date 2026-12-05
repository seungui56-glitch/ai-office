// AI 오피스 데스크톱 앱 (Electron) — 서버를 앱 안에서 실행하고 창으로 보여준다. cmd 창 없음.
'use strict';
const { app, BrowserWindow, Tray, Menu, dialog, shell, clipboard, nativeImage, ipcMain } = require('electron');
const path = require('path');
const fs = require('fs');
const os = require('os');
const net = require('net');
const crypto = require('crypto');

const PORT = +process.env.PORT || 8787;
const ROOT = path.join(__dirname, '..');
// 데이터 폴더: 포터블 exe면 exe 옆, 아니면 사용자 폴더
const DATA = process.env.DATA_DIR || (process.env.PORTABLE_EXECUTABLE_DIR
  ? path.join(process.env.PORTABLE_EXECUTABLE_DIR, 'AI-Office-data')
  : path.join(app.getPath('userData'), 'data'));
// 이 껍데기(창·메뉴·첫 화면)도 온라인 업데이트 대상이다: 내려받아 둔 더 새 버전(DATA/app)이 온전하면 그쪽의 main.js 에게 넘긴다.
// 지난번에 켜다 실패했으면(app.booting 이 남아 있음) 버리고 내장 버전으로 돈다.
if (!global.__aiShell) {
  global.__aiShell = 1;
  const over = path.join(DATA, 'app'), flag = path.join(DATA, 'app.booting');
  try {
    if (fs.existsSync(flag)) { fs.rmSync(over, { recursive: true, force: true }); fs.rmSync(flag, { force: true }); }
    else if (fs.existsSync(path.join(over, 'desktop', 'main.js'))) {
      const U0 = require(path.join(ROOT, 'lib', 'updater.js')), v = U0.verify(over);
      if (v && U0.cmp(v, require(path.join(ROOT, 'package.json')).version) > 0) {
        global.__aiOfficeOverlay = v; process.env.AI_OFFICE_OVERLAY = v; fs.writeFileSync(flag, v);
        setTimeout(() => { try { fs.rmSync(flag, { force: true }); } catch {} }, 20000); // 20초 동안 무사하면 성공으로 본다
        require(path.join(over, 'desktop', 'main.js')); return;
      }
    }
  } catch {}
  delete process.env.AI_OFFICE_OVERLAY;
}
const ICON = path.join(ROOT, 'public', 'icon-192.png');
const UPD = require(path.join(ROOT, 'lib', 'updater.js')), VER = require(path.join(ROOT, 'package.json')).version;
let win = null, tray = null, quitting = false, serverOn = false;
// 연결 방식: host = 이 PC가 본사(서버 실행), remote = 다른 PC의 사무실에 접속만 한다
const MODE_FILE = path.join(DATA, 'mode.json');
const TUN = require(path.join(ROOT, 'lib', 'tunnel.js'));
const readMode = () => { try { const m = JSON.parse(fs.readFileSync(MODE_FILE, 'utf8')); if (m.mode === 'host' || (m.mode === 'remote' && (/^https?:\/\//i.test(m.url || '') || TUN.isId(m.code)))) return m; } catch {} return null; };
const writeMode = m => { fs.mkdirSync(DATA, { recursive: true }); fs.writeFileSync(MODE_FILE, JSON.stringify(m)); };
let mode = null;

if (!app.requestSingleInstanceLock()) { app.quit(); }
else {
  app.on('second-instance', () => show());
  app.whenReady().then(boot);
}

function portFree(port) {
  return new Promise(ok => {
    const s = net.createServer().once('error', () => ok(false)).once('listening', () => s.close(() => ok(true))).listen(port, '0.0.0.0');
  });
}
const password = () => { try { return fs.readFileSync(path.join(DATA, 'password.txt'), 'utf8').trim(); } catch { return ''; } };
const addresses = () => Object.values(os.networkInterfaces()).flat().filter(i => i && i.family === 'IPv4' && !i.internal).map(i => `http://${i.address}:${PORT}`);

async function boot() {
  fs.mkdirSync(DATA, { recursive: true });
  mode = readMode();
  // 예전 버전부터 쓰던 PC(이미 사무실 데이터가 있음)는 묻지 않고 본사로 둔다
  if (!mode && fs.existsSync(path.join(DATA, 'state.json'))) { mode = { mode: 'host' }; writeMode(mode); }
  // 이 아이디의 사무실이 원래 이 PC에 있는데 '접속' 방식으로 바뀌어 있으면(자기 자신에게 접속 → 사무실이 꺼짐) 본사로 되돌린다
  if (mode && mode.mode === 'remote' && mode.code && !mode.forced) { try { const st = JSON.parse(fs.readFileSync(path.join(DATA, 'state.json'), 'utf8')); if (st.settings && st.settings.officeId === mode.code) { mode = { mode: 'host' }; writeMode(mode); } } catch {} }
  ipcMain.handle('office-choose', (e, v) => { if (String(e.senderFrame && e.senderFrame.url || '').startsWith('file:')) return choose(v); }); // 선택 화면에서 온 요청만 받는다
  // 접속한 사무실 화면이 알려 주는 것: 로그인 정보(주소가 바뀌어도 다시 묻지 않게), 연결 끊김(코드로 새 주소를 찾아 다시 접속)
  const fromOffice = e => mode && mode.mode === 'remote' && mode.url && String(e.senderFrame && e.senderFrame.url || '').startsWith(mode.url);
  ipcMain.on('office-token', (e, t) => { if (fromOffice(e) && /^[0-9a-f]{64}$/.test(String(t)) && mode.token !== t) { mode.token = t; writeMode(mode); } });
  ipcMain.on('office-lost', e => { if (fromOffice(e) && mode.code) loadOffice(true); });
  // 본사가 아닌 기기(서버를 돌리지 않음)는 껍데기가 직접 새 버전을 확인한다
  const selfUpdate = async () => { if (serverOn) return; try { const r = await UPD.check({ repo: UPD.DEFAULT_REPO, current: VER, dataDir: DATA }); if (r.status === 'downloaded' && process.env.AIO_UPDATED !== r.latest) { process.env.AIO_UPDATED = r.latest; restart(); } } catch {} };
  if (!process.env.AIO_NO_SELFUPDATE) { setTimeout(selfUpdate, 6000); setInterval(selfUpdate, 6 * 3600e3); }
  workerLoop();
  buildMenus();
  if (!mode) return showChooser();
  if (mode.mode === 'host' && !(await startServer())) return;
  show();
}
async function startServer() {
  if (serverOn) return true;
  if (!(await portFree(PORT))) {
    dialog.showErrorBox('AI 오피스', `포트 ${PORT}을(를) 다른 프로그램이 쓰고 있어요.\n이미 실행 중인 AI 오피스(검은 cmd 창 포함)를 닫고 다시 실행하세요.`);
    app.quit(); return false;
  }
  process.env.DATA_DIR = DATA; process.env.PORT = String(PORT);
  try { require(path.join(ROOT, 'server.js')); serverOn = true; return true; }
  catch (e) { dialog.showErrorBox('AI 오피스', '서버를 시작하지 못했어요.\n' + e.message); app.quit(); return false; }
}
async function choose(v) {
  if (v && v.mode === 'auto' && TUN.isId(v.id)) { // 아이디만 넣으면 알아서: 켜져 있는 사무실이 있으면 연결, 없으면 물어보고 이 PC에서 시작
    // 이 PC에 이미 사무실(직원·업무 데이터)이 있으면 이 PC가 본사다 — 자기 자신에게 '접속'해서 사무실이 꺼지는 일을 막는다
    if (serverOn || fs.existsSync(path.join(DATA, 'state.json'))) {
      let st = null; try { st = JSON.parse(fs.readFileSync(path.join(DATA, 'state.json'), 'utf8')); } catch {}
      const mineId = st && st.settings && st.settings.officeId || '';
      if (serverOn && mineId === TUN.cleanId(v.id)) return loadOffice();
      if (mineId === TUN.cleanId(v.id)) { v = { mode: 'host', id: v.id }; }
    }
    let url = ''; if (v.mode === 'auto') { try { url = await TUN.resolve(v.id); } catch (e) { return showChooser('아이디 확인에 실패했어요. 인터넷 연결을 확인하세요. (' + e.message + ')'); } }
    if (v.mode !== 'auto') {} else if (url) v = { mode: 'remote', url: v.id };
    else {
      const r = process.env.AIO_NO_PROMPT ? { response: 1 } : await dialog.showMessageBox(win, { type: 'question', buttons: ['이 PC에서 새로 시작', '취소'], defaultId: 0, cancelId: 1, message: '아이디 "' + TUN.cleanId(v.id) + '" 로 켜져 있는 사무실이 없어요.', detail: '이 PC에서 새 사무실을 시작할까요?\n\n다른 PC에 이미 사무실이 있다면 "취소"를 누르고, 그 PC에서 AI 오피스를 켠 뒤 다시 시도하세요.' });
      if (r.response !== 0) return showChooser('이 아이디의 사무실을 찾지 못했어요. 사무실이 있는 PC에서 AI 오피스를 켠 뒤 다시 눌러 주세요.');
      v = { mode: 'host', id: v.id };
    }
  }
  if (v && v.mode === 'remote' && TUN.isId(v.url)) v = { mode: 'remote', code: TUN.cleanId(v.url), url: '', forced: !!v.forced };
  if (v && v.mode === 'remote' && (v.code || /^https?:\/\/[^\s]+$/i.test(String(v.url || '')))) {
    const next = v.code ? { mode: 'remote', code: v.code, url: '', ...(v.forced ? { forced: true } : {}) } : { mode: 'remote', url: String(v.url).replace(/\/+$/, '') };
    if (serverOn) { // 본사로 돌던 PC를 접속용으로 바꾸면 서버를 내려야 하므로 다시 시작한다
      const r = process.env.AIO_NO_PROMPT ? { response: 0 } : await dialog.showMessageBox(win, { type: 'question', buttons: ['바꾸기', '취소'], defaultId: 0, message: '이 PC는 명령만 보내는 용도로 바꿀까요?', detail: '이 PC에서 일하던 AI 직원은 멈춥니다. 이 PC의 데이터는 지워지지 않습니다.' });
      if (r.response !== 0) return showChooser();
      try { TUN.stop(true); } catch {} // 이 PC가 올려 둔 주소를 내린다 — 같은 아이디로 다른 PC가 본사가 될 수 있게
      writeMode(next); return setTimeout(restart, 800);
    }
    mode = next; writeMode(mode);
  } else if (v && v.mode === 'host') {
    if (v.id) { // 아이디를 정해 본사로 시작: 이미 켜져 있는 사무실이 쓰는 아이디면 막는다
      if (!TUN.isId(v.id)) return showChooser('아이디는 6~30자의 영문 소문자·숫자·한글·-·_ 로 정해 주세요.');
      let other = ''; try { other = await TUN.resolve(v.id); } catch {}
      if (other) { let alive = false; try { alive = (await fetch(other + '/api/hello', { signal: AbortSignal.timeout(8000) })).ok; } catch {} if (alive && !(serverOn && other === TUN.status().url)) return showChooser('이 아이디로 일하는 컴퓨터가 이미 켜져 있어요. 이 PC에서는 "명령만 보내기"를 누르세요. (일하는 컴퓨터를 이 PC로 바꾸려면, 먼저 그 컴퓨터에서 "명령만 보내기"로 바꾸세요)'); }
      if (serverOn) process.emit('ai-office-set-id', TUN.cleanId(v.id)); // 이미 켜져 있으면 그 자리에서 아이디를 바꾼다
      else process.env.OFFICE_ID_SET = TUN.cleanId(v.id);
    }
    mode = { mode: 'host' }; writeMode(mode);
    if (!(await startServer())) return;
  } else return;
  buildMenus(); loadOffice();
}
const restart = () => { quitting = true; delete process.env.AI_OFFICE_OVERLAY; const o = process.env.PORTABLE_EXECUTABLE_FILE ? { execPath: process.env.PORTABLE_EXECUTABLE_FILE } : {}; app.relaunch(o); app.exit(0); };
// ── 이 PC도 일터로: 다른 PC의 사무실에 접속해 있는 동안, 이 PC에 배치된 직원의 업무를 이 PC의 Claude Code 로 실행한다 ──
const { spawn } = require('child_process');
const { findClaude } = require(path.join(ROOT, 'lib', 'claude.js'));
const wkProcs = new Map(), nap = ms => new Promise(r => setTimeout(r, ms));
let wkOn = false;
async function workerLoop() {
  if (wkOn) return; wkOn = true;
  const WS = path.join(DATA, 'workspace');
  const post = (u, b) => fetch(mode.url + u, { method: 'POST', headers: { 'x-token': mode.token, 'content-type': 'application/json' }, body: JSON.stringify(b), signal: AbortSignal.timeout(40000) }).then(r => r.ok ? r.json() : Promise.reject(new Error('HTTP ' + r.status)));
  const run = (j, cmd) => {
    if (!cmd || !Array.isArray(j.args) || j.args.length > 30 || !j.args.every(a => typeof a === 'string' && a.length < 300)) return post('/api/worker/out', { id: j.id, error: '이 컴퓨터에 Claude Code 가 없어요. 트레이 메뉴에서 "이 PC에 Claude 설치·로그인"을 눌러 주세요.' }).catch(() => {});
    let p; const sh = /\.cmd"?$/i.test(cmd);
    try { fs.mkdirSync(WS, { recursive: true }); p = spawn(sh ? cmd : cmd.replace(/^"|"$/g, ''), j.args, { cwd: WS, stdio: ['pipe', 'pipe', 'pipe'], shell: sh, windowsHide: true }); }
    catch (e) { return post('/api/worker/out', { id: j.id, error: e.message }).catch(() => {}); }
    wkProcs.set(j.id, p); let out = '', err = '', exit = null, sent = false, busy = false, fails = 0;
    const flush = async () => { // 출력을 순서대로, 한 번에 20만 자씩 본사로 보낸다
      if (busy) return; busy = true;
      while ((out || err || (exit !== null && !sent)) && fails < 15) {
        const b = { id: j.id, out: out.slice(0, 200000), err: err.slice(0, 20000) }, last = exit !== null && out.length <= 200000 && err.length <= 20000; if (last) b.exit = exit;
        try { const r = await post('/api/worker/out', b); out = out.slice(b.out.length); err = err.slice(b.err.length); fails = 0; if (last) sent = true; if (r.gone && exit === null) { try { p.kill(); } catch {} } }
        catch { fails++; await nap(2000); }
      }
      busy = false;
    };
    p.stdout.on('data', d => { out += d; flush(); }); p.stderr.on('data', d => { err += d; flush(); });
    p.on('error', e => { wkProcs.delete(j.id); post('/api/worker/out', { id: j.id, error: e.message }).catch(() => {}); });
    p.on('close', c => { wkProcs.delete(j.id); exit = c == null ? 1 : c; flush(); });
    p.stdin.on('error', () => {}); p.stdin.end(String(j.prompt || ''));
  };
  for (;;) {
    if (quitting) break;
    if (!mode || mode.mode !== 'remote' || !mode.url || !mode.token) { await nap(5000); continue; }
    try {
      const cmd = findClaude(), r = await post('/api/worker/poll', { claude: !!cmd, name: os.hostname() });
      for (const k of r.kills || []) { const p = wkProcs.get(k); if (p) try { p.kill(); } catch {} }
      for (const j of r.jobs || []) run(j, cmd);
    } catch { await nap(5000); }
  }
}
// 이 PC에 Claude Code 를 설치하고 로그인하는 창을 연다 (없으면 설치부터)
function localClaudeSetup() {
  const cmd = findClaude();
  try {
    if (process.platform === 'win32') {
      const f = path.join(DATA, 'claude-setup.cmd');
      fs.writeFileSync(f, '@echo off\r\nchcp 65001 >nul\r\n' + (cmd ? '' : 'echo Claude Code 설치 중... (1~3분)\r\npowershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://claude.ai/install.ps1 | iex"\r\n') + (cmd || '"%USERPROFILE%\\.local\\bin\\claude.exe"') + ' auth login\r\necho.\r\necho 끝났으면 이 창을 닫아도 됩니다.\r\n');
      spawn('cmd.exe', ['/c', 'start', '"Claude"', 'cmd', '/k', '"' + f + '"'], { detached: true, stdio: 'ignore', windowsVerbatimArguments: true }).unref();
    } else dialog.showMessageBox({ message: '터미널에서 실행하세요', detail: (cmd ? '' : 'curl -fsSL https://claude.ai/install.sh | bash\n') + 'claude auth login' });
  } catch (e) { dialog.showErrorBox('AI 오피스', '창을 열지 못했어요: ' + e.message); }
}
function buildMenus() {
  const host = !!(mode && mode.mode === 'host');
  const items = [
    { label: '사무실 열기', click: show },
    { label: '사무실 아이디 바꾸기…', click: () => showChooser() },
    ...(host ? [] : [{ label: '이 PC에 Claude 설치·로그인 (이 PC도 일터로 쓰기)', click: localClaudeSetup }]),
    { label: '데이터 폴더 열기', click: () => shell.openPath(DATA) },
    { label: '새로고침', click: () => win && win.webContents.reload() },
    { type: 'separator' },
    { label: '버전 ' + VER, enabled: false },
    { label: host ? '완전히 종료 (작업 중단)' : '종료', click: () => { quitting = true; app.quit(); } },
  ];
  if (!tray) { tray = new Tray(nativeImage.createFromPath(ICON).resize({ width: 16, height: 16 })); tray.on('click', show); }
  tray.setToolTip(host ? 'AI 오피스 — 실행 중' : mode ? 'AI 오피스 — ' + (mode.code ? '아이디 ' + mode.code + ' 로' : mode.url + ' 에') + ' 접속' : 'AI 오피스');
  tray.setContextMenu(Menu.buildFromTemplate(items));
  Menu.setApplicationMenu(Menu.buildFromTemplate([{ label: '메뉴', submenu: items.slice(1) }]));
}
function ensureWin() {
  if (win) { win.show(); win.focus(); return false; }
  win = new BrowserWindow({ width: 1380, height: 900, minWidth: 380, minHeight: 500, backgroundColor: '#f3f4f7', icon: ICON, title: 'AI 오피스', webPreferences: { contextIsolation: true, nodeIntegration: false, preload: path.join(__dirname, 'preload.js') } });
  // 이 PC가 본사일 때는 비밀번호 입력 없이 바로 들어가도록 토큰을 넣어 준다 (다른 PC에 접속할 때는 그쪽 비밀번호를 직접 입력)
  win.webContents.on('dom-ready', () => {
    if (!serverOn || !win.webContents.getURL().startsWith(`http://localhost:${PORT}/`)) return;
    const token = crypto.createHash('sha256').update('ai-office:' + password()).digest('hex');
    win.webContents.executeJavaScript(`try{if(localStorage.getItem('token')!==${JSON.stringify(token)}){localStorage.setItem('token',${JSON.stringify(token)});location.reload()}}catch(e){}`).catch(() => {});
  });
  // 접속에 실패하면 주소를 다시 적을 수 있게 선택 화면으로 돌아간다
  win.webContents.on('did-fail-load', (e, code, desc, url, isMain) => {
    if (!isMain || !mode || mode.mode !== 'remote' || !mode.url || !url.startsWith(mode.url) || code === -3) return;
    if (mode.code && !retried) { retried = true; return loadOffice(true); } // 주소가 바뀌었을 수 있으니 코드로 한 번 더 찾아본다
    showChooser('접속하지 못했어요. 본사 PC가 켜져 있는지, ' + (mode.code ? '아이디가' : '주소가') + ' 맞는지 확인하세요. (' + desc + ')');
  });
  win.webContents.on('did-finish-load', () => { if (mode && mode.url && win.webContents.getURL().startsWith(mode.url)) retried = false; });
  win.webContents.setWindowOpenHandler(({ url }) => { shell.openExternal(url); return { action: 'deny' }; });
  let told = false;
  win.on('close', e => {
    if (quitting || !serverOn) { if (!serverOn) { quitting = true; app.quit(); } return; }
    e.preventDefault(); win.hide(); // 창을 닫아도 AI 직원들은 계속 일한다
    if (!told && tray) { told = true; try { tray.displayBalloon({ title: 'AI 오피스', content: '창을 닫아도 직원들은 계속 일해요. 완전히 끄려면 트레이 아이콘 우클릭 → 완전히 종료' }); } catch {} }
  });
  win.on('closed', () => { win = null; });
  return true;
}
function showChooser(err) {
  ensureWin();
  win.loadFile(path.join(__dirname, 'connect.html'), { query: { err: typeof err === 'string' ? err : '', url: mode && (mode.code || mode.url) || '' } });
}
let retried = false, resolving = false, waitTimer = null, waits = 0;
async function loadOffice(again) {
  ensureWin(); clearTimeout(waitTimer);
  if (mode.mode !== 'remote') return win.loadURL(`http://localhost:${PORT}/#t=` + crypto.createHash('sha256').update('ai-office:' + password()).digest('hex')); // 본사 창은 로그인·기기 허용 없이 바로 들어간다
  if (mode.code && (again || !mode.url)) { // 사무실 코드로 지금 주소를 찾는다 (본사 PC를 켤 때마다 주소가 바뀜)
    if (resolving) return; resolving = true;
    let url = '', err = '';
    try { url = await TUN.resolve(mode.code); } catch (e) { err = e.message; } finally { resolving = false; }
    if (!url) return showChooser(err ? '아이디 확인에 실패했어요. 인터넷 연결을 확인하세요. (' + err + ')' : '이 아이디의 사무실을 찾지 못했어요. 본사 PC가 켜져 있는지, 아이디가 맞는지 확인하세요. 일하는 컴퓨터에서 "이 컴퓨터가 일한다"를 먼저 눌러 주세요.');
    if (again && url === mode.url && !retried && win.webContents.getURL().startsWith(url)) return; // 주소는 그대로 — 잠깐 끊긴 것이니 화면이 알아서 다시 잇는다
    mode.url = url; writeMode(mode);
  }
  if (mode.code) { // 주소가 실제로 열리는지 먼저 본다 — 본사가 방금 켜졌거나 꺼져 있으면 오류 화면(Error 1033) 대신 기다렸다가 다시 찾는다
    if (!(await TUN.alive(mode.url))) {
      const m0 = mode; mode.url = ''; writeMode(mode);
      if (++waits > 40) { waits = 0; return showChooser('본사 PC에 연결하지 못했어요. 본사 PC에서 AI 오피스가 켜져 있고 "연동 준비 완료"로 나오는지 확인한 뒤 다시 눌러 주세요.'); }
      showChooser('본사 PC에 연결하는 중이에요… 본사가 방금 켜졌다면 1분쯤 걸릴 수 있어요. 자동으로 다시 시도합니다. (' + waits + ')');
      waitTimer = setTimeout(() => { if (mode === m0) loadOffice(true); }, 6000); return;
    }
    waits = 0;
  }
  // 아이디로 찾은 주소에는, 진짜 내 사무실임을 확인한 뒤에만 로그인 정보를 넘긴다 (남이 같은 아이디로 가짜 주소를 올려도 넘어가지 않게)
  let pass = !!mode.token && !mode.code;
  if (mode.token && mode.code) {
    try {
      const n = crypto.randomBytes(16).toString('hex'), k = crypto.createHash('sha256').update('k:' + mode.token).digest('hex').slice(0, 16);
      const j = await (await fetch(`${mode.url}/api/proof?k=${k}&n=${n}`, { signal: AbortSignal.timeout(10000) })).json();
      pass = j.mac === crypto.createHmac('sha256', mode.token).update(n + '|' + mode.url).digest('hex');
    } catch {}
  }
  win.loadURL(mode.url + '/' + (pass ? '#t=' + mode.token : mode.code ? '#id=' + encodeURIComponent(mode.code) : '')); // 처음이면 아이디를 넘겨 '허용' 없이 바로 등록된다
}
function show() { if (win) { win.show(); win.focus(); return; } if (!mode) return showChooser(); loadOffice(!!mode.code); }

async function phoneInfo() {
  const list = addresses();
  const text = `주소: ${list.join('  또는  ') || '(네트워크 주소 없음)'}\n비밀번호: ${password()}`;
  const r = await dialog.showMessageBox(win, {
    type: 'info', title: '다른 기기 접속 정보', buttons: ['복사', '닫기'], defaultId: 0,
    message: '노트북의 AI 오피스(② 다른 PC의 사무실에 접속)나 휴대폰 앱·브라우저에 아래 주소를 입력하세요',
    detail: text + '\n\n같은 와이파이면 위 주소 그대로, 밖에서는 Tailscale을 설치하고 100.x 로 시작하는 주소를 쓰세요.\n접속이 안 되면 이 PC의 Windows 방화벽에서 AI Office를 허용했는지 확인하세요.',
  });
  if (r.response === 0) clipboard.writeText(text);
}

app.on('window-all-closed', () => { /* 트레이에 남아 계속 실행 */ });
// 자동 업데이트: 서버가 새 버전을 받은 뒤 다시 시작을 요청하면 앱을 재실행한다
process.on('ai-office-restart', restart);
app.on('before-quit', () => { quitting = true; process.emit('SIGTERM'); });
