# -*- coding: utf-8 -*-
"""관심 공고: 현황표에서 고른 공고를 data/search/picks.yaml 에 모아 두고, 준비(modes/prep.md)와 마감 알림에 쓴다.

  jobhunt pick <공고 주소>...                 관심 공고에 넣기
  jobhunt pick --remove <공고 주소>...        빼기
  jobhunt pick                                목록: 지금 상태 · 마감 · 준비 자료 (주간 보고에도 들어감)

현황표의 체크 상자는 정적 파일이라 직접 저장하지 못하고, 바뀐 체크를 이 명령으로 복사해 준다.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from typing import List, Optional, Tuple, TypedDict

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jobkit as K  # noqa: E402


class Pick(TypedDict):
    url: str
    company: str
    title: str
    picked: str


def load() -> List[Pick]:
    out: List[Pick] = []
    for p in K.load_yaml(K.P["picks"]).get("picks") or []:
        if isinstance(p, dict) and p.get("url"):
            out.append(Pick(url=str(p["url"]), company=str(p.get("company") or ""), title=str(p.get("title") or ""),
                            picked=str(p.get("picked") or "")))
    return out


def save(picks: List[Pick]) -> None:
    os.makedirs(os.path.dirname(K.P["picks"]), exist_ok=True)
    K.write_text(K.P["picks"], "# 관심 공고 (jobhunt pick). 손으로 고쳐도 된다.\n"
                 + yaml.safe_dump(dict(picks=[dict(p) for p in picks]), allow_unicode=True, sort_keys=False, width=1000))


def find(url: str) -> Optional[Tuple[str, str, str]]:
    """대기함(어느 장이든) 또는 지원 현황표에서 그 공고의 (수집한 그대로의 주소, 회사, 포지션)."""
    import alive
    k = K.url_key(url)
    for r in K.read_pipeline():
        if r.url and K.url_key(r.url) == k:
            return r.url, r.company, r.title
    for t in K.read_tracker():
        memo = K.URL_RE.search(t["memo"])
        for u in (alive.eval_url(t["eval"]), memo.group(0) if memo else ""):
            if u and K.url_key(u) == k:
                return u, t["company"], t["role"]
    return None


def add(urls: List[str]) -> int:
    picks, bad = load(), 0
    for u in urls:
        old = next((p for p in picks if K.url_key(p["url"]) == K.url_key(u)), None)
        if old:
            print(f"이미 관심 공고: {old['company']} — {old['title']}")
            continue
        got = find(u)
        if not got:
            print(f"대기함과 지원 현황표에 없는 주소라 넣지 않음: {u}", file=sys.stderr)
            bad += 1
            continue
        picks.append(Pick(url=got[0], company=got[1], title=got[2], picked=K.TODAY))
        print(f"관심 공고에 넣음: {got[1]} — {got[2]}")
    save(picks)
    return 1 if bad else 0


def remove(urls: List[str]) -> int:
    picks = load()
    keys = {K.url_key(u) for u in urls}
    keep = [p for p in picks if K.url_key(p["url"]) not in keys]
    for p in picks:
        if p not in keep:
            print(f"관심 공고에서 뺌: {p['company']} — {p['title']}")
    missing = keys - {K.url_key(p["url"]) for p in picks}
    for u in urls:
        if K.url_key(u) in missing:
            print(f"관심 공고에 없는 주소: {u}", file=sys.stderr)
    save(keep)
    return 1 if missing else 0


def show(today: date) -> int:
    import prep_page
    import report_html
    picks = load()
    if not picks:
        print("── 관심 공고 없음: 공고 현황표에서 체크하거나 jobhunt pick <공고 주소>")
        return 0
    data = report_html.collect(today, today.isoformat())
    report_html.attach(data, prep_page.index(K.P["postings"]).values())
    rows = data["picks"]
    print(f"── 관심 공고 {len(rows)}건: 준비 전 {sum(1 for r in rows if not r['gone'] and not r.get('prep'))} · "
          f"마감 7일 이내 {sum(1 for r in rows if r['soon'])} · 마감·내려감 {sum(1 for r in rows if r['gone'])}")
    for r in rows:
        due = "마감" if r["gone"] else report_html._due(r["closes"], today)[0]
        prep = r.get("prep")
        bits = [r["state"] + (f" {r['score']:.1f}" if r["score"] is not None else ""),
                (f"준비 자료 남은 {prep['left']}" if prep["left"] else "준비 자료 다 함") if prep else "준비 전"]
        print(f"  {due:<12} {r['company']} — {r['title']} · {' · '.join(bits)} {r['url']}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="관심 공고: 넣기 · 빼기 · 목록")
    ap.add_argument("urls", nargs="*", help="공고 주소 (현황표 체크가 복사해 준 그대로)")
    ap.add_argument("--remove", action="store_true", help="주소들을 관심 공고에서 뺀다")
    ap.add_argument("--today", help="기준일 YYYY-MM-DD (목록의 마감 D-일수)")
    a = ap.parse_args(argv)
    if a.remove and not a.urls:
        ap.error("뺄 공고 주소를 주세요")
    if a.urls:
        return remove(a.urls) if a.remove else add(a.urls)
    return show(date.fromisoformat(a.today) if a.today else date.today())


if __name__ == "__main__":
    sys.exit(main())
