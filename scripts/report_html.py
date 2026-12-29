#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""공고 현황표를 HTML 한 파일로 만든다 (디자인: .impeccable/surfaces/scripts-report-html-py.md, DESIGN.md).

  python3 scripts/report_html.py                      # data/search/reports/postings.html
  python3 scripts/report_html.py --fragment <경로>     # 올리는 판 — HTML 페이지를 올려 주는 곳(예: Claude Artifact)에 올릴 때. 준비 쪽은 그 폴더의 prep-publish/
  python3 scripts/report_html.py --demo -o <경로>      # 가상 회사로 채운 견본 (디자인 확인·문서용, 개인 자료 없음)

어느 AI 에이전트·브라우저에서도 열리도록 표준 라이브러리만 쓰고, 외부 자원은 제목 글꼴(Google Fonts) 하나뿐이다
(없으면 설치된 글꼴로 똑같이 보인다). 데이터는 data/search/pipeline.md · data/applications/tracker.md · 판정 파일에서 읽는다.
"""
import argparse
import html
import os
import re
import sys
from datetime import date, timedelta
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jobkit as K  # noqa: E402
import pick  # noqa: E402
import setup_status  # noqa: E402

BANDS = [("권장", "지원 권장", "4.0 이상"), ("고려", "지원 고려", "3.5 – 3.9"), ("보류", "보류", "3.0 – 3.4"), ("확인", "확인 필요", "본문을 못 받음")]
APPLIED = ("지원함", "서류합격", "면접", "최종합격", "입사", "불합격")
ENDED = ("최종합격", "입사", "불합격", "포기", "제외")      # 더 준비할 것이 없는 지원 상태 (jobkit.STATES)
PART_NAMES = [("work", "업무"), ("required", "필수"), ("preferred", "우대"), ("direction", "방향")]
# 직접 확인 결과 (data/search/manual-checks.yaml result). 앞의 넷은 다시 손봐야 하는 상태라 먼저 보인다.
RESULTS = ["못 봄", "주소 깨짐", "일부만 확인", "확인 기록 없음", "새 공고", "대기함에 있음", "맞는 공고 없음"]
TODO = set(RESULTS[:4])
HOW = {"firecrawl-markdown": "Firecrawl 본문", "firecrawl-links": "Firecrawl 링크", "html": "HTML", "workday-api": "Workday API",
       "search": "주소 다시 찾기", "browser": "브라우저"}
BOARD_NAMES = {"jobkorea": "잡코리아", "remember": "리멤버"}
STALE_DAYS = 7     # 이보다 오래된 확인은 다시 볼 곳으로 센다


# ── 데이터 ────────────────────────────────────────────────────────────────

def _closes(inbox: str) -> str:
    m = re.search(r"마감:\s*([^\s·\n]+)", K.read_text(inbox) or "") if inbox else None
    v = m.group(1) if m else ""
    return v if re.match(r"\d{4}-\d{2}-\d{2}$", v) else ("상시" if v in ("상시", "채용시") else "")


def collect(today: date, since: str) -> dict:
    import score as S
    cfg = S.config()
    first = {h["url"]: h["first_seen"] for h in K.read_history()}
    rows = []
    for p in K.read_pipeline():
        if p.section != "## 대기" or p.mark != " ":
            continue
        url, line = p.cells[0], p.line
        jf = re.search(r"판정: (\S+\.yaml)", line)
        j = S.load_judgment(jf.group(1)) if jf and os.path.exists(jf.group(1)) else S.Judgment()
        r = S.score(j, cfg) if j else None
        total = r["total"] if r else None
        verdict = r["verdict"] if r else "확인 필요"
        if "본문 확인 필요" in line:
            verdict, total = "확인 필요", None
        seen = first.get(url, "")
        rows.append(dict(
            url=url, company=p.company, title=re.sub(r"<[^>]+>", "", p.title),
            location=_short_loc(p.cell(3)), score=total, verdict=verdict,
            reason=(j.get("note") if j else "") or p.cell(5),
            parts={k: round(v, 1) for k, v in (r["parts"] if r else {}).items()},
            bonus=round(r.get("bonus", 0), 1) if r else 0, caps=(r["caps"] if r else []), band=(r.get("band", "") if r else ""),
            closes=_closes(j.get("source", "")) if j else "", seen=seen,
            new=bool(seen) and seen >= since,
            judgment=jf.group(1) if jf else "", same_as=(j.get("same_as") or "") if j else ""))
    pipe = K.read_text(K.P["pipeline"]) or ""
    for a in K.read_tracker():                    # 평가까지 마치고 아직 지원하지 않은 공고도 판정 구간에 함께 둔다
        if a["state"] != "평가함":
            continue
        sc = re.match(r"([\d.]+)/5", a["score"])
        total = float(sc.group(1)) if sc else None
        loc = re.search(r"근무지 ([^·;(]+)", a["memo"])
        rows.append(dict(
            url=_tracker_url(a, pipe), company=a["company"], title=a["role"], location=loc.group(1).strip() if loc else "",
            score=total, verdict=next(v for lim, v, _ in S.VERDICTS if total >= lim) if total is not None else "확인 필요",
            reason=f"평가함 ({a['date']} 평가, 이력서 PDF {a['pdf']}) — 아직 지원 전", parts={}, bonus=0, caps=[], band="",
            closes="", seen=a["date"], new=False, judgment=""))
    tracked = []
    for a in K.read_tracker():
        if a["state"] == "평가함":
            continue
        tracked.append(dict(no=a["num"], date=a["date"], company=a["company"], role=a["role"], state=a["state"],
                         memo=re.sub(r"\s+", " ", a["memo"]), url=_tracker_url(a, pipe)))
    apps = [a for a in tracked if a["state"] in APPLIED]
    sites, leads = _manual(pipe)
    rows = merge_same(rows)
    return dict(rows=rows, apps=apps, sites=sites, leads=leads, today=today.isoformat(), since=since,
                picks=picked(rows, tracked, pick.load(), K.read_pipeline(pipe), today))


def picked(rows: list, apps: list, picks: list, pipe: list, today: date) -> list:
    """관심 공고(pick.py)마다 지금 모습: 지원 기록 → 대기 줄(같은 공고의 다른 사이트 주소 포함) → 대기함의 다른 장 순으로 찾는다.
    대기에서 빠진 공고(마감 확인·제외)도 사라지지 않고 gone 으로 남는다. 마감 가까운 순, 빠진 공고는 끝."""
    out = []
    for p in picks:
        k = K.url_key(p["url"])
        row = next((r for r in rows if k in {K.url_key(u) for u in [r["url"]] + [u for _, u in r.get("also") or []]}), None)
        app = next((a for a in apps if a.get("url") and K.url_key(a["url"]) == k), None)
        line = next((x for x in pipe if x.url and K.url_key(x.url) == k), None)
        d = dict(url=p["url"], href=p["url"], company=p["company"], title=p["title"], picked=p["picked"],
                 state="대기함에 없음", verdict="", score=None, closes="", gone=True, also=[])
        if app:
            d.update(company=app["company"], title=app["role"], state=app["state"], gone=app["state"] in ENDED)
        elif row:
            d.update(company=row["company"], title=row["title"], state=row["verdict"], verdict=row["verdict"], score=row["score"],
                     closes=row["closes"], href=row["url"], gone=False, also=[("", row["url"])] + list(row.get("also") or []))
        elif line:
            sec = line.section.removeprefix("## ")
            if sec == "대기" and line.mark != " ":       # 대기 장의 [-] 는 지원함, [x] 는 제외 (jobkit.PipelineRow)
                sec = "지원 완료" if line.mark == "-" else "제외"
            for head, state, gone in (("새로 수집", "선별 전", False), ("대기", "대기", False), ("마감", "마감 확인", True),
                                      ("제외", "제외", True), ("지원 완료", "지원함", False)):
                if sec.startswith(head):
                    d.update(state=state, gone=gone)
                    break
            else:
                d.update(state=sec.split(" (")[0])
        d["soon"] = not d["gone"] and _due(d["closes"], today)[2]
        out.append(d)
    dated = lambda c: c if re.match(r"\d{4}-", c) else "9"  # noqa: E731
    out.sort(key=lambda d: (d["gone"], dated(d["closes"]), -(d["score"] or 0)))
    return out


SITE_NAMES = {"wanted.co.kr": "원티드", "jumpit.saramin.co.kr": "점핏", "saramin.co.kr": "사람인", "kr.linkedin.com": "링크드인",
              "career.rememberapp.co.kr": "리멤버", "jobkorea.co.kr": "잡코리아"}


def _site_name(url: str) -> str:
    host = urlsplit(url).netloc.lower().removeprefix("www.")
    return SITE_NAMES.get(host) or next((x for x in host.split(".") if x not in ("apply", "jobs", "job-boards", "career", "careers", "recruit")), host)


def merge_same(rows: list) -> list:
    """다른 사이트에 올라온 같은 공고를 한 줄로 합친다. 같은 공고로 보는 경우: 판정 파일의 same_as 가 서로를 가리킴,
    점수가 같고 near_dup 이 같은 공고일 수 있다고 봄, 또는 점수와 한 줄 근거가 똑같음 (판정 파일을 복사한 경우, modes/scan.md).
    남는 줄은 판정 파일이 있는 쪽, 그다음 먼저 찾은 쪽이고, 나머지 주소는 also 로 붙는다."""
    n = len(rows)
    up = list(range(n))

    def root(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i

    keys = [K.near_key(r["company"], r["title"], r["url"]) for r in rows]
    same = [K.url_key(r.get("same_as") or "") for r in rows]
    by_url = {K.url_key(r["url"]): i for i, r in enumerate(rows)}
    for i, r in enumerate(rows):
        if same[i] and same[i] in by_url:
            up[root(i)] = root(by_url[same[i]])
        for j in range(i + 1, n):
            if r["score"] is None or r["score"] != rows[j]["score"]:
                continue
            if K.near_dup(keys[i], keys[j]) or (len(r["reason"]) >= 20 and r["reason"] == rows[j]["reason"]):
                up[root(j)] = root(i)
    groups: dict = {}
    for i in range(n):
        groups.setdefault(root(i), []).append(rows[i])
    out = []
    for g in groups.values():
        g.sort(key=lambda r: (not r["judgment"], r["seen"] or "9"))
        head = dict(g[0], also=[(_site_name(r["url"]), r["url"]) for r in g[1:]])
        head["new"] = all(r["new"] for r in g)
        out.append(head)
    return out


def _also_links(r: dict) -> str:
    if not r.get("also"):
        return ""
    links = " · ".join(f'<a href="{_e(u)}" target="_blank" rel="noopener">{_e(name)}</a>' for name, u in r["also"])
    return f'<span class="also">같은 공고: {links}</span>'


def _tracker_url(a, pipe: str) -> str:
    """지원 기록의 공고 주소: 대기함 줄 → 평가 파일 → 메모 (주소를 직접 받아 평가한 공고는 대기함에 없다)."""
    import alive
    m = re.search(rf"#{a['num']:03d} \| (\S+)", pipe)
    memo = K.URL_RE.search(a["memo"])
    return m.group(1) if m else alive.eval_url(a["eval"]) or (memo.group(0) if memo else "")


def _manual(pipe: str):
    """스크립트가 못 도는 채널과 그 확인 결과, 그리고 판정하지 못한 공고 (references/judgment.md §2)."""
    import providers
    src, checks = K.load_yaml(K.P["sources"]), K.load_yaml(K.P["checks"])
    chans = [(n, c) for n, c in (src.get("boards") or {}).items() if c.get("enabled") and providers.board(n, c) is None]
    chans += [(c["name"], c) for c in src.get("companies") or [] if providers.for_company(c) is None]
    names = {x for x, _ in chans}
    # 자동 수집되는 보드·회사 (별칭 포함). 자동 수집으로 바뀌기 전의 직접 확인 기록은 다시 볼 곳이 아니다
    auto = {K.norm_company(n) for n, c in (src.get("boards") or {}).items() if c.get("enabled") and providers.board(n, c)}
    auto |= {K.norm_company(c["name"]) for c in src.get("companies") or [] if providers.for_company(c) is not None}
    chans += [(n, {}) for n in checks if n not in names and K.norm_company(n) not in auto]   # sources.yaml 밖에서 따로 확인한 채널
    sites, leads = [], []
    for n, c in chans:
        k, b = checks.get(n) or {}, c.get("browse") or {}
        sites.append(dict(name=BOARD_NAMES.get(n, n), url=b.get("url") or c.get("careers_url") or "", how=b.get("how") or "",
                          result=k.get("result") or "확인 기록 없음", checked=str(k.get("checked") or ""),
                          memo=k.get("memo") or b.get("note") or ""))
    # 잡코리아는 손으로 확인하다 자동 수집으로 바뀐 곳이라, 그때 적어 둔 판정 못 한 공고는 계속 보인다
    for n in dict.fromkeys([x for x, _ in chans] + ["jobkorea"]):
        k = checks.get(n) or {}
        for l in k.get("leads") or []:
            l = l if isinstance(l, dict) else dict(title=l)
            leads.append(dict(company=BOARD_NAMES.get(n, n), title=l.get("title") or "", url=l.get("url") or "",
                              where=f"직접 확인 {k.get('checked') or ''}".strip(), why=l.get("why") or "공고 주소나 본문을 못 얻음"))
    for p in K.read_pipeline(pipe):
        if p.section == "## 새로 수집 (선별 전)" and p.mark == " " and len(p.cells) > 5:
            leads.append(dict(company=p.company, title=p.title, url=p.cells[0], where=p.cells[5].split(" · 마감")[0],
                              why="선별 전 — 본문을 아직 판정하지 않음"))
    return sites, leads


def _short_loc(s: str) -> str:
    """주소를 '서울 성동구'처럼 시·구까지만."""
    s = re.sub(r"\[[^\]]*\]|\([^)]*\)|대한민국\s*|,?\s*South Korea|,?\s*Korea", "", s or "").strip(" ,")
    s = re.sub(r"(서울|부산|대구|인천|광주|대전|울산)(특별시|광역시)", r"\1", s)
    s = re.sub(r"(경기|강원|충청북|충청남|전라북|전라남|경상북|경상남|제주)(특별자치)?도", r"\1", s)
    s = {"Seoul": "서울", "SEOUL": "서울", "Bundang": "성남 분당", "Seongnam": "성남"}.get(s.split(",")[0].strip(), s)
    m = re.match(r"(\S+)\s+(\S+?(?:구|시|군))(?=\s|$)", s)
    return (m.group(1) + " " + m.group(2)) if m else (s.split(",")[0][:14].strip() or "—")


def demo(today: date) -> dict:
    """가상 회사 견본. 실제 공고·지원 기록이 아니다."""
    d = lambda n: (today + timedelta(days=n)).isoformat()  # noqa: E731
    base = [
        ("가나다페이", "Server Engineer (정산 플랫폼)", "서울 강남", 4.7, "지원 권장", "정산 정합성·멱등 처리가 주 업무, Go 허용 — 결제 도메인은 처음", d(5), True,
         dict(work=4.2, required=5.0, preferred=3.2, direction=5.0), 0.4, []),
        ("라마바클라우드", "Platform Backend Engineer", "성남 분당", 4.4, "지원 권장", "⚠ 다른 직무 불합격 이력 — 재지원 가능 여부 확인 필요 · K8s Operator·컨트롤 플레인 개발", "상시", False,
         dict(work=3.8, required=4.6, preferred=2.8, direction=5.0), 0.3, []),
        ("사아자모빌리티", "Backend Engineer - Realtime", "서울 성동", 4.1, "지원 권장", "실시간 위치 이벤트 파이프라인 — 트래픽 규모 수치는 없음", d(20), True,
         dict(work=3.5, required=4.3, preferred=2.5, direction=5.0), 0.2, []),
        ("차카타커머스", "Backend Engineer (주문)", "서울 송파", 3.8, "지원 고려", "주문 상태 전이·동시성은 맞음, 제품 기능 비중이 큼", d(2), False,
         dict(work=3.6, required=4.2, preferred=2.0, direction=3.0), 0.2, []),
        ("파하헬스", "서버 개발자 (B2B SaaS)", "서울 영등포", 3.6, "지원 고려", "요건은 충족, 병원 연동 납품 성격이 있음", "상시", False,
         dict(work=3.5, required=4.0, preferred=2.4, direction=3.0), -0.1, []),
        ("에이치엠에듀", "백엔드 개발자", "서울 구로", 3.4, "보류", "관리자 기능 위주 — 규모·정합성 과제가 드러나지 않음", d(9), True,
         dict(work=3.5, required=5.0, preferred=2.0, direction=1.5), 0.2, ["주 업무 방향 'product_admin' → 상한 3.4"]),
        ("오피스랩", "DevOps Engineer", "과천", 3.1, "보류", "CI/CD·K8s 는 맞지만 운영 비중이 큼", "상시", False,
         dict(work=2.8, required=3.2, preferred=2.0, direction=2.0), 0.0, []),
        ("테스트소프트", "플랫폼 Backend 개발자", "서울 마포", None, "확인 필요", "본문을 받지 못함", "", False, {}, 0, []),
    ]
    rows = [dict(url=f"https://example.com/jobs/{i}", company=b[0], title=b[1], location=b[2], score=b[3], verdict=b[4], reason=b[5],
                 closes=b[6], new=b[7], seen=today.isoformat() if b[7] else d(-14), parts=b[8], bonus=b[9], caps=b[10],
                 judgment=f"data/search/judgments/example_{i}.yaml") for i, b in enumerate(base)]
    apps = [dict(no=1, date=d(-10), company="가나다증권", role="Server Developer", state="지원함", memo="서류 결과 대기",
                 url="https://example.com/jobs/applied"),
            dict(no=2, date=d(-30), company="마바사랩", role="Backend Engineer", state="불합격", memo="1차 면접 탈락")]
    sites = [dict(name="하나게임즈", url="https://example.com/careers", how="firecrawl-links", result="일부만 확인", checked=d(0),
                  memo="게임 서버 공고 2건이 보이나 공고 주소를 못 얻음"),
             dict(name="두리캐피탈", url="https://example.com/recruit", how="search", result="주소 깨짐", checked=d(0),
                  memo="채용 사이트 개편 뒤 이전 안내만 보임"),
             dict(name="잡보드", url="", how="", result="확인 기록 없음", checked="", memo=""),
             dict(name="세모뱅크", url="https://example.com/jobs", how="firecrawl-markdown", result="대기함에 있음", checked=d(0),
                  memo="서버 개발자 1건 — 이미 대기함"),
             dict(name="네모소프트", url="https://example.com/jobs", how="html", result="맞는 공고 없음", checked=d(-9), memo="")]
    picks = [pick.Pick(url=str(rows[i]["url"]), company=str(rows[i]["company"]), title=str(rows[i]["title"]), picked=d(-n))
             for i, n in ((0, 2), (3, 6))]
    picks.append(pick.Pick(url="https://example.com/jobs/closed", company="모모핀테크", title="Backend Engineer (송금)", picked=d(-12)))
    gone = K.PipelineRow(f"## 마감 확인 ({d(-1)})", "-", picks[2]["url"], [picks[2]["url"], "모모핀테크", "Backend Engineer (송금)"], "")
    leads = [dict(company="하나게임즈", title="게임 서버 프로그래머", url="", where=f"직접 확인 {d(0)}", why="공고 주소나 본문을 못 얻음"),
             dict(company="별빛커머스", title="백엔드 개발자", url="https://example.com/jobs/9", where=f"saramin · {d(0)}",
                  why="선별 전 — 본문을 아직 판정하지 않음")]
    return dict(rows=rows, apps=apps, sites=sites, leads=leads, today=today.isoformat(), since=today.isoformat(), demo=True,
                picks=picked(rows, apps, picks, [gone], today))


def attach(data: dict, preps) -> None:
    """준비 자료(modes/prep.md)가 있는 공고 줄과 지원 기록에 그 쪽 링크를 단다. 주소는 url_key 로 맞춘다."""
    import prep_page
    by = {K.url_key(d["posting"]["url"]): d for d in preps}
    for r in data["rows"] + data["apps"] + data.get("picks", []):
        d = next((by[k] for u in [r.get("url") or ""] + [u for _, u in r.get("also") or []] if (k := K.url_key(u)) in by), None)
        r["prep"] = dict(href=f'prep/{prep_page.slug(d["posting"]["url"])}.html', left=prep_page.remaining(d),
                         total=len(d.get("prepare") or [])) if d else None
    data["preps"] = list(preps)


def _prep_link(r: dict) -> str:
    p = r.get("prep")
    if not p:
        return ""
    left = f' <small>남은 {p["left"]}</small>' if p["left"] else (" <small>모두 끝냄</small>" if p["total"] else "")
    return f'<a class="prep-link" href="{_e(p["href"])}">준비 자료{left}</a>'


# ── 그리기 ────────────────────────────────────────────────────────────────

CSS = r"""
/* 배치: 한 통의 증명서 — 위에 표제·발급 번호·결재란, 아래로 판정 구간별 괘선 대장. 구간이 내려갈수록 먹이 옅어진다. */
:root {
  --paper: #ffffff;        /* 서식지 */
  --ink: #17191c;          /* 먹 */
  --ink-2: #4a5059;        /* 보조 글 */
  --ink-3: #6b717a;        /* 옅은 글 (보류 구간) */
  --rule: #1b1d21;         /* 괘선 */
  --rule-2: #c9ced6;       /* 안쪽 가는 괘선 */
  --cell: #e8ecf1;         /* 머리 칸 음영 */
  --cell-2: #f4f6f9;       /* 첨부 칸 */
  --seal: #b3122e;         /* 인주 — 지원 권장에만 */
  --blue: #1f3a8a;         /* 청 결재 — 지원 고려·링크 */
  --blue-soft: #e6ebf6;
  --focus: #1f3a8a;
  --f-title: "Nanum Myeongjo", "AppleMyungjo", "Batang", "바탕", serif;
  --f-body: "Apple SD Gothic Neo", "Pretendard", "Malgun Gothic", "맑은 고딕", "Noto Sans KR", system-ui, sans-serif;
  --f-num: var(--f-body);  /* 공문 숫자: 본문 고딕 + tabular-nums */
  --f-code: ui-monospace, "SF Mono", "Menlo", monospace;
  --s-1: .25rem; --s-2: .5rem; --s-3: .75rem; --s-4: 1rem; --s-5: 1.5rem; --s-6: 2.5rem;
  color-scheme: light;
}
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --paper: #15171a; --ink: #e9eaec; --ink-2: #b4b9c1; --ink-3: #8d939c; --rule: #9aa1ab; --rule-2: #3a3f47;
  --cell: #22262c; --cell-2: #1b1e22; --seal: #ef5a72; --blue: #8fa9ff; --blue-soft: #1e2640; --focus: #8fa9ff;
  color-scheme: dark; } }
