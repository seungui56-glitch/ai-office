// 인터넷 어디서나 접속 — Cloudflare 임시 터널(계정 불필요)로 이 PC의 사무실을 밖에서 열 수 있게 한다.
// 터널 주소는 켤 때마다 바뀌므로, 바뀐 주소를 "사무실 아이디"에서 만든 이름의 ntfy 토픽에 올려 두고
// 다른 기기는 아이디만으로 지금 주소를 찾아온다. 공유기 설정·포트 열기·같은 와이파이가 필요 없다.
'use strict';
const fs = require('fs'), path = require('path'), crypto = require('crypto');
const { spawn } = require('child_process');
const NTFY = (process.env.NTFY_BASE || 'https://ntfy.sh').replace(/\/+$/, '');
const DL = process.env.CLOUDFLARED_BASE || 'https://github.com/cloudflare/cloudflared/releases/latest/download/';
const URL_RE = process.env.TUNNEL_URL_RE ? new RegExp(process.env.TUNNEL_URL_RE) : /https:\/\/[a-z0-9-]+\.trycloudflare\.com/;
// 예비 통로: Cloudflare 가 막은 동안에는 Windows 에 들어 있는 ssh 로 localhost.run 을 거쳐 연다 (계정·설치 불필요)
const FB_RE = process.env.TUNNEL_FB_RE ? new RegExp(process.env.TUNNEL_FB_RE) : /https:\/\/[a-z0-9-]+\.lhr\.life/;
const ANY_RE = new RegExp('^(?:' + URL_RE.source + '|' + FB_RE.source + ')$');
function sshBin() {
  if (process.env.SSH_BIN) return process.env.SSH_BIN;
  if (process.platform !== 'win32') return 'ssh';
  const f = path.join(process.env.SystemRoot || 'C:\\Windows', 'System32', 'OpenSSH', 'ssh.exe');
  return fs.existsSync(f) ? f : '';
}
// 사무실 아이디: 사용자가 직접 정한다. 모든 기기(PC·휴대폰 앱)가 같은 규칙으로 다듬고 같은 방식으로 토픽 이름을 만든다.
const READY_RE = new RegExp(process.env.TUNNEL_READY_RE || 'Registered tunnel connection|Connection [0-9a-f-]+ registered'), READY_WAIT = process.env.TUNNEL_READY_RE ? 300 : 6000;
const cleanId = c => String(c || '').trim().toLowerCase();
const isId = c => /^[a-z0-9가-힣_-]{6,30}$/.test(cleanId(c));
const topic = c => 'aioffice-' + crypto.createHash('sha256').update('aioffice-id:' + cleanId(c)).digest('hex').slice(0, 32);

let st = { on: false, status: 'off', url: '', error: '' }, gen = 0, pubTimer = null, hpTimer = null, opts = null;
const alive = async u => { try { return (await fetch(u + '/api/hello', { signal: AbortSignal.timeout(8000), cache: 'no-store' })).ok; } catch { return false; } };
const set = p => { st = { ...st, ...p }; if (opts && opts.onChange) opts.onChange(); };

