// Settings > Claude: think with the Claude account signed in on the main PC (no API key).
// The sign-in itself is Claude's own window; no password ever passes through this page.
import { useEffect, useState } from 'react';
import { authHeaders } from '../lib/api';

export type ClaudeInfo = { installed: boolean; logged_in: boolean; active: boolean; model: string };

const call = (path: string, body?: unknown) =>
  fetch(`/v1/fairy/claude${path}`, {
    method: 'POST',
    headers: { ...authHeaders(), 'Content-Type': 'application/json' },
    body: JSON.stringify(body ?? {}),
  });

export function claudeText(i: ClaudeInfo): string {
  if (!i.installed) return '이 PC에 Claude Code가 없습니다. 설치하면 API 키 없이 로그인으로 쓸 수 있습니다.';
  if (!i.logged_in) return 'Claude에 로그인되어 있지 않습니다.';
  return i.active
    ? `로그인됨. ${i.model}이(가) 답하고 있습니다. 구독 한도 안에서 쓰며 API 키는 필요 없습니다.`
    : '로그인됨. 지금은 다른 AI가 답하고 있습니다.';
}

export function ClaudeLogin() {
  const [info, setInfo] = useState<ClaudeInfo | null>(null);
  const [waiting, setWaiting] = useState(false);
  const [error, setError] = useState('');

  const load = (check = false) =>
    fetch(`/v1/fairy/claude${check ? '?check=true' : ''}`, { headers: authHeaders() })
      .then((r) => (r.ok ? r.json() : null))
      .then((i: ClaudeInfo | null) => {
        if (i) setInfo(i);
        return i;
      })
      .catch(() => null);

  useEffect(() => void load(), []);

  const use = async (on: boolean) => {
    const r = await call('/use', { on }).catch(() => null);
    if (r?.ok) setInfo(await r.json());
    else setError('메인 PC에서만 바꿀 수 있습니다.');
  };

  // After opening the sign-in, look every 4 s until it is done (at most 5 minutes).
  useEffect(() => {
    if (!waiting) return;
    let left = 75;
    const t = setInterval(async () => {
      const i = await load(true);
      if (i?.logged_in) {
        setWaiting(false);
        void use(true);
      } else if (--left <= 0) setWaiting(false);
    }, 4000);
    return () => clearInterval(t);
  }, [waiting]);

  const login = async () => {
    setError('');
    const r = await call('/login').catch(() => null);
    if (r?.ok) setWaiting(true);
    else setError('로그인 창을 열지 못했습니다. 메인 PC의 Fairy 화면에서 눌러 주십시오.');
  };

  if (!info) return null;
  return (
    <fieldset>
      <legend>Claude</legend>
      <p className="jv-hint">{waiting ? '열린 창에서 Claude 로그인을 마치면 자동으로 연결됩니다.' : claudeText(info)}</p>
      {!info.installed && (
        <p className="jv-hint">
          PowerShell에서 <code>irm https://claude.ai/install.ps1 | iex</code> 를 실행한 뒤 이 화면을 다시 여십시오.
        </p>
      )}
      {info.installed && !info.logged_in && (
        <button className="jv-reset" disabled={waiting} onClick={() => void login()}>
          Claude 로그인
        </button>
      )}
      {info.logged_in && (
        <button className="jv-reset" onClick={() => void use(!info.active)}>
          {info.active ? '로컬 모델로 바꾸기' : 'Claude로 바꾸기'}
        </button>
      )}
      {error && <p className="jv-hint">{error}</p>}
    </fieldset>
  );
}