:root[data-theme="dark"] {
  --paper: #15171a; --ink: #e9eaec; --ink-2: #b4b9c1; --ink-3: #8d939c; --rule: #9aa1ab; --rule-2: #3a3f47;
  --cell: #22262c; --cell-2: #1b1e22; --seal: #ef5a72; --blue: #8fa9ff; --blue-soft: #1e2640; --focus: #8fa9ff;
  color-scheme: dark; }

html { -webkit-text-size-adjust: 100%; }
[hidden] { display: none !important; }
body { margin: 0; background: var(--paper); color: var(--ink); font: 15px/1.55 var(--f-body); font-variant-numeric: tabular-nums; }
code { font: .85em var(--f-code); }
::selection { background: var(--blue-soft); color: var(--ink); }
input { caret-color: var(--blue); }
a { color: var(--blue); text-decoration-thickness: 1px; text-underline-offset: 3px; }
a:hover { text-decoration-thickness: 2px; }
:focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; }
* { scrollbar-color: var(--rule-2) transparent; }

.sheet { max-width: 1440px; margin: 0 auto; padding-inline: clamp(16px, 3vw, 40px); padding-block: var(--s-6); }

/* 표제부 */
.head { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: var(--s-5); align-items: end;
  border-bottom: 3px double var(--rule); padding-bottom: var(--s-4); }
