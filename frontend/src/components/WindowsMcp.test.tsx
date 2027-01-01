import { expect, it } from 'vitest';
import { mcpText } from './WindowsMcp';

it('says what state it is in', () => {
  const i = { available: true, on: true, state: 'ready', detail: '', package: 'p' };
  expect(mcpText(i)).toContain('연결됨');
  expect(mcpText({ ...i, on: false, state: 'off' })).toContain('꺼짐');
  expect(mcpText({ ...i, state: 'error', detail: 'x1' })).toContain('x1');
});
