"""로컬 의도 분석기. 여기서 처리되는 말은 Claude를 호출하지 않는다(사용량 0)."""
from __future__ import annotations

import re
from datetime import datetime

from . import store, timeparse

WAKE = re.compile(r"^\s*(헤이\s*)?(페어리|패어리|페어 리|fairy)[\s,야아]*", re.I)
RESEARCH = re.compile(r"(조사|리서치|알아봐|찾아봐|검색해|분석해|정리해\s*줘|요약해|어떻게\s*생각|왜\s|추천해|비교해|설명해|계획\s*(세워|짜))")
_POLITE = r"(해\s*줘|해줘요|해\s*주세요|해|줘|주세요|좀|요|줄래|부탁해|할게|하자|합니다|해라)*[.!?~\s]*$"


def strip_wake(text: str) -> str:
    return WAKE.sub("", text).strip()


def route(text: str) -> list[dict] | None:
    """명령 목록을 돌려주거나, 로컬에서 판단할 수 없으면 None(→ Claude)."""
    t = strip_wake(text)
    c = t.replace(" ", "")
    if not c:
        return [{"action": "_say", "args": {"text": "네, 듣고 있습니다."}}]

    sc = store.match_shortcut(t)
    if sc:
        return [dict(x, learned=True) for x in sc["commands"]]

    # 오피스: "팀에 맡겨", "직원한테 시켜", "업무 지시: …"
    m = re.search(r"^(?:업무\s*지시|오피스\s*지시|팀\s*지시)\s*[:：]?\s*(.+)$", t, re.S) or \
        re.search(r"^(.+?)\s*(?:을|를|은|는|좀)?\s*(?:팀|직원(?:들)?|오피스|회사)\s*(?:에|에게|한테)\s*(?:맡겨|시켜|지시해|넘겨)" + _POLITE, t, re.S)
    if m and len(m.group(1).strip()) >= 2:
        body = m.group(1).strip()
        return [_cmd("office_order", title=body.split("\n")[0][:80], detail=body)]
    m = re.search(r"^(?:회의|회의\s*지시)\s*[:：]\s*(.+)$", t, re.S) or re.search(r"^(.+?)\s*(?:을|를|은|는|좀)?\s*회의(?:해서|하고|로)\s*(?:진행|결정|나눠|정해)", t, re.S)
    if m and len(m.group(1).strip()) >= 2:
        body = m.group(1).strip()
        return [_cmd("office_order", title=body.split("\n")[0][:80], detail=body, meeting=True)]
    m = re.match(r"^@(\S+)\s+(.+)$", t, re.S)
    if m:
        return [_cmd("office_order", title=m.group(2).split("\n")[0][:80], detail=m.group(2).strip(), staff=m.group(1))]
    m = re.search(r"^(?:답변|오피스\s*답변)\s*[:：]\s*(.+)$", t, re.S)
    if m:
        return [_cmd("office_answer", text=m.group(1).strip())]
    if re.search(r"(오피스|회사|직원|팀).{0,6}(상태|현황|어때|뭐해|진행)", c):
        return [_cmd("office_status")]

    if RESEARCH.search(t) and not re.search(r"(노트|메모)\s*(에서|검색|찾)", t):
        return None

    # 시간/날짜
    if re.search(r"(지금)?몇시(야|지|니|인가|입니까|예요)?\??$", c) or c in ("시간", "지금시간"):
        n = datetime.now()
        return [_say(f"현재 시각은 {timeparse.speak_time(n).split(' ', 1)[1]}입니다.")]
    if re.search(r"(오늘)?(며칠|몇일|무슨요일|날짜)", c) and len(c) < 14:
        n = datetime.now()
        return [_say(f"오늘은 {n.month}월 {n.day}일 {timeparse.WEEKDAYS[n.weekday()]}요일입니다.")]

    # 근무 시간
    if re.search(r"(얼마나|몇시간|근무시간|일한시간|업무시간).{0,8}(일했|근무|했어|야|지|알려|보여|\?|$)", c) and \
            re.search(r"(일|근무|업무)", c):
        return [_cmd("work_report")]
    if re.search(r"^(지금부터)?(일|업무|근무|작업|공부)(을|를)?(이제)?(시작|스타트)|^출근", c):
        return [_cmd("work_start")]
    if re.search(r"^(일|업무|근무|작업|공부)(을|를)?(이제)?(끝|종료|마무리|그만)|^퇴근", c):
        return [_cmd("work_stop")]

    # 게으름 방지
    if re.search(r"(뭐해야|뭐하지|뭐부터|뭘해야|무엇을해야|할거추천|하기싫|귀찮|의욕)", c):
        return [_cmd("next_action")]

    # 할 일
    if re.search(r"(할일|할거|투두|todo).{0,6}(뭐|목록|보여|알려|있어|남았|\?)|^할일$", c, re.I):
        return [_cmd("list_tasks")]
    m = re.search(r"^(.+?)\s*(다\s*했어|끝냈어|완료했어|완료|끝났어|했어)[.!\s]*$", t)
    if m and store.tasks():
        q = re.sub(r"(은|는|을|를|이|가)$", "", m.group(1).strip())
        if any(store._norm(q) in store._norm(x["title"]) or store._norm(x["title"]) in store._norm(q)
               for x in store.tasks()):
            return [_cmd("complete_task", query=q)]
    m = re.search(r"^(?:할\s*일|할거|투두)\s*(?:에|로)?\s*(?:추가|등록)?\s*[:：]?\s*(.+)$", t) or \
        re.search(r"^(.+?)\s*(?:을|를)?\s*할\s*일(?:에|로)?\s*(?:추가|등록|넣어)" + _POLITE, t)
    if m:
        d, _, rest = timeparse.parse(m.group(1))
        title = _title(rest)
        if title:
            return [_cmd("add_task", title=title, due=d)]

    # 일정
    if re.search(r"(일정|스케줄|스케쥴|약속).{0,8}(뭐|알려|보여|있어|어때|확인|\?|$)", c) and \
            not re.search(r"(추가|등록|잡아|넣어|삭제|취소|지워)", c):
        return [_cmd("list_events", range=t)]
    m = re.search(r"^(.+?)\s*(?:일정|약속)?\s*(?:을|를)?\s*(삭제|취소|지워)" + _POLITE, t)
    if m and re.search(r"(일정|약속|스케줄)", t):
        return [_cmd("delete_event", query=_title(re.sub(r"(일정|약속|스케줄)", "", m.group(1))))]
    m = re.search(r"(알려\s*줘|알림|깨워|리마인드|타이머)", t)
    d, has_time, rest = timeparse.parse(t)
    if d and has_time and m:
        title = _title(re.sub(r"(알려\s*줘|알림|깨워\s*줘|리마인드|타이머|라고|다고)", " ", rest)) or "알림"
        return [_cmd("add_event", title=title, when=d, remind_min=0)]
    if d and re.search(r"(일정|약속|스케줄|스케쥴|회의|미팅|예약).{0,12}(추가|등록|잡아|넣어|있어$|있음|기록)|(추가|등록|잡아|넣어)" + _POLITE, t):
        title = _title(re.sub(r"(일정|스케줄|스케쥴)?\s*(을|를|으로|로)?\s*(추가|등록|잡아|넣어|기록)" + _POLITE, "", rest))
        if title:
            return [_cmd("add_event", title=title, when=d)]

    # 메모/노트
    m = re.search(r"^(?:메모|기록)\s*[:：]?\s*(.+)$", t) or re.search(r"^(.+?)\s*(?:라고|이라고)?\s*(?:메모|기록)" + _POLITE, t)
    if m and len(m.group(1).strip()) > 1 and "노트" not in m.group(1)[:3]:
        return [_cmd("memo", text=m.group(1).strip())]
    m = re.search(r"^(?:노트|메모)\s*(?:에서)?\s*(?:검색|찾아\s*줘?)\s*[:：]?\s*(.+)$", t) or \
        re.search(r"^(.+?)\s*(?:에\s*대한|관련)?\s*(?:노트|메모)\s*(?:를|을)?\s*(?:찾아|검색|보여)" + _POLITE, t)
    if m:
        return [_cmd("search_notes", query=_title(m.group(1)))]

    # 연결된 앱을 직접 조종: "anime brain에서 새 프로젝트 만들어줘"
    if re.search(r"^(조종|화면\s*조종|조작)\s*(중지|멈춰|그만|정지)", c):
        return [_cmd("app_stop")]
    m = re.search(r"^(.+?)\s*(?:에서|으로|로)\s+(.{2,})$", t, re.S)
    if m and store.resolve_app(m.group(1).strip())[0] == "app" and not re.fullmatch(r"(켜|실행|열어|띄워)\S*", m.group(2).strip()):
        return [_cmd("app_task", name=store.resolve_app(m.group(1).strip())[1], task=m.group(2).strip())]
    # 프로그램 실행
    m = re.search(r"^(.+?)\s*(?:을|를|좀)?\s*(켜|실행|열어|띄워|틀어|시작해)" + _POLITE, t)
    if m:
        name = m.group(1).strip()
        kind, real, _ = store.resolve_app(name)
        if kind:
            return [_cmd("launch_app", name=real)]
        if len(name) <= 12:
            return [_say(f"'{name}'은(는) 아직 등록되지 않은 프로그램입니다. 설정 탭에서 실행 경로를 등록해 주십시오.")]

    if re.fullmatch(r"(안녕|하이|헬로|hi|hello)[!.?\s]*", c, re.I):
        return [_cmd("next_action")]
    if re.fullmatch(r"(고마워|고맙습니다|감사|땡큐|수고했어)[요!.\s]*", c):
        return [_say("별말씀을요. 다음 지시를 기다리겠습니다.")]
    return None


def _cmd(action: str, **args) -> dict:
    return {"action": action, "args": args}


def _say(text: str) -> dict:
    return {"action": "_say", "args": {"text": text}}


def _title(s: str) -> str:
    s = re.sub(_POLITE, "", s.strip())
    s = re.sub(r"\s*(에|을|를|이|가|은|는|으로|로)$", "", s.strip())
    return re.sub(r"\s+", " ", s).strip(" ,.:")
