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

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY ( where python >nul 2>nul && set "PY=python" )
if not defined PY (
  echo   [중단] Python 이 없습니다. 아래 명령으로 설치한 뒤 이 파일을 다시 실행해 주세요.
  echo          winget install Python.Python.3.12
  echo.
  pause
  exit /b 1
)

echo   [1/5] 파일 복사
taskkill /F /FI "WINDOWTITLE eq Fairy" >nul 2>nul
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*.exe' -and $_.CommandLine -like '*run.py*' -and $_.ExecutablePath -like '*\Fairy\*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>nul
robocopy "%SRC%." "%DEST%" /E /XD .venv .git __pycache__ .pytest_cache /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 ( echo   [중단] 파일 복사에 실패했습니다. & pause & exit /b 1 )

echo   [2/5] 실행 환경 준비 (창·음성 인식 부품을 내려받습니다. 5~10분 걸릴 수 있습니다)
if not exist "%DEST%\.venv\Scripts\python.exe" ( %PY% -m venv "%DEST%\.venv" )
if not exist "%DEST%\.venv\Scripts\python.exe" ( echo   [중단] 가상 환경을 만들지 못했습니다. & pause & exit /b 1 )
"%DEST%\.venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r "%DEST%\requirements.txt"
if errorlevel 1 ( echo   [중단] 패키지 설치에 실패했습니다. 인터넷 연결을 확인해 주세요. & pause & exit /b 1 )
"%DEST%\.venv\Scripts\python.exe" -c "import PySide6, faster_whisper, sounddevice, edge_tts, anthropic"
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
