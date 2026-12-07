/* Fairy의 눈 — 상태(mode)에 따라 목표값을 정하고, 매 프레임 부드럽게 따라간다. */
(() => {
  const $ = (id) => document.getElementById(id);
  const el = { root: $('eye'), all: $('e-all'), glow: $('e-glow'), rim: $('e-rim'), dash: $('e-dash'), body: $('e-body'),
    lens: $('e-lens'), white: $('e-white'), pale: $('e-pale'), iris: $('e-iris'), pupil: $('e-pupil'), dot: $('e-dot') };
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // 현재값(cur)이 목표값(tgt)을 따라간다
  const cur = { open: 0, scale: .9, arrows: 0, dash: 0, glow: .6, lookX: 0, lookY: 0, dotA: 45, dotR: 1, flash: 0 };
  const tgt = { ...cur, open: 1, scale: 1 };
  let mode = 'idle', t0 = performance.now(), blinkAt = t0 + 2500, blinkEnd = 0, pulse = 0, spin = 0, wander = 45;
  let pointer = { x: 0, y: 0, at: 0 };

  const MODES = {
    idle:      { open: 1,    scale: 1,    arrows: 0, dash: 0, glow: .55 },
    listening: { open: 1.18, scale: 1.07, arrows: 1, dash: 0, glow: .9 },
    thinking:  { open: .62,  scale: .97,  arrows: 0, dash: 1, glow: .7 },
    speaking:  { open: 1,    scale: 1.02, arrows: 0, dash: 0, glow: .8 },
    alert:     { open: 1.25, scale: 1.1,  arrows: 1, dash: 0, glow: 1 },
    sleep:     { open: 0,    scale: .94,  arrows: 0, dash: 0, glow: .3 },
  };

  // 몸통: 원 + 대각선 네 곳의 화살촉. k(0..1)만큼 화살촉이 테두리 쪽으로 자란다
  function bodyPath(k) {
    const R = 71, tip = 71 + 4 + 12 * k, half = (9 + 7 * k) * Math.PI / 180;
    let d = '';
    for (let i = 0; i < 4; i++) {
      const a = (45 + 90 * i) * Math.PI / 180;
      const p = (ang, r) => `${(Math.cos(ang) * r).toFixed(2)} ${(Math.sin(ang) * r).toFixed(2)}`;
      d += `${i ? 'L' : 'M'}${p(a - half, R)} L${p(a, tip)} L${p(a + half, R)} `;
      d += `A${R} ${R} 0 0 1 ${p(a + Math.PI / 2 - half, R)} `;
    }
    return d + 'Z';
  }

  function frame(now) {
    const dt = Math.min(.05, (now - t0) / 1000); t0 = now;
    const m = MODES[mode] || MODES.idle;
    Object.assign(tgt, m);
    const s = now / 1000;

    if (mode === 'idle') {
      tgt.scale = 1 + Math.sin(s * 1.1) * .012;                         // 숨쉬기
      if (now > blinkAt) { blinkEnd = now + 150; blinkAt = now + 2600 + Math.random() * 4200; }
      wander += (Math.sin(s * .23) * 22 + 45 - wander) * dt;             // 하이라이트 점이 천천히 떠돈다
      tgt.dotA = wander; tgt.dotR = 1;
    } else if (mode === 'listening') {
      pulse = Math.max(0, pulse - dt * 2.2);
      tgt.scale = 1.07 + pulse * .07 + Math.sin(s * 5) * .008;
      tgt.arrows = .8 + Math.sin(s * 4) * .2;
      tgt.dotA = 45; tgt.dotR = .82;
    } else if (mode === 'thinking') {
      spin += dt * 300; tgt.dotA = spin; tgt.dotR = 1;                   // 점이 궤도를 돈다
      tgt.open = .62 + Math.sin(s * 3) * .06;
    } else if (mode === 'speaking') {
      const v = Math.abs(Math.sin(s * 9.3) * Math.sin(s * 3.1 + 1)) ;    // 말하는 리듬
      tgt.open = .82 + v * .38; tgt.scale = 1.02 + v * .03;
      tgt.dotA = 45; tgt.dotR = 1;
    } else if (mode === 'alert') {
      tgt.arrows = .6 + Math.abs(Math.sin(s * 6)) * .4; tgt.flash = Math.abs(Math.sin(s * 6));
      tgt.dotA = 45; tgt.dotR = 1;
    }
    if (mode !== 'alert') tgt.flash = 0;
    if (now < blinkEnd) tgt.open = 0;                                    // 깜빡임 = 렌즈가 닫혔다 열린다

    // 포인터(또는 손가락)를 눈동자가 따라간다
    const r = el.root.getBoundingClientRect();
    const fresh = now - pointer.at < 4000 && mode !== 'thinking';
    const dx = fresh ? (pointer.x - (r.left + r.width / 2)) / innerWidth : 0;
    const dy = fresh ? (pointer.y - (r.top + r.height / 2)) / innerHeight : 0;
    tgt.lookX = Math.max(-1, Math.min(1, dx * 2.4)) * 5.5; tgt.lookY = Math.max(-1, Math.min(1, dy * 2.4)) * 5.5;

    const k = reduce ? 1 : 1 - Math.exp(-dt * 11), kOpen = reduce ? 1 : 1 - Math.exp(-dt * (tgt.open < cur.open ? 30 : 13));
    for (const key of ['scale', 'arrows', 'dash', 'glow', 'lookX', 'lookY', 'dotR', 'flash']) cur[key] += (tgt[key] - cur[key]) * k;
    cur.open += (tgt.open - cur.open) * kOpen;
    let da = ((tgt.dotA - cur.dotA + 540) % 360) - 180;
    cur.dotA += mode === 'thinking' ? da : da * k;

    const o = Math.max(0, cur.open);
    el.all.setAttribute('transform', `scale(${cur.scale.toFixed(4)})`);
    el.body.setAttribute('d', bodyPath(Math.max(0, cur.arrows)));
    el.lens.setAttribute('transform', `translate(${cur.lookX.toFixed(2)} ${cur.lookY.toFixed(2)})`);
    el.pale.setAttribute('r', (35 * o).toFixed(2));
    el.iris.setAttribute('r', (27 * o).toFixed(2));
    el.pupil.setAttribute('r', (18 * o * (mode === 'listening' ? 1.12 : 1)).toFixed(2));
    const a = cur.dotA * Math.PI / 180, dr = 27 * cur.dotR * Math.max(o, .25);
    el.dot.setAttribute('cx', (Math.cos(a) * dr + cur.lookX * .5).toFixed(2));
    el.dot.setAttribute('cy', (Math.sin(a) * dr + cur.lookY * .5).toFixed(2));
    el.dot.setAttribute('r', (11.5 * Math.min(1, .35 + o * .65)).toFixed(2));
    el.dash.setAttribute('opacity', cur.dash.toFixed(3));
    el.dash.setAttribute('transform', `rotate(${(s * 70) % 360})`);
    el.glow.setAttribute('opacity', (cur.glow + cur.flash * .3).toFixed(3));
    el.rim.setAttribute('stroke-width', (1.4 + cur.arrows * 1.2 + cur.flash * 2).toFixed(2));
    requestAnimationFrame(frame);
  }

  addEventListener('pointermove', (e) => { pointer = { x: e.clientX, y: e.clientY, at: performance.now() }; }, { passive: true });
  addEventListener('pointerdown', (e) => { pointer = { x: e.clientX, y: e.clientY, at: performance.now() }; }, { passive: true });
  requestAnimationFrame(frame);

  window.Eye = {
    set(m) { if (MODES[m] && m !== mode) { mode = m; el.root.dataset.mode = m; if (m === 'thinking') spin = cur.dotA; } },
    get mode() { return mode; },
    pulse(v = 1) { pulse = Math.min(1, pulse + v); },
    blink() { blinkEnd = performance.now() + 160; },
  };
})();
