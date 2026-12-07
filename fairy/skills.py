"""직원 "기능"(역할 지침)과 업종별 팀 구성. ai-office의 lib/skills.js를 옮긴 것.

공개 에이전트 모음(모두 MIT)의 목록은 data/catalog.json에 들어 있고, 본문은 필요할 때 GitHub에서 받아 지식 폴더에 저장한다.
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

RAW = os.environ.get("SKILL_RAW_BASE", "https://raw.githubusercontent.com")
_CAT = None
STOP = {"the", "and", "for", "with", "who", "that", "this", "agent", "expert", "specialist", "senior", "use", "when", "you", "are", "need"}
# 한국어 직무 표현 → 영어 검색어
KO = [(re.compile(p, re.I if i else 0), kws) for p, i, kws in [["프론트|화면 ?개발|퍼블리", 0, ["frontend developer", "react", "ui"]], ["백엔드|서버|api", 1, ["backend architect", "backend developer", "api"]], ["풀스택", 0, ["fullstack developer", "senior developer"]], ["앱|모바일|안드로이드|아이폰|ios", 1, ["mobile app builder", "mobile developer", "mobile"]], ["플러터", 0, ["flutter"]], ["웹|홈페이지|사이트", 0, ["frontend developer", "web"]], ["디자인|디자이너|ui|ux", 1, ["ui designer", "ux architect", "design"]], ["기획|pm|프로덕트|제품", 1, ["product manager", "sprint prioritizer"]], ["프로젝트|일정|관리|피디|pd|프로듀서|제작 ?총괄", 1, ["project manager", "studio producer", "project shepherd"]], ["테스트|qa|품질|검수", 1, ["qa", "test automation", "tester"]], ["코드 ?리뷰|코드 ?검토", 0, ["code reviewer", "reviewer"]], ["보안", 0, ["security engineer", "security auditor"]], ["인프라|배포|데브옵스|클라우드", 0, ["devops", "cloud architect", "deployment"]], ["데이터|통계|분석", 0, ["data analyst", "data scientist", "analytics reporter", "statistician"]], ["시각화|차트|대시보드", 0, ["data visualization"]], ["ai|인공지능|머신러닝|딥러닝|llm", 1, ["ai engineer", "machine learning", "prompt engineer"]], ["리서치|조사|연구|자료", 0, ["trend researcher", "research synthesist", "research analyst"]], ["시장|경쟁사", 0, ["market researcher", "competitive analyst", "trend researcher"]], ["문서|매뉴얼|설명서|기술 ?문서", 0, ["technical writer", "documentation"]], ["글|작가|집필|원고|책|출판|소설", 0, ["book co-author", "content creator", "writer", "narratologist"]], ["카피|문구|광고 ?문안", 0, ["copywriter", "ad creative strategist"]], ["블로그|콘텐츠", 0, ["content creator", "content marketer", "seo content writer"]], ["마케팅|홍보|그로스", 0, ["growth hacker", "marketing", "content marketer"]], ["seo|검색 ?최적화", 1, ["seo specialist", "seo"]], ["광고|퍼포먼스", 0, ["paid social strategist", "ad creative strategist", "ppc"]], ["sns|소셜|인스타|틱톡|트위터", 1, ["social media strategist", "instagram curator", "tiktok strategist"]], ["유튜브|쇼츠|숏폼", 0, ["video optimization specialist", "short-video editing coach", "content creator"]], ["영화|영상|드라마|촬영|연출|감독", 0, ["visual storyteller", "motion director", "video", "narratologist"]], ["시나리오|각본|대본|스토리|서사|세계관", 0, ["narratologist", "narrative designer", "visual storyteller"]], ["콘티|스토리보드|이미지|일러스트|그림|포스터|썸네일", 0, ["image prompt engineer", "visual storyteller", "visual asset generator"]], ["편집|후반|컷", 0, ["short-video editing coach", "video optimization specialist"]], ["음악|사운드|오디오|효과음|팟캐스트", 0, ["game audio engineer", "podcast strategist", "audio"]], ["게임", 0, ["game designer", "level designer", "narrative designer", "game"]], ["유니티|unity", 1, ["unity"]], ["언리얼|unreal", 1, ["unreal"]], ["쇼핑몰|이커머스|커머스|스토어|판매", 0, ["e-commerce", "ecommerce", "pricing analyst"]], ["영업|세일즈", 0, ["sales", "outbound strategist"]], ["고객|상담|cs|지원", 1, ["customer support", "support responder"]], ["재무|회계|세무|투자", 0, ["finance", "financial analyst", "investment researcher"]], ["법률|법무|계약|규정|컴플라이언스", 0, ["legal compliance checker", "legal advisor", "compliance", "legal"]], ["번역|현지화|다국어", 0, ["localization", "translator", "cultural intelligence"]], ["교육|강의|커리큘럼|튜터", 0, ["corporate training designer", "educator", "tutor"]], ["인사|채용", 0, ["recruitment specialist", "hr"]], ["전략|사업|창업|비즈니스", 0, ["business analyst", "strategy", "startup"]], ["데이터베이스|db|sql", 1, ["database architect", "sql"]], ["파이썬|python", 1, ["python"]], ["자바스크립트|타입스크립트|typescript|javascript", 1, ["typescript", "javascript"]], ["리액트|react", 1, ["react"]], ["개발|코딩|프로그래밍|코드|버그", 0, ["senior developer", "software architect", "developer"]]]]
TEAMS = [
 {
  "id": "app",
  "emoji": "📱",
  "title": "앱 개발",
  "desc": "기획부터 출시까지 모바일 앱 만들기",
  "team": [
   {
    "name": "하루",
    "role": "기획·PM",
    "desc": "앱의 기능과 우선순위를 정하고 일정을 관리",
    "kw": [
     "product manager",
     "sprint prioritizer",
     "app store optimizer"
    ]
   },
   {
    "name": "코코",
    "role": "앱 개발",
    "desc": "모바일 앱 화면과 기능을 구현",
    "kw": [
     "mobile app builder",
     "mobile developer",
     "flutter expert",
     "backend architect"
    ]
   },
   {
    "name": "라라",
    "role": "UI·UX 디자인",
    "desc": "앱 화면 설계와 디자인",
    "kw": [
     "ui designer",
     "ux architect",
     "ux researcher"
    ]
   },
   {
    "name": "토토",
    "role": "테스트·출시",
    "desc": "앱을 테스트하고 스토어 출시를 준비",
    "kw": [
     "mobile release engineer",
     "qa",
     "test automation",
     "reality checker"
    ]
   }
  ]
 },
 {
  "id": "web",
  "emoji": "🌐",
  "title": "웹사이트·서비스 개발",
  "desc": "홈페이지, 웹 서비스, 사내 도구",
  "team": [
   {
    "name": "하루",
    "role": "기획·PM",
    "desc": "요구사항 정리와 일정 관리",
    "kw": [
     "product manager",
     "sprint prioritizer"
    ]
   },
   {
    "name": "코코",
    "role": "프론트엔드 개발",
    "desc": "웹 화면 구현",
    "kw": [
     "frontend developer",
     "react",
     "ui designer"
    ]
   },
   {
    "name": "모모",
    "role": "백엔드 개발",
    "desc": "서버·API·데이터베이스 구현",
    "kw": [
     "backend architect",
     "backend developer",
     "database architect"
    ]
   },
   {
    "name": "토토",
    "role": "테스트·검수",
    "desc": "기능 테스트와 코드 검토",
    "kw": [
     "code reviewer",
     "qa",
     "test automation"
    ]
   }
  ]
 },
 {
  "id": "film",
  "emoji": "🎬",
  "title": "영화·영상 제작",
  "desc": "시나리오, 콘티, 촬영 계획, 편집 방향",
  "team": [
   {
    "name": "하루",
    "role": "프로듀서",
    "desc": "제작 일정·예산·역할 분담을 총괄",
    "kw": [
     "studio producer",
     "project shepherd",
     "senior project manager"
    ]
   },
   {
    "name": "모모",
    "role": "시나리오 작가",
    "desc": "이야기 구조, 인물, 대사를 쓰는 작가",
    "kw": [
     "narratologist",
     "narrative designer",
     "book co-author"
    ]
   },
   {
    "name": "라라",
    "role": "연출·콘티",
    "desc": "장면 연출, 스토리보드, 이미지 프롬프트",
    "kw": [
     "visual storyteller",
     "image prompt engineer",
     "motion director"
    ]
   },
   {
    "name": "토토",
    "role": "편집·후반",
    "desc": "컷 편집 방향, 자막, 공개용 최적화",
    "kw": [
     "short-video editing coach",
     "video optimization specialist",
     "game audio engineer"
    ]
   }
  ]
 },
 {
  "id": "youtube",
  "emoji": "▶️",
  "title": "유튜브·SNS 콘텐츠",
  "desc": "기획, 대본, 썸네일, 업로드 전략",
  "team": [
   {
    "name": "하루",
    "role": "콘텐츠 기획",
    "desc": "주제 선정과 시리즈 기획",
    "kw": [
     "content creator",
     "trend researcher",
     "social media strategist"
    ]
   },
   {
    "name": "모모",
    "role": "대본·글",
    "desc": "영상 대본과 게시글 작성",
    "kw": [
     "content creator",
     "narratologist",
     "copywriter"
    ]
   },
   {
    "name": "라라",
    "role": "썸네일·비주얼",
    "desc": "썸네일, 이미지, 화면 구성",
    "kw": [
     "image prompt engineer",
     "visual storyteller",
     "instagram curator"
    ]
   },
   {
    "name": "토토",
    "role": "채널 성장",
    "desc": "검색·추천 최적화와 성과 분석",
    "kw": [
     "video optimization specialist",
     "tiktok strategist",
     "analytics reporter"
    ]
   }
  ]
 },
 {
  "id": "game",
  "emoji": "🎮",
  "title": "게임 개발",
  "desc": "게임 기획, 레벨, 스토리, 구현",
  "team": [
   {
    "name": "하루",
    "role": "게임 기획",
    "desc": "게임 규칙과 재미 요소 설계",
    "kw": [
     "game designer",
     "level designer"
    ]
   },
   {
    "name": "모모",
    "role": "스토리·세계관",
    "desc": "게임 서사와 대사",
    "kw": [
     "narrative designer",
     "narratologist"
    ]
   },
   {
    "name": "코코",
    "role": "게임 개발",
    "desc": "게임 기능 구현",
    "kw": [
     "game developer",
     "unity",
     "godot",
     "technical artist"
    ]
   },
   {
    "name": "토토",
    "role": "사운드·테스트",
    "desc": "효과음·음악 방향과 플레이 테스트",
    "kw": [
     "game audio engineer",
     "qa",
     "tester"
    ]
   }
  ]
 },
 {
  "id": "marketing",
  "emoji": "📣",
  "title": "마케팅·홍보",
  "desc": "전략, 콘텐츠, 광고, 검색 최적화",
  "team": [
   {
    "name": "하루",
    "role": "마케팅 전략",
    "desc": "목표 고객과 채널 전략 수립",
    "kw": [
     "growth hacker",
     "brand guardian",
     "trend researcher"
    ]
   },
   {
    "name": "모모",
    "role": "콘텐츠·카피",
    "desc": "홍보 글과 광고 문구 작성",
    "kw": [
     "content creator",
     "copywriter",
     "content marketer"
    ]
   },
   {
    "name": "라라",
    "role": "광고 운영",
    "desc": "광고 소재와 캠페인 설계",
    "kw": [
     "ad creative strategist",
     "paid social strategist",
     "ppc"
    ]
   },
   {
    "name": "토토",
    "role": "SEO·분석",
    "desc": "검색 최적화와 성과 분석",
    "kw": [
     "seo specialist",
     "analytics reporter"
    ]
   }
  ]
 },
 {
  "id": "writing",
  "emoji": "✍️",
  "title": "글쓰기·출판",
  "desc": "책, 기사, 보고서, 블로그",
  "team": [
   {
    "name": "모모",
    "role": "작가",
    "desc": "원고 구성과 집필",
    "kw": [
     "book co-author",
     "narratologist",
     "content creator"
    ]
   },
   {
    "name": "하루",
    "role": "자료 조사",
    "desc": "글에 필요한 자료와 근거 조사",
    "kw": [
     "research synthesist",
     "trend researcher",
     "research analyst"
    ]
   },
   {
    "name": "토토",
    "role": "편집·교정",
    "desc": "문장 다듬기와 사실 확인",
    "kw": [
     "technical writer",
     "editor",
     "documentation"
    ]
   }
  ]
 },
 {
  "id": "research",
  "emoji": "🔎",
  "title": "리서치·보고서",
  "desc": "시장 조사, 경쟁사 분석, 보고서 작성",
  "team": [
   {
    "name": "하루",
    "role": "리서치",
    "desc": "시장·경쟁사·트렌드 조사",
    "kw": [
     "trend researcher",
     "market researcher",
     "competitive analyst"
    ]
   },
   {
    "name": "코코",
    "role": "데이터 분석",
    "desc": "수치 분석과 표·그래프 정리",
    "kw": [
     "analytics reporter",
     "data analyst",
     "statistician"
    ]
   },
   {
    "name": "모모",
    "role": "보고서 작성",
    "desc": "조사 결과를 읽기 쉬운 보고서로 정리",
    "kw": [
     "research synthesist",
     "executive summary generator",
     "technical writer"
    ]
   }
  ]
 },
 {
  "id": "data",
  "emoji": "📊",
  "title": "데이터 분석",
  "desc": "데이터 정리, 통계, 시각화",
  "team": [
   {
    "name": "코코",
    "role": "데이터 엔지니어",
    "desc": "데이터 수집·정리·가공",
    "kw": [
     "data engineer",
     "database architect",
     "python"
    ]
   },
   {
    "name": "하루",
    "role": "분석가",
    "desc": "통계 분석과 해석",
    "kw": [
     "data scientist",
     "statistician",
     "data analyst"
    ]
   },
   {
    "name": "라라",
    "role": "시각화·보고",
    "desc": "차트와 대시보드, 결과 보고",
    "kw": [
     "data visualization engineer",
     "analytics reporter"
    ]
   }
  ]
 },
 {
  "id": "shop",
  "emoji": "🛒",
  "title": "쇼핑몰·창업",
  "desc": "상품 기획, 상세페이지, 고객 응대",
  "team": [
   {
    "name": "하루",
    "role": "사업 기획",
    "desc": "상품·가격·시장 전략",
    "kw": [
     "pricing analyst",
     "business analyst",
     "trend researcher"
    ]
   },
   {
    "name": "모모",
    "role": "상세페이지·카피",
    "desc": "상품 설명과 판매 문구 작성",
    "kw": [
     "landing page copywriter",
     "content creator",
     "e-commerce"
    ]
   },
   {
    "name": "라라",
    "role": "마케팅",
    "desc": "SNS·광고 홍보",
    "kw": [
     "growth hacker",
     "instagram curator",
     "paid social strategist"
    ]
   },
   {
    "name": "토토",
    "role": "고객 응대",
    "desc": "문의 답변과 후기 관리",
    "kw": [
     "support responder",
     "customer support"
    ]
   }
  ]
 }
]


def catalog() -> dict:
    global _CAT
    if _CAT is None:
        _CAT = json.loads((Path(__file__).parent / "data" / "catalog.json").read_text(encoding="utf-8"))
    return _CAT


def keywords_from(text: str, extra=()) -> list[str]:
    text = str(text or "")
    out = [str(s).lower().strip() for s in extra if str(s).strip()]
    hits = sorted((m.start(), kws) for rx, kws in KO for m in [rx.search(text)] if m)     # 먼저 나온 말이 더 중요
    for _, kws in hits:
        out += kws
    out += [w for w in re.findall(r"[a-z][a-z0-9+#.-]{2,}", text.lower()) if w not in STOP]
    return list(dict.fromkeys(out))[:24]


def search(keywords: list[str], limit: int = 3) -> list[dict]:
    """검색어에 맞는 에이전트 정의를 점수순으로."""
    if not keywords:
        return []
    cat = catalog(); scored = []
    for it in cat["items"]:
        name = (it["n"] + " " + it["p"].rsplit("/", 1)[-1][:-3]).lower().replace("-", " ").replace("_", " ")
        desc = it["d"].lower(); s = 0.0
        for i, kw in enumerate(keywords):
            w = 1.5 if i < 3 else 1; k = kw.replace("-", " ").replace("_", " ")
            if k in name:
                s += (9 if " " in k else 5) * w
            else:
                parts = [x for x in k.split(" ") if len(x) > 2 and x not in STOP]
                hit = sum(1 for x in parts if x in name)
                if len(parts) > 1 and hit:
                    s += 2.5 * hit * w
                if k in desc:
                    s += (3 if " " in k else 1.2) * w
        if s > 0:
            scored.append((s - .4 * len(name.split()), -it["r"], it))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    top = scored[0][0] if scored else 0
    return [{"name": it["n"], "desc": it["d"], "repo": cat["repos"][it["r"]]["repo"], "license": cat["repos"][it["r"]]["license"],
             "path": it["p"]} for s, _, it in scored if s >= max(5, top * .55)][:limit]


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60] or "skill"


def install(folder: Path, found: list[dict]) -> tuple[list[dict], list[str]]:
    """찾은 정의의 본문을 GitHub에서 받아 folder에 저장."""
    folder.mkdir(parents=True, exist_ok=True); saved, errors = [], []
    for f in found:
        url = f"{RAW}/{f['repo']}/HEAD/" + "/".join(urllib.parse.quote(x) for x in f["path"].split("/"))
        try:
            with urllib.request.urlopen(url, timeout=15) as r:
                body = r.read(60000).decode("utf-8", "replace")
            body = re.sub(r"^---\r?\n[\s\S]*?\r?\n---\r?\n?", "", body).strip()      # 머리말(도구·모델 지정)은 쓰지 않는다
            if len(body) < 80:
                raise ValueError("내용이 비어 있음")
            name = _slug(f["name"]) + ".md"
            (folder / name).write_text(f"<!-- 출처: https://github.com/{f['repo']}/blob/HEAD/{f['path']} ({f['license']}) -->\n# {f['name']}\n\n{body}\n", encoding="utf-8")
            saved.append({**f, "file": name})
        except Exception as e:
            errors.append(f"{f['name']}: {e}")
    return saved, errors


def load(folder: Path, metas: list[dict], total: int = 15000, each: int = 6000) -> str:
    """업무 지시문에 붙일 참고 자료."""
    out = ""
    for m in metas or []:
        if not re.fullmatch(r"[a-z0-9-]+\.md", m.get("file", "")):
            continue
        try:
            t = (folder / m["file"]).read_text(encoding="utf-8")
        except OSError:
            continue
        t = re.sub(r"^<!--[\s\S]*?-->\n", "", t)[:each]
        if len(out) + len(t) > total:
            break
        out += f'\n\n<참고자료 이름="{m["name"]}">\n{t}\n</참고자료>'
    return out
