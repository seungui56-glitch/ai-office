// 인터넷 어디서나 접속 — Cloudflare 임시 터널(계정 불필요)로 이 PC의 사무실을 밖에서 열 수 있게 한다.
// 터널 주소는 켤 때마다 바뀌므로, 바뀐 주소를 "사무실 코드" 이름의 ntfy 토픽에 올려 두고
// 다른 기기는 코드만으로 지금 주소를 찾아온다. 공유기 설정·포트 열기·같은 와이파이가 필요 없다.
'use strict';
const fs = require('fs'), path = require('path'), crypto = require('crypto');
const { spawn } = require('child_process');
const NTFY = (process.env.NTFY_BASE || 'https://ntfy.sh').replace(/\/+$/, '');
const DL = process.env.CLOUDFLARED_BASE || 'https://github.com/cloudflare/cloudflared/releases/latest/download/';
const URL_RE = process.env.TUNNEL_URL_RE ? new RegExp(process.env.TUNNEL_URL_RE) : /https:\/\/[a-z0-9-]+\.trycloudflare\.com/;
const ABC = 'abcdefghjkmnpqrstuvwxyz23456789'; // 헷갈리는 글자(i, l, o, 0, 1) 제외
const newCode = () => { const b = crypto.randomBytes(12); let s = ''; for (let i = 0; i < 12; i++) s += ABC[b[i] % ABC.length] + (i === 3 || i === 7 ? '-' : ''); return s; };
const cleanCode = c => String(c || '').toLowerCase().replace(/[^a-z0-9]/g, '');
const isCode = c => /^[a-z2-9]{12}$/.test(cleanCode(c)) && !/[.:/]/.test(String(c));
const topic = c => 'aioffice-' + cleanCode(c);

let st = { on: false, status: 'off', url: '', error: '' }, proc = null, gen = 0, pubTimer = null, opts = null;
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
  try { const r = await fetch(`${NTFY}/${topic(code)}`, { method: 'POST', body: url, headers: { 'Content-Type': 'text/plain', Title: 'AI Office' }, signal: AbortSignal.timeout(15000) }); if (!r.ok) throw new Error('HTTP ' + r.status); if (st.error.startsWith('코드 등록')) set({ error: '' }); return true; }
  catch (e) { set({ error: '코드 등록 실패(주소로는 접속 가능): ' + e.message }); return false; }
}
/** 사무실 코드로 지금 터널 주소를 찾는다. 못 찾으면 '' */
async function resolve(code) {
  if (!isCode(code)) return '';
  const r = await fetch(`${NTFY}/${topic(code)}/json?poll=1&since=12h`, { signal: AbortSignal.timeout(15000) });
  if (!r.ok) throw new Error('HTTP ' + r.status);
  let url = '';
  for (const line of (await r.text()).split('\n')) { try { const j = JSON.parse(line); const m = j.event === 'message' && String(j.message || '').trim(); if (m && new RegExp('^' + URL_RE.source + '$').test(m)) url = m; } catch {} }
  return url;
}

/** o: { port, dataDir, code, onChange } */
function start(o) {
  stop(); opts = o; const my = ++gen;
  st = { on: true, status: 'starting', url: '', error: '' }; if (o.onChange) o.onChange();
  (async () => {
    let bin; try { bin = await ensureBin(o.dataDir); } catch (e) { if (my === gen) set({ status: 'error', error: e.message }); return; }
    if (my !== gen) return;
    const run = () => {
      if (my !== gen) return;
      let p; try { p = spawn(bin, ['tunnel', '--no-autoupdate', '--url', 'http://localhost:' + o.port], { windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] }); }
      catch (e) { set({ status: 'error', error: '터널을 시작하지 못했어요: ' + e.message }); return; }
      proc = p; let buf = '';
      const onData = d => { if (my !== gen || st.url) return; buf = (buf + d).slice(-8000); const m = URL_RE.exec(buf); if (m) { set({ status: 'on', url: m[0], error: '' }); publish(o.code, m[0]); clearInterval(pubTimer); pubTimer = setInterval(() => st.url && publish(o.code, st.url), 3 * 3600e3); } };
      p.stdout.on('data', onData); p.stderr.on('data', onData);
      p.on('error', e => { if (my === gen) set({ status: 'error', error: '터널을 시작하지 못했어요: ' + e.message }); });
      p.on('exit', () => { if (proc === p) proc = null; if (my !== gen) return; set({ status: 'starting', url: '', error: '터널이 끊겨 다시 연결하는 중…' }); setTimeout(run, 15000); });
    };
    run();
  })();
}
function stop() { gen++; clearInterval(pubTimer); pubTimer = null; if (proc) { try { proc.kill(); } catch {} proc = null; } st = { on: false, status: 'off', url: '', error: '' }; }
const status = () => st;
process.on('exit', () => { if (proc) try { proc.kill(); } catch {} });
module.exports = { start, stop, status, resolve, newCode, isCode, cleanCode };
