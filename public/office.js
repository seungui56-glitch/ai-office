// 도트 사무실 렌더러 — 스프라이트는 전부 코드로 직접 그린 오리지널
'use strict';
(() => {
  const W = 480, H = 320;
  const HAIR = ['#8a5a44', '#3b3350', '#f6c95c', '#ff8fb1', '#7fc4ff', '#b9a0ff', '#6fd3a8', '#ff9f5a'];
  const CLOTH = ['#ff8fb1', '#6fbdfc', '#7fdcb8', '#ffd166', '#b9a0ff', '#ff9f5a', '#f7f3ea', '#6d7fe8'];
  const STYLES = ['단발', '고양이', '똥머리', '긴머리', '안테나'];
  const OUT = '#4a3340';
  const shade = (hex, k) => {
    const n = parseInt(hex.slice(1), 16);
    const f = v => Math.max(0, Math.min(255, Math.round(k > 0 ? v + (255 - v) * k : v * (1 + k))));
    return `rgb(${f(n >> 16)},${f((n >> 8) & 255)},${f(n & 255)})`;
  };

  // 16 x 20 치비 캐릭터 (머리 크고 눈 큰 2등신)
  const BASE = [
    '....oooooooo....',
    '..oohhhhhhhhoo..',
    '.ohhhHHHhhhhhho.',
    '.ohhHHhhhhhhhho.',
    'ohhhhhhhhhhhhhho',
    'ohhhhshhhhshhhho',
    'ohhssssssssssHho',
    'ohssssssssssssho',
    'ohssssssssssssho',
    '.osssssssssssso.',
    '.osssssssssssso.',
    '..oossssssssoo..',
    '...occcccccco...',
    '..osccccccccso..',
    '..osccCCCCccso..',
    '...occcccccco...',
    '...oppppppppo...',
    '...oppo..oppo...',
    '...offo..offo...',
    '....oo....oo....',
  ];
  const put = (rows, y, x, s) => { rows[y] = rows[y].slice(0, x) + s + rows[y].slice(x + s.length); };
  function buildRows(style, frame) {
    const r = ['................', '................', ...BASE];
    const o = 2; // 머리 위 장식용 2줄
    // 얼굴
    if (frame === 'sleep' || frame === 'blink') { put(r, o + 8, 3, 'ee'); put(r, o + 8, 11, 'ee'); }
    else if (frame === 'happy') { put(r, o + 7, 4, 'e'); put(r, o + 8, 3, 'e'); put(r, o + 8, 5, 'e'); put(r, o + 7, 11, 'e'); put(r, o + 8, 10, 'e'); put(r, o + 8, 12, 'e'); }
    else { put(r, o + 7, 3, 'ew'); put(r, o + 8, 3, 'ee'); put(r, o + 7, 11, 'we'); put(r, o + 8, 11, 'ee'); }
    put(r, o + 9, 2, 'bb'); put(r, o + 9, 12, 'bb');
    put(r, o + 10, 7, frame === 'happy' ? 'mm' : frame === 'sleep' ? 'o.'.replace('.', 's') : 'mm');
    if (frame === 'happy') put(r, o + 9, 7, 'mm');
    // 다리
    if (frame === 'walk1') { put(r, o + 18, 3, '.oo.'); put(r, o + 17, 3, 'offo'); put(r, o + 19, 3, '....'); }
    if (frame === 'walk2') { put(r, o + 18, 9, '.oo.'); put(r, o + 17, 9, 'offo'); put(r, o + 19, 9, '....'); }
    // 머리 스타일
    if (style === 1) { put(r, 0, 1, 'oo'); put(r, 0, 13, 'oo'); put(r, 1, 0, 'ohbo'); put(r, 1, 12, 'obho'); put(r, 2, 0, 'ohhho'); put(r, 2, 11, 'ohhho'); put(r, 3, 1, 'ohh'); put(r, 3, 12, 'hho'); }
    if (style === 2) { put(r, 0, 6, 'oooo'); put(r, 1, 5, 'ohHhho'); put(r, 2, 4, 'oohhhhoo'); }
    if (style === 3) { put(r, o + 9, 0, 'oh'); put(r, o + 9, 14, 'ho'); put(r, o + 10, 0, 'oh'); put(r, o + 10, 14, 'ho'); put(r, o + 11, 0, 'ohoo'); put(r, o + 11, 12, 'ooho'); put(r, o + 12, 0, 'ohh'); put(r, o + 12, 13, 'hho'); put(r, o + 13, 0, '.oo'); put(r, o + 13, 13, 'oo.'); }
    if (style === 4) { put(r, 0, 6, 'oyyo'); put(r, 1, 6, 'oyyo'); put(r, 2, 7, 'oo'); }
    return r;
  }
  const spriteCache = new Map();
  function sprite(look, frame) {
    const key = `${look.hair}|${look.cloth}|${look.style}|${frame}`;
    if (spriteCache.has(key)) return spriteCache.get(key);
    const hair = HAIR[Math.abs(look.hair) % HAIR.length], cloth = CLOTH[Math.abs(look.cloth) % CLOTH.length];
    const pal = { o: OUT, h: hair, H: shade(hair, 0.35), s: '#ffe3cf', e: '#3d2b3d', w: '#ffffff', b: '#ff9db0', m: '#e0607a', c: cloth, C: shade(cloth, 0.4), p: '#7b88b8', f: '#5a4250', y: '#ffe066' };
    const rows = buildRows(Math.abs(look.style) % STYLES.length, frame);
    const c = document.createElement('canvas'); c.width = 16; c.height = rows.length;
    const g = c.getContext('2d');
    rows.forEach((row, y) => { for (let x = 0; x < 16; x++) { const col = pal[row[x]]; if (col) { g.fillStyle = col; g.fillRect(x, y, 1, 1); } } });
    spriteCache.set(key, c); return c;
  }
  function avatarURL(look) {
    const s = sprite(look, 'stand'), c = document.createElement('canvas'); c.width = 64; c.height = 64;
    const g = c.getContext('2d'); g.imageSmoothingEnabled = false; g.drawImage(s, 0, 0, 16, 16, 0, 0, 64, 64); return c.toDataURL();
  }

  const CAT = ['.o......o.', 'oko....oko', 'okkooookko', 'okkkkkkkko', 'okekkkkeko', 'okbkppkbko', '.okkkkkko.', '.okkkkkkoo', '.okkkkkkok', '..oo..oo.o'];
  let catC;
  function catSprite() {
    if (catC) return catC;
    catC = document.createElement('canvas'); catC.width = 10; catC.height = 10; const g = catC.getContext('2d');
    const pal = { o: OUT, k: '#fff6ea', e: '#3d2b3d', p: '#ff8fb1', b: '#ffc2cf' };
    CAT.forEach((row, y) => { for (let x = 0; x < 10; x++) if (pal[row[x]]) { g.fillStyle = pal[row[x]]; g.fillRect(x, y, 1, 1); } });
    return catC;
  }

  const BOT = ['..o..o..', '.oooooo.', 'okkkkkko', 'okekkeko', 'okkkkkko', '.oooooo.', '.okaako.', '.oooooo.'];
  const botC = new Map();
  function botSprite(col) {
    if (botC.has(col)) return botC.get(col);
    const c = document.createElement('canvas'); c.width = 8; c.height = 8; const g2 = c.getContext('2d');
    const pal = { o: OUT, k: '#f4f7ff', e: '#3d2b3d', a: col };
    BOT.forEach((row, y) => { for (let x = 0; x < 8; x++) if (pal[row[x]]) { g2.fillStyle = pal[row[x]]; g2.fillRect(x, y, 1, 1); } });
    botC.set(col, c); return c;
  }
  const MEET = [[372, 188], [438, 188], [405, 216], [405, 152]];
  const IDLE_SAY = ['☕ 커피 한 잔', '🧘 스트레칭', '🐱 야옹이 어딨지', '🍪 간식 타임', '🎵 흥얼흥얼', '💭 다음 일 구상 중', '🌿 화분 물 주기'];
  const confetti = [];

  // ── 배치 ──
  const DESKS = []; for (let r = 0; r < 2; r++) for (let c = 0; c < 4; c++) DESKS.push({ x: 18 + c * 80, y: 132 + r * 112, walkY: r ? 204 : 100 });
  const BEANS = [[356, 256], [398, 264], [440, 256], [372, 296], [414, 302], [452, 292], [372, 128], [410, 128]];
  const BEANCOL = ['#ffb3c7', '#a8dcff', '#b8f0d2', '#ffe199', '#d3c4ff', '#ffc9a3'];
  const WANDER = [[362, 186], [424, 204], [452, 150], [398, 204], [60, 204], [150, 204], [240, 204], [300, 204], [90, 314], [200, 314], [300, 314], [440, 132]];
  const CORR = 334;

  let canvas, g, overlay, state = null, ents = new Map(), t0 = performance.now(), last = 0, onPick = () => {};
  const cat = { x: 300, y: 314, tx: 300, ty: 314, wait: 3, flip: false };
  const R = (x, y, w, h, c) => { g.fillStyle = c; g.fillRect(Math.round(x), Math.round(y), w, h); };
  const box = (x, y, w, h, fill, line = OUT) => { R(x, y, w, h, line); R(x + 1, y + 1, w - 2, h - 2, fill); };

  function sky() {
    const h = new Date().getHours();
    if (h >= 7 && h < 17) return ['#a9e4ff', '#d8f4ff', true];
    if (h >= 17 && h < 20) return ['#ffb59a', '#ffd9a8', true];
    if (h >= 5 && h < 7) return ['#ffc9d6', '#ffe9c9', true];
    return ['#39406e', '#565d94', false];
  }
  function drawWindow(x, y, t) {
    const [c1, c2, day] = sky();
    box(x - 2, y - 2, 76, 50, '#ffffff', '#b98a6c');
    R(x, y, 72, 46, c1); R(x, y + 26, 72, 20, c2);
    if (day) { const cx = (t * 4) % 110 - 30; for (const [ox, oy] of [[0, 8], [46, 18]]) { const px = Math.round((cx + ox) % 110 - 20); g.save(); g.beginPath(); g.rect(x, y, 72, 46); g.clip(); R(x + px, y + oy, 18, 5, '#fff'); R(x + px + 4, y + oy - 3, 9, 3, '#fff'); g.restore(); } }
    else { for (const [sx, sy] of [[8, 8], [30, 14], [52, 6], [62, 22], [18, 26]]) if ((Math.floor(t * 2) + sx) % 5) R(x + sx, y + sy, 1, 1, '#fff7c2'); R(x + 50, y + 8, 8, 8, '#fff3b0'); R(x + 53, y + 8, 5, 5, c1); }
    R(x + 35, y, 2, 46, '#fff'); R(x, y + 22, 72, 2, '#fff');
    R(x - 4, y - 4, 10, 40, '#ffb3c7'); R(x + 66, y - 4, 10, 40, '#ffb3c7'); R(x - 4, y + 30, 8, 4, '#ff8fb1'); R(x + 68, y + 30, 8, 4, '#ff8fb1');
    R(x - 4, y + 48, 80, 3, '#d9a07a');
  }
  function drawPlant(x, y) { box(x, y, 12, 10, '#ffb38a', '#a05f45'); R(x + 5, y - 8, 2, 8, '#4fae7c'); R(x + 1, y - 10, 5, 5, '#6fd3a8'); R(x + 6, y - 13, 5, 6, '#57c191'); R(x + 3, y - 15, 4, 4, '#8be3bd'); }
  function drawBackground(t) {
    R(0, 0, W, 86, '#fff0e0'); for (let x = 0; x < W; x += 24) R(x, 0, 12, 80, '#fff6ec');
    for (let x = 6; x < W; x += 24) for (let y = 14; y < 76; y += 20) R(x + ((y / 20) & 1) * 12, y, 2, 2, '#ffd9cc');
    R(0, 0, W, 5, '#ffc9b0'); R(0, 78, W, 6, '#e3ad88'); R(0, 84, W, 2, '#b98a6c');
    for (let y = 86, r = 0; y < H; y += 14, r++) for (let x = -24 + (r & 1) * 24; x < W; x += 48) { R(x, y, 48, 14, (r + Math.floor(x / 48)) & 1 ? '#f8e3c0' : '#f4dcb4'); R(x, y + 13, 48, 1, '#ead0a2'); R(x + 47, y, 1, 14, '#ead0a2'); }
    drawWindow(26, 18, t); drawWindow(382, 18, t + 40);
    // 화이트보드
    box(170, 10, 140, 60, '#fffdf8', '#9c8577'); R(172, 66, 136, 3, '#d9c9bd'); R(180, 64, 8, 3, '#ff8fb1'); R(192, 64, 8, 3, '#6fbdfc');
    // 책장
    box(114, 24, 44, 58, '#e8b98a', '#8a5a3c');
    for (let s = 0; s < 3; s++) { R(116, 40 + s * 18, 40, 2, '#b98a6c'); const cols = ['#ff8fb1', '#6fbdfc', '#ffd166', '#7fdcb8', '#b9a0ff', '#ff9f5a']; for (let b = 0; b < 6; b++) R(118 + b * 6, 28 + s * 18 + (b * 7 + s) % 3, 5, 12 - (b * 7 + s) % 3, cols[(b + s * 2) % 6]); }
    // 시계
    const d = new Date(); box(326, 22, 18, 18, '#fff', '#9c8577'); R(334, 30, 2, 2, OUT);
    const hand = (ang, len, c) => { for (let i = 1; i <= len; i++) R(334.5 + Math.sin(ang) * i, 30.5 - Math.cos(ang) * i, 1, 1, c); };
    hand((d.getHours() % 12 + d.getMinutes() / 60) / 12 * 6.283, 4, OUT); hand(d.getMinutes() / 60 * 6.283, 6, '#ff6f91');
    drawPlant(326, 68); drawPlant(92, 68);
    // 휴게실
    box(344, 140, 130, 78, '#d8f5e6', '#9fd9bd'); for (let x = 350; x < 470; x += 12) R(x, 146, 6, 2, '#b8ecd3'), R(x, 210, 6, 2, '#b8ecd3');
    box(352, 96, 92, 16, '#ff9db8', '#b0607a'); box(352, 108, 92, 18, '#ffb7cb', '#b0607a'); box(348, 102, 8, 26, '#ff9db8', '#b0607a'); box(440, 102, 8, 26, '#ff9db8', '#b0607a'); R(398, 109, 1, 16, '#e88aa6');
    box(388, 160, 34, 18, '#f3cfa4', '#8a5a3c'); R(394, 164, 6, 5, '#fff'); R(406, 165, 8, 4, '#d9955f'); R(408, 166, 1, 1, '#7a4b2b'); R(411, 167, 1, 1, '#7a4b2b');
    // 커피머신 & 정수기
    box(452, 88, 22, 30, '#e9e4f0', '#7d7390'); R(456, 92, 14, 6, '#5a4f70'); R(458, 93, 2, 2, '#7fdcb8'); R(462, 93, 2, 2, '#ff8fb1'); R(459, 104, 8, 8, '#4a3340'); R(461, 108, 4, 4, '#fff');
    if (Math.floor(t * 3) % 2) R(462, 102, 1, 3, '#fff');
    box(456, 118, 14, 8, '#d9a07a', '#8a5a3c');
    drawPlant(458, 306);
  }
  function drawBean(i) {
    const [x, y] = BEANS[i]; if (i >= 6) return;
    const c = BEANCOL[i % 6]; R(x - 13, y + 2, 28, 4, 'rgba(90,60,60,.12)');
    box(x - 14, y - 12, 28, 16, c, shade(c, -0.35)); R(x - 12, y - 14, 24, 3, shade(c, -0.35)); R(x - 11, y - 13, 22, 2, shade(c, 0.3)); R(x - 9, y - 9, 6, 2, shade(c, 0.4));
  }
  function drawDesk(d, a, t) {
    const { x, y } = d; const working = a && a.status === 'working' && ents.get(a.id)?.seated; const act = a ? a.act : '';
    R(x + 3, y + 27, 58, 3, 'rgba(90,60,60,.12)');
    box(x, y, 64, 15, '#f3cfa4', '#8a5a3c'); R(x + 1, y + 1, 62, 2, '#fbe2bf');
    box(x + 2, y + 14, 60, 13, '#e3b383', '#8a5a3c'); R(x + 4, y + 26, 4, 3, '#8a5a3c'); R(x + 56, y + 26, 4, 3, '#8a5a3c');
    if (!a) return;
    // 노트북 (뒷면이 보임)
    box(x + 21, y - 5, 22, 10, working ? '#f4f7ff' : '#dfe4f2', '#7d86ad');
    const pulse = working && act !== 'read' && Math.floor(t * 4) % 2;
    R(x + 29, y - 3, 2, 2, pulse ? '#ff6f91' : '#aab3d1'); R(x + 33, y - 3, 2, 2, pulse ? '#ff6f91' : '#aab3d1'); R(x + 29, y - 1, 6, 2, pulse ? '#ff6f91' : '#aab3d1'); R(x + 31, y + 1, 2, 1, pulse ? '#ff6f91' : '#aab3d1');
    box(x + 19, y + 4, 26, 4, '#cfd6ea', '#7d86ad');
    // 머그컵
    box(x + 6, y + 2, 7, 7, '#fff', '#9c8577'); R(x + 13, y + 4, 2, 3, '#9c8577'); R(x + 8, y + 4, 3, 1, CLOTH[Math.abs(a.look.cloth) % CLOTH.length]);
    if (working) { const s = Math.floor(t * 2) % 3; R(x + 8 + (s & 1), y - 2 - s, 1, 2, 'rgba(255,255,255,.9)'); }
    // 포스트잇
    R(x + 49, y + 3, 7, 6, '#ffe27a'); R(x + 50, y + 5, 4, 1, '#d9b84a'); R(x + 55, y + 6, 5, 5, '#b8f0d2');
    if (working && act === 'read') { // 읽는 중: 책장을 넘긴다
      const flip = Math.floor(t * 1.5) % 2; box(x + 46, y - 3, 14, 9, '#fffdf8', '#9c8577'); R(x + 52, y - 2, 1, 7, '#d9c9bd'); R(x + 48, y - 1 + flip, 3, 1, '#b9a0ff'); R(x + 54, y + 1 - flip, 4, 1, '#b9a0ff'); R(x + 48, y + 3, 3, 1, '#d9c9bd');
    } else if (working) {
      const cols = act === 'test' || act === 'build' || act === 'run' ? ['#7fdcb8', '#ffd166', '#7fdcb8'] : act === 'web' ? ['#6fbdfc', '#a8dcff', '#6fbdfc'] : ['#ff8fb1', '#6fbdfc', '#ffd166'];
      for (let i = 0; i < 3; i++) { const ph = (t * 0.9 + i * 0.37) % 1; const px = x + 24 + i * 8 + Math.sin((t + i) * 3) * 2, py = y - 12 - ph * 16; g.globalAlpha = 1 - ph; const col = cols[i];
        if (act === 'test' || act === 'build' || act === 'run') R(px, py - 1, 2, 2, col); else if (act === 'web') { R(px, py - 1, 3, 3, col); R(px + 1, py, 1, 1, '#fff'); } else { R(px, py, 3, 1, col); R(px + 1, py - 1, 1, 3, col); }
        g.globalAlpha = 1; }
    }
    // 하위 에이전트(도우미 로봇)
    (a.helpers || []).slice(0, 3).forEach((h, k) => { const bx = [x - 4, x + 52, x + 52][k], by = [y - 18, y - 18, y - 38][k] + Math.round(Math.sin(t * 4 + k * 2) * 2);
      g.drawImage(botSprite(['#7fdcb8', '#ffd166', '#b9a0ff'][k]), bx, by, 16, 16); if (Math.floor(t * 3 + k) % 2) R(bx + 7, by - 3, 2, 2, '#ffd166'); });
  }

  // ── 캐릭터 이동 ──
  function goTo(e, tx, ty, walkY) {
    const path = [];
    if (e.seated) path.push([e.x, e.walkY]);
    const sy = e.seated ? e.walkY : e.y;
    if (Math.abs(sy - walkY) > 1 || e.seated) { path.push([CORR, sy], [CORR, walkY]); }
    path.push([tx, walkY], [tx, ty]);
    e.path = path; e.seated = false; e.arrived = false;
  }
  function plan(a, i, e, agents) {
    const mode = a.status === 'working' ? 'work' : a.status === 'review' ? 'review' : a.status === 'meeting' ? 'meeting' : (a.status === 'sleep' || a.status === 'off') ? 'sleep' : 'idle';
    let j = i, key = mode;
    if (mode === 'review') { j = agents.findIndex(x => x.id === a.workerId); if (j < 0) j = i; key += j; }
    if (mode === 'meeting') { j = Math.max(0, agents.filter(x => x.status === 'meeting').indexOf(a)) % MEET.length; key += j; }
    if (key === e.key) return;
    e.key = key; e.mode = mode; e.wait = 0; e.idleSay = '';
    const d = DESKS[i % 8];
    if (mode === 'review') { const w = DESKS[j % 8]; goTo(e, w.x + 56, w.walkY, w.walkY); e.onArrive = null; return; }
    if (mode === 'meeting') { const m = MEET[j]; goTo(e, m[0], m[1], m[1]); e.onArrive = null; return; }
    if (mode === 'work') { goTo(e, d.x + 32, d.y + 6, d.walkY); e.walkYNext = d.walkY; e.onArrive = () => { e.seated = true; e.walkY = d.walkY; }; }
    else if (mode === 'sleep') { const b = BEANS[i % 8]; goTo(e, b[0], b[1], b[1]); e.onArrive = null; }
    else { e.onArrive = null; e.wait = 0.5; if (e.seated) { goTo(e, CORR, e.walkY, e.walkY); } }
  }
  function stepEnt(e, dt, i) {
    if (e.path && e.path.length) {
      const [tx, ty] = e.path[0]; const dx = tx - e.x, dy = ty - e.y, dist = Math.hypot(dx, dy), sp = 46 * dt;
      if (dist <= sp) { e.x = tx; e.y = ty; e.path.shift(); if (!e.path.length) { e.arrived = true; if (e.onArrive) e.onArrive(); } }
      else { e.x += dx / dist * sp; e.y += dy / dist * sp; }
      e.moving = true;
    } else {
      e.moving = false;
      if (e.mode === 'idle') { e.wait -= dt; if (e.arrived && !e.chatted) { e.chatted = true; if (Math.random() < 0.3) { e.idleSay = IDLE_SAY[Math.floor(Math.random() * IDLE_SAY.length)]; e.idleUntil = performance.now() + 3500; } } if (e.wait <= 0) { e.chatted = false; const p = WANDER[Math.floor(Math.random() * WANDER.length)]; goTo(e, p[0] + (i * 7) % 16 - 8, p[1], p[1]); e.wait = 3 + Math.random() * 6; } }
    }
  }
  function drawEnt(e, a, t, i) {
    const look = a.look || { hair: i, cloth: i, style: 0 };
    let frame = 'stand', oy = 0;
    const sleeping = e.mode === 'sleep' && e.arrived;
    if (sleeping) frame = 'sleep';
    else if (e.moving) { frame = Math.floor(t * 7 + i) % 2 ? 'walk1' : 'walk2'; oy = Math.floor(t * 7 + i) % 2; }
    else if (e.celebrate > t) { frame = 'happy'; oy = -Math.abs(Math.sin((e.celebrate - t) * 9)) * 6; }
    else if (a.speaking && e.arrived) { frame = Math.floor(t * 4) % 2 ? 'happy' : 'stand'; oy = -(Math.floor(t * 4) % 2); }
    else if (e.seated && a.status === 'working' && a.act === 'read') { if (Math.floor(t * 0.7 + i * 0.3) % 4 === 0) frame = 'blink'; }
    else if (e.seated && a.status === 'working') { oy = Math.floor(t * 5 + i) % 2; if (Math.floor(t * 0.7 + i * 0.3) % 6 === 0) frame = 'blink'; }
    else if (Math.floor(t * 0.5 + i * 0.37) % 7 === 0 && (t * 0.5 + i * 0.37) % 1 < 0.15) frame = 'blink';
    const s = sprite(look, frame), sx = Math.round(e.x - 16), sy = Math.round(e.y - 44 + oy);
    if (sleeping && i % 8 < 6) { // 빈백에 폭 파묻힘
      g.drawImage(s, 0, 0, 16, 15, sx, sy + 12, 32, 30);
    } else {
      if (!e.seated) R(e.x - 9, e.y - 2, 18, 3, 'rgba(90,60,60,.16)');
      g.drawImage(s, sx, sy, 32, 44);
    }
    if (sleeping) { const ph = (t * 0.6 + i * 0.3) % 1; g.globalAlpha = 1 - ph; g.fillStyle = '#7d86ad'; g.font = 'bold 9px monospace'; g.fillText('z', e.x + 10 + ph * 6, e.y - 30 - ph * 14); g.globalAlpha = 1; }
  }

  function frame(now) {
    requestAnimationFrame(frame);
    if (now - last < 50) return; const dt = Math.min(0.2, (now - last) / 1000); last = now;
    const t = (now - t0) / 1000;
    if (!state || document.hidden) return;
    g.imageSmoothingEnabled = false;
    drawBackground(t);
    const agents = state.agents.slice(0, 8);
    const items = [];
    for (let i = 0; i < 6; i++) items.push({ y: BEANS[i][1] - 20, draw: () => drawBean(i) });
    DESKS.forEach((d, i) => items.push({ y: d.y + 28, draw: () => drawDesk(d, agents[i], t) }));
    agents.forEach((a, i) => {
      let e = ents.get(a.id);
      if (!e) { const p = WANDER[i % WANDER.length]; e = { x: p[0], y: p[1], path: [], mode: null, wait: 1, celebrate: 0 }; ents.set(a.id, e); }
      plan(a, i, e, agents); stepEnt(e, dt, i);
      items.push({ y: e.seated ? DESKS[i % 8].y - 1 : e.y, draw: () => drawEnt(e, a, t, i) });
    });
    for (const id of [...ents.keys()]) if (!agents.some(a => a.id === id)) ents.delete(id);
    // 사무실 고양이
    cat.wait -= dt;
    if (Math.hypot(cat.tx - cat.x, cat.ty - cat.y) > 1) { const dx = cat.tx - cat.x, dy = cat.ty - cat.y, d = Math.hypot(dx, dy); cat.x += dx / d * 26 * dt; cat.y += dy / d * 26 * dt; cat.flip = dx < 0; }
    else if (cat.wait <= 0) { const p = WANDER[Math.floor(Math.random() * WANDER.length)]; if (p[1] === cat.y || Math.random() < 0.3) { cat.tx = p[0]; cat.ty = p[1]; } cat.wait = 4 + Math.random() * 8; }
    items.push({ y: cat.y, draw: () => { const hop = Math.hypot(cat.tx - cat.x, cat.ty - cat.y) > 1 ? Math.floor(t * 8) % 2 : 0; g.save(); g.translate(Math.round(cat.x), Math.round(cat.y - 18 - hop)); if (cat.flip) g.scale(-1, 1); g.drawImage(catSprite(), -10, 0, 20, 20); g.restore(); } });
    items.sort((p, q) => p.y - q.y).forEach(it => it.draw());
    if (!sky()[2]) { // 밤: 살짝 어둡게, 일하는 자리는 모니터 불빛
      R(0, 86, W, H - 86, 'rgba(30,26,80,.24)'); R(0, 0, W, 86, 'rgba(30,26,80,.14)');
      agents.forEach((a, i) => { const e = ents.get(a.id); if (!(e && e.seated && a.status === 'working')) return; const d = DESKS[i % 8]; for (let k = 0; k < 3; k++) R(d.x + 14 - k * 8, d.y - 16 - k * 6, 36 + k * 16, 34 + k * 12, 'rgba(255,240,190,.07)'); });
    }
    for (let k = confetti.length - 1; k >= 0; k--) { const p = confetti[k]; p.life -= dt; if (p.life <= 0) { confetti.splice(k, 1); continue; } p.vy += 160 * dt; p.x += p.vx * dt; p.y += p.vy * dt; g.globalAlpha = Math.min(1, p.life * 2); R(p.x, p.y, 2, Math.floor(p.life * 9) % 2 ? 2 : 3, p.c); g.globalAlpha = 1; }
    if (state.decisions && state.decisions.length) { const al = 0.35 + 0.35 * Math.abs(Math.sin(t * 2.4)); const c = `rgba(255,193,60,${al})`; R(0, 0, W, 3, c); R(0, H - 3, W, 3, c); R(0, 0, 3, H, c); R(W - 3, 0, 3, H, c); }
    layoutOverlay(agents, t);
  }

  // ── 말풍선 / 이름표 (DOM) ──
  const els = new Map();
  function el(key, cls) { let n = els.get(key); if (!n) { n = document.createElement('div'); n.className = cls; overlay.appendChild(n); els.set(key, n); } n._used = true; return n; }
  const pos = (n, x, y) => { n.style.left = (x / W * 100) + '%'; n.style.top = (y / H * 100) + '%'; };
  const cut = (s, n) => { s = String(s || '').replace(/\s+/g, ' '); return s.length > n ? s.slice(0, n - 1) + '…' : s; };
  function layoutOverlay(agents, t) {
    for (const n of els.values()) n._used = false;
    const wb = el('wb', 'wb'); pos(wb, 240, 38);
    const today = state.tasks.filter(x => x.date <= state.day && (x.status !== 'done' || x.date === state.day));
    const done = today.filter(x => x.status === 'done').length;
    const nq = (state.decisions || []).length;
    const html = `<b>${nq ? '🙋 답변 대기 ' + nq + '건' : '오늘의 할 일'}</b><span>${done} / ${today.length} 완료</span><i><u style="width:${today.length ? done / today.length * 100 : 0}%"></u></i>`;
    if (wb._h !== html) { wb.innerHTML = html; wb._h = html; }
    const placed = [];
    agents.forEach((a, i) => {
      const e = ents.get(a.id); if (!e) return; const d = DESKS[i % 8];
      const tag = el('tag' + a.id, 'tag'); pos(tag, d.x + 32, d.y + 20.5); if (tag.textContent !== a.name) tag.textContent = a.name; tag.onclick = () => onPick(a);
      let text = '', cls = 'bubble';
      if (e.say && e.sayUntil > t) { text = e.say; cls += ' report'; }
      else if (e.mode === 'sleep' && e.arrived) text = a.status === 'off' ? '휴가 중' : '💤 충전 중';
      else if (a.status === 'working' && e.seated) text = cut(a.activity || '🤔 생각 중', 26);
      else if (e.mode === 'review' && e.arrived) text = '🔍 검토 중';
      else if (e.mode === 'meeting' && e.arrived) text = a.speaking ? '🗣️ ' + '···'.slice(0, 1 + Math.floor(t * 3) % 3) : '';
      else if (e.mode === 'idle' && state.tasks.some(x => x.status === 'waiting' && x.runBy === a.id)) { text = '🙋 질문 있어요!'; cls += ' ask'; }
      else if (e.mode === 'idle' && e.idleSay && e.idleUntil > performance.now() && !e.moving) text = e.idleSay;
      if (text) { const b = el('b' + a.id, cls); b.className = cls; let by = e.y - (e.mode === 'sleep' && i % 8 < 6 ? 34 : 46); const big = cls.includes('report');
        for (let k = 0; k < 4 && placed.some(p => Math.abs(p.x - e.x) < (big || p.big ? 76 : 50) && Math.abs(p.y - by) < (big || p.big ? 30 : 14)); k++) by -= big ? 30 : 14;
        placed.push({ x: e.x, y: by, big }); pos(b, e.x, Math.max(26, by)); if (b.textContent !== text) b.textContent = text; b.onclick = () => onPick(a); }
    });
    for (const [k, n] of els) if (!n._used) { n.remove(); els.delete(k); }
  }

  window.Office = {
    HAIR, CLOTH, STYLES, avatarURL,
    init(c, ov, pick) { canvas = c; g = c.getContext('2d'); overlay = ov; onPick = pick || onPick; requestAnimationFrame(frame); },
    setState(s) { state = s; },
    say(agentId, text, kind) {
      const e = ents.get(agentId); if (!e) return; const t = (performance.now() - t0) / 1000;
      if (kind === 'meeting') for (const o of ents.values()) if (o.mode === 'meeting') o.sayUntil = 0; // 회의에서는 한 번에 한 명만 말한다
      e.say = (kind === 'done' ? '🎉 ' : kind === 'pause' ? '💤 ' : kind === 'review' ? '' : kind === 'meeting' ? '🗣️ ' : '📢 ') + cut(text.replace(/^\[(중간보고|완료보고)\]\s*/, ''), 46); e.sayUntil = t + 6;
      if (kind === 'done') { e.celebrate = t + 3; const cols = ['#ff8fb1', '#6fbdfc', '#ffd166', '#7fdcb8', '#b9a0ff'];
        if (!matchMedia('(prefers-reduced-motion: reduce)').matches) for (let k = 0; k < 28; k++) confetti.push({ x: e.x, y: e.y - 40, vx: (Math.random() - 0.5) * 120, vy: -60 - Math.random() * 90, c: cols[k % 5], life: 1.2 + Math.random() * 0.8 }); }
    },
  };
})();
