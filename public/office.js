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

  // ── 고양이 직원 스프라이트: 통통한 덩어리 고양이 (24x24 굵은 도트 · 옷 없음) ──
  // 머리와 몸이 한 덩어리, 점 눈, 분홍 볼, 굵은 외곽선. 포즈마다 16장면: 숨쉬기, 꼬리 까딱, 뒤뚱뒤뚱 걷기, 타자 치기, 폴짝, 식빵 굽기
  const N = 24, INK = '#2b2630';
  const spriteCache = new Map();
  function sprite(look, pose, f, eyes) {
    f = ((f | 0) % 16 + 16) % 16; pose = pose || 'idle'; eyes = pose === 'sleep' || pose === 'groom' || pose === 'stretch' ? 'closed' : pose === 'happy' ? 'happy' : eyes || 'open';
    const key = `${look.hair}|${look.style}|${pose}|${f}|${eyes}`;
    if (spriteCache.has(key)) return spriteCache.get(key);
    const fur = HAIR[Math.abs(look.hair) % HAIR.length], style = Math.abs(look.style) % STYLES.length, dark = /^#[3-7]/.test(fur);
    const C = { fur, lite: shade(fur, dark ? 0.8 : 0.65), deep: shade(fur, dark ? 0.3 : -0.3), edge: shade(fur, dark ? -0.3 : -0.14), blush: '#ffb0c4', eye: dark ? '#fff3b0' : INK, orange: '#f2a65a' };
    const px = new Array(N * N).fill(null), body = new Uint8Array(N * N);
    const set = (x, y, c, onlyFur) => { x = Math.round(x); y = Math.round(y); if (x < 0 || y < 0 || x >= N || y >= N) return; const i = y * N + x; if (onlyFur && !body[i]) return; px[i] = c; if (!onlyFur) body[i] = 1; };
    const ell = (cx, cy, rx, ry, c, onlyFur) => { for (let y = Math.floor(cy - ry); y <= cy + ry; y++) for (let x = Math.floor(cx - rx); x <= cx + rx; x++) if (((x + .5 - cx) / rx) ** 2 + ((y + .5 - cy) / ry) ** 2 <= 1) set(x, y, c, onlyFur); };
    const dots = (list, c, onlyFur) => { for (const [x, y] of list) set(x, y, c, onlyFur); };
    const sleep = pose === 'sleep', walk = pose === 'walk', work = pose === 'work', happy = pose === 'happy';
    const step = f >> 2 & 1, beat = f >> 3 & 1;                 // 빠른 박자 / 느린 박자
    const sq = sleep ? beat : walk ? step : work ? (f >> 1 & 1) : beat; // 숨쉴 때 1칸 납작해짐
    const dx = walk ? (step ? 1 : 0) : 0;                       // 뒤뚱뒤뚱
    const cx = 10.5 + dx, tipC = style === 4 ? C.deep : style === 1 ? C.lite : style === 2 ? C.orange : C.fur;
    const k2 = () => (f >> 2) % 4 === 1 ? 1 : 0;
    const roll = pose === 'roll', sit = pose === 'sit', groom = pose === 'groom', stretch = pose === 'stretch';
    const rot = (cx0, cy0, rx, ry, ang, c, onlyFur) => { const ca = Math.cos(ang), sa = Math.sin(ang); for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) { const X = x + .5 - cx0, Y = y + .5 - cy0, u = X * ca + Y * sa, v = -X * sa + Y * ca; if ((u / rx) ** 2 + (v / ry) ** 2 <= 1) set(x, y, c, onlyFur); } };
    if (stretch) {
      // 기지개: 앞발을 쭉 뻗고 엉덩이를 치켜든다
      const k = beat, ec = style === 4 ? C.deep : C.fur;
      dots([[20, 9 - k], [21, 8 - k], [21, 7 - k], [20, 10], [20, 11]], C.fur); dots([[21, 8 - k], [21, 7 - k]], tipC);   // 치켜든 꼬리
      rot(13.5, 15.5 - k * .3, 8.2, 4.8, -.42 - k * .06, C.fur);                                    // 비스듬한 몸
      ell(17, 14, 4.6, 4.8, C.fur); dots([[15, 21], [16, 21], [18, 21], [19, 21], [15, 20], [16, 20], [18, 20], [19, 20], [17, 20], [17, 19], [16, 19], [18, 19]], C.fur);   // 엉덩이 · 뒷발
      ell(6.5, 17.5, 5, 4.2, C.fur);                                                                // 낮춘 머리
      dots([[2, 11], [2, 12], [3, 12], [2, 13], [3, 13], [4, 13]], style === 2 ? C.orange : ec); dots([[10, 11], [10, 12], [9, 12], [10, 13], [9, 13], [8, 13], [11, 13]], style === 2 ? C.deep : ec);
      dots([[0, 21], [1, 21], [2, 21], [3, 21], [4, 21], [0, 22], [1, 22], [2, 22], [3, 22], [4, 22], [5, 22], [6, 22]], style === 1 ? C.lite : style === 4 ? C.deep : C.fur);   // 쭉 뻗은 앞발
      if (style === 1) ell(11, 19, 3, 1.6, C.lite, true);
      if (style === 2) { ell(18, 13, 2.6, 2.6, C.orange, true); ell(12, 15, 2, 2, C.deep, true); }
      if (style === 3) dots([[12, 12], [12, 13], [15, 10], [15, 11], [18, 10], [18, 11], [6, 14], [7, 14]], C.deep, true);
      if (style === 4) ell(6.5, 18.5, 2.8, 2.2, C.deep, true);
    } else if (roll) {
      // 발라당: 배를 보이고 비스듬히 누워 앞발을 오므린다. 발과 꼬리를 꼼지락
      const k = step, rx0 = beat ? 0 : 0, A = .66, legC = style === 4 ? C.deep : C.fur, pawC = style === 1 ? C.lite : style === 4 ? C.deep : C.fur;
      const hc = legC === C.fur ? pawC : legC;
      dots([[20, 21], [21, 21], [22, 21], [22, 20], [23, 20 - k], [23, 19 - k]], C.fur); dots([[23, 20 - k], [23, 19 - k]], tipC);   // 꼬리
      ell(21 - k * .5, 11.5 + k, 2.3, 2.3, hc); ell(15.5, 21.3 - k * .6, 2.4, 2.1, hc);                    // 뒷발 (몸 밖으로 쏙)
      rot(14, 15, 7.6, 6.9, .5, C.fur);                                                                  // 통통한 몸
      ell(8, 9.5, 6.4, 5.8, C.fur);                                                                       // 머리 (왼쪽 위)
      dots([[1, 3], [2, 3], [1, 4], [2, 4], [3, 4], [2, 5], [3, 5], [4, 5], [3, 6]], style === 2 ? C.orange : style === 4 ? C.deep : C.fur);   // 귀
      dots([[11, 1], [11, 2], [10, 2], [12, 3], [11, 3], [10, 3], [12, 4], [11, 4], [10, 4], [13, 4]], style === 2 ? C.deep : style === 4 ? C.deep : C.fur);
      rot(15, 16, 5.3, 4.6, .5, C.lite, true);                                                           // 배
      if (style === 2) { ell(19.5, 16, 2.2, 2.6, C.orange, true); ell(9, 17, 2.2, 2, C.deep, true); }
      if (style === 3) { dots([[19, 12], [20, 13], [20, 16], [21, 17], [8, 16], [9, 17], [11, 20], [12, 21]], C.deep, true); dots([[6, 5], [7, 5], [7, 6]], C.deep, true); }
      if (style === 4) ell(8, 10.5, 3.2, 2.6, C.deep, true);
      // 가슴 위에 오므린 앞발: 작은 덩어리에 어두운 밑줄
      const paw = (x, y, c) => { dots([[x, y], [x + 1, y], [x, y + 1], [x + 1, y + 1]], c, true); dots([[x - 1, y + 1], [x, y + 2], [x + 1, y + 2], [x + 2, y + 1]], INK, true); };
      paw(11, 14 + k, pawC === C.lite ? C.fur : pawC); paw(15, 12 + (1 - k), pawC === C.lite ? C.fur : pawC);
    } else if (sit) {
      // 뒤돌아 앉기: 몸은 옆으로 돌리고 고개만 돌려 이쪽을 본다. 꼬리는 앞으로 감아 끝만 까딱
      const k = (f >> 2) % 4 === 1 ? 1 : 0, ec = style === 4 ? C.deep : C.fur;
      ell(13.5, 17.2, 7.9, 5.3, C.fur); ell(12, 13.5, 6.4, 4.2, C.fur); ell(cx + .5, 10.5 + sq, 6.4, 5, C.fur);
      dots([[5, 2], [5, 3], [6, 3], [4, 4], [5, 4], [6, 4], [4, 5], [5, 5], [6, 5], [7, 5], [4, 6], [5, 6], [6, 6], [7, 6]].map(([x, y]) => [x, y + sq]), style === 2 ? C.orange : ec);
      dots([[16, 2], [16, 3], [15, 3], [17, 4], [16, 4], [15, 4], [17, 5], [16, 5], [15, 5], [14, 5], [17, 6], [16, 6], [15, 6], [14, 6]].map(([x, y]) => [x, y + sq]), style === 2 ? C.deep : ec);
      dots([[5, 21], [4, 21], [4, 20 - k], [3, 20 - k], [3, 19 - k]], C.fur);                        // 꼬리 끝 (몸 밖)
    } else if (sleep) {
      // 식빵 자세: 납작하고 넓게
      ell(cx + .5, 18.5 - sq * .5, 9.5, 4.6 + sq * .5, C.fur); ell(cx + .5, 15.5, 6.5, 4.2, C.fur);
      dots([[5, 9], [5, 10], [6, 10], [4, 11], [5, 11], [6, 11], [7, 11], [16, 9], [16, 10], [15, 10], [17, 11], [16, 11], [15, 11], [14, 11]].map(([x, y]) => [x + dx, y + sq]), style === 4 ? C.deep : C.fur);
      dots([[19, 21], [20, 21], [21, 21], [21, 20], [20, 22], [19, 22], [18, 22]], C.fur); dots([[21, 20], [21, 21]], tipC); // 몸에 붙인 꼬리
    } else {
      const top = sq + (happy ? 0 : 0);
      // 꼬리: 바닥에서 올라가 끝이 까딱
      const wag = sleep ? 0 : happy ? step : (f >> 2) % 4;      // 0..3
      const tail = [[18, 21], [19, 21], [20, 21], [21, 21], [21, 20], [21, 19]];
      const tips = [[[21, 18], [20, 17]], [[21, 18], [21, 17]], [[22, 18], [22, 17]], [[21, 18], [21, 17]]][wag];
      dots(tail, C.fur); dots(tips, tipC); if (style === 3) dots([[20, 21], [21, 19]], C.deep, true);
      // 몸통(아래가 통통) + 머리(위) 를 한 덩어리로
      ell(cx + .5, 16.5 + top * .5, 8.3, 6.4 - top * .5, C.fur);
      ell(cx + .5, 10.5 + top, 6.4, 5, C.fur);
      ell(cx + .5, 13.5 + top, 7.3, 5, C.fur);
      // 귀
      const tw = pose === 'idle' && f === 6 ? 1 : 0, ec = style === 4 ? C.deep : C.fur;
      dots([[5, 2], [5, 3], [6, 3], [4, 4], [5, 4], [6, 4], [4, 5], [5, 5], [6, 5], [7, 5], [4, 6], [5, 6], [6, 6], [7, 6]].map(([x, y]) => [x + dx, y + top]), style === 2 ? C.orange : ec);
      dots([[16, 2 - tw], [16, 3], [15, 3], [17, 4], [16, 4], [15, 4], [17, 5], [16, 5], [15, 5], [14, 5], [17, 6], [16, 6], [15, 6], [14, 6]].map(([x, y]) => [x + dx, y + top]), style === 2 ? C.deep : ec);
      // 발: 걷거나 타자 칠 때 번갈아 든다
      const l = walk ? step : 0, r = walk ? 1 - step : 0;
      dots([[7, 22 - l], [8, 22 - l], [13, 22 - r], [14, 22 - r]].map(([x, y]) => [x + dx, y]), style === 1 ? C.lite : style === 4 ? C.deep : C.fur);
      if (happy) dots([[1 + dx, 12 - step], [2 + dx, 13 - step], [20 + dx, 12 - (1 - step)], [19 + dx, 13 - (1 - step)]], C.fur); // 만세
    }
    const oy = sleep ? 5 : sq;                                   // 얼굴 높이
    if (!roll && !stretch) {
    // 무늬
    if (style === 1) { ell(cx + .5, 17.5 + (sleep ? 1 : 0), 4.2, 4, C.lite, true); dots([[10 + dx, 12 + oy], [11 + dx, 12 + oy], [10 + dx, 13 + oy], [11 + dx, 13 + oy]], C.lite, true); }
    if (style === 2) { ell(6 + dx, 8 + oy, 3.2, 3, C.orange, true); ell(16 + dx, 17, 3, 3.4, C.deep, true); ell(5 + dx, 18, 2.6, 2.6, C.orange, true); }
    if (style === 3) { dots([[10, 6], [11, 6], [9, 7], [12, 7], [10, 7], [11, 7]].map(([x, y]) => [x + dx, y + oy]), C.deep, true); for (const y of [15, 17, 19]) dots([[2 + dx, y], [3 + dx, y], [4 + dx, y + (y === 17 ? 0 : 0)], [19 + dx, y], [18 + dx, y], [17 + dx, y]].filter((_, k) => y === 17 || k % 3 !== 2), C.deep, true); }
    if (style === 4) { ell(cx + .5, 11 + oy, 3.6, 2.8, C.deep, true); }
    }
    if (sit) { // 등 선 · 앞으로 감은 꼬리
      dots([[16, 13], [17, 14], [18, 15]], C.edge, true);
      for (let x = 6; x <= 17; x++) set(x, 19 + (x > 15 ? 1 : 0), INK, true);
      for (let x = 5; x <= 17; x++) { set(x, 20 + (x > 15 ? 1 : 0), x < 8 ? tipC : style === 3 && x % 3 === 0 ? C.deep : C.fur, true); set(x, 21, x < 8 ? tipC : C.fur, true); }
      dots([[4, 20 - k2()], [3, 20 - k2()], [3, 19 - k2()]], tipC, true);
    }
    // 가장자리 음영 (오른쪽 아래)
    const base = px.slice();
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) { const i = y * N + x; if (base[i] !== C.fur) continue; const rgt = x + 1 < N && body[i + 1], dwn = y + 1 < N && body[i + N]; if (!rgt || !dwn) px[i] = C.edge; }
    if (stretch) { // 낮춘 얼굴: 눈을 꼭 감고 쭈욱
      dots([[3, 17], [4, 17], [8, 17], [9, 17]], style === 4 && !dark ? '#bfe6ff' : C.eye, true);
      dots([[2, 19], [3, 19], [9, 19], [10, 19]], C.blush, true); dots([[6, 18], [5, 19], [7, 19]], dark ? '#fff3b0' : INK, true);
    } else if (roll) { // 누운 얼굴 (비스듬히)
      const e2 = style === 4 && !dark ? '#bfe6ff' : C.eye;
      if (eyes === 'closed') dots([[4, 10], [5, 10], [10, 9], [11, 9]], e2, true); else dots([[5, 9], [5, 10], [10, 8], [10, 9]], e2, true);
      dots([[3, 12], [4, 12], [11, 11], [12, 11]], C.blush, true); dots([[7, 11], [8, 11], [6, 12], [9, 12]], dark ? '#fff3b0' : INK, true);
    } else {
    const ex1 = 6 + dx, ex2 = 15 + dx, ey = 10 + oy, ec2 = style === 4 && !dark ? '#bfe6ff' : C.eye;
    const yawn = eyes === 'yawn1' ? 1 : eyes === 'yawn2' ? 2 : 0;
    if (yawn) dots([[ex1 - 1, ey - 1], [ex1, ey - 2 + (yawn === 1 ? 1 : 0)], [ex1 + 1, ey - 1], [ex2 - 1, ey - 1], [ex2, ey - 2 + (yawn === 1 ? 1 : 0)], [ex2 + 1, ey - 1]], ec2, true); // 질끈 감은 눈
    else if (eyes === 'closed') dots([[ex1 - 1, ey], [ex1, ey], [ex2, ey], [ex2 + 1, ey]], ec2, true);
    else if (eyes === 'happy') dots([[ex1 - 1, ey], [ex1, ey - 1], [ex1 + 1, ey], [ex2 - 1, ey], [ex2, ey - 1], [ex2 + 1, ey]], ec2, true);
    else dots([[ex1, ey - 1], [ex1, ey], [ex2, ey - 1], [ex2, ey]], ec2, true);
    dots([[ex1 - 1, ey + 2], [ex1, ey + 2], [ex2, ey + 2], [ex2 + 1, ey + 2]], C.blush, true);
    const mc = dark ? '#fff3b0' : INK;
    if (yawn) { // 하품: 입을 쩍 — 어두운 테두리, 분홍 입 안과 혀
      const my = ey + (yawn === 2 ? 3 : 2), rx = yawn === 2 ? 4.7 : 3, ry = yawn === 2 ? 4 : 2.3;
      ell(cx + .5, my, rx, ry, INK, true); ell(cx + .5, my, rx - 1, ry - 1, '#e8707f', true);
      if (yawn === 2) { ell(cx + .5, ey + 5.2, 2, 1.2, '#ff9db0', true); }
    } else if (groom) { // 세수: 앞발을 들어 얼굴을 쓱쓱, 혀 날름
      const k = step, gx = 13, gy = ey - 1 + k, pc = style === 4 ? C.deep : fur === '#fff7ee' || style === 1 ? '#fff' : C.lite;
      dots([[9, ey + 1], [10, ey + 1]], mc, true); dots([[9, ey + 2], [10, ey + 2]], '#ff8fa8', true);          // 혀 날름
      for (let y = gy; y < gy + 3; y++) for (let x = gx; x < gx + 3; x++) set(x, y, pc, true);                    // 든 앞발
      dots([[gx - 1, gy], [gx - 1, gy + 1], [gx - 1, gy + 2], [gx, gy + 3], [gx + 1, gy + 3], [gx + 2, gy + 3], [gx, gy - 1], [gx + 1, gy - 1], [gx + 2, gy - 1]], INK, true);
      for (let y = gy + 4; y < 19; y++) set(gx + 3, y, C.edge, true);                                             // 팔 선
    } else if (happy) dots([[10 + dx, ey + 1], [11 + dx, ey + 1], [10 + dx, ey + 2], [11 + dx, ey + 2], [9 + dx, ey + 1], [12 + dx, ey + 1]], '#ff8fa8', true);
    else if (!sleep) dots([[10 + dx, ey + 1], [11 + dx, ey + 1], [9 + dx, ey + 2], [12 + dx, ey + 2]], mc, true);
    else dots([[10 + dx, ey + 1], [11 + dx, ey + 1]], mc, true);
    // 타자: 앞발 두 개가 번갈아 톡톡
    if (work) { const t2 = f >> 1 & 1; dots([[7 + dx, 17 - t2], [8 + dx, 17 - t2], [13 + dx, 16 + t2], [14 + dx, 16 + t2]], C.lite, true); dots([[7 + dx, 18 - t2], [8 + dx, 18 - t2], [13 + dx, 17 + t2], [14 + dx, 17 + t2]], C.edge, true); }
    else if (!sleep && !happy && !sit) dots([[8 + dx, 20], [8 + dx, 21], [13 + dx, 20], [13 + dx, 21]], C.edge, true); // 앞다리 선
    }
    // 굵은 외곽선
    const cv = document.createElement('canvas'); cv.width = N; cv.height = N; const cg = cv.getContext('2d');
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) { const i = y * N + x; let c = px[i];
      if (!c) { if ((x > 0 && body[i - 1]) || (x < N - 1 && body[i + 1]) || (y > 0 && body[i - N]) || (y < N - 1 && body[i + N])) c = INK; else continue; }
      cg.fillStyle = c; cg.fillRect(x, y, 1, 1); }
    spriteCache.set(key, cv); return cv;
  }
  function avatarURL(look) {
    const s = sprite(look, 'idle', 0), c = document.createElement('canvas'); c.width = 66; c.height = 66;
    const g = c.getContext('2d'); g.imageSmoothingEnabled = false; g.drawImage(s, 0, 1, 22, 22, 0, 0, 66, 66); return c.toDataURL();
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
    let pose = 'idle', f = Math.floor(t * 8 + i * 3), eyes = 'open', oy = 0, heart = -1;
    const sleeping = e.mode === 'sleep' && e.arrived;
    const blink = Math.floor(t * 0.5 + i * 0.37) % 7 === 0 && (t * 0.5 + i * 0.37) % 1 < 0.15;
    if (sleeping) { pose = 'sleep'; f = Math.floor(t * 3 + i * 5); }
    else if (e.moving) { pose = 'walk'; f = Math.floor(t * 18 + i * 3); }
    else if (e.celebrate > t) { pose = 'happy'; f = Math.floor(t * 16); oy = -Math.abs(Math.sin((e.celebrate - t) * 9)) * 6; }
    else if (a.speaking && e.arrived) { if (Math.floor(t * 3) % 2) pose = 'happy'; f = Math.floor(t * 12); }
    else if (e.seated && a.status === 'working' && a.act === 'read') { f = Math.floor(t * 5 + i * 3); if (Math.floor(t * 0.7 + i * 0.3) % 4 === 0) eyes = 'closed'; }
    else if (e.seated && a.status === 'working') { pose = 'work'; f = Math.floor(t * 12 + i * 3); if (blink) eyes = 'closed'; }
    else {
      if (blink) eyes = 'closed';
      const u = (t * 0.085 + i * 0.41) % 1; if (u < 0.17) eyes = u < 0.03 || u > 0.145 ? 'yawn1' : 'yawn2'; // 가끔 하품
      if (a.status === 'idle') { // 한가하면 6초마다 귀여운 짓 하나: 발라당 · 뒤돌아 앉기 · 세수 · 기지개 · 폴짝
        const w = Math.floor(t / 6 + i * 1.7), ph = (t / 6 + i * 1.7) % 1, pick = (w * 7 + i * 3 + (w >> 2)) % 9;
        if (pick === 2) { pose = 'groom'; f = Math.floor(t * 10 + i * 3); }
        else if (!e.seated) {
          if (pick === 0) { pose = 'roll'; f = Math.floor(t * 6 + i * 3); }
          else if (pick === 1 || pick === 6) { pose = 'sit'; f = Math.floor(t * 5 + i * 3); if (u < 0.17) eyes = 'open'; }
          else if (pick === 3 && ph < .5) { pose = 'stretch'; f = ph < .1 || ph > .4 ? 0 : 8; }
          else if (pick === 4 && ph < .35) { pose = 'happy'; f = Math.floor(t * 16); oy = -Math.abs(Math.sin(ph / .35 * Math.PI * 3)) * 7; heart = ph / .35; }
        }
      }
    }
    const s = sprite(look, pose, f, eyes), sx = Math.round(e.x - 18), sy = Math.round(e.y - 35 + oy);
    if (e.px != null && Math.abs(e.x - e.px) > .05) e.face = e.x > e.px ? 1 : -1; e.px = e.x; // 걷는 방향을 본다
    if (!e.seated && !sleeping) { g.fillStyle = 'rgba(40,40,60,.16)'; g.beginPath(); g.ellipse(e.x, e.y, pose === 'walk' ? 13 : 11, 2.5, 0, 0, Math.PI * 2); g.fill(); }
    if (pose === 'walk' && e.face === -1) { g.save(); g.translate(sx + 36, sy); g.scale(-1, 1); g.drawImage(s, 0, 0, 36, 36); g.restore(); }
    else g.drawImage(s, sx, sy + (sleeping ? 3 : 0), 36, 36);
    if (heart >= 0) { const hx = Math.round(e.x + 9), hy = Math.round(e.y - 38 - heart * 10); g.globalAlpha = 1 - heart * .8; g.fillStyle = '#ff6b8f'; g.fillRect(hx, hy, 2, 2); g.fillRect(hx + 3, hy, 2, 2); g.fillRect(hx - 1, hy + 1, 7, 2); g.fillRect(hx, hy + 3, 5, 1); g.fillRect(hx + 1, hy + 4, 3, 1); g.fillRect(hx + 2, hy + 5, 1, 1); g.globalAlpha = 1; } // 폴짝 뛸 때 하트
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
