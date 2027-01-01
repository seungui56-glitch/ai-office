// Settings > 할 일 · 예약: the to-do list, and what Fairy does by itself (set times, PC start).
import { useEffect, useState } from 'react';
import { authHeaders } from '../lib/api';
import { hub } from '../lib/phone';

type Item = { id: number; text: string; due?: string; overdue?: boolean; important?: boolean; when?: string };
type Kind = 'todos' | 'schedules' | 'startup';
export type PlanLists = Record<Kind, Item[]>;

export function planLine(kind: Kind, i: Item): string {
  if (kind === 'schedules') return `${i.when} · ${i.text}`;
  if (kind === 'startup') return `PC 켤 때 · ${i.text}`;
  return `${i.important ? '★ ' : ''}${i.text}${i.due ? ` (${i.due}${i.overdue ? ', 지남' : ''})` : ''}`;
}

export function Plans() {
  const [lists, setLists] = useState<PlanLists | null>(null);
  useEffect(() => {
    fetch(hub() + '/v1/fairy/plans', { headers: authHeaders() })
      .then((r) => (r.ok ? r.json() : null))
      .then(setLists)
      .catch(() => undefined);
  }, []);
  const done = (kind: Kind, id: number) =>
    fetch(hub() + '/v1/fairy/plans/done', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ kind, id }),
    })
      .then((r) => (r.ok ? r.json() : null))
      .then((l) => l && setLists(l))
      .catch(() => undefined);

  if (!lists) return null;
  const rows = (['todos', 'schedules', 'startup'] as Kind[]).flatMap((kind) => lists[kind].map((item) => ({ kind, item })));
  return (
    <fieldset>
      <legend>할 일 · 예약</legend>
      {!rows.length && (
        <p className="jv-hint">비어 있습니다. "내일까지 보고서 할 일에 추가해", "평일 아침 9시에 메일 확인해서 요약해"처럼 말씀해 주십시오.</p>
      )}
      {rows.map(({ kind, item }) => (
        <div key={kind + item.id} style={{ display: 'flex', gap: 10, alignItems: 'center', margin: '6px 0' }}>
          <span style={{ flex: 1, minWidth: 0, overflowWrap: 'anywhere', fontSize: 14 }}>{planLine(kind, item)}</span>
          <button className="jv-reset" style={{ width: 'auto', flex: 'none', padding: '6px 14px' }} onClick={() => void done(kind, item.id)}>
            {kind === 'todos' ? '완료' : '취소'}
          </button>
        </div>
      ))}
    </fieldset>
  );
}
