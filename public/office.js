// 도트 사무실 렌더러 — 스프라이트는 전부 코드로 직접 그린 오리지널
'use strict';
(() => {
  const W = 480, H = 320;
  // 고양이 직원: 털 색 · 옷 색 · 무늬
  const HAIR = ['#f2a65a', '#3d3a4a', '#fff7ee', '#a9b0bd', '#c7895b', '#f3dcb5', '#7a6657', '#ffc9d6'];
  const CLOTH = ['#ff8fb1', '#6fbdfc', '#7fdcb8', '#ffd166', '#b9a0ff', '#ff9f5a', '#f7f3ea', '#6d7fe8'];
  const STYLES = ['단색', '턱시도', '삼색이', '줄무늬', '샴'];
  const OUT = '#4a3340';
  const shade = (hex, k) => {
    const n = parseInt(hex.slice(1), 16);
    const f = v => Math.max(0, Math.min(255, Math.round(k > 0 ? v + (255 - v) * k : v * (1 + k))));
    return `rgb(${f(n >> 16)},${f((n >> 8) & 255)},${f(n & 255)})`;
  };

  // ── 고양이 직원 스프라이트: 72x72 격자에 직접 찍어 그린다 (실제 고양이 비율 · 옷 없음 · 목걸이만) ──
  // 앉은 모습(정면)과 네 발로 걷는 모습(옆면). 포즈마다 16장면: 숨쉬기, 꼬리 살랑, 귀 쫑긋, 걷기, 타자 치기, 만세, 식빵 굽기
  const N = 72;
  const spriteCache = new Map();
  function sprite(look, pose, f, eyes) {
    f = ((f | 0) % 16 + 16) % 16; pose = pose || 'idle'; eyes = pose === 'sleep' ? 'closed' : pose === 'happy' ? 'happy' : eyes || 'open';
    const key = `${look.hair}|${look.cloth}|${look.style}|${pose}|${f}|${eyes}`;
    if (spriteCache.has(key)) return spriteCache.get(key);
    const fur = HAIR[Math.abs(look.hair) % HAIR.length], collar = CLOTH[Math.abs(look.cloth) % CLOTH.length], style = Math.abs(look.style) % STYLES.length;
    const dark = /^#[3-7]/.test(fur);
    const C = { fur, lite: shade(fur, dark ? 0.8 : 0.6), deep: shade(fur, dark ? 0.28 : -0.26), shadow: shade(fur, dark ? -0.3 : -0.13), far: shade(fur, dark ? -0.2 : -0.2), glow: shade(fur, dark ? 0.16 : 0.3),
      ear: '#ffb3c7', nose: '#ff8fa8', eye: dark ? '#ffe98a' : '#3a2b3a', pupil: dark ? '#3a2b3a' : '#ffffff', mouth: dark ? '#e6d5dd' : '#8a5f6e', orange: '#f2a65a', collar, bell: '#ffd84d' };
    const px = new Array(N * N).fill(null), body = new Uint8Array(N * N);
    const set = (x, y, c, onlyFur) => { x = Math.round(x); y = Math.round(y); if (x < 0 || y < 0 || x >= N || y >= N) return; const i = y * N + x; if (onlyFur && !body[i]) return; px[i] = c; if (!onlyFur) body[i] = 1; };
    const ell = (cx, cy, rx, ry, c, onlyFur) => { for (let y = Math.floor(cy - ry); y <= cy + ry; y++) for (let x = Math.floor(cx - rx); x <= cx + rx; x++) if (((x + .5 - cx) / rx) ** 2 + ((y + .5 - cy) / ry) ** 2 <= 1) set(x, y, c, onlyFur); };
    const tri = (ax, ay, bx, by, cx, cy, c, onlyFur) => { const minX = Math.floor(Math.min(ax, bx, cx)), maxX = Math.ceil(Math.max(ax, bx, cx)), minY = Math.floor(Math.min(ay, by, cy)), maxY = Math.ceil(Math.max(ay, by, cy)), sg = (x1, y1, x2, y2, x, y) => (x - x2) * (y1 - y2) - (x1 - x2) * (y - y2);
      for (let y = minY; y <= maxY; y++) for (let x = minX; x <= maxX; x++) { const d1 = sg(ax, ay, bx, by, x + .5, y + .5), d2 = sg(bx, by, cx, cy, x + .5, y + .5), d3 = sg(cx, cy, ax, ay, x + .5, y + .5); if (!((d1 < 0 || d2 < 0 || d3 < 0) && (d1 > 0 || d2 > 0 || d3 > 0))) set(x, y, c, onlyFur); } };
    const line = (x1, y1, x2, y2, c, onlyFur) => { const n = Math.max(Math.abs(x2 - x1), Math.abs(y2 - y1), 1); for (let i = 0; i <= n; i++) set(x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n, c, onlyFur); };
    const limb = (x1, y1, x2, y2, r, c) => { const n = Math.ceil(Math.hypot(x2 - x1, y2 - y1)); for (let i = 0; i <= n; i++) ell(x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n, r, r, c); };
    const a = f / 16 * Math.PI * 2, sin = Math.sin, cos = Math.cos;
    const point = style === 4 ? C.deep : C.fur, sock = style === 1 ? C.lite : style === 4 ? C.deep : C.fur, tip = style === 4 ? C.deep : style === 1 ? C.lite : style === 2 ? C.orange : C.fur;
    // 정면 얼굴 (앉은 모습 · 식빵 자세 공용)
    const face = (hx, hy, earTw, droop) => {
      tri(hx - 12, hy - 3, hx - 10 - droop, hy - 16 + droop, hx - 2, hy - 8, style === 2 ? C.orange : point); tri(hx + 12, hy - 3, hx + 10 + droop + earTw, hy - 16 + droop - earTw, hx + 2, hy - 8, style === 2 ? C.deep : point);
      tri(hx - 10, hy - 5, hx - 9.5 - droop, hy - 12.5 + droop, hx - 4.5, hy - 8, C.ear); tri(hx + 10, hy - 5, hx + 9.5 + droop + earTw, hy - 12.5 + droop - earTw, hx + 4.5, hy - 8, C.ear);
      ell(hx, hy, 12.5, 10, C.fur); ell(hx, hy + 3, 13.5, 7, C.fur); // 볼이 살짝 넓은 고양이 얼굴
      ell(hx - 5, hy - 6.5, 4, 1.8, C.glow, true);
      if (style === 1) { ell(hx, hy + 5.5, 7, 5.5, C.lite, true); tri(hx - 2, hy + 1, hx + 2, hy + 1, hx, hy - 6, C.lite, true); } else ell(hx, hy + 5.5, 5, 3.6, C.lite, true);
      if (style === 2) { ell(hx - 8, hy - 4, 6, 5.5, C.orange, true); ell(hx + 9, hy - 4, 5, 5, C.deep, true); }
      if (style === 3) { line(hx, hy - 10, hx, hy - 5, C.deep, true); line(hx - 3, hy - 9, hx - 3, hy - 6, C.deep, true); line(hx + 3, hy - 9, hx + 3, hy - 6, C.deep, true); for (const yy of [1, 4]) { line(hx - 13, hy + yy, hx - 9, hy + yy + 1, C.deep, true); line(hx + 13, hy + yy, hx + 9, hy + yy + 1, C.deep, true); } }
      if (style === 4) { ell(hx, hy + 2.5, 8, 6.5, C.deep, true); ell(hx, hy + 5.5, 4.5, 3, shade(fur, dark ? 0.5 : -0.05), true); }
      const ex = 5.5, ey = hy;
      for (const sx of [-1, 1]) {
        if (eyes === 'closed') { line(hx + sx * ex - 2, ey + 1, hx + sx * ex + 2, ey + 1, C.eye, true); set(hx + sx * ex - 3, ey, C.eye, true); set(hx + sx * ex + 3, ey, C.eye, true); }
        else if (eyes === 'happy') { line(hx + sx * ex - 3, ey + 1, hx + sx * ex, ey - 2, C.eye, true); line(hx + sx * ex, ey - 2, hx + sx * ex + 3, ey + 1, C.eye, true); }
        else { ell(hx + sx * ex, ey, 2.4, 3, C.eye, true); set(hx + sx * ex - 1, ey - 1, C.pupil, true); set(hx + sx * ex - 1, ey - 2, C.pupil, true); }
      }
      set(hx - 1, hy + 4, C.nose, true); set(hx, hy + 4, C.nose, true); set(hx - 1, hy + 5, C.nose, true); set(hx, hy + 5, C.nose, true);
      if (eyes === 'happy') { ell(hx - .5, hy + 7.5, 1.6, 1.4, C.nose, true); } else if (pose !== 'sleep') { set(hx - 2, hy + 7, C.mouth, true); set(hx - 3, hy + 6, C.mouth, true); set(hx + 1, hy + 7, C.mouth, true); set(hx + 2, hy + 6, C.mouth, true); }
      for (const sx of [-1, 1]) { line(hx + sx * 10, hy + 4, hx + sx * 18, hy + 2, '#ffffff'); line(hx + sx * 10, hy + 6, hx + sx * 18, hy + 7, '#ffffff'); }
    };
    if (pose === 'walk') {
      // ── 옆모습: 네 발로 걷기 (오른쪽을 본다 — 왼쪽으로 갈 때는 그릴 때 뒤집는다) ──
      const bob = Math.abs(sin(a)) * -1.2, legAt = (hx, ph, c) => { const sw = sin(a + ph) * 6, lift = Math.max(0, cos(a + ph)) * 3.5; limb(hx, 48 + bob, hx + sw * .5, 57 - lift * .4, 3, c); limb(hx + sw * .5, 57 - lift * .4, hx + sw, 65 - lift, 2.6, c); ell(hx + sw + 1.2, 66.5 - lift, 3.6, 2.2, c === C.far ? C.far : sock); };
      for (let t = 0; t <= 1; t += .02) ell(15 - 7 * t + sin(a + t * 2.5) * 2.5 * t, 41 + bob - 22 * t, 3.2 - t * .9, 3.2 - t * .9, t > .7 ? tip : C.fur); // 세운 꼬리
      if (style === 3) for (const t of [.3, .5, .7]) { const x = 15 - 7 * t + sin(a + t * 2.5) * 2.5 * t, y = 41 + bob - 22 * t; line(x - 3, y, x + 3, y, C.deep, true); }
      legAt(24, Math.PI, C.far); legAt(47, 0, C.far);                        // 뒤쪽 다리(어둡게)
      ell(34, 44 + bob, 19, 9.5, C.fur); ell(49, 41 + bob, 8.5, 9.5, C.fur);     // 몸통 · 가슴
      ell(22, 42 + bob, 9.5, 10, C.fur);                                         // 엉덩이
      ell(36, 50 + bob, 13, 3.6, C.lite, true);
      if (style === 1) ell(52, 46 + bob, 5, 6, C.lite, true);
      if (style === 2) { ell(27, 40 + bob, 7, 6, C.orange, true); ell(41, 44 + bob, 6, 5, C.deep, true); }
      if (style === 3) for (const x of [22, 28, 34, 40, 46]) line(x, 35 + bob, x - 1, 43 + bob, C.deep, true);
      ell(32, 37 + bob, 9, 2.2, C.glow, true);
      legAt(22, 0, style === 4 ? C.deep : C.fur); legAt(49, Math.PI, style === 4 ? C.deep : C.fur); // 앞쪽 다리
      const hx = 58, hy = 31 + bob + sin(a * 2) * .6;
      limb(51, 36 + bob, 55, 41 + bob, 1.2, C.collar); ell(55.5, 42.5 + bob, 1.6, 1.6, C.bell, true);
      tri(hx - 7, hy - 4, hx - 6, hy - 15, hx, hy - 7, style === 2 ? C.orange : point); tri(hx + 1, hy - 7, hx + 5, hy - 15, hx + 8, hy - 4, style === 2 ? C.deep : point); tri(hx + 2.5, hy - 7, hx + 5, hy - 12, hx + 6.5, hy - 5, C.ear);
      ell(hx, hy, 10, 8.5, C.fur); ell(hx + 6.5, hy + 3.5, 4.6, 3.6, style === 4 ? shade(fur, dark ? 0.5 : -0.05) : C.lite);
      ell(hx - 3, hy - 5.5, 3.5, 1.5, C.glow, true);
      if (style === 2) ell(hx - 4, hy - 3, 5, 4.5, C.orange, true);
      if (style === 3) { line(hx - 1, hy - 8, hx - 1, hy - 4, C.deep, true); line(hx + 2, hy - 8, hx + 2, hy - 5, C.deep, true); line(hx - 9, hy + 1, hx - 5, hy + 2, C.deep, true); }
      if (style === 4) ell(hx + 4, hy + 1, 6, 5.5, C.deep, true), ell(hx + 7, hy + 4, 3.6, 2.6, shade(fur, dark ? 0.5 : -0.05), true);
      if (eyes === 'closed') line(hx + 2, hy, hx + 6, hy, C.eye, true); else { ell(hx + 4, hy - .5, 2.1, 2.7, C.eye, true); set(hx + 3, hy - 2, C.pupil, true); }
      set(hx + 10.5, hy + 2, C.nose, true); set(hx + 10.5, hy + 3, C.nose, true); set(hx + 9, hy + 5, C.mouth, true); set(hx + 8, hy + 5, C.mouth, true);
      line(hx + 8, hy + 4, hx + 13, hy + 3, '#ffffff'); line(hx + 8, hy + 5, hx + 13, hy + 6, '#ffffff');
    } else if (pose === 'sleep') {
      // ── 식빵 자세로 잠자기 ──
      const br = sin(a) * 1;
      for (let t = 0; t <= 1; t += .02) ell(54 - 30 * t, 64 + sin(t * Math.PI) * 3.5, 3.2 - t * .8, 2.8 - t * .6, t > .7 ? tip : C.fur); // 몸을 감싼 꼬리
      ell(36, 55 - br * .4, 21, 11.5 + br * .4, C.fur); ell(36, 60, 14, 4.5, C.lite, true);
      if (style === 2) { ell(24, 52, 7, 6, C.orange, true); ell(49, 55, 6, 5, C.deep, true); }
      if (style === 3) for (const x of [20, 26, 46, 52]) line(x, 46, x + (x < 36 ? -1 : 1), 53, C.deep, true);
      ell(36, 44 + br * .3, 14.5, 11.5, C.shadow, true);
      face(36, 42 + br * .5, 0, 2);
      ell(29, 63, 4.5, 2.6, sock); ell(43, 63, 4.5, 2.6, sock);
    } else {
      // ── 앉은 모습 (정면) ──
      const work = pose === 'work', happy = pose === 'happy', breath = work ? sin(a * 2) * .5 : sin(a) * .8;
      const hy = 19 + (happy ? -2 : 0) + (work ? Math.abs(sin(a * 2)) * 1 : sin(a) * .6), hx = 36;
      { const sway = happy ? 2 : 1; for (let t = 0; t <= 1; t += .02) ell(47 + 15 * t + sin(a + t * 2) * 1.5 * t * sway, 65 - sin(t * 2.2) * 6 - t * t * (6 + sin(a) * 5 * sway), 3.2 - t * .9, 3.2 - t * .9, t > .7 ? tip : C.fur);
        if (style === 3) for (const t of [.35, .55]) { const x = 47 + 15 * t, y = 65 - sin(t * 2.2) * 6 - t * t * 6; line(x, y - 3, x + 1, y + 3, C.deep, true); } }
      ell(36, 54, 15.5, 12.5, C.fur);                                   // 엉덩이 · 뒷다리
      ell(23, 66, 5.5, 3, sock); ell(49, 66, 5.5, 3, sock);             // 뒷발
      ell(36, 42 - breath * .3, 10.5, 13 + breath * .3, C.fur);         // 가슴
      ell(36, 45, 5.5, 10, C.lite, true);
      if (style === 2) { ell(27, 50, 6, 7, C.orange, true); ell(46, 56, 5, 6, C.deep, true); }
      if (style === 3) for (const yy of [48, 53, 58]) { line(21, yy, 25, yy + 1, C.deep, true); line(51, yy, 47, yy + 1, C.deep, true); }
      const tap = work ? (f % 4 < 2 ? -4 : 0) : 0, tap2 = work ? (f % 4 < 2 ? 0 : -4) : 0;
      if (happy) { limb(29, 40, 23, 32 + sin(a * 2) * 2, 3, sock === C.fur ? C.fur : sock); limb(43, 40, 49, 32 - sin(a * 2) * 2, 3, sock === C.fur ? C.fur : sock); ell(22.5, 30.5 + sin(a * 2) * 2, 3.6, 3.2, sock); ell(49.5, 30.5 - sin(a * 2) * 2, 3.6, 3.2, sock); }
      else { limb(31, 46, 31, 62 + tap, 3.3, style === 4 ? C.deep : C.fur); limb(41, 46, 41, 62 + tap2, 3.3, style === 4 ? C.deep : C.fur); ell(31, 65 + tap, 4.4, 2.8, sock); ell(41, 65 + tap2, 4.4, 2.8, sock);
        line(36, 50, 36, 62, C.shadow, true); }
      ell(hx, hy + 2, 14, 11.5, C.shadow, true);                        // 턱 밑 그늘
      for (let x = -7; x <= 7; x++) { const y = hy + 11.5 + (1 - (x / 7) ** 2) * 1.6; set(hx + x, y, C.collar, true); set(hx + x, y + 1, C.collar, true); } ell(hx, hy + 14.5, 1.6, 1.6, C.bell, true);
      face(hx, hy, pose === 'idle' && (f === 5 || f === 6) ? 1.5 : 0, 0);
    }
    // 입체감: 오른쪽 아래 가장자리를 살짝 어둡게
    const base = px.slice();
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) { const i = y * N + x; if (base[i] !== C.fur) continue; const j = Math.min(N - 1, y + 2) * N + Math.min(N - 1, x + 2); if (!body[j] || y + 2 >= N) px[i] = C.shadow; }
    // 외곽선
    const cv = document.createElement('canvas'); cv.width = N; cv.height = N; const cg = cv.getContext('2d');
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) { const i = y * N + x; let c = px[i];
      if (!c) { if ((x > 0 && body[i - 1]) || (x < N - 1 && body[i + 1]) || (y > 0 && body[i - N]) || (y < N - 1 && body[i + N])) c = OUT; else continue; }
      cg.fillStyle = c; cg.fillRect(x, y, 1, 1); }
    spriteCache.set(key, cv); return cv;
  }
  function avatarURL(look) {
    const s = sprite(look, 'idle', 0), c = document.createElement('canvas'); c.width = 64; c.height = 64;
    const g = c.getContext('2d'); g.imageSmoothingEnabled = false; g.drawImage(s, 20, 2, 32, 32, 0, 0, 64, 64); return c.toDataURL();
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
  const IDLE_SAY = ['☕ 커피 한 잔', '🧘 스트레칭', '🐟 간식 생각', '🍪 간식 타임', '🎵 흥얼흥얼', '💭 다음 일 구상 중', '🌿 화분 물 주기'];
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
  // ── 회사별 테마: 벽·바닥·러그·소파 색과 소품 ──
  const TH = (name, wall, wall2, dot, trim, base, fa, fb, fl, rug, rugL, sofa, sofaD, curtain, props) => ({ name, wall, wall2, dot, trim, base, fa, fb, fl, rug, rugL, sofa, sofaD, curtain, props });
  const THEMES = {
    cozy: TH('아늑한 사무실', '#fff0e0', '#fff6ec', '#ffd9cc', '#ffc9b0', '#e3ad88', '#f8e3c0', '#f4dcb4', '#ead0a2', '#d8f5e6', '#9fd9bd', '#ffb7cb', '#b0607a', '#ffb3c7', ['shelf', 'plant', 'plant', 'snack', 'plant']),
    tech: TH('개발 스튜디오', '#e6eef8', '#eef4fb', '#cddcf0', '#b9cdea', '#8fa3c4', '#e9edf2', '#dfe5ec', '#cbd3de', '#d5e6ff', '#8fb4e8', '#9ec3f5', '#4f6f9f', '#8fbcf5', ['server', 'plant', 'monitor', 'laptop', 'cables']),
    film: TH('영화 스튜디오', '#4a3046', '#553751', '#6a4763', '#2f1f2e', '#2a1b29', '#b98a62', '#ad7f58', '#946a47', '#c94f5f', '#8e2f3f', '#d9a441', '#7a5a1c', '#b3323f', ['posters', 'camera', 'spot', 'clap', 'chair']),
    studio: TH('콘텐츠 스튜디오', '#efe6ff', '#f5efff', '#dccdfa', '#cdb8f5', '#a48bd6', '#f4ecf7', '#ebe1f1', '#d9cbe3', '#ffe3ef', '#f29cc0', '#c9a8ff', '#6d4fa8', '#b9a0ff', ['onair', 'ring', 'camera', 'mic', 'softbox']),
    game: TH('게임 스튜디오', '#27294d', '#2f3160', '#474a8a', '#191a36', '#141530', '#4b3f7a', '#44396f', '#372d5c', '#3a2f6b', '#7a5cff', '#ff5fa2', '#8f2a5e', '#7a5cff', ['arcade', 'trophy', 'plant', 'pad', 'tv']),
    market: TH('마케팅 사무실', '#fff4cf', '#fff9e2', '#ffe08a', '#ffd166', '#e0a93a', '#fbe9c8', '#f6dfb6', '#e8cc9a', '#ffe0cc', '#ff9f5a', '#ff9f5a', '#a8551d', '#ffb45a', ['chart', 'banner', 'plant', 'mega', 'boxes']),
    writing: TH('작가의 서재', '#f3ead8', '#f8f1e3', '#e2d3b5', '#c9b089', '#8a6a45', '#c99a6b', '#be8f61', '#a67a4f', '#8fae8a', '#5d8059', '#a8744f', '#5e3d27', '#7a9a74', ['shelf', 'lamp', 'shelf2', 'typer', 'books']),
    research: TH('리서치 랩', '#e3f1e6', '#edf7ef', '#c5e2cb', '#a9d3b2', '#7fae8a', '#eef0e6', '#e5e8db', '#d2d6c5', '#d9ecf5', '#8fbcd1', '#8fd0b0', '#3f7a5c', '#8fd0b0', ['map', 'globe', 'plant', 'papers', 'cabinet']),
    data: TH('데이터 센터', '#dfe6ee', '#e8eef4', '#c6d2df', '#9fb1c4', '#6e8196', '#d9dee5', '#cfd5dd', '#bcc4ce', '#cfe9e4', '#6fc0b0', '#7fc8d8', '#2f6f80', '#6fbdfc', ['screen', 'plant', 'server2', 'tablet', 'server3']),
    shop: TH('쇼핑몰 사무실', '#ffe6d9', '#fff0e8', '#ffcdb8', '#ffb59a', '#e08a68', '#f9e6cf', '#f3dcc0', '#e6c9a6', '#fff0b8', '#f2c94c', '#ff9db8', '#b0607a', '#ffa88a', ['goods', 'plant', 'manne', 'gift', 'parcels']),
  };
  const theme = () => THEMES[state && state.theme] || THEMES.cozy;
  // 소품: (x, y) 는 바닥에 닿는 아랫변 가운데
  const PROPS = {
    plant: (x, y) => drawPlant(x - 6, y - 10),
    shelf: (x, y, t, wide) => { box(x - 22, y - 58, 44, 58, '#e8b98a', '#8a5a3c'); for (let k = 0; k < 3; k++) { R(x - 20, y - 42 + k * 18, 40, 2, '#b98a6c'); const cols = ['#ff8fb1', '#6fbdfc', '#ffd166', '#7fdcb8', '#b9a0ff', '#ff9f5a']; for (let b = 0; b < 6; b++) R(x - 18 + b * 6, y - 54 + k * 18 + (b * 7 + k) % 3, 5, 12 - (b * 7 + k) % 3, cols[(b + k * 2) % 6]); } },
    shelf2: (x, y) => { box(x - 8, y - 30, 16, 30, '#d9a877', '#7a4f33'); R(x - 6, y - 16, 12, 2, '#a87a52'); for (let b = 0; b < 3; b++) { R(x - 6 + b * 4, y - 27, 3, 10, ['#b9a0ff', '#ff8fb1', '#7fdcb8'][b]); R(x - 6 + b * 4, y - 13, 3, 11, ['#ffd166', '#6fbdfc', '#ff9f5a'][b]); } },
    server: (x, y, t) => { box(x - 20, y - 58, 40, 58, '#3d4660', '#1f2536'); for (let k = 0; k < 6; k++) { box(x - 17, y - 54 + k * 9, 34, 7, '#566182', '#2a3149'); R(x - 14, y - 52 + k * 9, 2, 2, Math.floor(t * 3 + k) % 3 ? '#7fdcb8' : '#2a3149'); R(x - 10, y - 52 + k * 9, 2, 2, Math.floor(t * 2 + k * 2) % 4 ? '#ffd166' : '#2a3149'); R(x - 2, y - 52 + k * 9, 16, 1, '#7d86ad'); } },
    server2: (x, y, t) => { box(x - 8, y - 32, 16, 32, '#3d4660', '#1f2536'); for (let k = 0; k < 4; k++) { R(x - 6, y - 29 + k * 7, 12, 5, '#566182'); R(x - 5, y - 28 + k * 7, 2, 2, Math.floor(t * 3 + k) % 2 ? '#7fdcb8' : '#ff8fb1'); } },
    server3: (x, y, t) => { box(x - 10, y - 26, 20, 26, '#3d4660', '#1f2536'); for (let k = 0; k < 3; k++) { R(x - 8, y - 23 + k * 7, 16, 5, '#566182'); R(x - 7, y - 22 + k * 7, 2, 2, Math.floor(t * 4 + k) % 2 ? '#7fdcb8' : '#ffd166'); } },
    monitor: (x, y, t) => { box(x - 9, y - 26, 18, 14, '#1f2536', '#1f2536'); R(x - 7, y - 24, 14, 10, '#2b3a67'); for (let k = 0; k < 4; k++) R(x - 6, y - 23 + k * 2, 4 + (k * 5 + Math.floor(t)) % 8, 1, ['#7fdcb8', '#ffd166', '#ff8fb1', '#6fbdfc'][k]); R(x - 1, y - 12, 2, 8, '#7d86ad'); R(x - 6, y - 4, 12, 4, '#7d86ad'); },
    cables: (x, y) => { box(x - 9, y - 12, 18, 12, '#c9a57a', '#8a5a3c'); R(x - 6, y - 15, 3, 5, '#6fbdfc'); R(x, y - 16, 3, 6, '#ff8fb1'); R(x + 4, y - 14, 2, 4, '#ffd166'); R(x - 7, y - 6, 14, 1, '#a87a52'); },
    laptop: (x, y) => { box(x - 7, y - 9, 14, 8, '#dfe4f2', '#7d86ad'); R(x - 5, y - 7, 10, 4, '#6fbdfc'); R(x - 9, y - 1, 18, 2, '#7d86ad'); },
    posters: (x, y) => { box(x - 22, y - 56, 20, 28, '#2b2238', '#d9a441'); R(x - 19, y - 53, 14, 12, '#c94f5f'); R(x - 16, y - 50, 8, 6, '#ffd166'); R(x - 19, y - 38, 14, 2, '#fff'); R(x - 19, y - 34, 9, 2, '#bbb'); box(x + 2, y - 56, 20, 28, '#2b2238', '#d9a441'); R(x + 5, y - 53, 14, 12, '#3f6fb0'); R(x + 9, y - 49, 6, 8, '#fff7c2'); R(x + 5, y - 38, 14, 2, '#fff'); R(x + 5, y - 34, 10, 2, '#bbb'); for (let k = 0; k < 5; k++) { box(x - 20 + k * 9, y - 20, 7, 9, '#fff', '#2b2238'); R(x - 18 + k * 9, y - 18, 3, 5, ['#ff8fb1', '#6fbdfc', '#ffd166', '#7fdcb8', '#b9a0ff'][k]); } },
    camera: (x, y) => { R(x - 1, y - 16, 2, 16, '#555'); R(x - 6, y - 2, 12, 2, '#555'); R(x - 5, y - 8, 1, 7, '#555'); R(x + 4, y - 8, 1, 7, '#555'); box(x - 7, y - 26, 14, 10, '#3a3a48', '#1c1c26'); box(x + 6, y - 24, 5, 6, '#22222c', '#1c1c26'); R(x + 8, y - 22, 2, 2, '#8fd0ff'); R(x - 5, y - 29, 5, 3, '#1c1c26'); R(x - 5, y - 24, 2, 2, '#ef5d7a'); },
    spot: (x, y, t) => { R(x - 1, y - 20, 2, 20, '#555'); R(x - 6, y - 2, 12, 2, '#555'); box(x - 7, y - 30, 12, 10, '#3a3a48', '#1c1c26'); R(x + 5, y - 28, 3, 6, '#fff3b0'); g.globalAlpha = 0.18 + 0.06 * Math.sin(t * 2); g.fillStyle = '#fff3b0'; g.beginPath(); g.moveTo(x + 8, y - 28); g.lineTo(x + 34, y - 6); g.lineTo(x + 34, y + 8); g.lineTo(x + 8, y - 22); g.fill(); g.globalAlpha = 1; },
    clap: (x, y) => { box(x - 8, y - 9, 16, 9, '#22222c', '#111'); R(x - 6, y - 5, 12, 1, '#fff'); R(x - 6, y - 3, 8, 1, '#aaa'); box(x - 8, y - 13, 16, 4, '#fff', '#111'); for (let k = 0; k < 4; k++) R(x - 6 + k * 4, y - 12, 2, 2, '#111'); },
    chair: (x, y) => { R(x - 8, y - 14, 2, 14, '#5e3d27'); R(x + 6, y - 14, 2, 14, '#5e3d27'); R(x - 8, y - 22, 2, 8, '#5e3d27'); R(x + 6, y - 22, 2, 8, '#5e3d27'); R(x - 8, y - 22, 16, 5, '#c94f5f'); R(x - 8, y - 12, 16, 3, '#c94f5f'); R(x - 7, y - 6, 14, 1, '#5e3d27'); },
    onair: (x, y, t) => { const on = Math.floor(t * 1.2) % 4 !== 0; box(x - 20, y - 54, 40, 14, on ? '#ef5d7a' : '#7a3a48', '#3a1c26'); g.fillStyle = on ? '#fff' : '#c9a0a8'; g.font = 'bold 8px monospace'; g.fillText('ON AIR', x - 16, y - 44); box(x - 14, y - 34, 28, 20, '#ffffff', '#b98a6c'); R(x - 6, y - 30, 12, 10, '#ef5d7a'); g.fillStyle = '#fff'; g.beginPath(); g.moveTo(x - 2, y - 28); g.lineTo(x + 4, y - 25); g.lineTo(x - 2, y - 22); g.fill(); R(x - 10, y - 18, 20, 2, '#d9c9bd'); },
    ring: (x, y, t) => { R(x - 1, y - 14, 2, 14, '#777'); R(x - 6, y - 2, 12, 2, '#777'); const c = Math.floor(t * 2) % 2 ? '#fff9d6' : '#fff3b0'; box(x - 8, y - 30, 16, 16, c, '#c9b089'); R(x - 4, y - 26, 8, 8, theme().wall); },
    mic: (x, y) => { R(x - 1, y - 8, 2, 8, '#777'); R(x - 5, y - 1, 10, 2, '#777'); box(x - 3, y - 15, 6, 8, '#3a3a48', '#1c1c26'); R(x - 2, y - 14, 4, 2, '#8a8a9a'); },
    softbox: (x, y) => { R(x - 1, y - 16, 2, 16, '#555'); R(x - 6, y - 2, 12, 2, '#555'); box(x - 10, y - 32, 20, 16, '#fffdf2', '#3a3a48'); R(x - 1, y - 30, 1, 12, '#e6e0c8'); R(x - 8, y - 25, 16, 1, '#e6e0c8'); },
    arcade: (x, y, t) => { box(x - 16, y - 58, 32, 58, '#3b2a7a', '#151530'); box(x - 13, y - 52, 26, 20, '#0d0d22', '#151530'); R(x - 10 + Math.floor(t * 6) % 16, y - 46, 3, 3, '#ffd166'); R(x + 2, y - 40 + Math.floor(t * 3) % 3, 3, 3, '#ff5fa2'); R(x - 8, y - 38, 2, 2, '#7fdcb8'); R(x - 16, y - 30, 32, 3, '#ff5fa2'); box(x - 14, y - 27, 28, 8, '#565aa8', '#151530'); R(x - 9, y - 26, 2, 4, '#ef5d7a'); R(x - 10, y - 27, 4, 2, '#ef5d7a'); R(x + 2, y - 24, 3, 3, '#ffd166'); R(x + 7, y - 24, 3, 3, '#7fdcb8'); R(x - 12, y - 14, 24, 10, '#2a1f5c'); R(x - 3, y - 12, 6, 6, '#151530'); },
    trophy: (x, y) => { box(x - 6, y - 6, 12, 6, '#5e3d27', '#3a2416'); R(x - 1, y - 12, 2, 6, '#d9a441'); box(x - 5, y - 22, 10, 10, '#ffd166', '#a87a1c'); R(x - 8, y - 20, 3, 5, '#d9a441'); R(x + 5, y - 20, 3, 5, '#d9a441'); R(x - 2, y - 19, 2, 4, '#fff7c2'); },
    pad: (x, y) => { box(x - 8, y - 7, 16, 7, '#565aa8', '#151530'); R(x - 6, y - 5, 4, 1, '#fff'); R(x - 5, y - 6, 1, 3, '#fff'); R(x + 3, y - 5, 2, 2, '#ff5fa2'); R(x + 6, y - 4, 1, 1, '#ffd166'); },
    tv: (x, y, t) => { box(x - 12, y - 8, 24, 8, '#3b2a7a', '#151530'); box(x - 11, y - 26, 22, 17, '#0d0d22', '#151530'); R(x - 9, y - 24, 18, 13, ['#2b3a67', '#3a2f6b'][Math.floor(t) % 2]); R(x - 6 + Math.floor(t * 5) % 10, y - 16, 3, 3, '#7fdcb8'); R(x + 4, y - 22, 2, 2, '#ffd166'); },
    chart: (x, y, t) => { box(x - 22, y - 56, 44, 34, '#fffdf8', '#9c8577'); const hs = [6, 10, 9, 15, 20]; hs.forEach((h, k) => R(x - 17 + k * 7, y - 26 - h, 5, h, ['#ffd166', '#ff9f5a', '#ff8fb1', '#7fdcb8', '#6fbdfc'][k])); for (let k = 0; k < 20; k++) R(x - 16 + k * 1.6, y - 34 - k * 0.8, 1, 1, '#ef5d7a'); R(x + 14, y - 51, 4, 1, '#ef5d7a'); R(x + 17, y - 51, 1, 4, '#ef5d7a'); box(x - 14, y - 18, 28, 14, '#ff9f5a', '#a8551d'); g.fillStyle = '#fff'; g.font = 'bold 8px monospace'; g.fillText('SALE', x - 10, y - 8); },
    banner: (x, y) => { R(x - 1, y - 34, 2, 34, '#777'); R(x - 6, y - 2, 12, 2, '#777'); box(x - 8, y - 34, 16, 28, '#ff9f5a', '#a8551d'); R(x - 5, y - 30, 10, 3, '#fff'); R(x - 5, y - 24, 7, 2, '#fff7c2'); R(x - 3, y - 18, 6, 6, '#ffd166'); },
    mega: (x, y) => { box(x - 8, y - 8, 6, 6, '#ef5d7a', '#8e2f3f'); R(x - 2, y - 10, 3, 10, '#fff'); R(x + 1, y - 12, 3, 14, '#ef5d7a'); R(x + 4, y - 14, 2, 18, '#8e2f3f'); R(x + 8, y - 8, 2, 1, '#ffd166'); R(x + 8, y - 5, 3, 1, '#ffd166'); R(x + 8, y - 2, 2, 1, '#ffd166'); },
    boxes: (x, y) => { box(x - 12, y - 12, 14, 12, '#d9a877', '#8a5a3c'); R(x - 6, y - 12, 2, 12, '#b98a5c'); box(x + 1, y - 9, 11, 9, '#e3b98a', '#8a5a3c'); box(x - 8, y - 21, 12, 9, '#e8c49a', '#8a5a3c'); R(x - 3, y - 21, 2, 9, '#b98a5c'); },
    lamp: (x, y) => { R(x - 1, y - 26, 2, 26, '#8a6a45'); R(x - 5, y - 2, 10, 2, '#8a6a45'); box(x - 7, y - 36, 14, 10, '#ffe9a8', '#c9a04a'); g.globalAlpha = 0.16; g.fillStyle = '#ffe9a8'; g.fillRect(x - 12, y - 26, 24, 20); g.globalAlpha = 1; },
    typer: (x, y) => { box(x - 8, y - 6, 16, 6, '#3a3a48', '#1c1c26'); for (let k = 0; k < 5; k++) R(x - 6 + k * 3, y - 4, 2, 1, '#d9d9e3'); box(x - 5, y - 15, 10, 9, '#fffdf8', '#9c8577'); R(x - 3, y - 13, 6, 1, '#b8b0a8'); R(x - 3, y - 11, 5, 1, '#b8b0a8'); },
    books: (x, y) => { ['#b9a0ff', '#ff8fb1', '#7fdcb8', '#ffd166', '#6fbdfc'].forEach((c, k) => { box(x - 10 + (k % 2), y - 5 - k * 5, 20, 5, c, '#5e3d27'); R(x - 7 + (k % 2), y - 3 - k * 5, 6, 1, '#fff'); }); },
    map: (x, y) => { box(x - 22, y - 56, 44, 36, '#cfe8f5', '#7fae8a'); R(x - 16, y - 50, 10, 8, '#8fd0a0'); R(x - 14, y - 42, 6, 10, '#8fd0a0'); R(x - 2, y - 52, 8, 6, '#8fd0a0'); R(x, y - 44, 6, 12, '#8fd0a0'); R(x + 8, y - 50, 10, 10, '#8fd0a0'); R(x + 12, y - 36, 6, 5, '#8fd0a0'); for (const [px, py] of [[-12, -46], [3, -40], [12, -46], [14, -33]]) { R(x + px, y + py, 2, 2, '#ef5d7a'); R(x + px, y + py + 2, 1, 2, '#8e2f3f'); } box(x - 14, y - 16, 28, 10, '#fffdf8', '#9c8577'); R(x - 11, y - 13, 16, 1, '#b8b0a8'); R(x - 11, y - 10, 20, 1, '#b8b0a8'); },
    globe: (x, y, t) => { R(x - 5, y - 3, 10, 3, '#8a6a45'); R(x - 1, y - 8, 2, 5, '#8a6a45'); box(x - 8, y - 24, 16, 16, '#7fc4ff', '#3f6fb0'); const o = Math.floor(t * 2) % 8; R(x - 6 + o % 6, y - 21, 5, 4, '#8fd0a0'); R(x - 4 + (o + 3) % 7, y - 14, 4, 4, '#8fd0a0'); },
    papers: (x, y) => { box(x - 9, y - 6, 12, 6, '#fffdf8', '#9c8577'); R(x - 7, y - 4, 8, 1, '#b8b0a8'); box(x + 2, y - 9, 8, 8, '#d9ecf5', '#3f6fb0'); R(x + 9, y - 2, 4, 2, '#8a6a45'); },
    cabinet: (x, y) => { box(x - 10, y - 28, 20, 28, '#a9b8a0', '#5d7a59'); for (let k = 0; k < 3; k++) { box(x - 8, y - 26 + k * 9, 16, 7, '#c2cfb9', '#5d7a59'); R(x - 3, y - 23 + k * 9, 6, 2, '#5d7a59'); } },
    screen: (x, y, t) => { box(x - 22, y - 56, 44, 40, '#16202e', '#0b111a'); for (let k = 0; k < 6; k++) { const h = 4 + ((k * 7 + Math.floor(t * 2)) % 12); R(x - 18 + k * 5, y - 22 - h, 3, h, '#6fc0b0'); } for (let k = 0; k < 16; k++) R(x - 18 + k * 2.2, y - 44 - Math.round(Math.sin(k * 0.8 + t * 2) * 4), 2, 1, '#ffd166'); box(x + 9, y - 52, 10, 10, '#16202e', '#6fbdfc'); R(x + 14, y - 51, 4, 4, '#ff8fb1'); R(x - 20, y - 14, 40, 2, '#6e8196'); },
    tablet: (x, y) => { box(x - 8, y - 10, 16, 10, '#16202e', '#0b111a'); R(x - 6, y - 8, 5, 5, '#6fc0b0'); R(x - 4, y - 8, 3, 3, '#ffd166'); R(x + 1, y - 7, 5, 1, '#fff'); R(x + 1, y - 5, 4, 1, '#9fb1c4'); },
    goods: (x, y) => { box(x - 22, y - 58, 44, 58, '#f3cfa4', '#8a5a3c'); for (let k = 0; k < 3; k++) { R(x - 20, y - 42 + k * 18, 40, 2, '#b98a6c'); for (let b = 0; b < 4; b++) { const c = ['#ff8fb1', '#6fbdfc', '#ffd166', '#7fdcb8', '#b9a0ff', '#ff9f5a'][(b + k * 2) % 6]; if ((b + k) % 3 === 0) { box(x - 18 + b * 10, y - 52 + k * 18, 8, 10, c, '#8a5a3c'); R(x - 15 + b * 10, y - 55 + k * 18, 2, 3, '#8a5a3c'); } else if ((b + k) % 3 === 1) { box(x - 18 + b * 10, y - 50 + k * 18, 8, 8, c, '#8a5a3c'); R(x - 15 + b * 10, y - 50 + k * 18, 2, 8, '#fff'); } else { R(x - 16 + b * 10, y - 53 + k * 18, 4, 11, c); R(x - 15 + b * 10, y - 55 + k * 18, 2, 2, '#8a5a3c'); } } } },
    manne: (x, y) => { R(x - 1, y - 12, 2, 12, '#8a6a45'); R(x - 5, y - 2, 10, 2, '#8a6a45'); box(x - 6, y - 28, 12, 16, '#ff9db8', '#b0607a'); R(x - 2, y - 32, 4, 4, '#ffe3cf'); R(x - 8, y - 26, 2, 8, '#ff9db8'); R(x + 6, y - 26, 2, 8, '#ff9db8'); },
    gift: (x, y) => { box(x - 7, y - 10, 14, 10, '#ff8fb1', '#b0607a'); R(x - 1, y - 10, 2, 10, '#ffd166'); R(x - 7, y - 6, 14, 2, '#ffd166'); R(x - 4, y - 13, 3, 3, '#ffd166'); R(x + 1, y - 13, 3, 3, '#ffd166'); },
    parcels: (x, y) => { box(x - 13, y - 12, 14, 12, '#d9a877', '#8a5a3c'); R(x - 7, y - 12, 2, 5, '#fff7c2'); box(x + 1, y - 10, 12, 10, '#e3b98a', '#8a5a3c'); R(x + 6, y - 10, 2, 4, '#fff7c2'); box(x - 8, y - 22, 13, 10, '#e8c49a', '#8a5a3c'); R(x - 3, y - 22, 2, 4, '#fff7c2'); R(x - 6, y - 16, 5, 3, '#fff'); },
    snack: (x, y) => { R(x - 11, y - 9, 6, 5, '#fff'); R(x + 1, y - 8, 8, 4, '#d9955f'); R(x + 3, y - 7, 1, 1, '#7a4b2b'); R(x + 6, y - 6, 1, 1, '#7a4b2b'); },
  };
  function drawWindow(x, y, t) {
    const [c1, c2, day] = sky();
    box(x - 2, y - 2, 76, 50, '#ffffff', '#b98a6c');
    R(x, y, 72, 46, c1); R(x, y + 26, 72, 20, c2);
    if (day) { const cx = (t * 4) % 110 - 30; for (const [ox, oy] of [[0, 8], [46, 18]]) { const px = Math.round((cx + ox) % 110 - 20); g.save(); g.beginPath(); g.rect(x, y, 72, 46); g.clip(); R(x + px, y + oy, 18, 5, '#fff'); R(x + px + 4, y + oy - 3, 9, 3, '#fff'); g.restore(); } }
    else { for (const [sx, sy] of [[8, 8], [30, 14], [52, 6], [62, 22], [18, 26]]) if ((Math.floor(t * 2) + sx) % 5) R(x + sx, y + sy, 1, 1, '#fff7c2'); R(x + 50, y + 8, 8, 8, '#fff3b0'); R(x + 53, y + 8, 5, 5, c1); }
    R(x + 35, y, 2, 46, '#fff'); R(x, y + 22, 72, 2, '#fff');
    const cu = theme().curtain; R(x - 4, y - 4, 10, 40, cu); R(x + 66, y - 4, 10, 40, cu); R(x - 4, y + 30, 8, 4, shade(cu, -0.2)); R(x + 68, y + 30, 8, 4, shade(cu, -0.2));
    R(x - 4, y + 48, 80, 3, '#d9a07a');
  }
  function drawPlant(x, y) { box(x, y, 12, 10, '#ffb38a', '#a05f45'); R(x + 5, y - 8, 2, 8, '#4fae7c'); R(x + 1, y - 10, 5, 5, '#6fd3a8'); R(x + 6, y - 13, 5, 6, '#57c191'); R(x + 3, y - 15, 4, 4, '#8be3bd'); }
  function drawBackground(t) {
    const T = theme(), P = T.props;
    R(0, 0, W, 86, T.wall); for (let x = 0; x < W; x += 24) R(x, 0, 12, 80, T.wall2);
    for (let x = 6; x < W; x += 24) for (let y = 14; y < 76; y += 20) R(x + ((y / 20) & 1) * 12, y, 2, 2, T.dot);
    R(0, 0, W, 5, T.trim); R(0, 78, W, 6, T.base); R(0, 84, W, 2, shade(T.base, -0.25));
    for (let y = 86, r = 0; y < H; y += 14, r++) for (let x = -24 + (r & 1) * 24; x < W; x += 48) { R(x, y, 48, 14, (r + Math.floor(x / 48)) & 1 ? T.fa : T.fb); R(x, y + 13, 48, 1, T.fl); R(x + 47, y, 1, 14, T.fl); }
    drawWindow(26, 18, t); drawWindow(382, 18, t + 40);
    // 화이트보드
    box(170, 10, 140, 60, '#fffdf8', '#9c8577'); R(172, 66, 136, 3, '#d9c9bd'); R(180, 64, 8, 3, '#ff8fb1'); R(192, 64, 8, 3, '#6fbdfc');
    PROPS[P[0]](136, 82, t); // 벽 소품
    // 시계
    const d = new Date(); box(326, 22, 18, 18, '#fff', '#9c8577'); R(334, 30, 2, 2, OUT);
    const hand = (ang, len, c) => { for (let i = 1; i <= len; i++) R(334.5 + Math.sin(ang) * i, 30.5 - Math.cos(ang) * i, 1, 1, c); };
    hand((d.getHours() % 12 + d.getMinutes() / 60) / 12 * 6.283, 4, OUT); hand(d.getMinutes() / 60 * 6.283, 6, '#ff6f91');
    PROPS[P[1]](98, 79, t); PROPS[P[2]](352, 79, t);
    // 휴게실
    box(344, 140, 130, 78, T.rug, T.rugL); for (let x = 350; x < 470; x += 12) R(x, 146, 6, 2, shade(T.rugL, 0.35)), R(x, 210, 6, 2, shade(T.rugL, 0.35));
    box(352, 96, 92, 16, shade(T.sofa, -0.12), T.sofaD); box(352, 108, 92, 18, T.sofa, T.sofaD); box(348, 102, 8, 26, shade(T.sofa, -0.12), T.sofaD); box(440, 102, 8, 26, shade(T.sofa, -0.12), T.sofaD); R(398, 109, 1, 16, shade(T.sofa, -0.25));
    box(388, 160, 34, 18, '#f3cfa4', '#8a5a3c'); PROPS[P[3]](405, 173, t); // 탁자 위 소품
    // 커피머신 & 정수기
    box(452, 88, 22, 30, '#e9e4f0', '#7d7390'); R(456, 92, 14, 6, '#5a4f70'); R(458, 93, 2, 2, '#7fdcb8'); R(462, 93, 2, 2, '#ff8fb1'); R(459, 104, 8, 8, '#4a3340'); R(461, 108, 4, 4, '#fff');
    if (Math.floor(t * 3) % 2) R(462, 102, 1, 3, '#fff');
    box(456, 118, 14, 8, '#d9a07a', '#8a5a3c');
    PROPS[P[4]](468, 317, t); // 구석 소품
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
    let pose = 'idle', f = Math.floor(t * 8 + i * 3), eyes = 'open', oy = 0;
    const sleeping = e.mode === 'sleep' && e.arrived;
    const blink = Math.floor(t * 0.5 + i * 0.37) % 7 === 0 && (t * 0.5 + i * 0.37) % 1 < 0.15;
    if (sleeping) { pose = 'sleep'; f = Math.floor(t * 3 + i * 5); }
    else if (e.moving) { pose = 'walk'; f = Math.floor(t * 18 + i * 3); }
    else if (e.celebrate > t) { pose = 'happy'; f = Math.floor(t * 16); oy = -Math.abs(Math.sin((e.celebrate - t) * 9)) * 6; }
    else if (a.speaking && e.arrived) { if (Math.floor(t * 3) % 2) pose = 'happy'; f = Math.floor(t * 12); }
    else if (e.seated && a.status === 'working' && a.act === 'read') { f = Math.floor(t * 5 + i * 3); if (Math.floor(t * 0.7 + i * 0.3) % 4 === 0) eyes = 'closed'; }
    else if (e.seated && a.status === 'working') { pose = 'work'; f = Math.floor(t * 12 + i * 3); if (blink) eyes = 'closed'; }
    else if (blink) eyes = 'closed';
    const s = sprite(look, pose, f, eyes), sx = Math.round(e.x - 18), sy = Math.round(e.y - 35 + oy);
    if (e.px != null && Math.abs(e.x - e.px) > .05) e.face = e.x > e.px ? 1 : -1; e.px = e.x; // 걷는 방향을 본다
    if (!e.seated && !sleeping) { g.fillStyle = 'rgba(40,40,60,.16)'; g.beginPath(); g.ellipse(e.x, e.y, pose === 'walk' ? 13 : 11, 2.5, 0, 0, Math.PI * 2); g.fill(); }
    if (pose === 'walk' && e.face === -1) { g.save(); g.translate(sx + 36, sy); g.scale(-1, 1); g.drawImage(s, 0, 0, 36, 36); g.restore(); }
    else g.drawImage(s, sx, sy + (sleeping ? 3 : 0), 36, 36);
    if (sleeping) { const ph = (t * 0.6 + i * 0.3) % 1; g.globalAlpha = 1 - ph; g.fillStyle = '#7d86ad'; g.font = 'bold 9px monospace'; g.fillText('z', e.x + 10 + ph * 6, e.y - 30 - ph * 14); g.globalAlpha = 1; }
  }

  function frame(now) {
    requestAnimationFrame(frame);
    if (now - last < 33) return; const dt = Math.min(0.2, (now - last) / 1000); last = now;
    const t = (now - t0) / 1000;
    if (!state || document.hidden) return;
    g.setTransform(2, 0, 0, 2, 0, 0); g.imageSmoothingEnabled = false;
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
    if (false) items.push({ y: cat.y, draw: () => { const hop = Math.hypot(cat.tx - cat.x, cat.ty - cat.y) > 1 ? Math.floor(t * 8) % 2 : 0; g.save(); g.translate(Math.round(cat.x), Math.round(cat.y - 18 - hop)); if (cat.flip) g.scale(-1, 1); g.drawImage(catSprite(), -10, 0, 20, 20); g.restore(); } });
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
  const escH = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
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
      // 머리 위 이름표: 어떤 직원인지(이름·역할)와 지금 하는 일
      const job = a.status === 'off' ? '🏖️ 휴가 중' : a.status === 'working' ? '📌 ' + cut((state.tasks.find(x => x.status === 'running' && x.runBy === a.id) || {}).title || '업무 중', 22)
        : a.status === 'meeting' ? '🗣️ 회의 중' : a.status === 'review' ? '🔍 검토 중' : a.status === 'sleep' ? '💤 사용량 충전 중' : '☕ 대기 중';
      const hd = el('h' + a.id, 'head'), hh = `<b>${escH(cut(a.name, 10))}</b> ${escH(cut(a.role || '', 14))}<i>${escH(job)}</i>`;
      if (hd._h !== hh) { hd.innerHTML = hh; hd._h = hh; } hd.classList.toggle('busy', a.status === 'working'); pos(hd, e.x, Math.max(16, e.y - 37)); hd.onclick = () => onPick(a);
      let text = '', cls = 'bubble';
      if (e.say && e.sayUntil > t) { text = e.say; cls += ' report'; }
      else if (e.mode === 'sleep' && e.arrived) text = a.status === 'off' ? '휴가 중' : '💤 충전 중';
      else if (a.status === 'working' && e.seated) text = cut(a.activity || '🤔 생각 중', 26);
      else if (e.mode === 'review' && e.arrived) text = '🔍 검토 중';
      else if (e.mode === 'meeting' && e.arrived) text = a.speaking ? '🗣️ ' + '···'.slice(0, 1 + Math.floor(t * 3) % 3) : '';
      else if (e.mode === 'idle' && state.tasks.some(x => x.status === 'waiting' && x.runBy === a.id)) { text = '🙋 질문 있어요!'; cls += ' ask'; }
      else if (e.mode === 'idle' && e.idleSay && e.idleUntil > performance.now() && !e.moving) text = e.idleSay;
      if (text) { const b = el('b' + a.id, cls); b.className = cls; let by = e.y - (e.mode === 'sleep' && i % 8 < 6 ? 30 : 38) - 22; const big = cls.includes('report');
        for (let k = 0; k < 4 && placed.some(p => Math.abs(p.x - e.x) < (big || p.big ? 76 : 50) && Math.abs(p.y - by) < (big || p.big ? 30 : 14)); k++) by -= big ? 30 : 14;
        placed.push({ x: e.x, y: by, big }); pos(b, e.x, Math.max(26, by)); if (b.textContent !== text) b.textContent = text; b.onclick = () => onPick(a); }
    });
    for (const [k, n] of els) if (!n._used) { n.remove(); els.delete(k); }
  }

  window.Office = {
    HAIR, CLOTH, STYLES, avatarURL, THEMES: Object.entries(THEMES).map(([id, v]) => ({ id, name: v.name })),
    init(c, ov, pick) { canvas = c; c.width = W * 2; c.height = H * 2; g = c.getContext('2d'); // 화면은 2배 촘촘하게 그린다 (고양이 스프라이트가 화면 점과 1:1)
       overlay = ov; onPick = pick || onPick; requestAnimationFrame(frame); },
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
