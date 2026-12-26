/**
 * Fairy's knowledge brain: the Obsidian notes, lessons, staff, jobs and apps Fairy has
 * gathered, floating as neurons in a brain shape (port of the old Fairy's web/brain.js).
 * Lines are real links ([[wiki links]], who works on what). Questions and work light up
 * the nodes they touch; thinking sends sparks through the web.
 *
 * Drawn in the HUD's centre, inside Ultron's rings, in the HUD's accent colour.
 * Data: GET /v1/fairy/graph. Activity: the main PC's live feed (GET /v1/fairy/live).
 */

export type GraphNode = { id: string; label: string; kind: string; sub?: string };
export type Graph = { nodes: GraphNode[]; edges: [string, string, boolean][] };
type Vec = [number, number, number];
type Pulse = { a: number; b: number; t: number; sp: number; h: number };

const RAD: Vec = [1.0, 0.8, 1.22]; // brain ellipsoid: left-right, up-down, front-back
const SIZE: Record<string, number> = { staff: 5, job: 4.6, app: 5.4, lesson: 3.2, self: 3.6 };
const WHITE: Record<string, number> = { note: 0.25, daily: 0, self: 0.6, lesson: 0.45, staff: 0.35, job: 0.15, app: 0.5 };

const hash = (s: string) => {
  let h = 2166136261;
  for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return h >>> 0;
};
const rng = (key: string) => {
  let s = hash(key) || 1;
  return () => ((s = Math.imul(s ^ (s >>> 15), 2246822507) ^ Math.imul(s ^ (s >>> 13), 3266489909)), (s >>>= 0) / 4294967296);
};
const gauss = (r: () => number) => Math.sqrt(-2 * Math.log(r() || 1e-9)) * Math.cos(2 * Math.PI * r());

/** The accent mixed toward white by k (0..1), as rgba. */
export function tint(hex: string, k: number, a: number): string {
  const n = parseInt(hex.replace('#', '').slice(0, 6), 16) || 0xff2a2a;
  const mix = (c: number) => Math.round(c + (255 - c) * k);
  return `rgba(${mix(n >> 16)},${mix((n >> 8) & 255)},${mix(n & 255)},${Math.max(0, Math.min(1, a)).toFixed(3)})`;
}

/** Words of a sentence that name a node (Korean or English, two letters and up). */
export function touched(text: string, labels: Map<string, number>): number[] {
  const t = text.toLowerCase();
  const out: number[] = [];
  for (const [label, k] of labels) if (label.length >= 2 && t.includes(label)) out.push(k);
  return out.slice(0, 6);
}

export class FairyBrain {
  ids: string[] = [];
  meta: GraphNode[] = [];
  P: Vec[] = [];
  V: Vec[] = [];
  heat: number[] = [];
  deg: number[] = [];
  E: [number, number][] = [];
  weak: boolean[] = [];
  nbr: number[][] = [];
  labels = new Map<string, number>();
  pulses: Pulse[] = [];
  amb: Vec[] = [];
  ambE: [number, number][] = [];
  alpha = 1;
  yaw = 0.5;
  pitch = -0.12;
  tick = 0;
  hold: Record<number, string> = {};
  doing = '';

