@echo off
setlocal
rem Starts Fairy (on Ultron): the tray icon near the clock, the floating orb and the Fairy window.
rem   Start Fairy.cmd            start (the first time, it asks for your AI key; you can skip)
rem   Start Fairy.cmd --setup    change your AI, keys and extras
rem   Start Fairy.cmd --no-start setup and checks only
rem   Start Fairy.cmd --shortcut add the Desktop and Start Menu shortcuts
rem This window says what is wrong if Ultron can't start, and stays open so you can read it.
title Fairy
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo [X] Fairy isn't installed in this folder yet: the .venv folder is missing.
  echo.
  echo     Install it with uv ^(https://docs.astral.sh/uv/^), in this folder:
  echo       uv sync --extra desktop --extra voice --extra ultron-desktop --extra browser
  echo       cd frontend
  echo       npx -y npm@11.19.0 install
  echo.
  pause
  exit /b 1
)

".venv\Scripts\python.exe" -m ultron.launcher %*
if errorlevel 1 (
  echo.
  pause
  exit /b 1
)
rem Started: leave the message up for a moment, then close.
timeout /t 6 >nul
exit /b 0
