// 에이전트 "기능"(역할 지침) — 공개 에이전트 모음(모두 MIT)에서 설명에 맞는 것을 찾아 GitHub에서 내려받아 저장한다.
// 목록(이름·설명)은 lib/catalog.json 에 들어 있고, 본문은 필요할 때 raw.githubusercontent.com 에서 받는다.
'use strict';
const fs = require('fs');
const path = require('path');
const CAT = require('./catalog.json');
const RAW = process.env.SKILL_RAW_BASE || 'https://raw.githubusercontent.com';

// 한국어 직무 표현 → 영어 검색어
const KO = [
  [/프론트|화면 ?개발|퍼블리/, ['frontend developer', 'react', 'ui']], [/백엔드|서버|api/i, ['backend architect', 'backend developer', 'api']],
  [/풀스택/, ['fullstack developer', 'senior developer']], [/앱|모바일|안드로이드|아이폰|ios/i, ['mobile app builder', 'mobile developer', 'mobile']],
  [/플러터/, ['flutter']], [/웹|홈페이지|사이트/, ['frontend developer', 'web']], [/디자인|디자이너|ui|ux/i, ['ui designer', 'ux architect', 'design']],
  [/기획|pm|프로덕트|제품/i, ['product manager', 'sprint prioritizer']], [/프로젝트|일정|관리|피디|pd|프로듀서|제작 ?총괄/i, ['project manager', 'studio producer', 'project shepherd']],
  [/테스트|qa|품질|검수/i, ['qa', 'test automation', 'tester']], [/코드 ?리뷰|코드 ?검토/, ['code reviewer', 'reviewer']], [/보안/, ['security engineer', 'security auditor']],
  [/인프라|배포|데브옵스|클라우드/, ['devops', 'cloud architect', 'deployment']], [/데이터|통계|분석/, ['data analyst', 'data scientist', 'analytics reporter', 'statistician']],
  [/시각화|차트|대시보드/, ['data visualization']], [/ai|인공지능|머신러닝|딥러닝|llm/i, ['ai engineer', 'machine learning', 'prompt engineer']],
  [/리서치|조사|연구|자료/, ['trend researcher', 'research synthesist', 'research analyst']], [/시장|경쟁사/, ['market researcher', 'competitive analyst', 'trend researcher']],
  [/문서|매뉴얼|설명서|기술 ?문서/, ['technical writer', 'documentation']], [/글|작가|집필|원고|책|출판|소설/, ['book co-author', 'content creator', 'writer', 'narratologist']],
  [/카피|문구|광고 ?문안/, ['copywriter', 'ad creative strategist']], [/블로그|콘텐츠/, ['content creator', 'content marketer', 'seo content writer']],
  [/마케팅|홍보|그로스/, ['growth hacker', 'marketing', 'content marketer']], [/seo|검색 ?최적화/i, ['seo specialist', 'seo']], [/광고|퍼포먼스/, ['paid social strategist', 'ad creative strategist', 'ppc']],
  [/sns|소셜|인스타|틱톡|트위터/i, ['social media strategist', 'instagram curator', 'tiktok strategist']], [/유튜브|쇼츠|숏폼/, ['video optimization specialist', 'short-video editing coach', 'content creator']],
  [/영화|영상|드라마|촬영|연출|감독/, ['visual storyteller', 'motion director', 'video', 'narratologist']], [/시나리오|각본|대본|스토리|서사|세계관/, ['narratologist', 'narrative designer', 'visual storyteller']],
  [/콘티|스토리보드|이미지|일러스트|그림|포스터|썸네일/, ['image prompt engineer', 'visual storyteller', 'visual asset generator']], [/편집|후반|컷/, ['short-video editing coach', 'video optimization specialist']],
  [/음악|사운드|오디오|효과음|팟캐스트/, ['game audio engineer', 'podcast strategist', 'audio']], [/게임/, ['game designer', 'level designer', 'narrative designer', 'game']],
  [/유니티|unity/i, ['unity']], [/언리얼|unreal/i, ['unreal']], [/쇼핑몰|이커머스|커머스|스토어|판매/, ['e-commerce', 'ecommerce', 'pricing analyst']],
  [/영업|세일즈/, ['sales', 'outbound strategist']], [/고객|상담|cs|지원/i, ['customer support', 'support responder']], [/재무|회계|세무|투자/, ['finance', 'financial analyst', 'investment researcher']],
  [/법률|법무|계약|규정|컴플라이언스/, ['legal compliance checker', 'legal advisor', 'compliance', 'legal']], [/번역|현지화|다국어/, ['localization', 'translator', 'cultural intelligence']],
  [/교육|강의|커리큘럼|튜터/, ['corporate training designer', 'educator', 'tutor']], [/인사|채용/, ['recruitment specialist', 'hr']], [/전략|사업|창업|비즈니스/, ['business analyst', 'strategy', 'startup']],
  [/데이터베이스|db|sql/i, ['database architect', 'sql']], [/파이썬|python/i, ['python']], [/자바스크립트|타입스크립트|typescript|javascript/i, ['typescript', 'javascript']], [/리액트|react/i, ['react']],
  [/개발|코딩|프로그래밍|코드|버그/, ['senior developer', 'software architect', 'developer']],
];
const STOP = new Set(['the', 'and', 'for', 'with', 'who', 'that', 'this', 'agent', 'expert', 'specialist', 'senior', 'use', 'when', 'you', 'are', 'need']);