.head h1 { font: 800 clamp(2rem, 3.4vw, 2.75rem)/1.1 var(--f-title); letter-spacing: .02em; margin: 0; text-wrap: balance; }
.head .sub { margin: var(--s-2) 0 0; color: var(--ink-2); }
.issue { display: grid; grid-template-columns: auto auto; gap: 0 var(--s-4); font-size: .85rem; color: var(--ink-2); text-align: right; }
.issue dt { letter-spacing: .08em; }
.issue dd { margin: 0; font: 500 .9rem var(--f-num); font-variant-numeric: tabular-nums; color: var(--ink); }

/* 결재란: 왼쪽 세로 표제 칸 + 칸마다 머리 칸과 건수 */
.ledger { display: grid; grid-template-columns: 2.4rem minmax(0, 1fr); margin-top: var(--s-5); border: 1px solid var(--rule); }
.lg-title { display: grid; place-items: center; background: var(--cell); border-right: 1px solid var(--rule);
  font: 800 .95rem/1.25 var(--f-title); letter-spacing: .2em; writing-mode: vertical-rl; }
.lg-cells { display: grid; grid-template-columns: repeat(auto-fit, minmax(128px, 1fr)); }
.lg-cells a, .lg-cells button { display: grid; grid-template-rows: auto 1fr; text-decoration: none; color: inherit;
  border: 0; border-right: 1px solid var(--rule-2); background: none; font: inherit; text-align: center; cursor: pointer; padding: 0; }
