# Fairy — 개인 AI 비서

말 한마디로 일정·할 일·근무 시간·메모·프로그램 실행을 처리하고, 먼저 말을 걸어 하루를 끌고 가는 비서.

## 설치 (Windows)

1. 압축을 풀고 `install.bat`을 더블클릭한다. (부품 내려받기에 5~10분)
2. 끝나면 바탕 화면에 **Fairy** 아이콘이 생긴다. 누르면 Fairy 창이 뜬다 — 브라우저를 쓰지 않는 PC 프로그램이다.

설치 위치는 `%LOCALAPPDATA%\Fairy`, 제거는 그 폴더의 `uninstall.bat`. Python 3.10 이상이 필요하다(없으면 설치 파일이 안내한다).

- **바탕화면 모드**: Fairy 창을 보고 있을 때는 창 안에 눈이 있고, 바탕 화면이나 다른 프로그램으로 넘어가면 눈만 화면 오른쪽 아래에 둥둥 떠 있는다. 클릭하면 듣고, 대답은 말풍선으로 뜨고, 끌어 놓으면 가까운 가장자리에 붙고, 더블클릭하면 창이 열린다. 설정 탭에서 끌 수 있다.
- 창을 닫아도(X) 꺼지지 않고 눈이 남는다. 완전히 끄려면 눈 또는 트레이 아이콘 우클릭 → 종료.
- 실행이 안 되면 설치 폴더의 `debug.bat`을 실행한다. 오류가 창에 그대로 표시된다.
- 처음 말을 걸 때 음성 인식 모델(small, 약 460MB)을 한 번 내려받는다.

## 가져다 쓴 오픈소스

| 역할 | 프로젝트 |
|---|---|
| 창·그리기·트레이·소리 재생 | [PySide6 (Qt)](https://github.com/pyside/pyside-setup) |
| 음성 인식 (PC에서 직접 실행) | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) — OpenAI Whisper의 고속 구현 |
| 마이크 입력 | [python-sounddevice](https://github.com/spatialaudio/python-sounddevice) |
| 음성 합성 | [edge-tts](https://github.com/rany2/edge-tts), 오프라인 대체 [pyttsx3](https://github.com/nateshmbhat/pyttsx3) |
| Claude 호출 | [anthropic-sdk-python](https://github.com/anthropics/anthropic-sdk-python), Claude Code CLI |

## 다른 실행 방법

| | |
|---|---|
| 설치 없이 실행 | `start.bat` (macOS / Linux는 `./start.sh`) |
| 휴대폰에서 쓰기 | `start.bat --lan` — 웹 화면 서버가 뜨고, 터미널에 휴대폰용 주소가 나온다 |

### Claude 연결 (리서치·해석 기능) — 자동

Fairy는 시작할 때와 호출할 때마다 아래 순서로 연결 경로를 스스로 찾는다. 설정할 것은 없다.

1. **Claude 앱 로그인** — 이 PC에 Claude Code가 설치되어 있고 로그인되어 있으면 그 계정(데스크톱 앱과 같은 claude.ai 계정)으로 호출한다. API 키가 필요 없고 구독 사용량으로 처리된다.
2. **API 키** — `ANTHROPIC_API_KEY` 환경 변수 또는 `ant auth login` 프로필.

앱 로그인이 안 되어 있으면 한 번만 로그인한다:

```bash
claude auth login
```

설정 탭 "Claude 연결"에서 현재 상태를 보고 경로(자동 / 앱 로그인만 / API 키만)를 고를 수 있다. 둘 다 없어도 로컬 명령은 전부 동작한다.

## 구조 — Claude는 생각만, 실행은 프로그램이

```
말 ─▶ ① 학습한 단축 명령 ─▶ ② 로컬 규칙(router.py) ─▶ ③ Claude(brain.py)
            API 0                  API 0              명령(action)만 생성
                         └────────────┬────────────────────┘
                                      ▼
                          actions.py 가 실제로 실행·저장
```

- **로컬에서 끝나는 말**: 일 시작/끝, 일정 추가·조회, 할 일, 메모, 노트 검색, 프로그램 실행, 알림, "뭐 해야 하지"
- **Claude로 가는 말**: 조사·분석·계획·해석이 필요한 요청. 웹 검색으로 확인하고 결과는 노트로 저장한다.
- **사용량 관리**: 하루 토큰 한도(설정 탭), 오늘 사용량 표시, 대화 이력은 텍스트만 짧게 전달.

## 진화하는 부분

| 무엇 | 어디에 |
|---|---|
| 나에 대해 배운 사실 | `Fairy/Profile.md` |
| 내 목표와 방향 | `Fairy/Goals.md` |
| 반복되는 요청 → 단축 명령 (다음부터 API 0) | 설정 탭 "학습한 단축 명령" |
| 매일 밤 자동 회고 + 다음 날 아침 브리핑 | `Fairy/Reflections/` |

## 저장소 = Obsidian 볼트

모든 기록은 `~/FairyVault`에 마크다운으로 저장된다(`FAIRY_VAULT` 환경 변수로 변경). Obsidian에서 이 폴더를 열면 그대로 그래프로 보인다.
노트를 저장할 때 본문에 기존 노트 제목이 나오면 자동으로 `[[링크]]`가 걸린다.

```
FairyVault/
  Notes/     지식 노트          Daily/   날짜별 기록(메모·완료·업무)
  Fairy/     Profile, Goals, Log(대화), Reflections(회고)
  .fairy/    일정·할 일·근무 기록·설정(JSON)
```

## 먼저 말 거는 규칙 (nudge.py, 전부 로컬)

일정 10분 전·정시 알림 / 업무 시작 시각이 지났는데 기록이 없으면 30분 간격 3회 재촉 / 90분 연속 작업 시 휴식 권유 /
기한 지난 할 일(14시·20시) / 하루 마감 요약과 회고.

## 프로그램 실행

설정 탭에서 이름과 실행 경로를 등록한 프로그램만 실행된다. Claude는 프로그램을 등록할 수 없고, 등록된 것에 인자를 넘겨 실행만 요청할 수 있다.
다른 기기에서 접속하려면 접속 키가 필요하다(`--lan` 실행 시 주소에 포함).

## 테스트

```bash
python -m pytest -q tests
```
