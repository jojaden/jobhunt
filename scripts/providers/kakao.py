# -*- coding: utf-8 -*-
"""카카오. /public/api/job-list?part=TECHNOLOGY. 공동체(S-) 공고는 자격요건이 비어 있음 — 외부 사이트 (2026-09-23).
마감: /public/api/job-detail?id={realId}&isAvailable=true — 열린 공고는 closeFlag, 내려간 공고는 404 (2026-12-17 실측)."""
import json
import re
from typing import List, Optional

from jobkit import Job, ShapeError, get_json, html_text, http_get, partial, max_pages

API = "https://careers.kakao.com/public/api/job-list?part=TECHNOLOGY&company=ALL&page={}"
DETAIL = "https://careers.kakao.com/public/api/job-detail?id={}&isAvailable=true"


def collect(cfg: dict) -> List[Job]:
    jobs: List[Job] = []
    page, total = 1, 1
    failed: Optional[Exception] = None
    last = max_pages(cfg, f"companies 의 '{cfg.get('name') or '카카오'}'", 20)
    try:
        while page <= total and page <= last:
            d = get_json(API.format(page))
            if "jobList" not in d:
                raise ShapeError("카카오 응답에 jobList 없음")
            total = d.get("totalPage") or 1
            for k in d["jobList"]:
                if k.get("closeFlag") or k.get("companyName") in cfg.get("skip_companies", ()):   # 계열사 채용 사이트로 따로 수집하는 곳
                    continue
                text = "\n\n".join(f"## {h}\n{html_text(k.get(f))}" for h, f in
                                   (("주요업무", "workContentDesc"), ("자격요건", "qualification")) if (k.get(f) or "").strip())
                if str(k["realId"]).startswith("S-") and len(text) < 50:
                    text += "\n\n[공동체 공고 — 본문은 해당 계열사 채용 사이트에서 확인]"
                jobs.append(Job("kakao", str(k["realId"]), f"https://careers.kakao.com/jobs/{k['realId']}", k.get("companyName") or "카카오",
                                k["jobOfferTitle"], location=k.get("locationName") or "", closes_at=(k.get("endDate") or "")[:10] or "상시",
                                text=text))
            page += 1
    except (ShapeError, OSError) as e:
        if not jobs:
            raise
        failed = e
    capped = ""
    if not failed and page <= total:
        capped = f"{total}쪽 중 {page - 1}쪽에서 멈춤 — 더 받으려면 sources.yaml companies 의 이 회사에 max_pages 를 늘림"
    return partial(jobs, failed, capped)


def detail(job: Job) -> str:
    return job.text


def handles(url: str) -> bool:
    return "careers.kakao.com/jobs/" in url


def alive(url: str) -> Optional[bool]:
    m = re.search(r"/jobs/([PS]-\d+)", url)
    if not m:
        return None
    status, body = http_get(DETAIL.format(m.group(1)))
    if status == 404:
        return False
    if status != 200:
        return None
    d = json.loads(body)
    if not isinstance(d, dict) or "closeFlag" not in d:
        raise ShapeError("카카오 공고 상세에 closeFlag 없음")
    return not d["closeFlag"]
