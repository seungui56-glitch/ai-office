import { useEffect, useRef, useState } from 'react';
import { authHeaders } from '../lib/api';
import { hub } from '../lib/phone';

/**
 * The main PC, live: what it is doing, who asked it what, Fairy's answers, its screen.
 * The phone only watches and sends commands (the ordinary talk box): the PC does the work.
 * Server side: ultron/fairy_live.py (GET /v1/fairy/live, /v1/fairy/live/screen.jpg).
 */
export type LiveEvent = { id: number; at: number; kind: string; text: string; device: string; name?: string };
type Busy = { state: string; doing: string };
type Live = { busy: Busy; events: LiveEvent[]; last: number; screen?: boolean };

const STATE: Record<string, string> = { idle: '대기 중', thinking: '생각하는 중', working: '작업 중' };
const KIND: Record<string, string> = { said: '명령', reply: 'Fairy', tool: '도구 시작', tool_done: '도구 끝', error: '오류', note: '알림' };

/** New events after the old ones, at most 150. */
export const merge = (old: LiveEvent[], add: LiveEvent[]): LiveEvent[] => {
  const seen = new Set(old.map((e) => e.id));
  return [...old, ...add.filter((e) => !seen.has(e.id))].slice(-150);
};

export function FairyLive({ linked }: { linked: boolean }) {
  const [events, setEvents] = useState<LiveEvent[]>([]);
  const [busy, setBusy] = useState<Busy>({ state: 'idle', doing: '' });
  const [shot, setShot] = useState('');
  const [screenOn, setScreenOn] = useState(true);
  const [error, setError] = useState('');
  const last = useRef(0);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!linked) return;
    let stop = false;
    const tick = async () => {
      try {
        const r = await fetch(`${hub()}/v1/fairy/live?after=${last.current}`, { headers: authHeaders(), cache: 'no-store' });
        if (!r.ok) throw new Error(String(r.status));
        const d = (await r.json()) as Live;
        last.current = d.last;
        setBusy(d.busy);
        if (d.events.length) setEvents((old) => merge(old, d.events));
        setError('');
      } catch {
        setError('메인 PC에 닿지 않습니다.');
      }
      if (!stop) setTimeout(tick, 1500);
    };
    void tick();
    return () => {
      stop = true;
    };
  }, [linked]);

  useEffect(() => {
    if (!linked || !screenOn) return;
    let stop = false;
    let url = '';
    const tick = async () => {
      if (!document.hidden) {
        try {
          const r = await fetch(`${hub()}/v1/fairy/live/screen.jpg`, { headers: authHeaders(), cache: 'no-store' });
          if (r.ok) {
            const next = URL.createObjectURL(await r.blob());
            setShot(next);
            if (url) URL.revokeObjectURL(url);
            url = next;
          }
        } catch {
          /* next tick */
        }
      }
      if (!stop) setTimeout(tick, 3000);
    };
    void tick();
    return () => {
      stop = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [linked, screenOn]);

  useEffect(() => {
    box.current?.scrollTo({ top: box.current.scrollHeight });
  }, [events]);

  if (!linked) return <p className="ph-empty">메인 PC와 연결되면 여기서 메인 PC의 작업을 실시간으로 봅니다. 설정 &gt; Your PC 에서 연결하십시오.</p>;
  return (
    <div className="fl">
      <p className={`fl-state fl-${busy.state}`}>
        메인 PC: {STATE[busy.state] ?? busy.state}
        {busy.doing ? ` · ${busy.doing}` : ''}
        {error && <span className="fl-err"> · {error}</span>}
      </p>
      <label className="fl-toggle">
        <input type="checkbox" checked={screenOn} onChange={(e) => setScreenOn(e.target.checked)} /> 화면 보기
      </label>
      {screenOn && shot && <img className="fl-shot" src={shot} alt="메인 PC 화면" />}
      <div className="fl-feed" ref={box}>
        {events.length === 0 && <p className="ph-empty">아직 작업이 없습니다. 아래에서 명령을 보내면 메인 PC가 합니다.</p>}
        {events.map((e) => (
          <div key={e.id} className={`fl-ev fl-${e.kind}`}>
            <small>
              <b>{e.device}</b> {KIND[e.kind] ?? e.kind}
              {e.name ? ` · ${e.name}` : ''} · {new Date(e.at * 1000).toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' })}
            </small>
            <div>{e.text}</div>
          </div>
        ))}
      </div>
      <style>{`
.fl{display:flex;flex-direction:column;gap:10px}
.fl-state{margin:0;font-weight:600;color:var(--text)}.fl-working,.fl-thinking{color:var(--acc)}.fl-err{color:var(--muted);font-weight:400}
.fl-toggle{font-size:14px;color:var(--muted);display:flex;gap:8px;align-items:center}
.fl-shot{width:100%;border-radius:16px;border:1px solid var(--edge)}
.fl-feed{display:flex;flex-direction:column;gap:8px}
.fl-ev{padding:10px 14px;border-radius:18px;background:var(--glass);border:1px solid var(--edge);font-size:15px;color:var(--text)}
.fl-ev small{display:block;color:var(--muted);font-size:12px;margin-bottom:2px}
.fl-reply{background:color-mix(in srgb,var(--acc) 22%,transparent)}.fl-tool,.fl-tool_done{border-color:color-mix(in srgb,var(--acc) 45%,transparent)}
`}</style>
    </div>
  );
}
