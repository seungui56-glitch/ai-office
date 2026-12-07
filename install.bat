@echo off
chcp 65001 >nul
setlocal
title Fairy 설치
set "SRC=%~dp0"
set "DEST=%LOCALAPPDATA%\Fairy"

echo.
echo   Fairy 를 이 PC 에 설치합니다.
echo   설치 위치: %DEST%
echo.

rem ── 알맞은 Python 고르기: 3.10~3.13 (64비트). 너무 최신(3.14 이상)이면 음성 인식 부품이 아직 없다 ──
set "CHK=import sys,platform;sys.exit(0 if (3,10)<=sys.version_info[:2]<=(3,13) and sys.maxsize>2**32 and platform.machine().lower() in ('amd64','x86_64') else 1)"
set "PY="
for %%V in (3.12 3.11 3.13 3.10) do call :trypy "py -%%V"
if not defined PY call :trypy "python"
if not defined PY call :tryexe "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if defined PY goto havepy
echo   이 PC 에 Fairy 가 쓸 수 있는 Python(3.10~3.13, 64비트)이 없습니다.
echo   Python 3.12 를 설치합니다 (다른 Python 은 그대로 둡니다)...
winget install -e --id Python.Python.3.12 --architecture x64 --scope user --accept-package-agreements --accept-source-agreements
call :tryexe "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if defined PY goto havepy
echo   [중단] Python 3.12 를 설치하지 못했습니다. https://www.python.org/downloads/release/python-3129/ 에서
echo          "Windows installer (64-bit)" 를 받아 설치한 뒤 이 파일을 다시 실행해 주세요.
pause
exit /b 1

:trypy
if defined PY exit /b 0
%~1 -c "%CHK%" >nul 2>nul && set "PY=%~1"
exit /b 0

:tryexe
if defined PY exit /b 0
if not exist "%~1" exit /b 0
"%~1" -c "%CHK%" >nul 2>nul && set PY="%~1"
exit /b 0

:havepy
%PY% -c "import sys;print('  사용할 Python: '+sys.version.split()[0])"

echo   [1/5] 파일 복사
taskkill /F /FI "WINDOWTITLE eq Fairy" >nul 2>nul
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*.exe' -and $_.CommandLine -like '*run.py*' -and $_.ExecutablePath -like '*\Fairy\*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>nul
robocopy "%SRC%." "%DEST%" /E /XD .venv .git __pycache__ .pytest_cache /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 ( echo   [중단] 파일 복사에 실패했습니다. & pause & exit /b 1 )

echo   [2/5] 실행 환경 준비 (창·음성 부품을 내려받습니다. 5~10분 걸릴 수 있습니다)
rem 예전에 맞지 않는 Python 으로 만든 실행 환경이면 지우고 새로 만든다
if exist "%DEST%\.venv\Scripts\python.exe" "%DEST%\.venv\Scripts\python.exe" -c "%CHK%" >nul 2>nul || rmdir /s /q "%DEST%\.venv"
if not exist "%DEST%\.venv\Scripts\python.exe" %PY% -m venv "%DEST%\.venv"
if not exist "%DEST%\.venv\Scripts\python.exe" ( echo   [중단] 가상 환경을 만들지 못했습니다. & pause & exit /b 1 )
"%DEST%\.venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r "%DEST%\requirements.txt"
if errorlevel 1 ( echo   [중단] 패키지 설치에 실패했습니다. 위 오류 내용을 알려 주세요. & pause & exit /b 1 )
echo         음성 인식 부품 설치 중...
"%DEST%\.venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r "%DEST%\scripts\requirements-voice.txt"
if errorlevel 1 echo         [알림] 음성 인식 부품을 설치하지 못했습니다. 글 대화와 Fairy 목소리는 그대로 됩니다.
"%DEST%\.venv\Scripts\python.exe" -c "import PySide6, sounddevice, edge_tts, anthropic"
if errorlevel 1 ( echo   [중단] 부품 확인에 실패했습니다. 위 오류 내용을 알려 주세요. & pause & exit /b 1 )

echo   [3/5] 이 PC의 역할
pushd "%DEST%"
"%DEST%\.venv\Scripts\python.exe" scripts\setup_role.py
popd

echo   [4/5] 바탕 화면 바로 가기
powershell -NoProfile -ExecutionPolicy Bypass -Command "$w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'),'Fairy.lnk')); $d=[IO.Path]::Combine($env:LOCALAPPDATA,'Fairy'); $s.TargetPath=[IO.Path]::Combine($env:WINDIR,'System32\wscript.exe'); $s.Arguments='\"'+[IO.Path]::Combine($d,'Fairy.vbs')+'\"'; $s.WorkingDirectory=$d; $s.IconLocation=[IO.Path]::Combine($d,'fairy.ico'); $s.Description='Fairy'; $s.Save()"

echo   [5/5] 자동 실행
choice /C YN /N /M "  PC 를 켤 때 Fairy 를 자동으로 시작할까요? (Y/N) "
if errorlevel 2 goto done
powershell -NoProfile -ExecutionPolicy Bypass -Command "$w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut([IO.Path]::Combine([Environment]::GetFolderPath('Startup'),'Fairy.lnk')); $d=[IO.Path]::Combine($env:LOCALAPPDATA,'Fairy'); $s.TargetPath=[IO.Path]::Combine($env:WINDIR,'System32\wscript.exe'); $s.Arguments='\"'+[IO.Path]::Combine($d,'Fairy.vbs')+'\" --no-browser'; $s.WorkingDirectory=$d; $s.IconLocation=[IO.Path]::Combine($d,'fairy.ico'); $s.Save()"

:done
echo.
echo   설치가 끝났습니다. 바탕 화면의 Fairy 아이콘으로 실행합니다.
echo   지금 Fairy 를 시작합니다...
wscript.exe "%DEST%\Fairy.vbs"
timeout /t 4 >nul
endlocal
