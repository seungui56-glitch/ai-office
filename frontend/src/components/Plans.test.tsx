import { expect, it } from 'vitest';
import { planLine } from './Plans';

it('writes one line per item', () => {
  expect(planLine('todos', { id: 1, text: '보고서', due: '2027-01-02', overdue: true, important: true })).toBe('★ 보고서 (2027-01-02, 지남)');
  expect(planLine('schedules', { id: 1, text: '메일 확인', when: '평일 09:00' })).toBe('평일 09:00 · 메일 확인');
  expect(planLine('startup', { id: 1, text: 'x' })).toBe('PC 켤 때 · x');
});
