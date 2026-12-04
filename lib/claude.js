// Claude Code 실행 파일 찾기 — 본사 서버와, 일꾼으로 붙는 다른 PC의 앱이 함께 쓴다
'use strict';
const fs = require('fs'), path = require('path'), os = require('os');
const { spawnSync } = require('child_process');
const hasClaude = () => { try { return spawnSync(process.platform === 'win32' ? 'where' : 'which', ['claude']).status === 0; } catch { return false; } };
// PATH 에 없으면(앱을 아이콘으로 켜면 PATH 가 다를 수 있음) 흔한 설치 위치를 직접 본다. 못 찾으면 ''
const findClaude = () => {
  if (hasClaude()) return 'claude';
  const H = os.homedir(), w = process.platform === 'win32', A = process.env.APPDATA || path.join(H, 'AppData', 'Roaming');
  const c = w ? [path.join(H, '.local', 'bin', 'claude.exe'), path.join(A, 'npm', 'claude.cmd'), path.join(H, '.claude', 'local', 'claude.exe')] : [path.join(H, '.local', 'bin', 'claude'), path.join(H, '.claude', 'local', 'claude'), '/usr/local/bin/claude', '/opt/homebrew/bin/claude'];
  const f = c.find(x => { try { return fs.existsSync(x); } catch { return false; } });
  return f ? (w && /\s/.test(f) ? '"' + f + '"' : f) : '';
};
module.exports = { findClaude, hasClaude };
