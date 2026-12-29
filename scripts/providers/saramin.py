# -*- coding: utf-8 -*-
"""사람인 검색 페이지(HTML) → 공고 본문 (2026-10-06 실측).

목록: /zf_user/search/recruit?searchword={키워드}&recruitPageCount=100&exp_cd=2&sort=reg_dt 의 div.item_recruit
      (최신순 한 쪽 100건, 다음 쪽은 &recruitPage=N). 근무지·경력은 job_condition 의 첫째·둘째 span.
      exp_cd=1 신입, 2 경력 (둘 다 경력무관·신입·경력 포함), 빼면 전체. 총건수는 span.cnt_result 의 "총 N건".
      마지막 쪽을 넘겨 요청하면 총건수 없이 상관없는 목록이 와서, 총건수까지만 받는다 (2026-12-29 실측).
본문: /zf_user/jobs/relay/view-detail?rec_idx={id}&rec_seq=0 (relay/view 는 본문이 iframe 이라 비어 있다).
마감: /zf_user/jobs/view?rec_idx={id} 의 "접수기간 및 방법"·지원 버튼 (2026-10-13 실측). relay/view 는 이 부분을 스크립트로 채워 비어 있다.
"""
import re
from datetime import date
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote

from jobkit import Job, ShapeError, board_career, cut_note, html_body, html_text, http_get, partial, status_error, config_list, max_pages

SEARCH = "https://www.saramin.co.kr/zf_user/search/recruit?searchword={}&recruitPageCount=100{}&sort=reg_dt"
EXP = {"신입": "&exp_cd=1", "경력": "&exp_cd=2", "전체": ""}
PAGE = 100
VIEW = "https://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx={}"
DETAIL = "https://www.saramin.co.kr/zf_user/jobs/relay/view-detail?rec_idx={}&rec_seq=0"
STATUS = "https://www.saramin.co.kr/zf_user/jobs/view?rec_idx={}"


def _txt(s: str) -> str:
    return re.sub(r"\s+", " ", html_text(s)).strip()


def _years(career: str):
    """'경력 3~8년' → (3, 8), '경력 5년↑' → (5, None), 그 밖(경력무관 등)은 None."""
    m = re.search(r"(\d+)\s*~\s*(\d+)년", career)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"(\d+)년\s*↑", career)
    return (int(m.group(1)), None) if m else None


def _closes(s: str) -> str:
    """'~ 11/01(일)' → 'YYYY-11-01' (지난 달이면 내년), '상시채용'·'채용시' → '상시'."""
    m = re.search(r"(\d{1,2})/(\d{1,2})", s)
    if not m:
        return "상시" if re.search(r"상시|채용시", s) else ""
    today = date.today()
    mon, day = int(m.group(1)), int(m.group(2))
    return date(today.year + (mon < today.month), mon, day).isoformat()


def _search(url: str, kw: str) -> Tuple[List[str], Optional[int]]:
    """(공고 조각들, 총건수). 총건수를 못 읽으면 None."""
    status, body = http_get(url, accept="text/html")
    if status != 200:
        raise status_error(status, f"사람인 검색 HTTP {status}: {kw}")
    blocks = re.split(r'<div class="item_recruit"', body)[1:]
    if not blocks and "item_recruit" not in body and "검색결과가 없습니다" not in body:
        raise ShapeError("사람인 검색 결과에 item_recruit 없음")
    total = re.search(r'class="cnt_result">\s*총\s*([\d,]+)\s*건', body)
    return blocks, int(total.group(1).replace(",", "")) if total else None


def _job(blk: str) -> Optional[Job]:
    rid = re.search(r'value="(\d+)"', blk)
    tit = re.search(r'class="job_tit".*?title="([^"]+)"', blk, re.S)
    corp = re.search(r'class="corp_name".*?<a[^>]*>(.*?)</a>', blk, re.S)
    if not (rid and tit and corp):
        return None
    cond = re.search(r'class="job_condition">(.*?)</div>', blk, re.S)
    spans = [_txt(x) for x in re.findall(r"<span[^>]*>(.*?)</span>", cond.group(1), re.S)] if cond else []
    due = re.search(r'class="date">(.*?)</span>', blk, re.S)
    return Job("saramin", rid.group(1), VIEW.format(rid.group(1)), _txt(corp.group(1)), _txt(tit.group(1)),
               location=spans[0] if spans else "", closes_at=_closes(_txt(due.group(1))) if due else "",
               extra=dict(career=_years(spans[1]) if len(spans) > 1 else None))


def collect(cfg: dict) -> List[Job]:
    jobs: Dict[str, Job] = {}
    cuts, unread = [], []
    failed: Optional[Exception] = None
    exp = EXP[board_career(cfg, "saramin")]
    pages = max_pages(cfg, "boards.saramin", 1)
    try:
        for kw in config_list(cfg, "keywords"):
            url = SEARCH.format(quote(kw), exp)
            got, total = 0, None
            for page in range(1, pages + 1):
                blocks, count = _search(url if page == 1 else f"{url}&recruitPage={page}", kw)
                if page == 1:
                    total = count
                got += len(blocks)
                jobs.update((j.id, j) for j in map(_job, blocks) if j)
                # 총건수를 모르면 끝을 알 수 없는데, 끝을 넘겨 요청하면 다른 목록이 온다
                if len(blocks) < PAGE or total is None or page * PAGE >= total:
                    break
            if total is None:
                if len(blocks) == PAGE:
                    unread.append(f"'{kw}' 총건수를 못 읽어 1쪽만 받음({got}건, 더 있을 수 있음)")
            elif page * PAGE < total:
                cuts.append((kw, got, total))
    except (ShapeError, OSError) as e:
        if not jobs:
            raise
        failed = e
    return partial(list(jobs.values()), failed, cut_note("saramin", cuts), *unread)


def detail(job: Job) -> str:
    status, body = http_get(DETAIL.format(job.id), accept="text/html")
    if status != 200:
        raise status_error(status, f"사람인 본문 HTTP {status}")
    return html_body(body)


def handles(url: str) -> bool:
    return "www.saramin.co.kr/zf_user/jobs/" in url


def alive(url: str) -> Optional[bool]:
    """마감 표시(마감되었습니다 · 접수마감 버튼)면 False, 지원 버튼이면 True, 지워진 공고(404)는 False, 그 밖은 None."""
    m = re.search(r"rec_idx=(\d+)", url)
    if not m:
        return None
    status, body = http_get(STATUS.format(m.group(1)), accept="text/html")
    if status == 404:
        return False
    if status != 200:
        return None
    btn = re.search(r'<button\s+class="sri_btn_lg[^"]*"\s+title="([^"]*)"', body)
    if 'class="copy end">마감되었습니다' in body or (btn and btn.group(1) == "접수마감"):
        return False
    return True if btn else None