.lg-cells > :last-child { border-right: 0; }
.lg-cells .k { background: var(--cell); border-bottom: 1px solid var(--rule); padding: var(--s-1) var(--s-2); font-size: .8rem;
  letter-spacing: .06em; color: var(--ink-2); }
.lg-cells .k small { display: block; font-size: .75rem; letter-spacing: 0; color: var(--ink-3); }
.lg-cells .v { padding: var(--s-3) var(--s-2); font: 700 1.3rem/1.2 var(--f-body); }
.lg-cells .v small { font: 400 .8rem var(--f-body); color: var(--ink-2); margin-left: .15em; }
.lg-cells .is-seal .v { color: var(--seal); }
.lg-cells .is-blue .v { color: var(--blue); }
.lg-cells a:hover .k, .lg-cells button:hover .k { background: var(--blue-soft); }
.lg-cells button[aria-pressed="true"] .k { background: var(--ink); color: var(--paper); }
.lg-cells button[aria-pressed="true"] .k small { color: var(--paper); }
/* 넓은 화면에서는 한 줄: 칸이 늘어도 둘째 줄에 빈 결재 칸이 생기지 않게 */
@media (min-width: 721px) {
  .lg-cells { grid-template-columns: none; grid-template-rows: auto 1fr; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); }
  .lg-cells a, .lg-cells button { grid-row: span 2; grid-template-rows: subgrid; }   /* 칸마다 머리 높이를 맞춘다 */
  .lg-cells .k small { text-wrap: balance; word-break: keep-all; }
}

/* 조회란 */
.query { display: flex; flex-wrap: wrap; gap: var(--s-3) var(--s-5); align-items: center; margin-top: var(--s-5); }
.query label { font-size: .85rem; letter-spacing: .08em; color: var(--ink-2); }
.query input { font: inherit; color: var(--ink); background: transparent; border: 0; border-bottom: 1px solid var(--rule);
  padding: var(--s-1) 0; width: min(28rem, 100%); }
.query input::placeholder { color: var(--ink-3); }
.query .count { font: .85rem var(--f-num); color: var(--ink-2); font-variant-numeric: tabular-nums; }

/* 대장 */
.band { margin-top: var(--s-6); }
.band h2 { display: flex; flex-wrap: wrap; gap: var(--s-2) var(--s-4); align-items: baseline; margin: 0 0 var(--s-2);
  font: 800 1.25rem/1.3 var(--f-title); letter-spacing: .04em; }
.band h2 .range { font: 400 .85rem var(--f-body); color: var(--ink-2); letter-spacing: 0; }
.band h2 .n { font: 500 .9rem var(--f-num); color: var(--ink-2); }
/* 괘선 틀은 감싸개가 아니라 표에 둔다: 칸 여백이 곧 틀 안쪽 여백이 되게.
   separate 라야 마지막 줄의 가는 괘선이 틀(먹색)을 덮지 않는다 (collapse 에서는 칸 테두리가 표 테두리를 이긴다) */
.wrap > table { border: 1px solid var(--rule); border-collapse: separate; border-spacing: 0; }
table { border-collapse: collapse; width: 100%; }
th, td { border-bottom: 1px solid var(--rule-2); border-right: 1px solid var(--rule-2); padding: var(--s-2) var(--s-3);
  text-align: left; vertical-align: top; }
th:last-child, td:last-child { border-right: 0; }
thead th { position: sticky; top: env(safe-area-inset-top, 0px); z-index: 1; background: var(--cell); border-bottom: 1px solid var(--rule);
  font-weight: 600; font-size: .8rem; letter-spacing: .12em; color: var(--ink-2); white-space: nowrap; }
.c-no { width: 3.6rem; text-align: center; font-family: var(--f-num); color: var(--ink-3); }
.c-co { width: 11rem; }
.c-loc { width: 7rem; color: var(--ink-2); }
.c-score { width: 6.2rem; text-align: right; }
.c-seal { width: 4.6rem; text-align: center; }
.c-due { width: 7.4rem; font-size: .88rem; white-space: nowrap; }
.co { font-weight: 600; }
.title { display: block; }
.title a { color: var(--ink); text-decoration-color: var(--rule-2); }
.title a:hover { color: var(--blue); text-decoration-color: currentColor; }
.new { display: inline-block; margin-top: 2px; padding: 0 .3em; border: 1px solid var(--ink); color: var(--ink);
  font: 600 .75rem/1.45 var(--f-body); letter-spacing: .08em; }
.score { font: 600 1.05rem var(--f-num); }
.score small { color: var(--ink-3); font-weight: 400; font-size: .75rem; }
.open { margin-top: 2px; font: .72rem var(--f-body); color: var(--blue); background: none; border: 0; padding: 0; cursor: pointer;
  text-decoration: underline; text-underline-offset: 3px; text-decoration-color: var(--rule-2); }
.open:hover { text-decoration-color: currentColor; }
.due-soon { display: inline-block; padding: 0 .3em; border: 1px solid var(--ink); color: var(--ink); font-weight: 700; }
.caution { display: inline-block; margin-right: .35em; padding: 0 .3em; border: 1px solid var(--ink); color: var(--ink);
  font-size: .78rem; font-weight: 600; letter-spacing: .06em; }
.due-past { color: var(--ink-3); text-decoration: line-through; }
.reason { color: var(--ink-2); max-width: 60ch; }
.prep-link { display: inline-block; margin-top: var(--s-1); padding: 1px .45em; border: 1px solid var(--blue); color: var(--blue);
  font-size: .78rem; letter-spacing: .04em; text-decoration: none; }
.prep-link:hover { background: var(--blue-soft); }
.prep-link small { color: var(--ink-2); }
.a-role .prep-link { display: block; width: fit-content; }
.also { display: block; margin-top: var(--s-1); color: var(--ink-2); font-size: .78rem; }
.also a { color: var(--ink-2); }

/* 도장 */
.seal { display: inline-grid; place-items: center; width: 2.9rem; height: 2.9rem; border: 2px solid var(--seal); border-radius: 50%;
  color: var(--seal); font: 800 .9rem/1 var(--f-title); letter-spacing: .02em; transform: rotate(var(--r, -9deg));
  box-shadow: inset 0 0 0 2px var(--paper), inset 0 0 0 3px var(--seal); opacity: .9; }
.stamp-blue { display: inline-grid; place-items: center; width: 2.6rem; height: 2.6rem; border: 1.5px solid var(--blue);
  color: var(--blue); font: 700 .78rem/1.05 var(--f-title); letter-spacing: .05em; }
.stamp-grey { color: var(--ink-3); font-size: .82rem; letter-spacing: .08em; }
.stamp-check { display: inline-block; padding: 0 .35em; border: 1px dashed var(--ink-3); color: var(--ink-2); font-size: .78rem; }

/* 구간이 내려갈수록 먹이 옅어진다 */
.band[data-band="보류"] .co, .band[data-band="보류"] .title a, .band[data-band="보류"] .score { color: var(--ink-2); font-weight: 500; }
.band[data-band="확인"] .co, .band[data-band="확인"] .title a { color: var(--ink-3); font-weight: 500; }

/* 첨부: 붙임 1. 항목별 점수 — 점선 지시선으로 이은 서식 행 */
tr.att td { background: var(--cell-2); padding: var(--s-3) var(--s-4); }
.att-doc { display: grid; grid-template-columns: minmax(0, 22rem) minmax(0, 1fr); gap: var(--s-2) var(--s-6);
  margin-left: calc(3.6rem + var(--s-3)); padding-left: var(--s-4); border-left: 1px solid var(--rule); }
.att-no { grid-column: 1 / -1; margin: 0; font: 700 .85rem var(--f-title); letter-spacing: .06em; }
.leaders { list-style: none; margin: 0; padding: 0; display: grid; gap: 2px; }
.leaders li { display: flex; align-items: baseline; gap: var(--s-2); }
.leaders span { color: var(--ink-2); font-size: .85rem; }
.leaders i { flex: 1; border-bottom: 1px dotted var(--ink-3); transform: translateY(-.3em); }
.leaders b { font-weight: 700; }
.att-meta { margin: 0; align-self: end; font-size: .82rem; color: var(--ink-2); }

