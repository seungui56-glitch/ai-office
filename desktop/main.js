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
const ICON = path.join(ROOT, 'public', 'icon-192.png');
let win = null, tray = null, quitting = false, serverOn = false;
// 연결 방식: host = 이 PC가 본사(서버 실행), remote = 다른 PC의 사무실에 접속만 한다
const MODE_FILE = path.join(DATA, 'mode.json');
const readMode = () => { try { const m = JSON.parse(fs.readFileSync(MODE_FILE, 'utf8')); if (m.mode === 'host' || (m.mode === 'remote' && /^https?:\/\//i.test(m.url))) return m; } catch {} return null; };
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
  ipcMain.handle('office-choose', (e, v) => { if (String(e.senderFrame && e.senderFrame.url || '').startsWith('file:')) return choose(v); }); // 선택 화면에서 온 요청만 받는다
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
  if (v && v.mode === 'remote' && /^https?:\/\/[^\s]+$/i.test(String(v.url || ''))) {
    if (serverOn) { // 본사로 돌던 PC를 접속용으로 바꾸면 서버를 내려야 하므로 다시 시작한다
      const r = await dialog.showMessageBox(win, { type: 'question', buttons: ['바꾸기', '취소'], defaultId: 1, message: '이 PC의 사무실을 멈추고 다른 PC에 접속할까요?', detail: '이 PC에서 일하던 AI 직원은 멈춥니다. 이 PC의 데이터는 지워지지 않습니다.' });
      if (r.response !== 0) return;
      writeMode({ mode: 'remote', url: String(v.url).replace(/\/+$/, '') }); return restart();
    }
    mode = { mode: 'remote', url: String(v.url).replace(/\/+$/, '') }; writeMode(mode);
  } else if (v && v.mode === 'host') {
    mode = { mode: 'host' }; writeMode(mode);
    if (!(await startServer())) return;
  } else return;
  buildMenus(); loadOffice();
}
const restart = () => { quitting = true; const o = process.env.PORTABLE_EXECUTABLE_FILE ? { execPath: process.env.PORTABLE_EXECUTABLE_FILE } : {}; app.relaunch(o); app.exit(0); };
function buildMenus() {
  const host = !!(mode && mode.mode === 'host');
  const items = [
    { label: '사무실 열기', click: show },
    ...(host ? [{ label: '다른 기기 접속 정보 (노트북·휴대폰)', click: phoneInfo }] : []),
    { label: host ? '다른 PC의 사무실에 접속…' : '접속 방식 바꾸기…', click: () => showChooser() },
    { label: '데이터 폴더 열기', click: () => shell.openPath(DATA) },
    { label: '새로고침', click: () => win && win.webContents.reload() },
    { type: 'separator' },
    { label: host ? '완전히 종료 (작업 중단)' : '종료', click: () => { quitting = true; app.quit(); } },
  ];
  if (!tray) { tray = new Tray(nativeImage.createFromPath(ICON).resize({ width: 16, height: 16 })); tray.on('click', show); }
  tray.setToolTip(host ? 'AI 오피스 — 실행 중' : mode ? 'AI 오피스 — ' + mode.url + ' 에 접속' : 'AI 오피스');
  tray.setContextMenu(Menu.buildFromTemplate(items));
  Menu.setApplicationMenu(Menu.buildFromTemplate([{ label: '메뉴', submenu: items.slice(1) }]));
}
function ensureWin() {
  if (win) { win.show(); win.focus(); return false; }
  win = new BrowserWindow({ width: 1380, height: 900, minWidth: 380, minHeight: 500, backgroundColor: '#ffe9ee', icon: ICON, title: 'AI 오피스', webPreferences: { contextIsolation: true, nodeIntegration: false, preload: path.join(__dirname, 'preload.js') } });
  // 이 PC가 본사일 때는 비밀번호 입력 없이 바로 들어가도록 토큰을 넣어 준다 (다른 PC에 접속할 때는 그쪽 비밀번호를 직접 입력)
  win.webContents.on('dom-ready', () => {
    if (!serverOn || !win.webContents.getURL().startsWith(`http://localhost:${PORT}/`)) return;
    const token = crypto.createHash('sha256').update('ai-office:' + password()).digest('hex');
    win.webContents.executeJavaScript(`try{if(localStorage.getItem('token')!==${JSON.stringify(token)}){localStorage.setItem('token',${JSON.stringify(token)});location.reload()}}catch(e){}`).catch(() => {});
  });
  // 접속에 실패하면 주소를 다시 적을 수 있게 선택 화면으로 돌아간다
  win.webContents.on('did-fail-load', (e, code, desc, url, isMain) => { if (isMain && mode && mode.mode === 'remote' && url.startsWith(mode.url)) showChooser('접속하지 못했어요. 본사 PC가 켜져 있는지, 주소가 맞는지 확인하세요. (' + desc + ')'); });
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
  win.loadFile(path.join(__dirname, 'connect.html'), { query: { err: typeof err === 'string' ? err : '', url: mode && mode.url || '' } });
}
function loadOffice() { ensureWin(); win.loadURL(mode.mode === 'remote' ? mode.url + '/' : `http://localhost:${PORT}/`); }
function show() { if (win) { win.show(); win.focus(); return; } if (!mode) return showChooser(); loadOffice(); }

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
