# Fairy-Ultron (Fairy를 울트론에 합병)

울트론이 몸(음성, 오브, PC 조작, HUD)이고, Fairy가 성격과 기억으로 들어갑니다.

## 설치 (Windows)

PowerShell에서:

```powershell
irm https://raw.githubusercontent.com/seungui56-glitch/ai-office/ultron/deploy/windows/install-fairy.ps1 -OutFile $HOME\install-fairy.ps1
powershell -ExecutionPolicy Bypass -File $HOME\install-fairy.ps1
```

실행할 명령을 전부 먼저 보여 주고, `Y`를 눌러야 진행합니다.
클라우드 키(NVIDIA, OmniRoute)는 쓰지 않고, 사용 통계는 끕니다(`--no-analytics`).

## 무엇이 옮겨지나

`uv run ultron fairy import`가 Fairy가 남긴 파일을 읽습니다. 원본은 그대로 둡니다.

| Fairy | 울트론 |
|---|---|
| 말투, 호칭(마스터) | `~/.openjarvis/personas/fairy/SOUL.md` |
| `FairyVault/Fairy/Profile.md` | 울트론 기억(remember/recall) + `USER.md` |
| 등록 프로그램(`apps.json`, 예: anime brain) | 시작 메뉴 `Fairy` 폴더 바로가기 → "anime brain 열어" |
| 오피스 회사, 직원, 업무, 가계부 요약 | `MEMORY.md` |
| 대화 기록, 오피스 보고서 | `~/.openjarvis/fairy/대화기록.md`, `오피스기록.md` |
| 노트, 분석(볼트, FairyKnowledge, FairyOffice) | `fairy_notes`, `fairy_read` 도구로 검색 |

한국어로 듣고(`ULTRON_STT_LANGUAGE=ko`), 한국어로 답하고, Fairy 목소리(`ko-KR-SunHiNeural`)로 말합니다.
호출어는 "페어리"와 "울트론" 둘 다 됩니다.

## 두뇌: Claude 또는 울트론 로컬 모델

가져오기가 끝나면 묻습니다. 나중에 바꾸려면:

```powershell
uv run ultron fairy brain          # 질문
uv run ultron fairy brain --local  # 울트론 로컬 모델 (qwen3.5:2b)
uv run ultron fairy brain --claude --model claude-opus-5-5
uv run ultron fairy status
```

Claude는 API 키(console.anthropic.com)가 필요하고, 키는 이 PC의 `~/.openjarvis/cloud-keys.env`에만 저장됩니다.
Claude가 응답하지 않으면 로컬 모델이 대신 답합니다. 바꾼 뒤에는 울트론을 껐다 켜야 적용됩니다.

## 켜기, 끄기

- 켜기: 설치 폴더의 `Start Fairy.cmd` 더블클릭
- 끄기: 시계 옆 트레이 아이콘이나 오브 우클릭 → **Fairy 끄기**

## 휴대폰과 다른 PC (멀티플랫폼)

울트론의 휴대폰 앱을 Fairy 파란색, Fairy 이름으로 빌드합니다(패키지 `com.fairy.ultron`).
예전 Fairy 가계부 앱(`com.fairy.app`)과 따로 설치되므로 둘 다 둘 수 있습니다.

| 파일 | 내용 |
|---|---|
| `fairy-ultron-<버전>-arm64.apk` | 울트론 기능 전부 (휴대폰 조작 Pilot 포함) |
| `fairy-ultron-safe-<버전>-arm64.apk` | Pilot(접근성)과 앱 안 설치 권한을 뺀 판. 모니모 같은 금융앱이 막지 않게 |

- 집 밖에서는 휴대폰 혼자 답합니다(무료 키, Claude 키, 또는 휴대폰 안 Gemma).
- PC와 연결: PC와 휴대폰에 Tailscale을 켜고, PC의 Fairy 화면에서 설정 > Phone > Pair my phone,
  휴대폰 앱에서 설정 > Your PC > QR 코드 스캔. 연결되면 PC의 두뇌, Fairy 성격, Fairy 노트를 씁니다.
- 다른 PC(보조 PC): 그 PC에도 같은 방법으로 설치하고, 지식은 본체에서 `uv run ultron fairy import`로 옮긴
  폴더(`~/.openjarvis`)를 쓰거나, 본체에 연결된 휴대폰처럼 Tailscale 주소로 본체를 씁니다.

빌드: `ANDROID_HOME=... NDK_HOME=... bash android/build-fairy.sh` (서명 키는 Fairy 앱과 같은 키, 저장소에는 없음)

## Fairy 지식 다시 옮기기

Fairy에 새로 쌓인 것이 있으면 언제든 다시 실행합니다. 같은 것은 두 번 들어가지 않습니다.

```powershell
cd $HOME\FairyUltron
uv run ultron fairy import --no-brain-question
```

옮기는 것: 성격, 기억(Profile), 노트와 분석, 오피스 기록, 대화 기록, 일정과 할 일(알림으로), 말 명령,
마지막 브리핑, 등록 프로그램(시작 메뉴), 텔레그램 봇.

## 한국어 확인 단어

`src/ultron/languages/ko.json`의 "네/응/그래/좋아/진행해/보내/해줘"는 위험한 동작을 승인하는 말입니다.
마스터께서 한 번 확인해 주십시오.