/* 지원 기록 */
.apps td.st { white-space: nowrap; font-weight: 600; }
.apps .st-fail { color: var(--ink-3); text-decoration: line-through; font-weight: 500; }
.apps .st-live { color: var(--blue); }

/* 직접 확인한 곳 · 판정 못 한 공고 */
.c-res { width: 7.4rem; white-space: nowrap; }
.c-how { width: 8.4rem; color: var(--ink-2); font-size: .88rem; }
.c-src { width: 11rem; color: var(--ink-2); font-size: .88rem; }
.manual .co a { color: var(--ink); text-decoration-color: var(--rule-2); }
.manual .co a:hover { color: var(--blue); text-decoration-color: currentColor; }
.todo { display: inline-block; padding: 0 .3em; border: 1px solid var(--ink); color: var(--ink); font-weight: 700; }

/* 관심 공고: 회사 이름을 누르면 그 줄이 청색 음영으로 바뀐다. 바뀐 고름은 아래 명령 띠가 jobhunt pick 명령으로 보여 준다 (정적 파일이라 직접 저장하지 못함) */
.pick { padding: 0; border: 0; background: none; color: var(--ink); font-family: inherit; font-size: inherit; line-height: inherit;
  text-align: left; cursor: pointer; text-decoration: underline dotted var(--rule-2); text-underline-offset: 4px; }
.pick:hover { text-decoration-color: currentColor; }
tr.on > td { background: var(--blue-soft); }
.picks .st-live { color: var(--blue); font-weight: 600; }
.picks .picked { display: block; margin-top: var(--s-1); color: var(--ink-2); font-size: .78rem; }
.picks .gone .co, .picks .gone .title a { color: var(--ink-3); font-weight: 500; }
.picks .gone .state { color: var(--ink-3); text-decoration: line-through; }
.prep-none { display: inline-block; margin-top: var(--s-1); padding: 1px .45em; border: 1px dashed var(--ink-3); color: var(--ink-2);
  font-size: .78rem; }
.pick-bar { position: sticky; bottom: 0; z-index: 2; display: grid; gap: var(--s-2); margin-top: var(--s-5); padding: var(--s-3) var(--s-4);
  background: var(--paper); border: 1px solid var(--rule); border-top: 3px double var(--rule); }
.pick-bar p { margin: 0; font-size: .88rem; color: var(--ink-2); }
.pick-bar b { color: var(--ink); }
.pick-bar pre { margin: 0; padding: var(--s-2) var(--s-3); background: var(--cell-2); border: 1px solid var(--rule-2);
  font: .82rem/1.5 var(--f-code); white-space: pre-wrap; word-break: break-all; user-select: all; }
.pick-bar .acts { display: flex; flex-wrap: wrap; gap: var(--s-3); align-items: center; font-size: .85rem; color: var(--ink-2); }
.pick-bar button { font: 600 .85rem var(--f-body); padding: var(--s-1) var(--s-3); border: 1px solid var(--ink); background: var(--paper);
  color: var(--ink); cursor: pointer; }
.pick-bar button:hover { background: var(--cell); }
.pick-bar button.copy { background: var(--ink); color: var(--paper); }

.empty { margin-top: var(--s-5); padding: var(--s-5); border: 1px dashed var(--rule-2); color: var(--ink-2); text-align: center; }
.foot { margin-top: var(--s-6); padding-top: var(--s-4); border-top: 3px double var(--rule); display: flex; flex-wrap: wrap;
  gap: var(--s-3) var(--s-6); font-size: .8rem; color: var(--ink-2); }
.foot .legend { display: flex; flex-wrap: wrap; gap: var(--s-4); align-items: center; }
.foot .legend .seal { transform: scale(.72) rotate(-9deg); }
.foot .legend .stamp-blue { transform: scale(.72); }
.demo-note { margin-top: var(--s-3); padding: var(--s-2) var(--s-3); border: 1px dashed var(--ink); color: var(--ink); font-size: .85rem; }
.closing { margin: var(--s-6) 0 0; text-align: right; font: 700 1rem/1.6 var(--f-title); letter-spacing: .04em; }