/** 설명(한국어/영어)에서 검색어 목록을 만든다. */
function keywordsFrom(text, extra = []) {
  text = String(text || '');
  const out = [...extra.map(s => String(s).toLowerCase().trim()).filter(Boolean)];
  const hits = []; for (const [re, kws] of KO) { const m = re.exec(text); if (m) hits.push([m.index, kws]); }
  hits.sort((x, y) => x[0] - y[0]); // 설명에서 먼저 나온 말이 더 중요
  for (const [, kws] of hits) out.push(...kws);
  for (const w of text.toLowerCase().match(/[a-z][a-z0-9+#.-]{2,}/g) || []) if (!STOP.has(w)) out.push(w);
  return [...new Set(out)].slice(0, 24);
}

/** 검색어에 맞는 에이전트 정의를 점수순으로 돌려준다. */
function search(keywords, limit = 4) {
  if (!keywords.length) return [];
  const scored = [];
  for (const it of CAT.items) {
    const name = (it.n + ' ' + path.posix.basename(it.p, '.md')).toLowerCase().replace(/[-_]/g, ' '), desc = it.d.toLowerCase();
    let s = 0;
    keywords.forEach((kw, i) => {
      const w = i < 3 ? 1.5 : 1; // 앞쪽 검색어일수록 중요
      const k = kw.replace(/[-_]/g, ' ');
      if (name.includes(k)) s += (k.includes(' ') ? 9 : 5) * w;
      else { const parts = k.split(' ').filter(x => x.length > 2 && !STOP.has(x)); const hit = parts.filter(x => name.includes(x)).length; if (parts.length > 1 && hit) s += 2.5 * hit * w; if (desc.includes(k)) s += (k.includes(' ') ? 3 : 1.2) * w; }
    });
    if (s > 0) scored.push({ ...it, score: s - 0.4 * name.split(' ').length }); // 이름이 짧은(일반적인) 쪽을 조금 우대
  }
  scored.sort((a, b) => b.score - a.score || a.r - b.r);
  const top = scored[0] ? scored[0].score : 0;
  return scored.filter(x => x.score >= Math.max(5, top * 0.55)).slice(0, limit).map(x => ({ name: x.n, desc: x.d, repo: CAT.repos[x.r].repo, license: CAT.repos[x.r].license, path: x.p, score: Math.round(x.score * 10) / 10 }));
}

const slug = s => String(s).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 60) || 'skill';
/** 찾은 정의의 본문을 GitHub에서 받아 dir 에 저장. 반환: 저장된 항목 메타 배열 */
async function install(dir, found) {
  fs.mkdirSync(dir, { recursive: true });
  const saved = [], errors = [];
  for (const f of found) {
    const url = `${RAW}/${f.repo}/HEAD/${f.path.split('/').map(encodeURIComponent).join('/')}`;
    try {
      const r = await fetch(url, { signal: AbortSignal.timeout(15000) });
      if (!r.ok) throw new Error('HTTP ' + r.status);
      let body = (await r.text()).slice(0, 60000);
      body = body.replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n?/, '').trim(); // 머리말(도구·모델 지정 등)은 쓰지 않는다
      if (body.length < 80) throw new Error('내용이 비어 있음');
      const file = slug(f.name) + '.md';
      fs.writeFileSync(path.join(dir, file), `<!-- 출처: https://github.com/${f.repo}/blob/HEAD/${f.path} (${f.license}) -->\n# ${f.name}\n\n${body}\n`);
      saved.push({ name: f.name, desc: f.desc, repo: f.repo, path: f.path, license: f.license, file, bytes: body.length });
    } catch (e) { errors.push(`${f.name}: ${e.name === 'TimeoutError' ? '시간 초과' : e.message}`); }
  }
  return { saved, errors };
}
/** 업무 지시문에 붙일 참고 자료 문자열 */
function load(dir, metas, total = 15000, each = 6000) {
  let out = '';
  for (const m of metas || []) {
    if (!/^[a-z0-9-]+\.md$/.test(m.file)) continue;
    let t; try { t = fs.readFileSync(path.join(dir, m.file), 'utf8'); } catch { continue; }
    t = t.replace(/^<!--[\s\S]*?-->\n/, '').slice(0, each);
    if (out.length + t.length > total) break;
    out += `\n\n<참고자료 이름="${m.name}">\n${t}\n</참고자료>`;
  }
  return out;
}

// ── 큰 업무별 팀 구성 ("원하는 업무를 선택하세요") ──
const L = (hair, cloth, style) => ({ hair, cloth, style });
const TEAMS = [
  { id: 'app', emoji: '📱', title: '앱 개발', desc: '기획부터 출시까지 모바일 앱 만들기', team: [
    { name: '하루', role: '기획·PM', about: '앱의 기능과 우선순위를 정하고 일정을 관리', kw: ['product manager', 'sprint prioritizer', 'app store optimizer'], look: L(1, 3, 0) },
    { name: '코코', role: '앱 개발', about: '모바일 앱 화면과 기능을 구현', kw: ['mobile app builder', 'mobile developer', 'flutter expert', 'backend architect'], look: L(0, 0, 1) },
    { name: '라라', role: 'UI·UX 디자인', about: '앱 화면 설계와 디자인', kw: ['ui designer', 'ux architect', 'ux researcher'], look: L(5, 4, 2) },
    { name: '토토', role: '테스트·출시', about: '앱을 테스트하고 스토어 출시를 준비', kw: ['mobile release engineer', 'qa', 'test automation', 'reality checker'], look: L(2, 1, 4) } ] },
  { id: 'web', emoji: '🌐', title: '웹사이트·서비스 개발', desc: '홈페이지, 웹 서비스, 사내 도구', team: [
    { name: '하루', role: '기획·PM', about: '요구사항 정리와 일정 관리', kw: ['product manager', 'sprint prioritizer'], look: L(1, 3, 0) },
    { name: '코코', role: '프론트엔드 개발', about: '웹 화면 구현', kw: ['frontend developer', 'react', 'ui designer'], look: L(0, 0, 1) },
    { name: '모모', role: '백엔드 개발', about: '서버·API·데이터베이스 구현', kw: ['backend architect', 'backend developer', 'database architect'], look: L(3, 2, 3) },
    { name: '토토', role: '테스트·검수', about: '기능 테스트와 코드 검토', kw: ['code reviewer', 'qa', 'test automation'], look: L(2, 1, 4) } ] },
  { id: 'film', emoji: '🎬', title: '영화·영상 제작', desc: '시나리오, 콘티, 촬영 계획, 편집 방향', team: [
    { name: '하루', role: '프로듀서', about: '제작 일정·예산·역할 분담을 총괄', kw: ['studio producer', 'project shepherd', 'senior project manager'], look: L(1, 3, 0) },
    { name: '모모', role: '시나리오 작가', about: '이야기 구조, 인물, 대사를 쓰는 작가', kw: ['narratologist', 'narrative designer', 'book co-author'], look: L(3, 2, 3) },
    { name: '라라', role: '연출·콘티', about: '장면 연출, 스토리보드, 이미지 프롬프트', kw: ['visual storyteller', 'image prompt engineer', 'motion director'], look: L(5, 4, 2) },
    { name: '토토', role: '편집·후반', about: '컷 편집 방향, 자막, 공개용 최적화', kw: ['short-video editing coach', 'video optimization specialist', 'game audio engineer'], look: L(2, 1, 4) } ] },
  { id: 'youtube', emoji: '▶️', title: '유튜브·SNS 콘텐츠', desc: '기획, 대본, 썸네일, 업로드 전략', team: [
    { name: '하루', role: '콘텐츠 기획', about: '주제 선정과 시리즈 기획', kw: ['content creator', 'trend researcher', 'social media strategist'], look: L(1, 3, 0) },
    { name: '모모', role: '대본·글', about: '영상 대본과 게시글 작성', kw: ['content creator', 'narratologist', 'copywriter'], look: L(3, 2, 3) },
    { name: '라라', role: '썸네일·비주얼', about: '썸네일, 이미지, 화면 구성', kw: ['image prompt engineer', 'visual storyteller', 'instagram curator'], look: L(5, 4, 2) },
    { name: '토토', role: '채널 성장', about: '검색·추천 최적화와 성과 분석', kw: ['video optimization specialist', 'tiktok strategist', 'analytics reporter'], look: L(2, 1, 4) } ] },
  { id: 'game', emoji: '🎮', title: '게임 개발', desc: '게임 기획, 레벨, 스토리, 구현', team: [
    { name: '하루', role: '게임 기획', about: '게임 규칙과 재미 요소 설계', kw: ['game designer', 'level designer'], look: L(1, 3, 0) },
    { name: '모모', role: '스토리·세계관', about: '게임 서사와 대사', kw: ['narrative designer', 'narratologist'], look: L(3, 2, 3) },
    { name: '코코', role: '게임 개발', about: '게임 기능 구현', kw: ['game developer', 'unity', 'godot', 'technical artist'], look: L(0, 0, 1) },
    { name: '토토', role: '사운드·테스트', about: '효과음·음악 방향과 플레이 테스트', kw: ['game audio engineer', 'qa', 'tester'], look: L(2, 1, 4) } ] },
  { id: 'marketing', emoji: '📣', title: '마케팅·홍보', desc: '전략, 콘텐츠, 광고, 검색 최적화', team: [
    { name: '하루', role: '마케팅 전략', about: '목표 고객과 채널 전략 수립', kw: ['growth hacker', 'brand guardian', 'trend researcher'], look: L(1, 3, 0) },
    { name: '모모', role: '콘텐츠·카피', about: '홍보 글과 광고 문구 작성', kw: ['content creator', 'copywriter', 'content marketer'], look: L(3, 2, 3) },
    { name: '라라', role: '광고 운영', about: '광고 소재와 캠페인 설계', kw: ['ad creative strategist', 'paid social strategist', 'ppc'], look: L(5, 4, 2) },
    { name: '토토', role: 'SEO·분석', about: '검색 최적화와 성과 분석', kw: ['seo specialist', 'analytics reporter'], look: L(2, 1, 4) } ] },
  { id: 'writing', emoji: '✍️', title: '글쓰기·출판', desc: '책, 기사, 보고서, 블로그', team: [
    { name: '모모', role: '작가', about: '원고 구성과 집필', kw: ['book co-author', 'narratologist', 'content creator'], look: L(3, 2, 3) },
    { name: '하루', role: '자료 조사', about: '글에 필요한 자료와 근거 조사', kw: ['research synthesist', 'trend researcher', 'research analyst'], look: L(1, 3, 0) },
    { name: '토토', role: '편집·교정', about: '문장 다듬기와 사실 확인', kw: ['technical writer', 'editor', 'documentation'], look: L(2, 1, 4) } ] },
  { id: 'research', emoji: '🔎', title: '리서치·보고서', desc: '시장 조사, 경쟁사 분석, 보고서 작성', team: [
    { name: '하루', role: '리서치', about: '시장·경쟁사·트렌드 조사', kw: ['trend researcher', 'market researcher', 'competitive analyst'], look: L(1, 3, 0) },
    { name: '코코', role: '데이터 분석', about: '수치 분석과 표·그래프 정리', kw: ['analytics reporter', 'data analyst', 'statistician'], look: L(0, 0, 1) },
    { name: '모모', role: '보고서 작성', about: '조사 결과를 읽기 쉬운 보고서로 정리', kw: ['research synthesist', 'executive summary generator', 'technical writer'], look: L(3, 2, 3) } ] },
  { id: 'data', emoji: '📊', title: '데이터 분석', desc: '데이터 정리, 통계, 시각화', team: [
    { name: '코코', role: '데이터 엔지니어', about: '데이터 수집·정리·가공', kw: ['data engineer', 'database architect', 'python'], look: L(0, 0, 1) },
    { name: '하루', role: '분석가', about: '통계 분석과 해석', kw: ['data scientist', 'statistician', 'data analyst'], look: L(1, 3, 0) },
    { name: '라라', role: '시각화·보고', about: '차트와 대시보드, 결과 보고', kw: ['data visualization engineer', 'analytics reporter'], look: L(5, 4, 2) } ] },
  { id: 'shop', emoji: '🛒', title: '쇼핑몰·창업', desc: '상품 기획, 상세페이지, 고객 응대', team: [
    { name: '하루', role: '사업 기획', about: '상품·가격·시장 전략', kw: ['pricing analyst', 'business analyst', 'trend researcher'], look: L(1, 3, 0) },
    { name: '모모', role: '상세페이지·카피', about: '상품 설명과 판매 문구 작성', kw: ['landing page copywriter', 'content creator', 'e-commerce'], look: L(3, 2, 3) },
    { name: '라라', role: '마케팅', about: 'SNS·광고 홍보', kw: ['growth hacker', 'instagram curator', 'paid social strategist'], look: L(5, 4, 2) },
    { name: '토토', role: '고객 응대', about: '문의 답변과 후기 관리', kw: ['support responder', 'customer support'], look: L(2, 1, 4) } ] },
];

module.exports = { keywordsFrom, search, install, load, TEAMS, catalogInfo: { built: CAT.built, count: CAT.items.length, repos: CAT.repos } };
