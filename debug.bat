@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo   Fairy 를 진단 모드로 실행합니다. 오류가 나면 이 창에 그대로 표시됩니다.
echo.
if not exist ".venv\Scripts\python.exe" ( echo   [문제] 실행 환경(.venv)이 없습니다. install.bat 을 다시 실행해 주세요. & pause & exit /b 1 )
".venv\Scripts\python.exe" -c "import sys; print('  Python', sys.version.split()[0])"
".venv\Scripts\python.exe" -c "import PySide6, faster_whisper, sounddevice, edge_tts, anthropic; print('  부품 확인: 정상')"
if errorlevel 1 ( echo   [문제] 부품이 빠져 있습니다. install.bat 을 다시 실행해 주세요. & pause & exit /b 1 )
".venv\Scripts\python.exe" run.py
echo.
echo   종료 코드: %errorlevel%
pause