function binName() {
  const a = { x64: 'amd64', arm64: 'arm64', ia32: '386' }[process.arch];
  if (!a) return null;
  if (process.platform === 'win32') return a === 'arm64' ? 'cloudflared-windows-amd64.exe' : `cloudflared-windows-${a}.exe`;
  if (process.platform === 'linux') return `cloudflared-linux-${a}`;
  return null; // macOS 는 압축 파일로만 배포되어 자동 설치하지 않는다
}
async function ensureBin(dataDir) {
  if (process.env.CLOUDFLARED_BIN) return process.env.CLOUDFLARED_BIN;
  const name = binName(); if (!name) throw new Error('이 운영체제에서는 자동 설치를 지원하지 않아요. cloudflared 를 직접 설치한 뒤 CLOUDFLARED_BIN 으로 경로를 알려 주세요.');
  const dir = path.join(dataDir, 'bin'), file = path.join(dir, process.platform === 'win32' ? 'cloudflared.exe' : 'cloudflared');
  if (fs.existsSync(file) && fs.statSync(file).size > 5e6) return file;
  fs.mkdirSync(dir, { recursive: true });
  const r = await fetch(DL + name, { redirect: 'follow', signal: AbortSignal.timeout(180000) });
  if (!r.ok) throw new Error('터널 프로그램을 내려받지 못했어요 (HTTP ' + r.status + ')');
  const buf = Buffer.from(await r.arrayBuffer());
  if (buf.length < 5e6) throw new Error('터널 프로그램 파일이 올바르지 않아요.');
  fs.writeFileSync(file + '.part', buf); fs.renameSync(file + '.part', file); try { fs.chmodSync(file, 0o755); } catch {}
  return file;
}
async function publish(code, url) {
  try { const r = await fetch(`${NTFY}/${topic(code)}`, { method: 'POST', body: url, headers: { 'Content-Type': 'text/plain', Title: 'AI Office' }, signal: AbortSignal.timeout(15000) }); if (!r.ok) throw new Error('HTTP ' + r.status); if (st.error.startsWith('아이디 등록')) set({ error: '' }); return true; }
  catch (e) { set({ error: '아이디 등록 실패(주소로는 접속 가능): ' + e.message }); return false; }
}
// 왜 끊겼는지 원격에서 볼 수 있게, 연결 프로그램의 마지막 출력 몇 줄을 같은 토픽에 'diag:' 로 남긴다 (경로·IP 는 지운다. 주소 찾기는 이 줄을 무시한다)
const VER = (() => { try { return require('../package.json').version; } catch { return ''; } })();
function diag(code, d) {
  try {
    const log = String(d.log || '').replace(/[A-Za-z]:\\[^\s"']+/g, '<path>').replace(/\/(?:home|Users)\/[^\s"']+/g, '<path>').replace(/\b\d{1,3}(?:\.\d{1,3}){3}\b/g, '<ip>').replace(/\s+/g, ' ').slice(-900);
    fetch(`${NTFY}/${topic(code)}`, { method: 'POST', body: 'diag:' + JSON.stringify({ ...d, log, v: VER, os: process.platform }), headers: { 'Content-Type': 'text/plain' }, signal: AbortSignal.timeout(10000) }).catch(() => {});
  } catch {}
}
/** 사무실 아이디로 지금 터널 주소를 찾는다. 못 찾으면 '' */
async function resolve(code) {
  if (!isId(code)) return '';
  const r = await fetch(`${NTFY}/${topic(code)}/json?poll=1&since=12h`, { signal: AbortSignal.timeout(15000) });
  if (!r.ok) throw new Error('HTTP ' + r.status);
  let url = '';
  for (const line of (await r.text()).split('\n')) { try { const j = JSON.parse(line); const m = j.event === 'message' && String(j.message || '').trim(); if (m === 'off') url = ''; else if (m && ANY_RE.test(m)) url = m; } catch {} }
  return url;
}

/** o: { port, dataDir, code, onChange } */
// 연결 프로그램(cloudflared)은 앱과 따로 살아 있게 띄운다: 앱을 껐다 켜거나 업데이트로 다시 시작해도 같은 주소를 그대로 이어 쓴다.
// (주소를 새로 받을 때마다 Cloudflare 가 횟수를 세고, 너무 잦으면 한동안 막는다 — 429)
const pidAlive = pid => { if (!pid) return false; try { process.kill(pid, 0); return true; } catch (e) { return e.code === 'EPERM'; } };
let curPid = 0, mine = false, SF = '', fbPid = 0, fbUrl = '';
const rd = () => { try { return JSON.parse(fs.readFileSync(SF, 'utf8')) || {}; } catch { return {}; } };
const wr = x => { try { fs.writeFileSync(SF, JSON.stringify(x)); } catch {} };
function start(o) {
  stop(); opts = o; const my = ++gen;
  SF = path.join(o.dataDir, 'tunnel.json'); const LOG = path.join(o.dataDir, 'tunnel.log');
  st = { on: true, status: 'starting', url: '', error: '' }; if (o.onChange) o.onChange();
  const later = (fn, ms) => setTimeout(() => { if (my === gen) fn(); }, ms);
  const pub = async (url, n) => { if (my !== gen || st.url !== url) return; if (!(await publish(o.code, url)) && n < 30) later(() => pub(url, n + 1), 60000); };
  const goOn = url => { if (url !== fbUrl) fbKill(); set({ status: 'on', url, error: '' }); pub(url, 0); clearInterval(pubTimer); pubTimer = setInterval(() => st.url && publish(o.code, st.url), 3600e3); };
  // ── 예비 통로 ──
  const FLOG = path.join(o.dataDir, 'tunnel2.log'); let fbBusy = false, fbFails = 0, fbNext = 0;
  const fbKill = () => { if (fbPid) { try { process.kill(fbPid); } catch {} } fbPid = 0; fbUrl = ''; wr({ ...rd(), fbPid: 0, fbUrl: '' }); };
  const fbWatch = async (pid, n = 0, bad = 0) => { if (my !== gen || fbPid !== pid) return;
    if (pidAlive(pid) && n && n % 100 === 0) { bad = (await alive(fbUrl)) ? 0 : bad + 1; if (my !== gen || fbPid !== pid) return; if (bad >= 3) try { process.kill(pid); } catch {} } // 5분마다 실제로 열리는지 확인
    if (pidAlive(pid)) return later(() => fbWatch(pid, n + 1, bad), 3000);
    const was = fbUrl; fbPid = 0; fbUrl = ''; wr({ ...rd(), fbPid: 0, fbUrl: '' }); if (was && st.url === was) set({ status: 'starting', url: '' }); };
  const fbStart = async () => {
    if (fbBusy || (fbPid && pidAlive(fbPid)) || Date.now() < fbNext) return; fbBusy = true;
    try {
      const s0 = rd();
      if (s0.fbPid && pidAlive(s0.fbPid)) { // 지난번에 띄운 것이 살아 있으면 이어 쓴다
        if (s0.fbUrl && await alive(s0.fbUrl)) { if (my !== gen) return; fbPid = s0.fbPid; fbUrl = s0.fbUrl; goOn(fbUrl); return fbWatch(fbPid); }
        try { process.kill(s0.fbPid); } catch {}
      }
      if (my !== gen) return;
      const ssh = sshBin(); if (!ssh) { fbNext = Infinity; return diag(o.code, { ev: 'fb-nossh' }); }
      fs.writeFileSync(FLOG, ''); const fd = fs.openSync(FLOG, 'a');
      const p = spawn(ssh, ['-T', '-o', 'StrictHostKeyChecking=accept-new', '-o', 'UserKnownHostsFile=' + path.join(o.dataDir, 'known_hosts'), '-o', 'ServerAliveInterval=30', '-o', 'ExitOnForwardFailure=yes', '-R', '80:localhost:' + o.port, 'nokey@localhost.run'], { detached: true, windowsHide: true, stdio: ['ignore', fd, fd] });
      let dead = false; p.on('error', () => { dead = true; }); p.on('exit', () => { dead = true; }); p.unref(); fs.closeSync(fd);
      const pid = p.pid || 0; let url = '', log = '';
      for (let n = 0; n < 40 && pid && !dead && my === gen && !url; n++) { await new Promise(r => setTimeout(r, 750)); try { log = fs.readFileSync(FLOG, 'utf8').slice(-4000); } catch {} const m = FB_RE.exec(log); if (m) url = m[0]; }
      let ok = false; for (let n = 0; n < 6 && url && !dead && my === gen && !ok; n++) { ok = await alive(url); if (!ok) await new Promise(r => setTimeout(r, 2000)); }
      if (my !== gen) { try { process.kill(pid); } catch {} return; }
      if (!ok) { try { process.kill(pid); } catch {} fbFails++; fbNext = Date.now() + Math.min(600, 60 * 2 ** (fbFails - 1)) * 1000; return diag(o.code, { ev: 'fb-fail', url: !!url, dead, log: log.slice(-600) }); }
      fbFails = 0; fbPid = pid; fbUrl = url; wr({ ...rd(), fbPid: pid, fbUrl: url }); diag(o.code, { ev: 'fb-on' });
      if (st.status !== 'on') goOn(url); // 그사이 본래 통로가 열렸으면 그쪽을 쓴다
      else fbKill();
      fbWatch(pid);
    } catch (e) { fbFails++; fbNext = Date.now() + 120000; diag(o.code, { ev: 'fb-err', log: String(e.message) }); }
    finally { fbBusy = false; }
  };
  (async () => {
    let bin; try { bin = await ensureBin(o.dataDir); } catch (e) { if (my === gen) set({ status: 'error', error: e.message }); return; }
    if (my !== gen) return;
    let proto = rd().proto === 'quic' ? 'quic' : 'http2', fails = 0;
    // 로그 파일을 따라 읽으며 주소 → "연결 등록됨" 신호를 기다리고, 프로세스가 끝났는지도 본다
    const follow = (pid, url, ready, fromEnd, gone) => {
      curPid = pid; const t0 = Date.now(); let pos = 0, buf = '', tail = '', urlAt = 0, gaveUp = false, bad = 0, lastCheck = Date.now();
      if (fromEnd) try { pos = fs.statSync(LOG).size; } catch {}
      const tick = async () => {
        try { const sz = fs.statSync(LOG).size; if (sz > pos) { const b = Buffer.alloc(Math.min(sz - pos, 65536)), f = fs.openSync(LOG, 'r'); fs.readSync(f, b, 0, b.length, pos); fs.closeSync(f); pos += b.length; const d = b.toString(); tail = (tail + d).slice(-1500);
          if (!ready) { buf = (buf + d).slice(-20000);
            if (!url) { const m = URL_RE.exec(buf); if (m) { url = m[0]; urlAt = Date.now(); if (!fbUrl) set({ status: 'starting', url, error: '' }); } }
            if (url && READY_RE.test(buf)) { ready = true; wr({ ...rd(), pid, port: o.port, url, proto, coolUntil: 0, coolN: 0 }); later(() => { if (pidAlive(pid)) goOn(url); }, READY_WAIT); } } } } catch {}
        if (!ready && url && !gaveUp && Date.now() - urlAt > 60000) { gaveUp = true; set({ error: '인터넷 연결 통로가 열리지 않아 다른 방식으로 다시 시도하는 중… (방화벽·보안 프로그램이 cloudflared 를 막고 있지 않은지 확인하세요)' }); try { process.kill(pid); } catch {} }
        // 열려 있는 동안 5분마다 실제로 열리는지 확인: 세 번 연속 안 열리면 새로 연다
        if (ready && Date.now() - lastCheck > 300000) { lastCheck = Date.now(); bad = (await alive(url)) ? 0 : bad + 1; if (my !== gen) return; if (bad >= 3) { if (mine) try { process.kill(pid); } catch {} else { curPid = 0; wr({ ...rd(), pid: 0, url: '' }); diag(o.code, { ev: 'dead', proto, up: Math.round((Date.now() - t0) / 1000) }); return run(); } } }
        if (pidAlive(pid) && !(gone && gone())) return later(tick, 700);
        const up = Math.round((Date.now() - t0) / 1000), limited = /status 429|Too Many Requests/i.test(tail), s0 = rd();
        if (!ready) proto = proto === 'http2' && !limited ? 'quic' : limited ? proto : 'http2';
        fails = up > 300 ? 0 : fails + 1;
        // 막혔으면 30분 → 1시간 → 2시간 쉬었다가 다시 (쉬는 시간은 파일에 적어 두어 앱을 다시 켜도 지킨다)
        const coolN = limited ? Math.min((s0.coolN || 0) + 1, 3) : 0, wait = limited ? 900 * 2 ** coolN : Math.min(300, 5 * 2 ** Math.min(fails - 1, 6));
        curPid = 0; wr({ ...rd(), proto, pid: 0, url: '', coolN, coolUntil: limited ? Date.now() + wait * 1000 : 0 });
        diag(o.code, { ev: gaveUp ? 'giveup' : 'exit', proto, ready, up, wait, log: tail });
        if (!(fbUrl && st.url === fbUrl)) set({ status: 'starting', url: '', error: limited ? '' : gaveUp ? st.error : `인터넷 연결이 끊겨 ${wait}초 뒤 다시 연결합니다…` });
        later(run, limited ? 0 : wait * 1000);
      };
      later(tick, 300);
    };
    const run = () => {
      const s0 = rd();
      if (s0.coolUntil > Date.now()) { // Cloudflare 가 막은 동안에는 새 주소를 청하지 않는다 (청할수록 더 오래 막힌다)
        if (!(fbPid && fbUrl)) set({ status: 'starting', url: '', error: `연결 주소를 너무 자주 받아 Cloudflare 가 잠시 막았어요. 약 ${Math.ceil((s0.coolUntil - Date.now()) / 60000)}분 뒤 자동으로 다시 연결합니다. (그동안은 예비 통로로 연결을 시도해요)` });
        if (fbPid && fbUrl && pidAlive(fbPid)) { if (st.url !== fbUrl || st.status !== 'on') goOn(fbUrl); } else fbStart(); // 막힌 동안은 예비 통로로 연다
        return later(run, Math.min(s0.coolUntil - Date.now() + 1000, 20000));
      }
      let p; try { fs.writeFileSync(LOG, ''); const fd = fs.openSync(LOG, 'a'); p = spawn(bin, ['tunnel', '--no-autoupdate', '--protocol', proto, '--url', 'http://localhost:' + o.port], { detached: true, windowsHide: true, stdio: ['ignore', fd, fd] }); p.on('error', () => {}); p.on('exit', () => { p.dead = true; }); p.unref(); fs.closeSync(fd); }
      catch (e) { set({ status: 'error', error: '터널을 시작하지 못했어요: ' + e.message }); return; }
      if (!p.pid) { set({ status: 'error', error: '터널을 시작하지 못했어요.' }); return later(run, 60000); }
      mine = true; wr({ ...s0, pid: p.pid, port: o.port, url: '', proto }); follow(p.pid, '', false, false, () => p.dead);
    };
    // 지난번에 띄워 둔 연결이 아직 살아 있으면 그대로 이어 쓴다
    const s0 = rd();
    if (s0.pid && s0.url && s0.port === o.port && pidAlive(s0.pid) && URL_RE.test(s0.url)) {
      let ok = false; for (let n = 0; n < 3 && !ok && my === gen; n++) { ok = await alive(s0.url); if (!ok) await new Promise(r => setTimeout(r, 2500)); }
      if (my !== gen) return;
      if (ok) { mine = false; set({ status: 'starting', url: s0.url, error: '' }); goOn(s0.url); return follow(s0.pid, s0.url, true, true); }
    }
    if (s0.pid && pidAlive(s0.pid)) try { process.kill(s0.pid); } catch {} // 이어 쓰지 못한 예전 연결은 남겨 두지 않는다
    run();
  })();
}
/** kill=true 면 연결 프로그램도 끈다(연동을 끌 때). 기본은 앱만 떨어지고 연결은 살려 둔다 */
function stop(kill) {
  gen++; clearInterval(pubTimer); pubTimer = null;
  if (st.url && opts && opts.code) fetch(`${NTFY}/${topic(opts.code)}`, { method: 'POST', body: 'off', signal: AbortSignal.timeout(5000) }).catch(() => {});
  if (kill) { if (curPid) try { process.kill(curPid); } catch {} const s = SF ? rd() : {}; for (const p of [fbPid, s.fbPid, s.pid]) if (p) try { process.kill(p); } catch {} if (SF) wr({ ...s, pid: 0, url: '', fbPid: 0, fbUrl: '' }); }
  fbPid = 0; fbUrl = '';
  curPid = 0; st = { on: false, status: 'off', url: '', error: '' };
}
const status = () => st;
module.exports = { start, stop, status, resolve, isId, cleanId, alive };
