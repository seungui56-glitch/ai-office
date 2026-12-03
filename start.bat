@echo off
chcp 65001 >nul
title AI Office Server
cd /d "%~dp0"

where node >nul 2>nul
if errorlevel 1 (
  echo.
  echo  [!] Node.js 가 설치되어 있지 않습니다.
  echo      https://nodejs.org 에서 LTS 버전을 설치한 뒤 다시 실행하세요.
  echo.
  pause
  exit /b 1
)

echo.
echo  AI 오피스 서버를 시작합니다. 이 검은 창이 서버입니다 - 닫으면 꺼집니다.
echo  잠시 후 브라우저가 자동으로 열립니다. (안 열리면 http://localhost:8787 접속)
echo  비밀번호는 아래에 표시됩니다. (data\password.txt 에도 있습니다)
echo.
start "" /b cmd /c "timeout /t 2 /nobreak >nul & start http://localhost:8787"
:run
node server.js
if %errorlevel%==75 goto run
echo.
echo  서버가 종료되었습니다. 위에 오류 메시지가 있으면 확인하세요.
pause
