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

function Have($cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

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
    if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) {
        if ($s[0] -eq "점검") { Write-Host "점검에서 경고가 나왔습니다. 위 내용을 확인해 주십시오." -ForegroundColor Yellow; continue }
        throw "실패: $($s[0]) (종료 코드 $LASTEXITCODE)"
    }
    # winget installs change PATH: pick it up without reopening the window
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}

Write-Host ""
Write-Host "설치가 끝났습니다." -ForegroundColor Green
Write-Host "켜기: $Dir\Start Ultron.cmd 를 더블클릭 (처음에 AI 키를 물으면 건너뛰기)"
Write-Host "끄기: 시계 옆 트레이 아이콘이나 오브를 우클릭 > Quit"
Write-Host "두뇌 바꾸기: cd `"$Dir`"; uv run ultron fairy brain"
