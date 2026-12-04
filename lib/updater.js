// 자동 업데이트 — 지정한 GitHub 저장소의 update.json(파일 목록+해시)을 보고 새 버전을 DATA/app 에 내려받는다.
// 내려받은 버전은 다음 시작 때 server.js 맨 위의 부트 코드가 불러온다. (Electron 껍데기 자체는 바뀌지 않음)
'use strict';
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const RAW = process.env.UPDATE_RAW_BASE || 'https://raw.githubusercontent.com';
const OK_PATH = /^(server\.js|package\.json|start\.bat|README\.md|lib\/[\w.-]+|scripts\/[\w.-]+|desktop\/[\w.-]+|public\/[\w.-]+(\/[\w.-]+)*)$/;
const cmp = (a, b) => { const x = String(a).split('.').map(Number), y = String(b).split('.').map(Number); for (let i = 0; i < 3; i++) { if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) - (y[i] || 0); } return 0; };
const sha = buf => crypto.createHash('sha256').update(buf).digest('hex');
const validRepo = r => /^[\w.-]{1,40}\/[\w.-]{1,100}$/.test(r || '');

/** 내려받아 둔 버전이 온전한지 검사. 온전하면 그 버전 문자열, 아니면 null */
function verify(dir) {
  try {
    const m = JSON.parse(fs.readFileSync(path.join(dir, 'update.json'), 'utf8'));
    for (const f of m.files) { if (!OK_PATH.test(f.p) || f.p.includes('..')) return null; if (sha(fs.readFileSync(path.join(dir, f.p))) !== f.h) return null; }
    return m.files.some(f => f.p === 'server.js') ? String(m.version) : null;
  } catch { return null; }
}
/**
 * 새 버전 확인 + 내려받기. 반환: { status:'latest'|'downloaded'|'error', version, latest, error }
 */
async function check({ repo, branch = 'main', current, dataDir }) {
  if (!validRepo(repo)) return { status: 'error', error: '업데이트 저장소가 지정되지 않았어요 (예: 내아이디/ai-office)' };
  const base = `${RAW}/${repo}/${encodeURIComponent(branch)}/`;
  const get = async p => { const r = await fetch(base + p.split('/').map(encodeURIComponent).join('/'), { signal: AbortSignal.timeout(30000), cache: 'no-store' }); if (!r.ok) throw new Error(`${p}: HTTP ${r.status}`); return Buffer.from(await r.arrayBuffer()); };
  try {
    const m = JSON.parse((await get('update.json')).toString('utf8'));
    if (!m || !/^\d+\.\d+\.\d+$/.test(m.version) || !Array.isArray(m.files) || m.files.length > 400) throw new Error('update.json 형식이 올바르지 않아요');
    if (cmp(m.version, current) <= 0) return { status: 'latest', version: current, latest: m.version };
    const live = path.join(dataDir, 'app'), tmp = path.join(dataDir, 'app.new');
    if (verify(live) === m.version) return { status: 'downloaded', version: current, latest: m.version };
    fs.rmSync(tmp, { recursive: true, force: true });
    let total = 0;
    for (const f of m.files) {
      if (!OK_PATH.test(f.p) || f.p.includes('..')) throw new Error('허용되지 않는 파일 경로: ' + f.p);
      const buf = await get(f.p); total += buf.length;
      if (total > 30e6) throw new Error('업데이트가 너무 큽니다');
      if (sha(buf) !== f.h) throw new Error('파일 검증 실패: ' + f.p);
      const dst = path.join(tmp, f.p); fs.mkdirSync(path.dirname(dst), { recursive: true }); fs.writeFileSync(dst, buf);
    }
    fs.writeFileSync(path.join(tmp, 'update.json'), JSON.stringify(m));
    fs.rmSync(live, { recursive: true, force: true }); fs.renameSync(tmp, live);
    return { status: 'downloaded', version: current, latest: m.version };
  } catch (e) { return { status: 'error', error: e.name === 'TimeoutError' ? '시간 초과' : String(e.message).slice(0, 200) }; }
}
const DEFAULT_REPO = 'seungui56-glitch/ai-office'; // 따로 정하지 않아도 여기서 새 버전을 받아 온다
module.exports = { check, verify, cmp, validRepo, DEFAULT_REPO };
