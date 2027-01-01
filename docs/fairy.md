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

## 윈도우 시작할 때 켜기

Fairy를 한 번 켜면 시작프로그램에 "Fairy"로 등록됩니다. 끄거나 다시 켜려면 트레이 아이콘을 우클릭해
"윈도우 시작할 때 켜기"를 누릅니다. 한 번 끄면 계속 꺼져 있습니다.

### PC를 켤 때마다 할 일

"컴퓨터 켜지면 animebrain 켜서 두뇌 최신화 버튼 눌러 줘"처럼 말하면 등록되고, 윈도우에 로그인해 Fairy가
켜질 때마다 스스로 합니다. 끝나면 결과를 말과 알림으로 알려 줍니다. "시작 작업 뭐 있어?", "시작 작업 취소해 줘"도 됩니다.
손으로 Fairy를 껐다 켤 때는 실행하지 않습니다. 확인이 필요한 일(삭제, 전송 등)은 실행하지 않고 알려만 줍니다.

## 할 일, 예약 작업, 권한

- **할 일:** "내일까지 보고서 할 일에 추가해", "할 일 뭐 남았어?", "보고서 끝냈어". 아침 브리핑에도 나옵니다.
- **예약 작업(Fairy가 스스로 하는 일):** "평일 아침 9시에 메일 확인해서 요약해", "30분마다 ... 확인해".
  Fairy가 켜져 있어야 하고, PC가 늦게 켜지면 3시간까지는 늦게라도 합니다. 간격은 10분 이상입니다.
- **권한:** 입력창 옆 도구 버튼에서 도구마다 허용 / 물어보기 / 끄기를 고릅니다. "물어보기"는 쓰기 전에 묻고,
  "응"이라고 하면 그 요청에만 허락합니다. 사람이 없는 예약 작업에서는 실행하지 않고 알려만 줍니다.
- 목록은 Settings > 할 일 · 예약에서 보고 지울 수 있습니다.

## 외부 프로그램: Windows-MCP

