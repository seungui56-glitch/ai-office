@echo off
chcp 65001 >nul
rem Fairy: Tailscale(100.64.0.0/10)에서 오는 연결만 8765 포트로 받도록 Windows 방화벽 규칙을 만든다. (관리자 권한 필요)
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
netsh advfirewall firewall delete rule name="Fairy (Tailscale)" >nul 2>&1
netsh advfirewall firewall add rule name="Fairy (Tailscale)" dir=in action=allow protocol=TCP localport=8765 remoteip=100.64.0.0/10 profile=any
if errorlevel 1 (
  echo   방화벽 규칙을 만들지 못했습니다.
) else (
  echo   완료: Tailscale 기기에서 이 PC의 Fairy(8765 포트)로 접속할 수 있습니다.
)
timeout /t 5 >nul
