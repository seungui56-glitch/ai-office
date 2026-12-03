// 공개 에이전트 모음(모두 MIT)에서 이름·설명만 뽑아 lib/catalog.json 을 만든다. 본문은 실행 중에 GitHub에서 내려받는다.
// 사용: node scripts/build-catalog.js <저장소들을 clone 해 둔 폴더>
'use strict';
const fs = require('fs'), path = require('path');
const BASE = process.argv[2];
const REPOS = [
  { repo: 'msitarzewski/agency-agents', dir: 'msitarzewski_agency-agents', license: 'MIT', pick: p => /^[a-z-]+\/[^/]+\.md$/.test(p) && !/^(integrations|examples|scripts)\//.test(p) },
  { repo: 'VoltAgent/awesome-claude-code-subagents', dir: 'VoltAgent_awesome-claude-code-subagents', license: 'MIT', pick: p => /^categories\/[^/]+\/[^/]+\.md$/.test(p) && !/README\.md$/i.test(p) },
  { repo: 'wshobson/agents', dir: 'wshobson_agents', license: 'MIT', pick: p => /^plugins\/[^/]+\/agents\/[^/]+\.md$/.test(p) },
];
const walk = (d, rel = '') => fs.readdirSync(path.join(d, rel), { withFileTypes: true }).flatMap(e => e.name.startsWith('.') ? [] : e.isDirectory() ? walk(d, path.posix.join(rel, e.name)) : [path.posix.join(rel, e.name)]);
const items = [], seen = new Set();
REPOS.forEach((R, ri) => {
  const root = path.join(BASE, R.dir);
  for (const p of walk(root).filter(R.pick).sort()) {
    const txt = fs.readFileSync(path.join(root, p), 'utf8'); const fm = /^---\r?\n([\s\S]*?)\r?\n---/.exec(txt); if (!fm) continue;
    const get = k => { const m = new RegExp('^' + k + ':\\s*(.*)$', 'm').exec(fm[1]); return m ? m[1].trim().replace(/^["']|["']$/g, '') : ''; };
    const name = get('name') || path.basename(p, '.md'), desc = get('description').replace(/\\n[\s\S]*$/, '').replace(/<example>[\s\S]*$/, '').replace(/\s+/g, ' ').slice(0, 220);
    const key = name.toLowerCase().replace(/[^a-z0-9]+/g, '-'), base = path.basename(p, '.md').toLowerCase(); if (seen.has(key) || seen.has(base)) continue; seen.add(key); seen.add(base);
    const shown = ri === 2 ? base : name; // wshobson 은 플러그인 접두어가 붙어 있어 파일 이름을 쓴다
    items.push({ n: shown, d: desc, r: ri, p });
  }
});
const out = { built: new Date().toISOString().slice(0, 10), repos: REPOS.map(({ repo, license }) => ({ repo, license })), items };
fs.writeFileSync(path.join(__dirname, '..', 'lib', 'catalog.json'), JSON.stringify(out));
console.log(items.length, 'agents');
