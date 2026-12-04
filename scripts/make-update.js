// 배포용 update.json 만들기 — 저장소에 올리기 전에 실행: node scripts/make-update.js
'use strict';
const fs = require('fs'), path = require('path'), crypto = require('crypto');
const ROOT = path.join(__dirname, '..');
const walk = rel => fs.readdirSync(path.join(ROOT, rel), { withFileTypes: true }).flatMap(e => e.isDirectory() ? walk(rel + '/' + e.name) : [rel + '/' + e.name]);
const list = ['server.js', 'package.json', 'start.bat', 'README.md', ...walk('lib'), ...walk('public'), ...walk('scripts'), ...walk('desktop')];
const files = list.map(p => { const b = fs.readFileSync(path.join(ROOT, p)); return { p, h: crypto.createHash('sha256').update(b).digest('hex'), n: b.length }; });
const version = require('../package.json').version;
fs.writeFileSync(path.join(ROOT, 'update.json'), JSON.stringify({ version, files }, null, 1));
console.log('update.json', version, files.length, 'files');
