"""활동 신호. 질문·명령·저장·직원 작업이 실제로 일어나는 순간을 화면(3D 뇌)에 알린다."""
from __future__ import annotations

listeners: list = []
ACTION_KO = {"add_event": "일정 추가", "list_events": "일정 조회", "delete_event": "일정 삭제", "add_task": "할 일 추가",
             "list_tasks": "할 일 조회", "complete_task": "할 일 완료", "save_note": "노트 저장", "memo": "메모", "read_note": "노트 열람",
             "search_notes": "노트 검색", "launch_app": "프로그램 실행", "open_url": "사이트 열기", "work_start": "업무 시작",
             "work_stop": "업무 종료", "work_report": "근무 보고", "remember": "기억", "learn_shortcut": "단축 명령 학습",
             "next_action": "다음 행동 판단", "app_task": "앱 조종", "app_stop": "조종 중지", "office_order": "오피스 지시", "office_status": "오피스 현황", "office_answer": "오피스 답변"}


def emit(kind: str, **data) -> None:
    for fn in list(listeners):
        try:
            fn(kind, data)
        except Exception:
            pass
