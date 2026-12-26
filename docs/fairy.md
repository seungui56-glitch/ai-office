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

- 켜기: 설치 폴더의 `Start Ultron.cmd` 더블클릭
- 끄기: 시계 옆 트레이 아이콘이나 오브 우클릭 → **Quit Ultron**

## 한국어 확인 단어

`src/ultron/languages/ko.json`의 "네/응/그래/좋아/진행해/보내/해줘"는 위험한 동작을 승인하는 말입니다.
마스터께서 한 번 확인해 주십시오.
