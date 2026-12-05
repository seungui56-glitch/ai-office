// 인터넷 어디서나 접속 — Cloudflare 임시 터널(계정 불필요)로 이 PC의 사무실을 밖에서 열 수 있게 한다.
// 터널 주소는 켤 때마다 바뀌므로, 바뀐 주소를 "사무실 아이디"에서 만든 이름의 ntfy 토픽에 올려 두고
// 다른 기기는 아이디만으로 지금 주소를 찾아온다. 공유기 설정·포트 열기·같은 와이파이가 필요 없다.
'use strict';
const fs = require('fs'), path = require('path'), crypto = require('crypto');
const { spawn } = require('child_process');
const NTFY = (process.env.NTFY_BASE || 'https://ntfy.sh').replace(/\/+$/, '');
const DL = process.env.CLOUDFLARED_BASE || 'https://github.com/cloudflare/cloudflared/releases/latest/download/';
const URL_RE = process.env.TUNNEL_URL_RE ? new RegExp(process.env.TUNNEL_URL_RE) : /https:\/\/[a-z0-9-]+\.trycloudflare\.com/;
// 사무실 아이디: 사용자가 직접 정한다. 모든 기기(PC·휴대폰 앱)가 같은 규칙으로 다듬고 같은 방식으로 토픽 이름을 만든다.
const READY_RE = new RegExp(process.env.TUNNEL_READY_RE || 'Registered tunnel connection|Connection [0-9a-f-]+ registered'), READY_WAIT = process.env.TUNNEL_READY_RE ? 300 : 6000;
const cleanId = c => String(c || '').trim().toLowerCase();
const isId = c => /^[a-z0-9가-힣_-]{6,30}$/.test(cleanId(c));
const topic = c => 'aioffice-' + crypto.createHash('sha256').update('aioffice-id:' + cleanId(c)).digest('hex').slice(0, 32);

let st = { on: false, status: 'off', url: '', error: '' }, proc = null, gen = 0, pubTimer = null, hpTimer = null, opts = null;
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
  for (const line of (await r.text()).split('\n')) { try { const j = JSON.parse(line); const m = j.event === 'message' && String(j.message || '').trim(); if (m === 'off') url = ''; else if (m && new RegExp('^' + URL_RE.source + '$').test(m)) url = m; } catch {} }
  return url;
}

/** o: { port, dataDir, code, onChange } */
function start(o) {
  stop(); opts = o; const my = ++gen;
  st = { on: true, status: 'starting', url: '', error: '' }; if (o.onChange) o.onChange();
  (async () => {
    let bin; try { bin = await ensureBin(o.dataDir); } catch (e) { if (my === gen) set({ status: 'error', error: e.message }); return; }
    if (my !== gen) return;
    // 연결 방식: 회사·공유기에서 UDP 를 막으면 기본 방식(quic)은 주소만 나오고 열리지 않는다(Error 1033) — http2 로 먼저 열고, 한 번도 못 열었을 때만 다른 방식으로 바꾼다.
    // 자꾸 끊기면 점점 천천히 다시 시도한다 (너무 자주 새 주소를 받으면 Cloudflare 가 한동안 막는다).
    let proto = 'http2', fails = 0;
    const run = () => {
      if (my !== gen) return;
      let p; try { p = spawn(bin, ['tunnel', '--no-autoupdate', '--protocol', proto, '--url', 'http://localhost:' + o.port], { windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] }); }
      catch (e) { set({ status: 'error', error: '터널을 시작하지 못했어요: ' + e.message }); return; }
      proc = p; let buf = '', tail = ''; const t0 = Date.now();
      // 주소가 찍힌 직후에는 아직 열리지 않는다(Error 1033). cloudflared 가 "연결 등록됨"을 알릴 때까지 기다렸다가 아이디에 올린다.
      let url = '', ready = false, giveUp = null, gaveUp = false;
      const pub = async n => { if (my !== gen || st.url !== url) return; if (!(await publish(o.code, url)) && n < 30) setTimeout(() => pub(n + 1), 60000); };
      const onData = d => {
        tail = (tail + d).slice(-1500);
        if (my !== gen || ready) return; buf = (buf + d).slice(-20000);
        if (!url) { const m = URL_RE.exec(buf); if (!m) return; url = m[0]; set({ status: 'starting', url, error: '' });
          giveUp = setTimeout(() => { if (my !== gen || ready || proc !== p) return; gaveUp = true; set({ error: '인터넷 연결 통로가 열리지 않아 다른 방식으로 다시 시도하는 중… (방화벽·보안 프로그램이 cloudflared 를 막고 있지 않은지 확인하세요)' }); try { p.kill(); } catch {} }, 60000); }
        if (READY_RE.test(buf)) { ready = true; clearTimeout(giveUp);
          setTimeout(() => { if (my !== gen || proc !== p) return; set({ status: 'on', error: '' }); pub(0); clearInterval(pubTimer); pubTimer = setInterval(() => st.url && publish(o.code, st.url), 3600e3); }, READY_WAIT); }
      };
      p.stdout.on('data', onData); p.stderr.on('data', onData);
      p.on('error', e => { if (my === gen) set({ status: 'error', error: '터널을 시작하지 못했어요: ' + e.message }); });
      p.on('exit', code => {
        clearTimeout(giveUp); if (proc === p) proc = null; if (my !== gen) return;
        const up = Math.round((Date.now() - t0) / 1000), limited = /429|Too Many Requests|rate.?limit/i.test(tail);
        if (!ready) proto = proto === 'http2' ? 'quic' : 'http2';
        fails = up > 300 ? 0 : fails + 1;
        const wait = limited ? 600 : Math.min(300, 5 * 2 ** Math.min(fails - 1, 6));
        diag(o.code, { ev: gaveUp ? 'giveup' : 'exit', code, proto, ready, up, wait, log: tail });
        set({ status: 'starting', url: '', error: limited ? '연결 주소를 너무 자주 받아 Cloudflare 가 잠시 막았어요. 10분 뒤 자동으로 다시 시도합니다.' : gaveUp ? st.error : `인터넷 연결이 끊겨 ${wait}초 뒤 다시 연결합니다…` });
        setTimeout(run, wait * 1000);
      });
    };
    run();
  })();
}
function stop() { gen++; clearInterval(pubTimer); pubTimer = null; clearInterval(hpTimer); hpTimer = null; if (st.url && opts && opts.code) fetch(`${NTFY}/${topic(opts.code)}`, { method: 'POST', body: 'off', signal: AbortSignal.timeout(5000) }).catch(() => {}); if (proc) { try { proc.kill(); } catch {} proc = null; } st = { on: false, status: 'off', url: '', error: '' }; }
const status = () => st;
process.on('exit', () => { if (proc) try { proc.kill(); } catch {} });
module.exports = { start, stop, status, resolve, isId, cleanId, alive };
