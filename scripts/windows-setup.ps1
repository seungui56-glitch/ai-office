# AI 오피스 — 노트북(Windows) 무인 운영 설정. PowerShell을 "관리자 권한"으로 열고 실행하세요:
#   powershell -ExecutionPolicy Bypass -File scripts\windows-setup.ps1 -ResetTime 05:00
# 하는 일
#   1) 전원 연결 상태에서 덮개를 닫아도 절전으로 가지 않게 설정 (배터리 사용 시 설정은 건드리지 않음)
#   2) 로그인하면 AI 오피스 서버가 자동으로 시작되도록 등록
#   3) 매일 초기화 시각에 PC를 절전에서 깨우는 예약 작업 등록 (깨어나면 서버가 남은 업무를 이어서 진행)
# 되돌리기: 작업 스케줄러에서 "AI Office Server", "AI Office Wake" 삭제 / 전원 옵션에서 덮개 동작 복원
param([string]$ResetTime = "05:00")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$node = (Get-Command node -ErrorAction Stop).Source

# 1) 덮개 닫기 = 아무 것도 안 함 (AC 전원), 절전 해제 타이머 허용
powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
powercfg /setacvalueindex SCHEME_CURRENT SUB_SLEEP RTCWAKE 1
powercfg /setactive SCHEME_CURRENT

# 2) 로그인 시 서버 자동 시작
$act = New-ScheduledTaskAction -Execute $node -Argument "server.js" -WorkingDirectory $root
$trg = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "AI Office Server" -Action $act -Trigger $trg -Settings $set -Force | Out-Null

# 3) 초기화 시각 1분 뒤에 PC 깨우기
$wakeAt = ([datetime]::ParseExact($ResetTime, "HH:mm", $null)).AddMinutes(1)
$wact = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c timeout /t 120 /nobreak"
$wtrg = New-ScheduledTaskTrigger -Daily -At $wakeAt
$wset = New-ScheduledTaskSettingsSet -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "AI Office Wake" -Action $wact -Trigger $wtrg -Settings $wset -Force | Out-Null

Write-Host "완료! 지금 서버를 시작하려면: Start-ScheduledTask -TaskName 'AI Office Server'"
Write-Host "주의: 최대 절전(Hibernate)·완전 종료 상태에서는 깨울 수 없습니다. 전원 어댑터를 연결해 두세요."
