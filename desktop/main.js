// AI 오피스 데스크톱 앱 (Electron) — 서버를 앱 안에서 실행하고 창으로 보여준다. cmd 창 없음.
'use strict';
const { app, BrowserWindow, Tray, Menu, dialog, shell, clipboard, nativeImage } = require('electron');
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
let win = null, tray = null, quitting = false;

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
  if (!(await portFree(PORT))) {
    dialog.showErrorBox('AI 오피스', `포트 ${PORT}을(를) 다른 프로그램이 쓰고 있어요.\n이미 실행 중인 AI 오피스(검은 cmd 창 포함)를 닫고 다시 실행하세요.`);
    return app.quit();
  }
  fs.mkdirSync(DATA, { recursive: true });
  process.env.DATA_DIR = DATA; process.env.PORT = String(PORT);
  try { require(path.join(ROOT, 'server.js')); }
  catch (e) { dialog.showErrorBox('AI 오피스', '서버를 시작하지 못했어요.\n' + e.message); return app.quit(); }

  tray = new Tray(nativeImage.createFromPath(ICON).resize({ width: 16, height: 16 }));
  tray.setToolTip('AI 오피스 — 실행 중');
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: '사무실 열기', click: show },
    { label: '휴대폰 접속 정보', click: phoneInfo },
    { label: '데이터 폴더 열기', click: () => shell.openPath(DATA) },
    { type: 'separator' },
    { label: '완전히 종료 (작업 중단)', click: () => { quitting = true; app.quit(); } },
  ]));
  tray.on('click', show);
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    { label: '메뉴', submenu: [
      { label: '휴대폰 접속 정보', click: phoneInfo },
      { label: '데이터 폴더 열기', click: () => shell.openPath(DATA) },
      { label: '새로고침', role: 'reload' },
      { type: 'separator' },
      { label: '완전히 종료 (작업 중단)', click: () => { quitting = true; app.quit(); } },
    ] },
  ]));
  show();
}

function show() {
  if (win) { win.show(); win.focus(); return; }
  win = new BrowserWindow({ width: 1380, height: 900, minWidth: 380, minHeight: 500, backgroundColor: '#ffe9ee', icon: ICON, title: 'AI 오피스', webPreferences: { contextIsolation: true, nodeIntegration: false } });
  // 이 PC에서는 비밀번호 입력 없이 바로 들어가도록 토큰을 넣어 준다
  const token = crypto.createHash('sha256').update('ai-office:' + password()).digest('hex');
  win.webContents.on('dom-ready', () => {
    win.webContents.executeJavaScript(`try{if(localStorage.getItem('token')!==${JSON.stringify(token)}){localStorage.setItem('token',${JSON.stringify(token)});location.reload()}}catch(e){}`).catch(() => {});
  });
  win.webContents.setWindowOpenHandler(({ url }) => { shell.openExternal(url); return { action: 'deny' }; });
  win.loadURL(`http://localhost:${PORT}/`);
  let told = false;
  win.on('close', e => {
    if (quitting) return;
    e.preventDefault(); win.hide(); // 창을 닫아도 AI 직원들은 계속 일한다
    if (!told && tray) { told = true; try { tray.displayBalloon({ title: 'AI 오피스', content: '창을 닫아도 직원들은 계속 일해요. 완전히 끄려면 트레이 아이콘 우클릭 → 완전히 종료.' }); } catch {} }
  });
  win.on('closed', () => { win = null; });
}

async function phoneInfo() {
  const list = addresses();
  const text = `주소: ${list.join('  또는  ') || '(네트워크 주소 없음)'}\n비밀번호: ${password()}`;
  const r = await dialog.showMessageBox(win, {
    type: 'info', title: '휴대폰 접속 정보', buttons: ['복사', '닫기'], defaultId: 0,
    message: '휴대폰 앱(또는 브라우저)에 아래 주소를 입력하세요',
    detail: text + '\n\n같은 와이파이면 위 주소 그대로, 밖에서는 Tailscale을 설치하고 100.x 로 시작하는 주소를 쓰세요.',
  });
  if (r.response === 0) clipboard.writeText(text);
}

app.on('window-all-closed', () => { /* 트레이에 남아 계속 실행 */ });
// 자동 업데이트: 서버가 새 버전을 받은 뒤 다시 시작을 요청하면 앱을 재실행한다
process.on('ai-office-restart', () => { quitting = true; const o = process.env.PORTABLE_EXECUTABLE_FILE ? { execPath: process.env.PORTABLE_EXECUTABLE_FILE } : {}; app.relaunch(o); app.exit(0); });
app.on('before-quit', () => { quitting = true; process.emit('SIGTERM'); });
