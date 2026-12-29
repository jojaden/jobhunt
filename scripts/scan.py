# -*- coding: utf-8 -*-
"""공고 수집 (LLM 호출 없음). modes/scan.md 의 1~3단계와 5단계 기록을 자동으로 한다.

  python3 scripts/scan.py                 켜진 채널 전부
  python3 scripts/scan.py --only wanted,linkedin,toss
  python3 scripts/scan.py --dry-run       파일을 쓰지 않고 결과만 출력
  python3 scripts/scan.py --no-detail     본문을 받지 않음 (빠름, 1차 선별 불가)
  python3 scripts/scan.py --seed          지금 열린 공고를 "본 것"으로만 기록 (대기함에 넣지 않음, 다음 실행부터 새 공고만)
  python3 scripts/scan.py --add 찾은공고.yaml   손으로 찾은 공고를 중복 확인·필터(제목 필터 빼고)에 넣고 기록 (채널 수집은 안 함)
  python3 scripts/scan.py --recheck-dups  예전 버전이 다른 회사 공고를 중복으로 잘못 거른 기록을 지움 (다음 수집에서 다시 받음)
  python3 scripts/scan.py --recheck   판정한 적 없이 본 것으로 남은 기록(seeded, 그 중복, 지금은 제목 필터를 통과하는 것)을 지움

결과
  data/search/pipeline.md   "## 새로 수집 (선별 전)" 섹션에 추가 → AI 에이전트가 brief.md 로 1차 선별
  data/search/inbox/*.md    공고별 본문 (자격요건·우대·주요업무) + 언어 요건 힌트
  data/search/scan-history.tsv  본 공고 전부 (중복 제거용)

스택 조건으로는 거르지 않는다(판정 단계에서만, standing.md). 언어 힌트는 참고용이다.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from types import SimpleNamespace
from typing import Dict, FrozenSet, List, Optional, Set, Tuple, cast
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import jobkit as K  # noqa: E402
import providers  # noqa: E402
import setup_status  # noqa: E402

NEW_HEADER = "## 새로 수집 (선별 전)"
Run = Tuple[str, providers.Collector, dict]   # (출처 이름, 모듈, sources.yaml 설정)


def plan(sources: dict, only: Optional[List[str]]) -> Tuple[List[Run], List[Tuple[str, dict]]]:
    """(이름, 모듈, cfg) 목록과 스크립트가 못 도는 (이름, cfg) 목록."""
    runs: List[Run] = []
    manual: List[Tuple[str, dict]] = []
    for name, cfg in (sources.get("boards") or {}).items():
        if not cfg.get("enabled"):
            continue
        mod = providers.board(name, cfg)
        (runs.append((name, mod, cfg)) if mod else manual.append((name, cfg)))
    for c in sources.get("companies") or []:
        mod = providers.for_company(c)
        (runs.append((c["name"], mod, c)) if mod else manual.append((c["name"], c)))
    if only:
        keep = set(only)
        runs = [r for r in runs if r[0] in keep or r[1].__name__.split(".")[-1] in keep]
    return runs, manual


def added(path: str) -> List[Run]:
    """--add 파일 → 출처 하나처럼 도는 (이름, 모듈, cfg). 항목: url · company · title · source 필수,
    location · career [최소, 최대] · posted_at · closes_at · text(본문) 선택. 본문은 받지 않고 적힌 그대로 쓴다.
    제목 필터는 걸지 않는다: 에이전트가 읽고 고른 공고라, 필터에 없는 제목(예: "웹 애플리케이션 엔지니어")도 넣을 수 있어야 한다."""
    if not os.path.exists(path):
        sys.exit(f"{path} 이 없습니다.")
    jobs = []
    for it in K.load_yaml(path) or []:
        jobs.append(K.Job(source=it["source"], id=hashlib.sha1(it["url"].encode()).hexdigest()[:10], url=it["url"],
                          company=it["company"], title=it["title"], location=it.get("location") or "",
                          posted_at=str(it.get("posted_at") or ""), closes_at=str(it.get("closes_at") or ""),
                          text=it.get("text") or "", extra=dict(career=it.get("career"))))
    mod = cast(providers.Collector, SimpleNamespace(__name__="added", collect=lambda cfg: jobs, detail=lambda j: j.text))
    return [("직접 찾음", mod, {})]


def _collect(run: Run, seen_urls: FrozenSet[str]) -> Tuple[List[K.Job], Optional[str]]:
    """(공고 목록, 오류). 한 채널이 깨져도 나머지는 돈다. seen_urls 는 상세를 공고마다 받는 공급원이 본 공고를 건너뛰는 데 쓴다."""
    try:
        return run[1].collect(dict(run[2], seen_urls=seen_urls)), None
    except Exception as e:
        return [], K.describe(e)


def _detail(mod: providers.Collector, j: K.Job, site: str, limited: Set[Tuple[str, str]],
            refused: Dict[str, Tuple[int, str]]) -> None:
    """429 를 받으면 더 요청하지 않고, 요청하지 못한 공고는 다음 수집에 미룬다(extra["deferred"]). 멈추는 범위는
    회사 사이트는 공고 주소의 호스트(같은 채용 시스템의 다른 회사에 번지지 않게), 채용 보드는 (공급원, 사이트)다
    (보드는 공고 주소의 호스트가 갈려도 본문 요청이 한 곳으로 간다).
    403 은 공고 주소의 호스트에서 이어서 두 번이면 멈춘다(htmllinks 와 같은 규칙). 이때 요청하지 못한 공고는 본문 없이
    기록한다: 영영 막힌 곳이면 미뤄서는 한 번도 못 들어온다.
    refused: 호스트 → (이어진 403 수, 이유). 사이트마다 스레드 하나라 같은 칸을 겹쳐 쓰지 않는다."""
    host = urlsplit(j.url).hostname or ""
    scope = (mod.__name__, site if mod in providers.BOARDS.values() else host)
    listed = bool(j.text)       # 목록에서 본문까지 받아 둔 공고는 요청이 없어, 막거나 403 수를 지우지 않는다
    if not listed and scope in limited:
        j.extra["deferred"] = True
        return
    count, why = refused.get(host, (0, ""))
    if listed or count < 2:
        try:
            j.text = mod.detail(j)
            if not listed:
                refused.pop(host, None)
            return
        except Exception as e:
            why = K.describe(e)
            if isinstance(e, K.RateLimited):
                limited.add(scope)
            elif isinstance(e, K.Blocked):
                refused[host] = (count + 1, why)
            elif not listed:
                refused.pop(host, None)
    j.extra["body_failed"] = why
    j.text = f"[본문 받기 실패: {why}]"


def _drop_history(drop: dict, dry_run: bool) -> None:
    """scan-history.tsv 에서 주소 → 이유 의 줄을 지운다. 지운 공고는 다음 수집에서 아직 열려 있으면 다시 받는다."""
    rows = K.read_history()
    for why in sorted(set(drop.values())):
        n = sum(1 for v in drop.values() if v == why)
        print(f"── {why} {n}건{' (dry-run: 파일 안 씀)' if dry_run else ''}")
        for r in rows:
            if drop.get(r["url"]) == why:
                print(f"   {r['first_seen']} {r['company']} / {r['title']} — {r['url']}")
    if drop and not dry_run:
        lines = K.read_text(K.P["history"]).split("\n")
        K.write_text(K.P["history"], "\n".join(lines[:1] + [l for l in lines[1:] if l.split("\t")[0] not in drop]))
        print("   scan-history.tsv 에서 지움 → 다음 수집(jobhunt scan)에서 아직 열린 공고를 다시 받습니다")


def recheck_dups(dry_run: bool) -> int:
    """v1.3.0 까지는 "(주)" 의 "주" 를 회사 이름으로 봐서, 제목만 같은 다른 (주)회사 공고를 skipped_dup 으로 기록했다 (#56).
    지금 기준으로 겹치는 공고가 없는 skipped_dup 줄을 scan-history.tsv 에서 지운다. 지운 공고는 다음 수집에서 다시 받는다."""
    rows = K.read_history()
    keep = {k for r in rows if r.get("status") != "skipped_dup" for k in K.dup_keys(r["company"], r["title"])}
    keep |= {k for r in K.read_tracker() for k in K.dup_keys(r["company"], r["role"])} | K.pipeline_keys()
    _drop_history({r["url"]: "중복으로 잘못 거른 기록" for r in rows
                   if r.get("status") == "skipped_dup" and not K.dup_keys(r["company"], r["title"]) & keep}, dry_run)
    return 0


def recheck(dry_run: bool) -> int:
    """한 번도 판정하지 않은 채 "본 것"으로 남은 기록을 지워, 다음 수집에서 아직 열린 공고를 받아 선별하게 한다.
    - seeded: --seed 로 본 것으로만 적고 대기함(pipeline.md)에도 없는 공고
    - skipped_title 인데 지금 제목 필터는 통과하는 것 (title_filter 에 말을 더한 뒤)
    - skipped_dup 인데 같은 공고가 남은 기록 어디에서도 판단받지 않은 것: 받거나(added) 필터로 거른 줄이 없고 대기함·지원 기록에도
      없음 (seeded 공고의 중복으로 걸러진 공식 사이트 공고 등). 겹치는 줄이 "마감 확인" 섹션뿐이어도 지운다 (다른 사이트 사본만 내려간 경우)"""
    rows = K.read_history()
    tf = (K.load_yaml(K.P["sources"]) or {}).get("title_filter") or {}
    queued = {K.url_key(u) for u in K.pipeline_urls()}     # 대기함에 있으면 seeded 라도 판정을 받았다
    drop = {}
    for r in rows:
        if r.get("status") == "seeded" and K.url_key(r["url"]) not in queued:
            drop[r["url"]] = "본 것으로만 적은 공고 (seeded)"
        elif r.get("status") == "skipped_title" and not K.title_ok(r["title"], tf):
            drop[r["url"]] = "지금 제목 필터는 통과하는 공고"
    closed = {K.url_key(p.url) for p in K.read_pipeline() if p.section.startswith("## 마감 확인")}
    judged = {k for r in rows if r.get("status") != "skipped_dup" and r["url"] not in drop and K.url_key(r["url"]) not in closed
              for k in K.dup_keys(r["company"], r["title"])}
    judged |= {k for r in K.read_tracker() for k in K.dup_keys(r["company"], r["role"])} | K.pipeline_keys(open_only=True)
    for r in rows:
        if r.get("status") == "skipped_dup" and not K.dup_keys(r["company"], r["title"]) & judged:
            drop[r["url"]] = "판단받은 적 없는 공고의 중복으로 거른 공고"
    _drop_history(drop, dry_run)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="공고 수집")
    ap.add_argument("--only", help="쉼표로 구분한 채널·회사·공급원 이름")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-detail", action="store_true")
    ap.add_argument("--seed", action="store_true")
    ap.add_argument("--add", metavar="YAML", help="손으로 찾은 공고 목록 (형식은 added() 설명)")
    ap.add_argument("--recheck-dups", action="store_true", help="중복으로 잘못 거른 기록을 지움 (recheck_dups 설명)")
    ap.add_argument("--recheck", action="store_true", help="판정한 적 없이 본 것으로 남은 기록을 지움 (recheck 설명)")
    a = ap.parse_args(argv)
    if a.recheck_dups:
        return recheck_dups(a.dry_run)
    if a.recheck:
        return recheck(a.dry_run)
    if a.seed:
        a.no_detail = True

    sources = K.load_yaml(K.P["sources"])
    if not sources:
        sys.exit("수집 조건(data/search/sources.yaml)이 없습니다. 에이전트에게 \"처음 설정해줘\"라고 하세요. 확인: jobhunt status")
    setup_status.warn("sources")
    targets = K.load_yaml(K.P["targets"])
    tf, lf = sources.get("title_filter") or {}, sources.get("location_filter") or {}
    cf = sources.get("career_filter") or {}

    history = K.read_history()
    seen = {K.url_key(r["url"]) for r in history} | {K.url_key(u) for u in K.pipeline_urls()}
    # 제목 필터로 거른 뒤 제목이 바뀐 공고 (토스 "Site Reliability Engineer" → "Server Developer (Commerce - SRE)")
    title_skipped = {K.url_key(r["url"]): r["title"] for r in history if r.get("status") == "skipped_title"}
    retitled: set[str] = set()
    tracked = {k for r in K.read_tracker() for k in K.dup_keys(r["company"], r["role"])} | K.pipeline_keys(open_only=True)
    near = [(K.near_key(c, t, u), (u, c, t)) for u, c, t in K.pipeline_rows()]   # 거르지 않고 표시만 하는 비교 대상
    cool = K.cooldown_companies(int(targets.get("reapply_days", 183)))
    black = K.blacklist_companies()

    runs, manual = (added(a.add), []) if a.add else plan(sources, a.only.split(",") if a.only else None)
    stats, errors, fresh = {}, {}, []
    hist: List[K.HistoryRow] = []
    reasons: Counter[str] = Counter()
    batch_keys: set[tuple[str, str]] = set()
    # 출처마다 스레드 하나. 같은 사이트 요청은 jobkit.http_get 이 한 번에 하나씩, 간격을 두고 보낸다
    pool = ThreadPoolExecutor(max(len(runs), 1))
    known = frozenset(seen)
    futures = [pool.submit(_collect, r, known) for r in runs]
    # 본문은 사이트마다 줄 하나(스레드 하나)로 받는다. 앞 출처가 끝나는 대로 시작해 다른 출처 수집과 겹친다
    lanes, pending = {}, []
    limited: Set[Tuple[str, str]] = set()
    refused: Dict[str, Tuple[int, str]] = {}
    try:
        # 결과는 출처 순서대로 처리한다 (중복 판정이 앞 출처 우선이라, 차례로 돌 때와 결과가 같다)
        for (name, mod, _), fut in zip(runs, futures):
            jobs, err = fut.result()
            if err:
                errors[name] = err
                continue
            news: List[K.Job] = []
            for j in jobs:
                status = None
                keys = K.dup_keys(j.company, j.title)
                uk = K.url_key(j.url)
                if uk in title_skipped and title_skipped[uk] != j.title and not K.title_ok(j.title, tf) and uk not in retitled:
                    retitled.add(uk)
                    seen.discard(uk)
                url_seen = uk in seen
                if url_seen or keys & tracked or keys & batch_keys:
                    status = "skipped_dup"      # 다른 사이트에 올라온 같은 공고도 URL은 기록해 둔다 (다음 실행에서 다시 안 나오게)
                elif not a.add and K.title_ok(j.title, tf):
                    status = "skipped_title"
                elif K.career_check(j.extra.get("career"), cf):
                    status = "skipped_career"
                elif K.location_check(j.location, lf) == "block":
                    status = "skipped_location"
                elif K.company_in(j.company, black):
                    status = "skipped_blacklist"
                elif K.company_in(j.company, cool, exact=True):
                    status = "skipped_cooldown"
                elif a.seed:
                    status = "seeded"
                batch_keys |= keys
                if not url_seen:
                    seen.add(K.url_key(j.url))
                    hist.append(K.HistoryRow(url=j.url, first_seen=K.TODAY, portal=j.source, title=j.title, company=j.company,
                                             status=status or "added", location=j.location, posted_at=j.posted_at,
                                             normalized_company=K.norm_company(j.company)))
                if status:
                    reasons[status] += 1
                    continue
                news.append(j)
                nk = K.near_key(j.company, j.title, j.url)
                score, other = max(((K.near_dup(nk, k), o) for k, o in near), default=(0, None))
                if score:
                    j.extra["near"] = other
                near.append((nk, (j.url, j.company, j.title)))
                fresh.append((mod, j))
                if not a.no_detail:
                    key = K.site(urlsplit(j.url).netloc)
                    if key not in lanes:
                        lanes[key] = ThreadPoolExecutor(1)
                    pending.append(lanes[key].submit(_detail, mod, j, key, limited, refused))
            stats[name] = (len(jobs), news, getattr(jobs, "why", ""), getattr(jobs, "broken", False))

        for i, _ in enumerate(as_completed(pending), 1):
            if i % 25 == 0:
                print(f"  … 본문 {i}/{len(pending)}", file=sys.stderr)
    except KeyboardInterrupt:
        # 파일은 수집이 다 끝난 뒤에 쓰므로 남는 것이 없다. 도는 수집 스레드를 기다리지 않고 바로 끝낸다
        print("\n중단 — 쓴 파일 없음", file=sys.stderr, flush=True)
        os._exit(130)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        for lane in lanes.values():
            lane.shutdown(wait=False, cancel_futures=True)

    # 429 로 미룬 공고는 어디에도 남기지 않는다: 다음 수집이 새 공고로 다시 받는다
    deferred = {j.url for _, j in fresh if j.extra.get("deferred")}
    fresh = [(m, j) for m, j in fresh if j.url not in deferred]
    hist = [h for h in hist if h["url"] not in deferred]
    for _, j in fresh:
        if j.extra.get("near", ("",))[0] in deferred:
            del j.extra["near"]

    if not a.no_detail:
        for _, j in fresh:
            # 본문을 받은 뒤 근무지가 구체화되면 다시 본다. 공급원이 본문을 보고 뺄 수도 있다 (예: LinkedIn 영어 전용 JD)
            if not j.extra.get("skip") and K.location_check(j.location, lf) == "block":
                j.extra["skip"] = "skipped_location"

    fresh_ok = [(m, j) for m, j in fresh if not j.extra.get("skip")]
    late = {j.url: j.extra["skip"] for _, j in fresh if j.extra.get("skip")}
    for why in late.values():
        reasons[why] += 1
    for h in hist:
        if h["url"] in late:
            h["status"] = late[h["url"]]

    lines = []
    for _, j in fresh_ok:
        loc = j.location or "?"
        tag = " [근무지 확인 필요]" if K.location_check(j.location, lf) == "unknown" else ""
        nd = j.extra.get("near")
        tag += " [같은 공고일 수 있음]" if nd else ""     # 다른 줄 URL 은 본문에만 (score apply 가 줄 안의 URL 로 줄을 찾음)
        hint = K.stack_hint(j.text) if j.text else "본문 없음"
        raw = ""
        if not a.dry_run and not a.no_detail:
            os.makedirs(K.P["inbox"], exist_ok=True)
            fn = f"{K.TODAY}_{j.source.replace(':', '-')}_{j.id}.md"
            with open(os.path.join(K.P["inbox"], fn), "w", encoding="utf-8") as f:
                f.write(f"# {j.company} — {j.title}\n\n- URL: {j.url}\n- 출처: {j.source}\n- 근무지: {loc}\n"
                        f"- 게시: {j.posted_at or '?'} · 마감: {j.closes_at or '?'}\n- 수집: {K.TODAY} (scripts/scan.py)\n"
                        f"- 언어 요건 힌트: {hint}\n"
                        + (f"- 같은 공고일 수 있음: {nd[0]} ({nd[1]} / {nd[2]})\n" if nd else "")
                        + f"\n{j.text}\n")
            raw = f" | 본문: data/search/inbox/{fn}"
        lines.append(f"- [ ] {j.url} | {j.company} | {j.title} | {loc}{tag} | 선별 전 | {j.source} · {K.TODAY}"
                     f" · 마감 {j.closes_at or '?'} | 언어: {hint}{raw}")

    if not a.dry_run:
        if lines and not a.seed:
            md = K.read_text(K.P["pipeline"]) or "# 공고 대기함\n"
            K.write_text(K.P["pipeline"], K.insert_under(md, NEW_HEADER, lines, before="## 대기"))
        if retitled:   # 예전 제목으로 거른 줄을 지우고 새 제목으로 다시 적는다
            lines_h = K.read_text(K.P["history"]).split("\n")
            K.write_text(K.P["history"], "\n".join(lines_h[:1] + [l for l in lines_h[1:]
                                                                    if not (K.url_key(l.split("\t")[0]) in retitled and "\tskipped_title\t" in l)]))
        if hist:
            K.append_history(hist)

    # 보고
    print(f"── 공고 수집 {K.TODAY} {'(dry-run: 파일 안 씀)' if a.dry_run else ''}")
    for name, (n, news, why, broken) in stats.items():
        mark = "✗ 중간에 실패" if broken else "⚠ 일부만"
        later = sum(1 for j in news if j.extra.get("deferred"))
        print(f"  {name:<22} 받음 {n:>4} · 새 공고 {len(news) - later}" + (f" · {mark} — {why}" if why else ""))
        if later:
            print(f"  {name:<22} 본문 요청 제한(429)으로 다음 수집에 미룬 공고 {later}건")
    for name, err in errors.items():
        print(f"  {name:<22} ✗ {err}")
    unread = [j.extra["body_failed"] for _, j in fresh if "body_failed" in j.extra]
    if unread:
        print(f"  본문을 못 받은 공고 {len(unread)}건 — {unread[0]}")
    if manual:
        checks = K.load_yaml(K.P["checks"])
        print("  스크립트 미지원 — 아래 읽는 법(sources.yaml browse)대로 확인하고 결과는 manual-checks.yaml 에 (references/judgment.md §2):")
        for name, cfg in manual:
            b, last = cfg.get("browse") or {}, checks.get(name) or {}
            hint = " · sources.yaml boards.jobkorea.keywords 를 적으면 자동으로 모음" if name == "jobkorea" else ""
            print(f"    {name:<20} {b.get('how') or '읽는 법 없음'} {b.get('url') or cfg.get('careers_url') or ''}{hint}"
                  + (f" · 지난 확인 {last.get('checked')} {last.get('result')}" if last else ""))
    print("  제외: " + (", ".join(f"{k} {v}" for k, v in sorted(reasons.items())) or "없음"))
    print(f"  새로 추가: {len(lines)}건 → {'pipeline.md ' + NEW_HEADER if not a.dry_run else '(dry-run)'}")
    nears = [j for _, j in fresh_ok if j.extra.get("near")]
    if nears:
        print(f"  같은 공고일 수 있음 {len(nears)}건 — 다른 사이트의 비슷한 공고 (거르지 않음, 본문을 비교해 같으면 그 판정을 따름):")
        for j in nears:
            u, c, t = j.extra["near"]
            print(f"   {j.company} / {j.title} ≈ {c} / {t} ({u})")
    for l in lines[:40]:
        print("   " + re.sub(r" \| 본문: .*$", "", l)[6:])
    if len(lines) > 40:
        print(f"   … 외 {len(lines) - 40}건")
    return 1 if errors or any(broken for *_, broken in stats.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
