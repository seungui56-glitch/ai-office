@echo off
chcp 65001 >nul
title Fairy 제거
echo.
echo   Fairy 프로그램을 제거합니다. 기록(FairyVault 폴더)은 지우지 않습니다.
choice /C YN /N /M "  계속할까요? (Y/N) "
if errorlevel 2 exit /b 0
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*.exe' -and $_.CommandLine -like '*run.py*' -and $_.ExecutablePath -like '*\Fairy\*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
powershell -NoProfile -Command "Remove-Item -ErrorAction SilentlyContinue ([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'),'Fairy.lnk')), ([IO.Path]::Combine([Environment]::GetFolderPath('Startup'),'Fairy.lnk'))"
cd /d "%TEMP%"
rmdir /S /Q "%LOCALAPPDATA%\Fairy"
echo   제거했습니다.
pause
