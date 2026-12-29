# -*- coding: utf-8 -*-
"""잡코리아. 검색 페이지(Next.js)에 실린 목록과 상세 본문 (2026-12-29 실측).

목록: /Search/?stext={검색어}&careerType=2,4&Page_No=N (정확도순, 한 쪽 20건)
      등록일순(&ord=RegDtDesc)은 검색어가 느슨하게 맞아, 상위 100건이 하루 이틀치의 상관없는 공고로 찬다.
      careerType 1 신입(신입·경력 포함), 2 경력(신입·경력 포함), 4 경력무관. 빼면 전체.
      self.__next_f 조각을 이으면 {"pageSize":20,"totalElements","totalPages","content":[…]} 와 지역 이름표가 있다.
      공고의 careerType 1 신입, 2 경력, 3 신입·경력, 4 경력무관. careerRange 는 경력의 최소 연차 (0·100 은 없음).
본문: /Recruit/GI_Read_Comt_Ifrm?Gno={id}. 헤드헌팅(userRefType S)은 &PageGbn=HH 를 붙여야 본문만 온다.
마감: /Recruit/GI_Read/{id} 의 statusType·postingEndAt·applicationEndAt (2070-01-01 은 상시). 지워진 공고는 404.
      헤드헌팅은 옛 화면이라 위 값이 없고 스크립트의 blnAgiEnd 로 본다.
"""
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

from jobkit import JOBKOREA_ID, Job, ShapeError, board_career, cut_note, html_body, http_get, partial, status_error, config_list, max_pages

KST = timezone(timedelta(hours=9))
SEARCH = "https://www.jobkorea.co.kr/Search/?stext={}{}&Page_No={}"
CAREER = {"신입": "&careerType=1,4", "경력": "&careerType=2,4", "전체": ""}
READ = "https://www.jobkorea.co.kr/Recruit/GI_Read/{}"
BODY = "https://www.jobkorea.co.kr/Recruit/GI_Read_Comt_Ifrm?Gno={}"


def _get(url: str, what: str) -> str:
    status, body = http_get(url, accept="text/html")
    if status != 200:
        raise status_error(status, f"잡코리아 {what} HTTP {status}")
    return body


