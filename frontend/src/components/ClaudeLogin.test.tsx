import { expect, it } from 'vitest';
import { claudeText } from './ClaudeLogin';

const base = { installed: true, logged_in: true, active: true, model: 'claude-opus-5-6' };

it('says what answers now', () => {
  expect(claudeText(base)).toContain('claude-opus-5-6');
  expect(claudeText({ ...base, active: false })).toContain('다른 AI');
  expect(claudeText({ ...base, logged_in: false })).toContain('로그인되어 있지 않습니다');
  expect(claudeText({ ...base, installed: false })).toContain('Claude Code가 없습니다');
});