/* 도장 찍히는 순간: 이미 보이는 상태에서 살짝 눌리며 자리를 잡는다 */
@media (prefers-reduced-motion: no-preference) {
  .seal { animation: press .5s cubic-bezier(.16, 1, .3, 1) both; animation-delay: calc(var(--i, 0) * 45ms); }
  @keyframes press { from { transform: rotate(var(--r, -9deg)) scale(1.28); opacity: .55; } to { transform: rotate(var(--r, -9deg)) scale(1); opacity: .9; } }
}
@media (max-width: 720px) {
  .head { grid-template-columns: 1fr; }
  .issue { text-align: left; }
  .band[data-band] thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
  .band[data-band] table, .band[data-band] tbody { display: block; }
  .band[data-band] tr[data-row] { display: grid; grid-template-columns: 2rem minmax(0, 1fr) auto auto;
    grid-template-areas: "no co score seal" "no title title seal" "no due loc loc" "no reason reason reason";
    gap: var(--s-1) var(--s-3); padding: var(--s-3); border-bottom: 1px solid var(--rule-2); }
  .band[data-band] tr[data-row] > td { border: 0; padding: 0; width: auto; }
  .band[data-band] .c-no { grid-area: no; } .band[data-band] .c-co { grid-area: co; } .band[data-band] .c-title { grid-area: title; }
  .band[data-band] .c-loc { grid-area: loc; font-size: .85rem; } .band[data-band] .c-score { grid-area: score; }
  .band[data-band] .c-seal { grid-area: seal; } .band[data-band] .c-due { grid-area: due; }
  .band[data-band] .reason { grid-area: reason; font-size: .88rem; }
  .band[data-band] tr.att { display: block; } .band[data-band] tr.att > td { display: block; }
  .att-doc { grid-template-columns: 1fr; margin-left: 0; }
  .apps thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
  .apps table, .apps tbody { display: block; }
  .apps tr { display: grid; grid-template-columns: 2rem minmax(0, 1fr) auto;
    grid-template-areas: "no co st" "no role date" "no memo memo"; gap: var(--s-1) var(--s-3); padding: var(--s-3);
    border-bottom: 1px solid var(--rule-2); }
  .apps tr > td { border: 0; padding: 0; width: auto; }
  .apps .a-no { grid-area: no; } .apps .a-co { grid-area: co; } .apps .st { grid-area: st; }
  .apps .a-role { grid-area: role; } .apps .a-date { grid-area: date; font-size: .85rem; } .apps .a-memo { grid-area: memo; font-size: .88rem; }
  .picks thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
  .picks table, .picks tbody { display: block; }
  .picks tr { display: grid; grid-template-columns: 2rem minmax(0, 1fr) auto auto;
    grid-template-areas: "no co score seal" "no title title seal" "no due due due"; gap: var(--s-1) var(--s-3);
    padding: var(--s-3); border-bottom: 1px solid var(--rule-2); }
  .picks tr > td { border: 0; padding: 0; width: auto; }
  .picks .p-no { grid-area: no; } .picks .p-co { grid-area: co; } .picks .p-title { grid-area: title; } .picks .p-score { grid-area: score; }
  .picks .p-seal { grid-area: seal; } .picks .p-due { grid-area: due; }
  .manual thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
  .manual table, .manual tbody { display: block; }
  .manual tr { display: grid; grid-template-columns: 2rem minmax(0, 1fr) auto;
    grid-template-areas: "no co res" "no how date" "no memo memo"; gap: var(--s-1) var(--s-3); padding: var(--s-3);
    border-bottom: 1px solid var(--rule-2); }
  .manual.leads tr { grid-template-areas: "no co src" "no title title" "no memo memo"; }
  .manual tr > td { border: 0; padding: 0; width: auto; }
  .manual .m-no { grid-area: no; } .manual .m-co { grid-area: co; } .manual .m-res { grid-area: res; }
  .manual .m-how { grid-area: how; } .manual .m-date { grid-area: date; font-size: .85rem; } .manual .m-memo { grid-area: memo; font-size: .88rem; }
  .manual .m-title { grid-area: title; } .manual .m-src { grid-area: src; }
}
"""

JS = r"""
(function () {
  var q = document.getElementById('q'), soon = document.getElementById('soon'), count = document.getElementById('count'),
      empty = document.getElementById('empty'), rows = Array.prototype.slice.call(document.querySelectorAll('tr[data-row]'));
  function apply() {
    var t = (q.value || '').trim().toLowerCase(), onlySoon = soon.getAttribute('aria-pressed') === 'true', shown = 0;
    rows.forEach(function (r) {
      var ok = (!t || r.getAttribute('data-text').indexOf(t) >= 0) && (!onlySoon || r.getAttribute('data-soon') === '1');
      r.hidden = !ok;
      var att = document.getElementById(r.getAttribute('data-att'));
      if (att && !ok) att.hidden = true;
      if (ok) shown++;
    });
    document.querySelectorAll('section.band[data-band]').forEach(function (s) {
      var n = s.querySelectorAll('tr[data-row]:not([hidden])').length;
      s.hidden = n === 0;
      var el = s.querySelector('.n'); if (el) el.textContent = n + '건';
    });
    count.textContent = (t || onlySoon) ? ('조건에 맞는 공고 ' + shown + '건') : ('전체 ' + rows.length + '건');
    empty.hidden = shown !== 0;
  }
  q.addEventListener('input', apply);
  soon.addEventListener('click', function () {
    soon.setAttribute('aria-pressed', soon.getAttribute('aria-pressed') === 'true' ? 'false' : 'true'); apply();
  });
  document.addEventListener('click', function (e) {
    var b = e.target.closest('button.open'); if (!b) return;
    var att = document.getElementById(b.getAttribute('aria-controls')), open = b.getAttribute('aria-expanded') === 'true';
    att.hidden = open; b.setAttribute('aria-expanded', open ? 'false' : 'true'); b.textContent = open ? '항목별 점수' : '접기';
  });
  apply();
})();
(function () {
  var boxes = Array.prototype.slice.call(document.querySelectorAll('button.pick')), bar = document.getElementById('pickbar');
  if (!boxes.length || !bar) return;
  var KEY = 'jobhunt-picks', cmd = document.getElementById('pickcmd'), msg = document.getElementById('pickmsg'),
      n = document.getElementById('pickn'), init = {}, url = {};
  // 고른 상태는 data-key(jobkit.url_key)로 잇고, 명령에는 수집한 주소를 쓴다: LinkedIn 은 같은 공고의 주소 조각을 바꾼다
  function key(b) { return b.getAttribute('data-key'); }
  boxes.forEach(function (b) { init[key(b)] = b.getAttribute('data-init') === '1'; url[key(b)] = b.getAttribute('data-url'); });
  // Artifact 같은 샌드박스·file:// 에서는 저장소와 클립보드가 막혀 있을 수 있다
  function read() { try { return JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { return {}; } }
  function write(o) { try { localStorage.setItem(KEY, JSON.stringify(o)); } catch (e) { /* 저장 못 해도 이번 화면에서는 동작 */ } }
  function on(b) { return b.getAttribute('aria-pressed') === 'true'; }
  function set(k, v) {
    boxes.forEach(function (b) {
      if (key(b) !== k) return;
      b.setAttribute('aria-pressed', v ? 'true' : 'false'); b.closest('tr').classList.toggle('on', v);
    });
  }
  // 주소의 ? 와 & 를 셸이 해석하지 않게 작은따옴표로 감싼다
  function q(u) { return "'" + u.replace(/'/g, "'\\''") + "'"; }
  function render() {
    var now = {}, add = [], rm = [], keep = {};
    boxes.forEach(function (b) { now[key(b)] = on(b); });
    Object.keys(now).forEach(function (k) { if (now[k] !== init[k]) { keep[k] = now[k]; (now[k] ? add : rm).push(url[k]); } });
    write(keep);
    var lines = [];
    if (add.length) lines.push('jobhunt pick ' + add.map(q).join(' '));
    if (rm.length) lines.push('jobhunt pick --remove ' + rm.map(q).join(' '));
    cmd.textContent = lines.join('\n');
    n.textContent = [add.length ? '넣을 공고 ' + add.length + '건' : '', rm.length ? '뺄 공고 ' + rm.length + '건' : ''].filter(Boolean).join(' · ');
    bar.hidden = !lines.length;
    msg.textContent = '';
  }
  var saved = read();
  Object.keys(saved).forEach(function (k) { if (k in init) set(k, !!saved[k]); });
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('button.pick'); if (!b) return;
    set(key(b), !on(b)); render();
  });
  document.getElementById('pickcopy').addEventListener('click', function () {
    function done(ok) { msg.textContent = ok ? '복사했습니다. 터미널에 붙이거나 에이전트에게 보내면 다음 현황표부터 반영됩니다.'
                                             : '복사하지 못했습니다. 위 명령을 직접 선택해 복사하세요.'; }
    function fallback() {
      try { var r = document.createRange(), s = window.getSelection(); r.selectNodeContents(cmd); s.removeAllRanges(); s.addRange(r);
            done(document.execCommand('copy')); } catch (e) { done(false); }
    }
    try { navigator.clipboard.writeText(cmd.textContent).then(function () { done(true); }, fallback); } catch (e) { fallback(); }
  });
  document.getElementById('pickreset').addEventListener('click', function () {
    Object.keys(init).forEach(function (k) { set(k, init[k]); }); render();
  });
  render();
})();
"""


def _e(s) -> str:
    return html.escape(str(s or ""), quote=True)


def _due(v: str, today: date):
    if not v:
        return "—", "", False
    if v == "상시":
        return "상시", "", False
    d = date.fromisoformat(v)
    left = (d - today).days
    if left < 0:
        return f"{v[5:].replace('-', '.')}", "due-past", False
    return (f"{v[5:].replace('-', '.')} · D-{left}" if left <= 7 else v[5:].replace("-", "."),
            "due-soon" if left <= 7 else "", left <= 7)


def _reason(text: str) -> str:
    """판정 메모의 ⚠ 같은 기호는 먹 테두리 '주의' 표식으로."""
    t = _e(text)
    return re.sub(r"^\s*⚠\ufe0f?\s*", '<span class="caution">주의</span>', t)


def _stamp(verdict: str) -> str:
    if verdict == "지원 권장":
        return '<span class="seal" aria-label="지원 권장">지원<br>권장</span>'
    if verdict == "지원 고려":
        return '<span class="stamp-blue" aria-label="지원 고려">지원<br>고려</span>'
    if verdict == "보류":
        return '<span class="stamp-grey">보류</span>'
    return '<span class="stamp-check">확인 필요</span>'


def _pick_name(url: str, on: bool, company: str) -> str:
    return (f'<button type="button" class="co pick" data-url="{_e(url)}" data-key="{_e(K.url_key(url))}" data-init="{1 if on else 0}" aria-pressed="{"true" if on else "false"}" '
            f'title="눌러서 관심 공고로 고르기·빼기">{_e(company)}</button>')


def _picks_band(picks: list, today: date) -> str:
    todo = sum(1 for p in picks if not p["gone"] and not p.get("prep"))
    out = ['<section class="band picks" id="picks"><h2>관심 공고<span class="range">골라 둔 공고 · 마감 가까운 순</span>'
           f'<span class="n">{len(picks)}건 · 준비 전 {todo}</span></h2><div class="wrap"><table>'
           '<thead><tr><th class="c-no">번호</th><th class="c-co">회사</th><th>포지션</th><th class="c-score">점수</th>'
           '<th class="c-seal">판정</th><th class="c-due">마감</th></tr></thead><tbody>']
    for n, p in enumerate(picks, 1):
        due, due_cls, _ = ("—", "", False) if p["gone"] else _due(p["closes"], today)
        if p["verdict"]:
            stamp = _stamp(p["verdict"])
        else:
            stamp = f'<span class="state{"" if p["gone"] else " st-live"}">{_e(p["state"])}</span>'
        score = f'{p["score"]:.1f}<small>/5</small>' if p["score"] is not None else "—"
        prep = _prep_link(p) or ("" if p["gone"] else '<span class="prep-none">준비 전</span>')
        day = f'<span class="picked">{_e(p["picked"][5:].replace("-", "."))} 고름</span>' if p["picked"] else ""
        out.append(f'<tr class="{"gone " if p["gone"] else ""}on"><td class="c-no p-no">{n}</td>'
                   f'<td class="c-co p-co">{_pick_name(p["url"], True, p["company"])}</td>'
                   f'<td class="c-title p-title"><span class="title"><a href="{_e(p["href"])}" target="_blank" rel="noopener">{_e(p["title"])}</a></span>{prep}</td>'
                   f'<td class="c-score p-score"><span class="score">{score}</span></td>'
                   f'<td class="c-seal p-seal" style="--i:{min(n - 1, 12)};--r:{-9 + (n * 37) % 9 - 4}deg">{stamp}</td>'
                   f'<td class="c-due p-due"><span class="{due_cls}">{_e(due)}</span>{day}</td></tr>')
    out.append("</tbody></table></div></section>")
    return "\n".join(out)


PICK_BAR = ('<div class="pick-bar" id="pickbar" role="region" aria-label="관심 공고 변경" hidden>'
            '<p><b>관심 공고 변경</b> <span id="pickn"></span> — 현황표는 파일이라 고른 것을 직접 저장하지 못합니다. '
            '아래 명령을 터미널에서 실행하거나 에이전트에게 보내세요.</p><pre id="pickcmd"></pre>'
            '<div class="acts"><button type="button" class="copy" id="pickcopy">명령 복사</button>'
            '<button type="button" id="pickreset">고른 것 되돌리기</button><span id="pickmsg" aria-live="polite"></span></div></div>')


def body(data: dict) -> str:
    today = date.fromisoformat(data["today"])
    rows, apps = data["rows"], data["apps"]
    picks = data.get("picks") or []
    picked_keys = {K.url_key(p["url"]) for p in picks}
    # 관심 공고 띠로 올라간 공고는 판정 구간에 다시 싣지 않는다 (같은 공고의 다른 사이트 주소로 고른 경우 포함)
    listed = [r for r in rows if not picked_keys & {K.url_key(u) for u in [r["url"]] + [u for _, u in r.get("also") or []]}]
    by = {k: [r for r in listed if r["verdict"] == v] for k, v, _ in BANDS}
    for k in by:
        by[k].sort(key=lambda r: -(r["score"] or 0))
    soon_n = sum(1 for r in listed if _due(r["closes"], today)[2])
    new_n = sum(1 for r in rows if r["new"])
    live = [a for a in apps if a["state"] != "불합격"]
    sites, leads = data.get("sites") or [], data.get("leads") or []
    stale = (today - timedelta(days=STALE_DAYS)).isoformat()
    for st in sites:
        st["todo"] = st["result"] in TODO or st["checked"] < stale
    sites.sort(key=lambda st: (not st["todo"], RESULTS.index(st["result"]) if st["result"] in RESULTS else len(RESULTS)))
    todo_n = sum(1 for st in sites if st["todo"])
    out = []
    out.append('<main class="sheet">')
    out.append('<header class="head"><div><h1>공고 현황</h1>'
               f'<p class="sub">대기 중인 공고 {len(rows)}건 · {_e(data["since"])} 이후 새로 찾은 공고 {new_n}건</p></div>'
               f'<dl class="issue"><dt>발급일</dt><dd>{_e(data["today"])}</dd>'
               f'<dt>발급 번호</dt><dd>제 {today:%Y}-{today:%m%d} 호</dd></dl></header>')
    if data.get("demo"):
        out.append('<p class="demo-note">견본입니다. 회사와 공고는 모두 가상이며 실제 지원 기록이 아닙니다.</p>')
    cells = []
    for k, v, rng in BANDS:
        cls = "is-seal" if k == "권장" else "is-blue" if k == "고려" else ""
        cells.append(f'<a class="{cls}" href="#band-{k}"><span class="k">{v}<small>{rng}</small></span>'
                     f'<span class="v">{len(by[k])}<small>건</small></span></a>')
    cells.append(f'<button type="button" id="soon" aria-pressed="false"><span class="k">마감 7일 이내<small>눌러서 이것만 보기</small></span>'
                 f'<span class="v">{soon_n}<small>건</small></span></button>')
    cells.append(f'<a href="#apps"><span class="k">지원 기록<small>진행 중 / 전체</small></span>'
                 f'<span class="v">{len(live)}<small>/ {len(apps)}건</small></span></a>')
    if sites or leads:
        cells.append(f'<a href="#manual"><span class="k">직접 확인<small>다시 볼 곳 / 전체</small></span>'
                     f'<span class="v">{todo_n}<small>/ {len(sites)}곳</small></span></a>')
    out.append('<nav class="ledger" aria-label="판정별 건수"><div class="lg-title" aria-hidden="true">판정</div>'
               '<div class="lg-cells">' + "".join(cells) + "</div></nav>")
    if picks:
        out.append(_picks_band(picks, today))
    out.append('<div class="query"><label for="q">조회</label>'
               '<input id="q" type="search" placeholder="회사, 포지션, 근거로 찾기" autocomplete="off">'
               '<span class="count" id="count" aria-live="polite"></span></div>')

    i = 0
    for k, v, rng in BANDS:
        if not by[k]:
            continue
        out.append(f'<section class="band" id="band-{k}" data-band="{k}"><h2>{v}<span class="range">{rng}</span>'
                   f'<span class="n">{len(by[k])}건</span></h2><div class="wrap"><table>'
                   '<thead><tr><th class="c-no">번호</th><th class="c-co">회사</th><th>포지션</th><th class="c-loc">근무지</th>'
                   '<th class="c-score">점수</th><th class="c-seal">판정</th><th class="c-due">마감</th><th>비고</th></tr></thead><tbody>')
        for n, r in enumerate(by[k], 1):
            i += 1
            due, due_cls, soon = _due(r["closes"], today)
            att_id = f"att-{i}"
            text = " ".join([r["company"], r["title"], r["reason"], r["location"]]).lower()
            score = f'{r["score"]:.1f}<small>/5</small>' if r["score"] is not None else "—"
            opener = (f'<br><button type="button" class="open" aria-expanded="false" aria-controls="{att_id}">항목별 점수</button>'
                      if r["parts"] else "")
            out.append(f'<tr data-row data-att="{att_id}" data-soon="{1 if soon else 0}" data-text="{_e(text)}">'
                       f'<td class="c-no">{n}{"<br><span class=new>신규</span>" if r["new"] else ""}</td>'
                       f'<td class="c-co">{_pick_name(r["url"], False, r["company"])}</td>'
                       f'<td class="c-title"><span class="title"><a href="{_e(r["url"])}" target="_blank" rel="noopener">{_e(r["title"])}</a></span>{_also_links(r)}{_prep_link(r)}</td>'
                       f'<td class="c-loc">{_e(r["location"])}</td>'
                       f'<td class="c-score"><span class="score">{score}</span>{opener}</td>'
                       f'<td class="c-seal" style="--i:{min(n - 1, 12)};--r:{-9 + (n * 37) % 9 - 4}deg">{_stamp(r["verdict"])}</td>'
                       f'<td class="c-due"><span class="{due_cls}">{_e(due)}</span></td>'
                       f'<td class="reason">{_reason(r["reason"])}</td></tr>')
            if r["parts"]:
                items = "".join(f'<li><span>{name}</span><i></i><b>{r["parts"].get(key, 0):.1f}</b></li>' for key, name in PART_NAMES)
                items += f'<li><span>신호·가점</span><i></i><b>{r["bonus"]:+.1f}</b></li>'
                caps = " · ".join(_e(c) for c in r["caps"])
                meta = (f'등급 {_e(r["band"])}<br>' if r.get("band") else "") + (f'상한·검토: {caps}<br>' if caps else "") + f'판정 파일 <code>{_e(r["judgment"])}</code>' + \
                       (f'<br>처음 찾은 날 {_e(r["seen"])}' if r["seen"] else "")
                out.append(f'<tr class="att" id="{att_id}" hidden><td colspan="8"><div class="att-doc">'
                           f'<p class="att-no">붙임 {n}. 항목별 점수 (1–5)</p><ul class="leaders">{items}</ul>'
                           f'<p class="att-meta">{meta}</p></div></td></tr>')
        out.append("</tbody></table></div></section>")
    out.append('<p class="empty" id="empty" hidden>조건에 맞는 공고가 없습니다. 조회어를 지우거나 "마감 7일 이내"를 다시 눌러 해제하세요.</p>')

    out.append('<section class="band apps" id="apps"><h2>지원 기록<span class="range">지원 현황표 기준</span>'
               f'<span class="n">{len(apps)}건</span></h2><div class="wrap"><table>'
               '<thead><tr><th class="c-no">번호</th><th class="c-due">기록일</th><th class="c-co">회사</th><th>포지션</th>'
               '<th class="c-loc">상태</th><th>메모</th></tr></thead><tbody>')
    for a in sorted(sorted(apps, key=lambda a: a["date"], reverse=True), key=lambda a: a["state"] == "불합격"):   # 진행 중 먼저, 최근 순
        st_cls = "st-fail" if a["state"] == "불합격" else "st-live"
        role = f'<a href="{_e(a["url"])}" target="_blank" rel="noopener">{_e(a["role"])}</a>' if a.get("url") else _e(a["role"])
        out.append(f'<tr><td class="c-no a-no">{a["no"]}</td><td class="c-due a-date">{_e(a["date"])}</td><td class="c-co co a-co">{_e(a["company"])}</td>'
                   f'<td class="a-role"><span class="title">{role}</span>{_prep_link(a)}</td><td class="st {st_cls}">{_e(a["state"])}</td><td class="reason a-memo">{_e(a["memo"][:120])}</td></tr>')
    out.append("</tbody></table></div></section>")

    if sites:
        out.append('<section class="band manual" id="manual"><h2>직접 확인한 곳<span class="range">스크립트가 못 읽는 채용 사이트 · '
                   f'{STALE_DAYS}일 넘은 확인은 다시 볼 곳</span><span class="n">{len(sites)}곳</span></h2><div class="wrap"><table>'
                   '<thead><tr><th class="c-no">번호</th><th class="c-co">채널</th><th class="c-res">결과</th><th class="c-due">확인일</th>'
                   '<th class="c-how">읽는 법</th><th>내용</th></tr></thead><tbody>')
        for n, st in enumerate(sites, 1):
            name = (f'<a href="{_e(st["url"])}" target="_blank" rel="noopener">{_e(st["name"])}</a>' if st["url"] else _e(st["name"]))
            res = f'<span class="todo">{_e(st["result"])}</span>' if st["todo"] and st["result"] in TODO else _e(st["result"])
            day = (f'<span class="due-past">{_e(st["checked"][5:].replace("-", "."))}</span><br>다시 확인' if st["checked"] and st["checked"] < stale
                   else _e(st["checked"][5:].replace("-", ".")) or "—")
            out.append(f'<tr><td class="c-no m-no">{n}</td><td class="c-co co m-co">{name}</td><td class="c-res m-res">{res}</td>'
                       f'<td class="c-due m-date">{day}</td><td class="c-how m-how">{_e(HOW.get(st["how"], st["how"]) or "—")}</td>'
                       f'<td class="reason m-memo">{_e(st["memo"])}</td></tr>')
        out.append("</tbody></table></div></section>")
    if leads:
        out.append('<section class="band manual leads" id="leads"><h2>판정 못 한 공고<span class="range">보였지만 주소·본문을 못 얻었거나 아직 선별 전</span>'
                   f'<span class="n">{len(leads)}건</span></h2><div class="wrap"><table>'
                   '<thead><tr><th class="c-no">번호</th><th class="c-co">회사</th><th>포지션</th><th class="c-src">찾은 곳</th><th>사유</th></tr></thead><tbody>')
        for n, l in enumerate(leads, 1):
            title = (f'<a href="{_e(l["url"])}" target="_blank" rel="noopener">{_e(l["title"])}</a>' if l["url"] else _e(l["title"]))
            out.append(f'<tr><td class="c-no m-no">{n}</td><td class="c-co co m-co">{_e(l["company"])}</td>'
                       f'<td class="c-title m-title"><span class="title">{title}</span></td><td class="c-src m-src">{_e(l["where"])}</td>'
                       f'<td class="reason m-memo">{_e(l["why"])}</td></tr>')
        out.append("</tbody></table></div></section>")

    out.append(PICK_BAR)
    out.append('<p class="closing">위와 같이 대기 중인 공고 현황을 발급합니다. 끝.</p>')
    out.append('<footer class="foot"><div class="legend"><span class="seal" style="animation:none">지원<br>권장</span>4.0 이상'
               '<span class="stamp-blue">지원<br>고려</span>3.5 – 3.9<span class="stamp-grey">보류</span>3.0 – 3.4</div>'
               '<p>점수는 공고 줄마다 매긴 판정을 <code>scripts/score.py</code>가 계산한 값입니다. '
               '마감이 7일 안에 오면 마감 칸에 D-일수를 칸 테두리로 표시합니다. '
               '회사 이름을 눌러 관심 공고를 고르면(줄이 청색으로 바뀜) <code>jobhunt pick</code> 명령이 나오고, 실행하면 다음 현황표 맨 위에 모입니다. 발급: <code>scripts/report_html.py</code></p></footer>')
    out.append("</main>")
    return "\n".join(out)


# 페이지를 올려 주는 곳(Claude Artifact)이 검색에 쓰는 설명. 누구나 읽으므로 개인 자료는 넣지 않는다
SEARCH = ("공고 현황표: 대기 중인 채용 공고를 판정 구간(지원 권장·지원 고려·보류·확인 필요)별 괘선 대장으로 보여 주는 등본 서식 문서. "
          "줄마다 점수와 판정 도장, 마감 D-일수, 항목별 점수 붙임이 있고, 회사 이름을 눌러 관심 공고를 골라 jobhunt pick 명령을 복사한다. "
          "구직 공고 목록, 지원 현황표, 채용 대시보드.")
FONT = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Nanum+Myeongjo:wght@700;800&amp;display=swap">'


def document(data: dict) -> str:
    return ('<!doctype html>\n<html lang="ko">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            f'<meta name="report-since" content="{_e(data["since"])}">\n<meta name="report-issued" content="{_e(data["today"])}">\n'
            f'<title>공고 현황</title>\n<meta name="claude:search" content="{SEARCH}">\n{FONT}\n<style>{CSS}</style>\n</head>\n<body>\n{body(data)}\n<script>{JS}</script>\n</body>\n</html>\n')


def _since(out: str, today: date) -> str:
    """지난번 현황표의 발급일. 같은 날 다시 만들면 그 판의 기준일을 그대로 쓴다. 처음이면 7일 전."""
    prev = K.read_text(out) or ""
    issued = re.search(r'name="report-issued" content="([\d-]+)"', prev)
    since = re.search(r'name="report-since" content="([\d-]+)"', prev)
    if issued and issued.group(1) == today.isoformat() and since:
        return since.group(1)
    return issued.group(1) if issued else (today - timedelta(days=7)).isoformat()


def main(argv=None):
    ap = argparse.ArgumentParser(description="공고 현황표 HTML")
    ap.add_argument("-o", "--out", default=os.path.join(K.DATA, "search", "reports", "postings.html"))
    ap.add_argument("--fragment", help="올리는 판도 이 경로에 쓴다 (Claude Artifact 등). 준비 쪽은 그 폴더의 prep-publish/ 에, 복귀 링크가 올린 곳 기준")
    ap.add_argument("--demo", action="store_true", help="가상 회사 견본으로 그린다")
    ap.add_argument("--today", help="기준일 YYYY-MM-DD (기본: 오늘)")
    ap.add_argument("--since", help="이 날 이후 처음 찾은 공고에 신규 표시 (기본: 지난번 현황표 발급일)")
    a = ap.parse_args(argv)
    today = date.fromisoformat(a.today) if a.today else date.today()
    import prep_page
    data = demo(today) if a.demo else collect(today, a.since or _since(a.out, today))
    attach(data, [prep_page.example()] if a.demo else prep_page.index(K.P["postings"]).values())
    for d in data["preps"]:
        for msg in prep_page.problems(d):
            print(f"준비 자료 확인: {os.path.basename(d['_path'])} — {msg}")
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    K.write_text(a.out, document(data))
    print(f"공고 현황표: {a.out} ({len(data['rows'])}건)")
    if not a.demo:
        setup_status.warn("projects", "targets", "brief", "sources")
    if prep_page.write_pages(data["preps"], os.path.dirname(os.path.abspath(a.out)), back=os.path.basename(a.out)):
        print(f"준비 자료 쪽 {len(data['preps'])}개: {os.path.join(os.path.dirname(os.path.abspath(a.out)), 'prep')}")
    if a.fragment:
        os.makedirs(os.path.dirname(os.path.abspath(a.fragment)), exist_ok=True)
        K.write_text(a.fragment, document(data))
        print(f"올리는 판: {a.fragment}")
        # 페이지를 올리는 호스트는 이 폴더의 파일을 prep/<파일 이름> 경로로 함께 올린다.
        # 현황표와 같은 폴더여도 그 prep/ 쪽(복귀 링크가 현황표 파일)을 덮어쓰지 않게 따로 둔다
        for path in prep_page.write_pages(data["preps"], os.path.dirname(os.path.abspath(a.fragment)), back="", sub="prep-publish"):
            print(f"  함께 올릴 쪽: prep/{os.path.basename(path)} ← {path}")


if __name__ == "__main__":
    main()