  constructor() {
    // The brain's outline (decoration): a folded ellipsoid shell and its nearest-neighbour web.
    let seed = 7;
    const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    const n = 170;
    for (let i = 0; i < n; i++) {
      const y = 1 - (2 * (i + 0.5)) / n, r = Math.sqrt(1 - y * y), th = i * 2.399963;
      const v: Vec = [Math.cos(th) * r, y, Math.sin(th) * r];
      let f = 1 + 0.07 * Math.sin(7 * v[2] + 3 * v[1]) * Math.cos(6 * v[0] + 2 * v[2]);
      if (Math.abs(v[0]) < 0.16) f *= 0.8 + 1.25 * Math.abs(v[0]);
      if (v[1] < -0.45) f *= 0.86;
      this.amb.push(v.map((c, k) => c * RAD[k] * f * 1.1 + (rnd() - 0.5) * 0.04) as Vec);
    }
    const seen = new Set<string>();
    this.amb.forEach((p, i) => {
      const d = this.amb.map((q, j) => [(q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 + (q[2] - p[2]) ** 2, j]).sort((a, b) => a[0] - b[0]);
      for (const [, j] of d.slice(1, 4)) {
        const key = `${Math.min(i, j)}:${Math.max(i, j)}`;
        if (!seen.has(key)) (seen.add(key), this.ambE.push([Math.min(i, j), Math.max(i, j)]));
      }
    });
    this.load({ nodes: [{ id: 'fairy', label: 'Fairy', kind: 'core' }], edges: [] });
  }

  /** New knowledge: known nodes keep their place, new ones grow next to a neighbour. */
  load(g: Graph): void {
    const old = new Map(this.ids.map((id, k) => [id, this.P[k]]));
    const oldHeat = new Map(this.ids.map((id, k) => [id, this.heat[k]]));
    this.meta = g.nodes.length ? g.nodes : [{ id: 'fairy', label: 'Fairy', kind: 'core' }];
    this.ids = this.meta.map((n) => n.id);
    const idx = new Map(this.ids.map((id, k) => [id, k]));
    this.labels = new Map(this.meta.filter((n) => n.kind !== 'core').map((n) => [n.label.toLowerCase(), idx.get(n.id)!]));
    this.E = [];
    this.weak = [];
    this.nbr = this.ids.map(() => []);
    for (const [a, b, w] of g.edges) {
      const i = idx.get(a), j = idx.get(b);
      if (i === undefined || j === undefined) continue;
      this.E.push([i, j]);
      this.weak.push(!!w);
      this.nbr[i].push(j);
      this.nbr[j].push(i);
    }
    this.deg = this.nbr.map((n) => n.length);
    let fresh = 0;
    this.P = this.ids.map((id, k) => {
      const was = old.get(id);
      if (was) return [...was] as Vec;
      if (id === 'fairy') return [0, 0, 0];
      const r = rng(id);
      fresh++;
      const near = this.nbr[k].map((j) => old.get(this.ids[j])).find(Boolean);
      const v: Vec = [gauss(r), gauss(r), gauss(r)];
      const L = Math.hypot(...v) + 1e-9;
      return (near ? near.map((c, i) => c + (v[i] / L) * 0.12) : v.map((c, i) => (c / L) * RAD[i] * (0.5 + r() * 0.45))) as Vec;
    });
    this.V = this.ids.map(() => [0, 0, 0]);
    this.heat = this.ids.map((id) => oldHeat.get(id) ?? 0);
    this.alpha = old.size > 1 ? Math.max(this.alpha, fresh ? 0.5 : 0.15) : 1;
  }

  private fire(a: number, b: number, h = 0.9, sp = 0.045): void {
    if (a < 0 || b < 0 || a === b) return;
    this.pulses.push({ a, b, t: 0, sp: sp * (0.8 + Math.random() * 0.45), h });
    this.heat[a] = Math.max(this.heat[a], 0.7);
  }

  /** Something happened on the main PC (its live feed): light what it touched. */
  event(kind: string, text: string, name = ''): void {
    const core = this.ids.indexOf('fairy');
    if (kind === 'said') {
      this.doing = '질문 해석 중';
      touched(text, this.labels).forEach((k, i) => setTimeout(() => this.fire(core, k, 1.2), 200 + 170 * i));
    } else if (kind === 'tool') {
      this.doing = name;
      const app = this.labels.get(name.toLowerCase()) ?? touched(text, this.labels)[0];
      if (app !== undefined) (this.fire(core, app, 1.3), (this.hold[app] = name));
      else this.burst(4);
    } else if (kind === 'tool_done') {
      for (const k of Object.keys(this.hold)) delete this.hold[+k];
    } else if (kind === 'reply' || kind === 'error') {
      this.doing = '';
      touched(text, this.labels).forEach((k) => this.fire(k, core, 0.8));
    }
  }

  /** Sparks from the core to a few neighbours (thinking). */
  burst(n: number): void {
    const core = this.ids.indexOf('fairy');
    const ns = [...(this.nbr[core] ?? [])].sort(() => Math.random() - 0.5).slice(0, n);
    if (!ns.length) for (let i = 0; i < n && this.ids.length > 1; i++) ns.push(1 + Math.floor(Math.random() * (this.ids.length - 1)));
    ns.forEach((j) => this.fire(core, j, 0.5));
  }

  private simulate(): void {
    const n = this.ids.length;
    const { P, V } = this;
    if (this.alpha < 0.02 || n < 2) return;
    const F: Vec[] = this.ids.map(() => [0, 0, 0]);
    for (let i = 0; i < n; i++)
      for (let j = i + 1; j < n; j++) {
        const dx = P[i][0] - P[j][0], dy = P[i][1] - P[j][1], dz = P[i][2] - P[j][2];
        const q = 0.009 / (dx * dx + dy * dy + dz * dz + 0.004);
        F[i][0] += dx * q; F[i][1] += dy * q; F[i][2] += dz * q;
        F[j][0] -= dx * q; F[j][1] -= dy * q; F[j][2] -= dz * q;
      }
    this.E.forEach(([a, b], k) => {
      const dv = [0, 1, 2].map((c) => P[b][c] - P[a][c]);
      const L = Math.hypot(...dv) + 1e-6;
      const f = ((L - (this.weak[k] ? 0.55 : 0.4)) * (this.weak[k] ? 0.012 : 0.05)) / L;
      for (let c = 0; c < 3; c++) (F[a][c] += f * dv[c]), (F[b][c] -= f * dv[c]);
    });
    for (let i = 0; i < n; i++) {
      for (let c = 0; c < 3; c++) V[i][c] = (V[i][c] + F[i][c] - P[i][c] * 0.004) * 0.82;
      const lim = Math.min(1, 0.06 / (Math.hypot(...V[i]) + 1e-9));
      for (let c = 0; c < 3; c++) P[i][c] += V[i][c] * lim * this.alpha;
      const r = Math.hypot(P[i][0] / RAD[0], P[i][1] / RAD[1], P[i][2] / RAD[2]) + 1e-9;
      if (r > 1) P[i] = P[i].map((c) => c / r) as Vec;
      else if (r < 0.46) P[i] = P[i].map((c) => (c / r) * 0.46) as Vec;
    }
    const core = this.ids.indexOf('fairy');
    if (core >= 0) P[core] = [0, 0, 0];
    this.alpha *= 0.992;
  }

  /** One frame. phase: the HUD's (idle, listening, thinking, speaking); level: voice loudness 0..1. */
  /** grow: 0..1, how far the brain has come out of the core (it grows from the centre and fades in). */
  draw(g: CanvasRenderingContext2D, size: number, phase: string, level: number, accent: string, still = false, grow = 1): void {
    this.tick++;
    if (!still) this.yaw += 0.0022 + (phase === 'thinking' ? 0.004 : 0);
    this.simulate();
    const ease = grow * grow * (3 - 2 * grow);
    const W = size, R = size * 0.34 * (1 + level * 0.06) * (0.12 + 0.88 * ease);
    const cy = Math.cos(this.yaw), sy = Math.sin(this.yaw), cp = Math.cos(this.pitch), sp = Math.sin(this.pitch);
    const proj = (p: Vec): [number, number, number, number] => {
      const x = p[0] * cy + p[2] * sy;
      let z = -p[0] * sy + p[2] * cy;
      const y = p[1] * cp - z * sp;
      z = p[1] * sp + z * cp;
      const s = 3.4 / (3.4 + z);
      return [W / 2 + x * s * R, W / 2 - y * s * R, s, z];
    };

    // Activity: heat cools, held nodes glow, sparks run; thinking keeps firing from the core.
    this.heat = this.heat.map((h) => h * 0.975);
    for (const k of Object.keys(this.hold)) this.heat[+k] = Math.max(this.heat[+k] ?? 0, 0.8 + 0.2 * Math.sin(this.tick * 0.25));
    const active = phase === 'thinking' || phase === 'speaking' || !!this.doing;
    if (phase === 'thinking' && this.tick % 9 === 0) this.burst(2);
    if (phase === 'speaking' && Math.random() < level * 0.5) this.burst(1);
    if (active && this.tick % 5 === 0) {
      const hot = this.heat.map((h, k) => (h > 0.45 && this.nbr[k]?.length ? k : -1)).filter((k) => k >= 0);
      if (hot.length) {
        const a = hot[Math.floor(Math.random() * hot.length)];
        this.pulses.push({ a, b: this.nbr[a][Math.floor(Math.random() * this.nbr[a].length)], t: 0, sp: 0.05, h: this.heat[a] * 0.55 });
      }
    }
    for (const p of this.pulses) {
      p.t += p.sp;
      if (p.t >= 1) this.heat[p.b] = Math.max(this.heat[p.b] ?? 0, p.h);
    }
    this.pulses = this.pulses.filter((p) => p.t < 1);

    g.clearRect(0, 0, W, W);
    g.globalAlpha = Math.min(1, ease * 1.3);
    g.lineCap = 'round';
    const A = this.amb.map(proj);
    g.lineWidth = 1;
    for (const [i, j] of this.ambE) {
      const z = (A[i][3] + A[j][3]) / 2;
      g.strokeStyle = tint(accent, 0.35, (z > 0.35 ? 0.07 : z > -0.35 ? 0.12 : 0.19) + (active ? 0.06 : 0));
      g.beginPath(); g.moveTo(A[i][0], A[i][1]); g.lineTo(A[j][0], A[j][1]); g.stroke();
    }
    g.fillStyle = tint(accent, 0.5, 0.35);
    for (const a of A) (g.beginPath(), g.arc(a[0], a[1], 1.1, 0, 7), g.fill());

    const S = this.P.map(proj);
    this.E.forEach(([i, j], k) => {
      const h = Math.min(this.heat[i], this.heat[j]);
      g.strokeStyle = h > 0.12 ? tint(accent, 0.7, 0.35 + 0.6 * Math.min(1, h)) : tint(accent, 0.4, this.weak[k] ? 0.13 : 0.32);
      g.lineWidth = h > 0.12 ? 1 + 1.4 * Math.min(1, h) : 1;
      g.beginPath(); g.moveTo(S[i][0], S[i][1]); g.lineTo(S[j][0], S[j][1]); g.stroke();
    });
    for (const p of this.pulses) {
      const a = S[p.a], b = S[p.b];
      if (!a || !b) continue;
      for (const [back, al, wd] of [[0.1, 0.27, 3], [0.05, 0.55, 4.5], [0, 1, 6]]) {
        const t = Math.max(0, p.t - back);
        g.fillStyle = tint(accent, 0.75, al);
        g.beginPath(); g.arc(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, (wd * (a[2] + b[2])) / 4, 0, 7); g.fill();
      }
    }

    // Nodes, far ones first; the brightest and best-linked get their names.
    const order = this.ids.map((_, k) => k).sort((a, b) => S[b][3] - S[a][3]);
    const top = new Set(this.ids.map((_, k) => k).sort((a, b) => this.deg[b] - this.deg[a]).slice(0, 6));
    const named: [number, number, number, number, GraphNode, number][] = [];
    for (const k of order) {
      const m = this.meta[k];
      const [x, y, s, z] = S[k], h = Math.min(1.6, this.heat[k]);
      if (m.kind === 'core') {
        const gr = g.createRadialGradient(x, y, 0, x, y, 14 + 10 * level + 6 * h);
        gr.addColorStop(0, tint(accent, 0.9, 0.95));
        gr.addColorStop(1, tint(accent, 0, 0));
        g.fillStyle = gr;
        g.beginPath(); g.arc(x, y, 14 + 10 * level + 6 * h, 0, 7); g.fill();
        continue;
      }
      const rr = ((SIZE[m.kind] ?? 2.5) + 0.9 * Math.sqrt(this.deg[k])) * s * (size / 420);
      const w = WHITE[m.kind] ?? 0.25;
      if (h > 0.08) {
        const gr = g.createRadialGradient(x, y, 0, x, y, rr * (2.6 + 2.2 * h));
        gr.addColorStop(0, tint(accent, w + 0.2, 0.75 * h));
        gr.addColorStop(1, tint(accent, w, 0));
        g.fillStyle = gr;
        g.beginPath(); g.arc(x, y, rr * (2.6 + 2.2 * h), 0, 7); g.fill();
      }
      const near = Math.max(0, Math.min(1, (1.2 - z) / 2.4));
      g.fillStyle = tint(accent, w, 0.35 + 0.65 * near);
      g.beginPath(); g.arc(x, y, rr, 0, 7); g.fill();
      if (h > 0.3) (g.strokeStyle = `rgba(255,255,255,${0.25 + 0.5 * Math.min(1, h)})`), (g.lineWidth = 1), g.stroke();
      if (h > 0.35 || k in this.hold || (top.has(k) && near > 0.5) || ['staff', 'job', 'app'].includes(m.kind)) named.push([h, x, y, rr, m, near]);
    }
    g.font = `${Math.max(10, Math.round(size / 38))}px "Malgun Gothic", system-ui, sans-serif`;
    g.textBaseline = 'middle';
    if (ease > 0.6) named
      .sort((a, b) => b[0] - a[0])
      .slice(0, 9)
      .forEach(([h, x, y, r, m, near]) => {
        g.fillStyle = `rgba(255,255,255,${0.45 + 0.55 * Math.max(near, Math.min(1, h))})`;
        g.fillText(m.label.slice(0, 12), x + r + 4, y);
        const k = this.ids.indexOf(m.id);
        if (this.hold[k]) (g.fillStyle = tint(accent, 0.6, 1)), g.fillText('▸ ' + this.hold[k].slice(0, 16), x + r + 4, y + 13);
      });
    g.globalAlpha = 1;
  }
}
