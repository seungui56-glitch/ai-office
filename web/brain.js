/* 눈 주변 브레인맵 — 본체(노트북)의 뇌 화면(fairy/brainwidget.py)을 휴대폰용으로 옮긴 것.
   본체의 지식(노트·교훈·직원·업무)이 뉴런처럼 떠 있고, 본체가 보내는 실제 활동 신호에 따라 불이 켜진다. */
(() => {
  const RAD = [1.0, 0.80, 1.22];
  const COL = { core: '#ffffff', note: '#9cc2ff', daily: '#5f86d8', self: '#e8f0ff', lesson: '#ffd166', staff: '#2fb7c9', job: '#ff8fb1', app: '#7dffb0', ask: '#7dffd9', act: '#c9a6ff' };
  const cv = document.getElementById('brain'), ctx = cv.getContext('2d');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let ids = [], idx = {}, meta = [], P = [], V = [], heat = [], deg = [], E = [], weak = [], nbr = {}, byLabel = {};
  let alpha = 1, yaw = .5, pitch = -.12, tick = 0, hold = {}, tmp = {}, pulses = [], links = [], ambP = [], thinking = false, lastLive = {};

  // 뇌 겉모양 (장식): 주름진 타원체 표면 점과 가까운 점끼리의 그물
  const amb = [], ambE = [];
  (() => {
    let seed = 7; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    const n = 170;
    for (let i = 0; i < n; i++) {
      const y = 1 - 2 * (i + .5) / n, r = Math.sqrt(1 - y * y), th = i * 2.399963;
      const v = [Math.cos(th) * r, y, Math.sin(th) * r];
      let f = 1 + .07 * Math.sin(7 * v[2] + 3 * v[1]) * Math.cos(6 * v[0] + 2 * v[2]);
      if (Math.abs(v[0]) < .16) f *= .8 + 1.25 * Math.abs(v[0]);
      if (v[1] < -.45) f *= .86;
      amb.push(v.map((c, k) => c * RAD[k] * f * 1.1 + (rnd() - .5) * .04));
    }
    const seen = new Set();
    for (let i = 0; i < n; i++) {
      const d = amb.map((q, j) => [(q[0] - amb[i][0]) ** 2 + (q[1] - amb[i][1]) ** 2 + (q[2] - amb[i][2]) ** 2, j]).sort((a, b) => a[0] - b[0]);
      for (const [, j] of d.slice(1, 4)) { const k = Math.min(i, j) + ':' + Math.max(i, j); if (!seen.has(k)) { seen.add(k); ambE.push([Math.min(i, j), Math.max(i, j)]); } }
    }
  })();

  const hash = (s) => { let h = 2166136261; for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return h >>> 0; };
  const gauss = (r) => { const u = r() || 1e-9, v = r(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v); };
  const rng = (key) => { let s = hash(key) || 1; return () => ((s = Math.imul(s ^ (s >>> 15), 2246822507) ^ Math.imul(s ^ (s >>> 13), 3266489909), (s >>>= 0) / 4294967296)); };

  function apply(g) {
    const old = {}, oldHeat = {};
    ids.forEach((id, k) => { old[id] = P[k]; oldHeat[id] = heat[k]; });
    meta = g.nodes; ids = meta.map((n) => n.id); idx = {}; ids.forEach((id, k) => { idx[id] = k; });
    byLabel = {}; meta.forEach((n) => { byLabel[n.label.toLowerCase()] = n.id; });
    E = []; weak = []; nbr = {};
    for (const [a, b, w] of g.edges) if (a in idx && b in idx) { const i = idx[a], j = idx[b]; E.push([i, j]); weak.push(!!w); (nbr[i] ||= []).push(j); (nbr[j] ||= []).push(i); }
    deg = ids.map((_, k) => (nbr[k] || []).length);
    let fresh = 0;
    P = ids.map((id, k) => {
      if (old[id]) return old[id].slice();
      if (id === 'fairy') return [0, 0, 0];
      const r = rng(id); fresh++;
      const near = (nbr[k] || []).map((j) => old[ids[j]]).find((x) => x && ids[k] !== 'fairy');
      let v = [gauss(r), gauss(r), gauss(r)]; const L = Math.hypot(...v) + 1e-9; v = v.map((c) => c / L);
      return near ? near.map((c, i) => c + v[i] * .12) : v.map((c, i) => c * RAD[i] * (.5 + r() * .45));
    });
    V = ids.map(() => [0, 0, 0]); heat = ids.map((id) => oldHeat[id] || 0);
    alpha = Object.keys(old).length ? Math.max(alpha, fresh ? .5 : .15) : 1;
  }

  let loading = false, again = false, reloadT = null;
  async function reload() {
    if (loading) { again = true; return; }
    loading = true;
    try { apply(await api('/api/graph')); } catch {}
    loading = false; if (again) { again = false; reload(); }
  }
  const reloadSoon = () => { clearTimeout(reloadT); reloadT = setTimeout(reload, 400); };

  const find = (name) => { if (!name) return null; if (name in idx || name in tmp) return name; return byLabel[String(name).trim().toLowerCase()] || null; };
  function fire(a, b, h = .9, col = '#bfe3ff', speed = .045, link = true) {
    a = find(a); b = find(b); if (!a || !b || a === b) return;
    pulses.push({ a, b, t: 0, sp: speed * (.8 + Math.random() * .45), col, h });
    if (link && !(a in idx && b in idx && (nbr[idx[a]] || []).includes(idx[b]))) links.push({ a, b, ttl: 5 });
    if (a in idx) heat[idx[a]] = Math.max(heat[idx[a]], .7);
  }
  function spawn(id, label, kind, ttl = 7) {
    let v = [gauss(Math.random), Math.abs(gauss(Math.random)) * .6 + .2, gauss(Math.random)]; const L = Math.hypot(...v); v = v.map((c, i) => c / L * RAD[i] * .5);
    tmp[id] = { pos: v, label, kind, ttl, born: performance.now() }; return id;
  }

  // 본체에서 온 실제 활동 신호
  function event(kind, d, live) {
    d = d || {};
    if (kind === 'ask') {
      thinking = true; hold.fairy = '질문 해석 중'; spawn('ask', '질문: ' + String(d.text || '').slice(0, 18), 'ask', 600); fire('ask', 'fairy', .9, '#7dffd9');
      (d.related || []).filter(find).forEach((t, i) => setTimeout(() => fire('fairy', t, 1.2), 260 + 170 * i));
    } else if (kind === 'route') hold.fairy = d.source === 'local' ? '로컬 규칙으로 처리' : 'Claude와 추론 중';
    else if (kind === 'think') { hold.fairy = 'Claude와 추론 중'; const ns = (nbr[idx.fairy] || []).slice().sort(() => Math.random() - .5).slice(0, 4); ns.forEach((j) => fire('fairy', ids[j], .5, '#bfe3ff', .045, false)); }
    else if (kind === 'action') { const n = spawn('act' + Date.now(), d.action || '명령', 'act'); fire('fairy', n, .9, '#c9a6ff'); (d.titles || []).filter(find).forEach((t) => setTimeout(() => fire(n, t, 1.3, '#c9a6ff'), 420)); }
    else if (kind === 'note' || kind === 'learned') { reloadSoon(); setTimeout(() => { const t = find(d.title); if (t) { fire('fairy', t, 1.6); heat[idx[t]] = 1.6; } }, 900); }
    else if (kind === 'pilot') fire('fairy', 'a:' + String(d.app || '').toLowerCase(), 1.2, '#7dffb0');
    else if (kind === 'pilot_done') fire('a:' + String(d.app || '').toLowerCase(), 'fairy', .9, '#ffffff');
    else if (kind === 'answer') { thinking = false; delete hold.fairy; fire('fairy', 'ask', .9, '#ffffff'); if (tmp.ask) tmp.ask.ttl = 4; }
    else if (kind === 'state') reloadSoon();
    else if (kind === 'report') { const who = find(d.who) || 'fairy', job = 'j:' + d.job; fire(who, find(job) ? job : 'fairy', .9, ['final', 'done'].includes(d.report_kind) ? '#ffd166' : '#bfe3ff'); if (who !== 'fairy') fire(who, 'fairy', .6, '#bfe3ff', .045, false); }
    else if (kind === 'recall') (d.lessons || []).forEach((l, i) => setTimeout(() => fire(l, 's:' + d.staff, 1.2, '#ffd166'), 200 * i));
    else if ((kind === 'done' || kind === 'ask') && d.job) reloadSoon();
    if (live) setLive(live);
  }
  function setLive(live) {
    const office = live.office || {}, pilot = live.pilot || {};
    for (const k of Object.keys(hold)) if (k.startsWith('s:') || k.startsWith('a:')) delete hold[k];
    for (const [app, what] of Object.entries(pilot)) hold['a:' + app.toLowerCase()] = what;
    for (const [sid, what] of Object.entries(office)) { if (sid === 'ceo') hold.fairy = what; else hold['s:' + sid] = what; }
    if (!('ceo' in office) && !thinking) delete hold.fairy;
    for (const [sid, what] of Object.entries(office)) if (sid !== 'ceo' && lastLive[sid] !== what) fire(sid in lastLive ? 's:' + sid : 'fairy', 's:' + sid, .8, '#9be8f2', .045, false);
    lastLive = office;
  }

  function simulate() {
    const n = ids.length; if (alpha < .02 || n < 2) return;
    const F = ids.map(() => [0, 0, 0]);
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
      const dx = P[i][0] - P[j][0], dy = P[i][1] - P[j][1], dz = P[i][2] - P[j][2], q = .009 / (dx * dx + dy * dy + dz * dz + .004);
      F[i][0] += dx * q; F[i][1] += dy * q; F[i][2] += dz * q; F[j][0] -= dx * q; F[j][1] -= dy * q; F[j][2] -= dz * q;
    }
    E.forEach(([a, b], k) => {
      const dv = [0, 1, 2].map((c) => P[b][c] - P[a][c]), L = Math.hypot(...dv) + 1e-6;
      const f = (L - (weak[k] ? .55 : .40)) * (weak[k] ? .012 : .05) / L;
      for (let c = 0; c < 3; c++) { F[a][c] += f * dv[c]; F[b][c] -= f * dv[c]; }
    });
    for (let i = 0; i < n; i++) {
      for (let c = 0; c < 3; c++) V[i][c] = (V[i][c] + F[i][c] - P[i][c] * .004) * .82;
      const sp = Math.hypot(...V[i]), lim = Math.min(1, .06 / (sp + 1e-9));
      for (let c = 0; c < 3; c++) P[i][c] += V[i][c] * lim * alpha;
      const r = Math.hypot(P[i][0] / RAD[0], P[i][1] / RAD[1], P[i][2] / RAD[2]) + 1e-9;
      if (r > 1) P[i] = P[i].map((c) => c / r); else if (r < .46) P[i] = P[i].map((c) => c / r * .46);
    }
    if ('fairy' in idx) P[idx.fairy] = [0, 0, 0];
    alpha *= .992;
  }

  let W = 0, H = 0, R = 0, eyeR = 0;
  const proj = (p) => {
    const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
    const x = p[0] * cy + p[2] * sy; let z = -p[0] * sy + p[2] * cy; const y = p[1] * cp - z * sp; z = p[1] * sp + z * cp;
    const s = 3.4 / (3.4 + z); return [W / 2 + x * s * R, H / 2 - y * s * R, s, z];
  };
  const rgba = (hex, a) => { const n = parseInt(hex.slice(1), 16); return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${Math.max(0, Math.min(1, a)).toFixed(3)})`; };

  function frame() {
    requestAnimationFrame(frame);
    const show = !document.hidden && !document.body.classList.contains('dock') && getComputedStyle(cv).opacity !== '0';
    if (!show) return;
    const eye = document.getElementById('eye').getBoundingClientRect();
    const size = Math.round(eye.width * 2.5), dpr = Math.min(2, devicePixelRatio || 1);
    if (cv.width !== size * dpr) { cv.width = cv.height = size * dpr; cv.style.width = cv.style.height = size + 'px'; }
    cv.style.left = (eye.left + eye.width / 2 - size / 2) + 'px'; cv.style.top = (eye.top + eye.height / 2 - size / 2) + 'px';
    W = H = size; R = size * .40; eyeR = eye.width / 2;
    tick++; if (!reduce) yaw += .0022;
    simulate();
    // 활동: 열기 식히기, 활성 노드에서 이웃으로 번지는 신호, 달리는 신호
    heat = heat.map((h) => h * .975);
    for (const id of Object.keys(hold)) if (id in idx) heat[idx[id]] = Math.max(heat[idx[id]], .8 + .2 * Math.sin(tick * .25));
    const active = Object.keys(hold).length > 0;
    if (active && tick % 5 === 0) { const hot = heat.map((h, k) => (h > .45 && nbr[k] ? k : -1)).filter((k) => k >= 0); if (hot.length) { const a = hot[Math.floor(Math.random() * hot.length)], b = nbr[a][Math.floor(Math.random() * nbr[a].length)]; pulses.push({ a: ids[a], b: ids[b], t: 0, sp: .05, col: '#bfe3ff', h: heat[a] * .55 }); } }
    pulses.forEach((p) => { p.t += p.sp; if (p.t >= 1 && p.b in idx) heat[idx[p.b]] = Math.max(heat[idx[p.b]], p.h); });
    pulses = pulses.filter((p) => p.t < 1);
    links.forEach((l) => { l.ttl -= .033; }); links = links.filter((l) => l.ttl > 0);
    for (const k of Object.keys(tmp)) { tmp[k].ttl -= .033; if (tmp[k].ttl <= 0) delete tmp[k]; }
    let rate = active ? 1.3 : .12; while (Math.random() < rate) { rate -= 1; ambP.push([Math.floor(Math.random() * ambE.length), 0, Math.random() < .5]); }
    ambP.forEach((a) => { a[1] += .06; }); ambP = ambP.filter((a) => a[1] < 1);

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H); ctx.lineCap = 'round';
    // 바깥으로 갈수록 흐려지게 (눈 주변에 자연스럽게 섞인다)
    const A = amb.map(proj);
    ctx.lineWidth = 1;
    for (const [i, j] of ambE) { const z = (A[i][3] + A[j][3]) / 2; ctx.strokeStyle = `rgba(130,180,255,${(z > .35 ? .07 : z > -.35 ? .12 : .19) + (active ? .05 : 0)})`; ctx.beginPath(); ctx.moveTo(A[i][0], A[i][1]); ctx.lineTo(A[j][0], A[j][1]); ctx.stroke(); }
    ctx.fillStyle = 'rgba(170,205,255,.35)'; for (const a of A) { ctx.beginPath(); ctx.arc(a[0], a[1], 1.1, 0, 7); ctx.fill(); }
    for (const [e, t, rev] of ambP) { let [i, j] = ambE[e]; if (rev) [i, j] = [j, i]; ctx.fillStyle = `rgba(200,230,255,${.6 * Math.sin(Math.PI * t)})`; ctx.beginPath(); ctx.arc(A[i][0] + (A[j][0] - A[i][0]) * t, A[i][1] + (A[j][1] - A[i][1]) * t, 1.6, 0, 7); ctx.fill(); }
    const S = P.map(proj);
    const scr = (id) => (id in idx ? S[idx[id]] : tmp[id] ? proj(tmp[id].pos) : null);
    E.forEach(([i, j], k) => { const h = Math.min(heat[i], heat[j]); ctx.strokeStyle = h > .12 ? `rgba(190,235,255,${.35 + .6 * Math.min(1, h)})` : weak[k] ? 'rgba(140,180,255,.13)' : 'rgba(160,200,255,.32)'; ctx.lineWidth = h > .12 ? 1 + 1.4 * Math.min(1, h) : 1; ctx.beginPath(); ctx.moveTo(S[i][0], S[i][1]); ctx.lineTo(S[j][0], S[j][1]); ctx.stroke(); });
    ctx.setLineDash([4, 4]); ctx.lineWidth = 1.1;
    for (const l of links) { const a = scr(l.a), b = scr(l.b); if (!a || !b) continue; ctx.strokeStyle = `rgba(190,235,255,${.6 * Math.min(1, l.ttl / 2)})`; ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke(); }
    ctx.setLineDash([]);
    for (const p of pulses) { const a = scr(p.a), b = scr(p.b); if (!a || !b) continue; for (const [back, al, wd] of [[.1, .27, 3], [.05, .55, 4.5], [0, 1, 6]]) { const t = Math.max(0, p.t - back); ctx.fillStyle = rgba(p.col, al); ctx.beginPath(); ctx.arc(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, wd * (a[2] + b[2]) / 4, 0, 7); ctx.fill(); } }
    // 노드 (먼 것부터). 눈 뒤에 가린 것은 이름을 붙이지 않는다
    const order = ids.map((_, k) => k).sort((a, b) => S[b][3] - S[a][3]);
    const labels = [], top = new Set(ids.map((_, k) => k).sort((a, b) => deg[b] - deg[a]).slice(0, 6));
    for (const k of order) {
      const m = meta[k]; if (m.kind === 'core') continue;
      const [x, y, s, z] = S[k], h = Math.min(1.6, heat[k]);
      const r = (({ staff: 5, job: 4.6, app: 5.4, lesson: 3.2, self: 3.6 })[m.kind] || 2.5) + .9 * Math.sqrt(deg[k]);
      const col = m.tint || COL[m.kind] || '#9cc2ff', rr = r * s;
      if (h > .08) { const gr = ctx.createRadialGradient(x, y, 0, x, y, rr * (2.6 + 2.2 * h)); gr.addColorStop(0, rgba(col, .75 * h)); gr.addColorStop(1, rgba(col, 0)); ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(x, y, rr * (2.6 + 2.2 * h), 0, 7); ctx.fill(); }
      const near = Math.max(0, Math.min(1, (1.2 - z) / 2.4));
      ctx.fillStyle = rgba(col, .35 + .65 * near); ctx.beginPath(); ctx.arc(x, y, rr, 0, 7); ctx.fill();
      if (h > .3) { ctx.strokeStyle = `rgba(255,255,255,${.25 + .5 * Math.min(1, h)})`; ctx.lineWidth = 1; ctx.stroke(); }
      if (Math.hypot(x - W / 2, y - H / 2) < eyeR + 4) continue;
      if (h > .35 || m.id in hold || (top.has(k) && near > .5) || ['staff', 'job', 'app'].includes(m.kind)) labels.push([h, x, y, rr, m, near]);
    }
    ctx.font = '10px system-ui, sans-serif'; ctx.textBaseline = 'middle';
    for (const [id, t] of Object.entries(tmp)) {
      const [x, y, s] = proj(t.pos), age = (performance.now() - t.born) / 1000, a = Math.min(1, age * 3) * Math.min(1, t.ttl / 1.5), col = COL[t.kind];
      const r = 6 * s + 1.2 * Math.sin(age * 5);
      ctx.strokeStyle = rgba(col, .9 * a); ctx.fillStyle = rgba(col, .27 * a); ctx.lineWidth = 1.4; ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill(); ctx.stroke();
      if (Math.hypot(x - W / 2, y - H / 2) > eyeR + 4) { ctx.fillStyle = rgba(col, a); ctx.fillText(t.label, x + r + 4, y); }
    }
    labels.sort((a, b) => b[0] - a[0]).slice(0, 9).forEach(([h, x, y, r, m, near]) => {
      ctx.fillStyle = `rgba(255,255,255,${.45 + .55 * Math.max(near, Math.min(1, h))})`; ctx.fillText(m.label.slice(0, 12), x + r + 4, y);
      if (hold[m.id]) { ctx.fillStyle = '#7dffd9'; ctx.fillText('▸ ' + String(hold[m.id]).slice(0, 16), x + r + 4, y + 12); }
    });
  }

  window.Brain = { event, reload, live: setLive };
  reload(); requestAnimationFrame(frame);
})();
