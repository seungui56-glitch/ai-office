# Fairy-Ultron: installs Ultron (the base) with only the local Ollama model, no cloud keys,
# analytics off, then moves Fairy's persona, notes, analyses, office records and registered
# programs in, and asks which brain to use (Claude or the local model).
#
# Run in PowerShell from anywhere:
#   powershell -ExecutionPolicy Bypass -File install-fairy.ps1
# It lists every command first and does nothing until you answer Y.

param(
    [string]$Dir = "$HOME\FairyUltron",
    [string]$Repo = "https://github.com/seungui56-glitch/ai-office.git",
    [string]$Branch = "ultron",
    [switch]$Yes
)
$ErrorActionPreference = "Stop"

# The user's own PATH too (uv, Ollama and winget put themselves there), also in an admin window.
function Refresh-Path {
    $extra = @("$HOME\.local\bin", "$env:LOCALAPPDATA\Microsoft\WinGet\Links", "$env:LOCALAPPDATA\Programs\Ollama")
    $env:Path = (@([Environment]::GetEnvironmentVariable("Path", "Machine"), [Environment]::GetEnvironmentVariable("Path", "User")) + $extra) -join ";"
}
Refresh-Path
function Have($cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }
# winget: "already installed" / "installed for the user, not from an admin window" are not failures
$WingetOk = @(0, -1978335189, -1978335107, -1978334963)

$need = @()
if (-not (Have git))    { $need += "Git.Git" }
if (-not (Have uv))     { $need += "astral-sh.uv" }
if (-not (Have node))   { $need += "OpenJS.NodeJS.LTS" }
if (-not (Have ollama)) { $need += "Ollama.Ollama" }

$steps = @()
foreach ($id in $need) {
    $steps += ,@("필요한 프로그램 설치: $id", "winget install --id $id -e --accept-source-agreements --accept-package-agreements")
}
if (Test-Path "$Dir\.git") {
    $steps += ,@("최신 코드 받기", "git -C `"$Dir`" pull --ff-only")
} else {
    $steps += ,@("코드 내려받기 ($Branch 브랜치)", "git clone --depth 1 -b $Branch $Repo `"$Dir`"")
}
$steps += ,@("파이썬 패키지 설치 (음성, 오브, 브라우저)", "uv sync --locked --extra desktop --extra voice --extra ultron-desktop --extra browser")
$steps += ,@("화면(HUD) 패키지 설치", "cd frontend; npx -y npm@11.19.0 ci; cd ..")
$steps += ,@("로컬 모델 받기 (약 2GB)", "ollama pull qwen3.5:2b")
$steps += ,@("울트론 초기 설정: Ollama만, 사용 통계 끔", "uv run ultron init --engine ollama --no-download --no-analytics --force")
$steps += ,@("Fairy 합병 + 두뇌 선택 질문", "uv run ultron fairy import")
$steps += ,@("점검", "uv run ultron doctor")

Write-Host ""
Write-Host "설치 폴더: $Dir"
Write-Host "클라우드 키(NVIDIA, OmniRoute)는 쓰지 않습니다. 아래 명령을 차례로 실행합니다:"
$i = 1
foreach ($s in $steps) { Write-Host ("  {0}. {1}`n     {2}" -f $i, $s[0], $s[1]); $i++ }
Write-Host ""
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($admin) { Write-Host "참고: 관리자 창입니다. 일반 PowerShell 창에서 실행하는 것을 권합니다." -ForegroundColor Yellow }
if (-not $Yes) {
    $ok = Read-Host "진행할까요? (Y/N)"
    if ($ok -notmatch '^[Yy]') { Write-Host "아무것도 하지 않았습니다."; exit 0 }
}

$env:OPENJARVIS_SKIP_SERVICE = "1"
foreach ($s in $steps) {
    Write-Host ""
    Write-Host "== $($s[0])" -ForegroundColor Cyan
    if ($s[1] -like "git clone*") {
        Invoke-Expression $s[1]
        continue
    }
    if (Test-Path $Dir) { Set-Location $Dir }
    Invoke-Expression $s[1]
    if ($s[1] -like "winget *" -and $WingetOk -contains $LASTEXITCODE) {
        if ($LASTEXITCODE -ne 0) { Write-Host "이미 설치되어 있습니다. 넘어갑니다." }
        $global:LASTEXITCODE = 0
    }
    if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) {
        if ($s[0] -eq "점검") { Write-Host "점검에서 경고가 나왔습니다. 위 내용을 확인해 주십시오." -ForegroundColor Yellow; continue }
        throw "실패: $($s[0]) (종료 코드 $LASTEXITCODE)"
    }
    Refresh-Path  # winget installs change PATH: pick it up without reopening the window
}

Write-Host ""
Write-Host "설치가 끝났습니다." -ForegroundColor Green
Write-Host "켜기: $Dir\Start Fairy.cmd 를 더블클릭 (처음에 AI 키를 물으면 건너뛰기)"
Write-Host "끄기: 시계 옆 트레이 아이콘이나 오브를 우클릭 > Fairy 끄기"
Write-Host "두뇌 바꾸기: cd `"$Dir`"; uv run ultron fairy brain"