Settings > 외부 프로그램에서 켭니다. [Windows-MCP](https://github.com/CursorTouch/Windows-MCP) 0.9.1(MIT)을
uv가 내려받아 이 PC에서만 실행합니다. Fairy는 그중 PowerShell, 파일, 프로세스, 창 배치만 씁니다.
보기만 하는 일은 바로 하고, 실행·쓰기·복사·이동·삭제·종료는 내용을 보여 주고 묻습니다. 사용 통계 전송은 꺼져 있고,
암호·키·로그인 파일은 열지 않습니다.

CowAgent의 예약 기능과 OpenClaw의 자동화·권한 설계(둘 다 MIT)를 참고했고, 코드는 가져오지 않았습니다.

## 두뇌: Claude 또는 울트론 로컬 모델

가져오기가 끝나면 묻습니다. 나중에 바꾸려면:

```powershell
uv run ultron fairy brain          # 질문
uv run ultron fairy brain --local  # 울트론 로컬 모델 (qwen3.5:2b)
uv run ultron fairy brain --claude # Claude 로그인 (기본 모델 claude-opus-5-6)
uv run ultron fairy status
```

Claude는 API 키 없이, 메인 PC에 로그인된 Claude Code를 통해 답합니다. 사용량은 그 계정의 구독 한도에서 빠집니다.
로그인되어 있고 다른 클라우드 AI를 정해 두지 않았으면 Fairy가 알아서 Claude를 씁니다.
로그인이 없으면 화면의 Settings > Claude에서 "Claude 로그인"을 누릅니다. Claude의 공식 로그인 창이 열리고,
Fairy는 비밀번호나 저장된 로그인 정보를 보지 않습니다. 같은 곳에서 로컬 모델로 바꿀 수도 있습니다(바로 적용).
Claude가 답하지 못하면 이유를 먼저 말하고 로컬 모델이 대신 답합니다.

## 켜기, 끄기

- 켜기: 설치 폴더의 `Start Fairy.cmd` 더블클릭
- 끄기: 시계 옆 트레이 아이콘이나 오브 우클릭 → **Fairy 끄기**

## 휴대폰과 다른 PC (멀티플랫폼)

울트론의 휴대폰 앱을 Fairy 이름으로 빌드합니다(패키지 `com.fairy.ultron`). 디자인과 색은 울트론 그대로이고, 색은 설정에서 고릅니다.
예전 Fairy 가계부 앱(`com.fairy.app`)과 따로 설치되므로 둘 다 둘 수 있습니다.

| 파일 | 내용 |
|---|---|
| `fairy-ultron-<버전>-arm64.apk` | 울트론 기능 전부 (휴대폰 조작 Pilot 포함) |
| `fairy-ultron-safe-<버전>-arm64.apk` | Pilot(접근성)과 앱 안 설치 권한을 뺀 판. 모니모 같은 금융앱이 막지 않게 |

- 집 밖에서는 휴대폰 혼자 답합니다(무료 키, Claude 키, 또는 휴대폰 안 Gemma).
- PC와 연결: PC와 휴대폰에 Tailscale을 켜고, PC의 Fairy 화면에서 설정 > Phone > Pair my phone,
  휴대폰 앱에서 설정 > Your PC > QR 코드 스캔. 연결되면 PC의 두뇌, Fairy 성격, Fairy 노트를 씁니다.
- 휴대폰 앱 위쪽의 모니터 아이콘(또는 아래 시트의 **메인 PC** 탭): 메인 PC의 작업 현황과 화면을 실시간으로 봅니다.

빌드: `ANDROID_HOME=... NDK_HOME=... bash android/build-fairy.sh` (서명 키는 Fairy 앱과 같은 키, 저장소에는 없음)

## 가운데 지식 뇌

화면 가운데에는 예전 Fairy처럼 지식 뇌가 뜹니다. Obsidian 노트(FairyVault), 배운 것, 오피스 직원과 업무,
등록 프로그램이 뉴런처럼 이어져 있고, 명령이 닿는 지식과 프로그램에 불이 켜집니다.
설정 > Core 에서 울트론의 오브로 바꿀 수 있습니다.

## 메인 PC · 서브 PC · 휴대폰

일은 **메인 PC 한 대**가 합니다. 서브 PC와 휴대폰은 명령을 보내고, 메인 PC가 하는 일을 실시간으로 봅니다.

| 기기 | 하는 일 |
|---|---|
| 메인 PC | Fairy가 돌고, 모든 명령을 실제로 실행 (프로그램 열기, animebrain, 오피스, 파일...) |
| 서브 PC | 브라우저로 메인 PC의 Fairy 화면(울트론 화면 그대로)을 엽니다. 명령은 메인 PC가 하고, 가운데 지식 뇌와 작업 기록에 메인 PC의 일이 실시간으로 보입니다 |
| 휴대폰 | Fairy 앱: 말·글자로 명령, **메인 PC** 탭에서 작업 현황과 화면 실시간 보기 |

서브 PC 연결 (처음 한 번):

1. 메인 PC와 서브 PC 모두 Tailscale을 켜고 같은 계정으로 로그인합니다.
2. 메인 PC에서 Fairy를 켠 상태로 PowerShell:
   ```powershell
   cd $HOME\FairyUltron
   uv run ultron fairy remote
   ```
3. 나온 주소(`https://<메인PC>.ts.net/fairy/remote#key=...`)를 서브 PC 브라우저(Edge, Chrome)로 엽니다.
   한 번 열면 그 브라우저가 기억합니다. Edge의 "앱으로 설치"를 누르면 창 하나로 뜹니다.
   처음 실행할 때와 업데이트 뒤에는 서브 PC용 화면을 만드느라 1~2분 걸립니다.

서브 PC에는 Fairy나 Ollama를 설치할 필요가 없습니다. 주소에 키가 들어 있으니 남에게 보내지 마십시오.
메인 PC 화면을 보여 주기 싫으면 `~/.openjarvis/cloud-keys.env`에 `FAIRY_SHARE_SCREEN=0`을 넣습니다
(작업 현황 글은 계속 보입니다).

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
