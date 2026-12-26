import { expect, it } from 'vitest';
import { merge, type LiveEvent } from './FairyLive';

const ev = (id: number): LiveEvent => ({ id, at: id, kind: 'said', text: String(id), device: '서브 PC' });

it('adds only new events and keeps the last 150', () => {
  expect(merge([ev(1), ev(2)], [ev(2), ev(3)]).map((e) => e.id)).toEqual([1, 2, 3]);
  const many = Array.from({ length: 200 }, (_, i) => ev(i + 1));
  const kept = merge([], many);
  expect(kept).toHaveLength(150);
  expect(kept[0].id).toBe(51);
});
