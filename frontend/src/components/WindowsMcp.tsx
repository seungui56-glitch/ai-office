// Settings > 외부 프로그램: Windows-MCP (PowerShell, files, processes, windows) on or off.
import { useEffect, useState } from 'react';
import { authHeaders } from '../lib/api';

export type McpInfo = { available: boolean; on: boolean; state: string; detail: string; package: string };

export function mcpText(i: McpInfo): string {
  if (!i.on) return 'Windows-MCP: 꺼짐. 켜면 Fairy가 PowerShell, 모든 폴더의 파일, 프로세스, 창 크기까지 다룹니다. 바꾸거나 지우는 일은 먼저 묻습니다.';
  if (i.state === 'starting') return 'Windows-MCP: 준비 중입니다. 처음에는 내려받느라 몇 분 걸릴 수 있습니다.';
  if (i.state === 'error') return `Windows-MCP: 켜지 못했습니다. ${i.detail}`;
  return i.state === 'ready' ? 'Windows-MCP: 연결됨.' : 'Windows-MCP: 켜짐. 필요할 때 시작합니다.';
}

export function WindowsMcp() {
  const [info, setInfo] = useState<McpInfo | null>(null);
  const [error, setError] = useState('');
  const load = () =>
    fetch('/v1/fairy/windows-mcp', { headers: authHeaders() })
      .then((r) => (r.ok ? r.json() : null))
      .then((i) => i && setInfo(i))
      .catch(() => undefined);
  useEffect(() => void load(), []);
  useEffect(() => {
    if (info?.state !== 'starting') return;
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [info?.state]);
  const use = async (on: boolean) => {
    setError('');
    const r = await fetch('/v1/fairy/windows-mcp', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ on }),
    }).catch(() => null);
    if (r?.ok) setInfo(await r.json());
    else setError('메인 PC의 Fairy 화면에서만 바꿀 수 있습니다.');
  };
  if (!info?.available) return null;
  return (
    <fieldset>
      <legend>외부 프로그램</legend>
      <p className="jv-hint">{mcpText(info)}</p>
      <button className="jv-reset" onClick={() => void use(!info.on)}>{info.on ? 'Windows-MCP 끄기' : 'Windows-MCP 켜기'}</button>
      {error && <p className="jv-hint">{error}</p>}
    </fieldset>
  );
}