def _flight(body: str) -> str:
    try:
        return "".join(json.loads(p) for p in re.findall(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', body))
    except ValueError:
        raise ShapeError("잡코리아 화면 조각을 읽지 못함")


def _decode(text: str, start: int) -> Any:
    try:
        return json.JSONDecoder().raw_decode(text, start)[0]
    except ValueError:
        raise ShapeError("잡코리아 페이지의 데이터를 JSON 으로 읽지 못함") from None


def _list(flight: str) -> dict:
    """검색 결과 목록 객체. 같은 모양의 배너·다른 목록이 함께 실려 있어, 화면의 결과 수와 총건수가 같은 것을 고른다."""
    count = re.search(r'"resultCount":(\d+)', flight)
    if count:
        for m in re.finditer(r'\{"pageSize":20,', flight):
            d = _decode(flight, m.start())
            if d.get("totalElements") == int(count.group(1)) and isinstance(d.get("content"), list):
                return d
    raise ShapeError("잡코리아 검색 결과에 공고 목록이 없음")


def _career(item: dict) -> Optional[Tuple[int, None]]:
    kind, years = item.get("careerType"), str(item.get("careerRange"))
    if kind in ("1", "3"):
        return 0, None
    if kind == "2" and years.isdigit() and 0 < int(years) < 100:
        return int(years), None
    return None


def _job(item: dict, areas: Dict[str, str]) -> Job:
    headhunting = item.get("userRefType") == "S"     # 실제 회사는 비공개 (companyName 은 "중견기업(300명이상)" 같은 말)
    try:
        company = f"[헤드헌팅] {item['postingCompanyName']}" if headhunting else item["companyName"]
        jid, title = str(item["id"]), item["title"]
    except KeyError as e:
        raise ShapeError(f"잡코리아 공고에 {e} 없음") from None
    end = ((item.get("applicationPeriod") or {}).get("end") or "")[:10]
    return Job("jobkorea", jid, READ.format(jid), company, title,
               location=", ".join(areas[c] for c in item.get("areaCodeList") or [] if c in areas),
               posted_at=(item.get("createdAt") or "")[:10], closes_at="상시" if end.startswith("2070") else end,
               extra=dict(career=_career(item), headhunting=headhunting))


def collect(cfg: dict) -> List[Job]:
    keywords = config_list(cfg, "keywords")
    if not keywords:
        raise ValueError("잡코리아 검색어가 없음: sources.yaml boards.jobkorea.keywords 를 적어야 함")
    career = CAREER[board_career(cfg, "jobkorea")]
    last = max_pages(cfg, "boards.jobkorea", 5)
    jobs: Dict[str, Job] = {}
    cuts = []
    failed: Optional[Exception] = None
    try:
        for kw in keywords:
            got = 0
            for page in range(1, last + 1):
                flight = _flight(_get(SEARCH.format(quote(kw), career, page), "검색"))
                found = _list(flight)
                areas = {code: name.replace(">", " ") for code, name in re.findall(
                    r'"code":"([A-Z]\d{3})","parentCode":"[^"]*"[^{}]*?"tagDisplayName":"([^"]*)"', flight)}
                got += len(found["content"])
                jobs.update((j.id, j) for j in (_job(it, areas) for it in found["content"]))
                pages = found.get("totalPages") or 0
                if page >= pages or not found["content"]:
                    break
            if page < pages:
                cuts.append((kw, got, found.get("totalElements")))
    except (ShapeError, OSError) as e:
        if not jobs:
            raise
        failed = e
    return partial(list(jobs.values()), failed, cut_note("jobkorea", cuts))


def detail(job: Job) -> str:
    part = "&PageGbn=HH" if job.extra.get("headhunting") else ""
    text = "## 상세요강\n" + html_body(_get(BODY.format(job.id) + part, "본문"))
    career = job.extra.get("career")
    if career:                                       # 본문이 이미지뿐인 공고도 경력 조건은 글로 남긴다
        text += "\n\n## 경력\n" + (f"{career[0]}년 이상" if career[0] else "신입 가능")
    return text


def handles(url: str) -> bool:
    return bool(JOBKOREA_ID.search(url))


def _when(value: str) -> datetime:
    """사이트가 준 마감 시각. 시간대가 없으면 한국 시각, 날짜만 있으면 그날 끝. 읽을 수 없으면 ValueError."""
    if not isinstance(value, str):
        raise ValueError(f"시각이 아님: {value!r}")
    # Python 3.10 의 fromisoformat 은 Z 와 6자리가 아닌 소수 초를 못 읽는다
    at = datetime.fromisoformat(re.sub(r"\.\d+", "", value).replace("Z", "+00:00"))
    if re.fullmatch(r"[\d-]+", value):
        at = at.replace(hour=23, minute=59, second=59)
    return at if at.tzinfo else at.replace(tzinfo=KST)


def alive(url: str) -> Optional[bool]:
    m = JOBKOREA_ID.search(url)
    if not m:
        return None
    status, body = http_get(READ.format(m.group(1)), accept="text/html")
    if status == 404:
        return False
    if status != 200:
        raise status_error(status, f"잡코리아 상세 HTTP {status}")
    flight = _flight(body)
    at = flight.find('"base":{"jobHubId"')
    if at < 0:
        closed = re.search(r"var blnAgiEnd = (true|false)", body)
        return closed.group(1) == "false" if closed else None
    base = _decode(flight, at + len('"base":'))
    ends = [(base.get("post") or {}).get("postingEndAt"),
            ((base.get("overview") or {}).get("recruitment") or {}).get("applicationEndAt")]
    state = base.get("statusType")
    if state == "CLOSE" or base.get("deleted"):
        return False
    now, unread = datetime.now(KST), False
    for end in filter(None, ends):
        try:
            if _when(end) <= now:
                return False
        except ValueError:
            unread = True
    return True if state == "POSTING" and not unread else None
