# -*- coding: utf-8 -*-
"""공고 수집·기록 공통 도구. scan.py / alive.py / tracker.py 가 쓴다.

표준 라이브러리 + PyYAML 만 쓴다. 파일 형식은 modes/scan.md, modes/track.md 기준.
"""
from __future__ import annotations

import difflib
import gzip
import html
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime
from http.client import HTTPMessage
from typing import IO, Any, Dict, Iterable, List, NamedTuple, Optional, Sequence, Set, Tuple, TypedDict, Union, cast
from urllib.parse import urlsplit

import yaml

_HERE = os.path.dirname(os.path.abspath(__file__))
# 함께 배포되는 파일(references/ · modes/ · examples/)이 있는 곳: 저장소에서 돌면 저장소 루트, 설치본(uv tool)이면 패키지 폴더
RES = _HERE if os.path.isdir(os.path.join(_HERE, "references")) else os.path.dirname(_HERE)
# 설치 때 기본이 아닌 개인 자료 폴더를 고르면 jobhunt setup 이 여기에 적는다 (cron 처럼 JOBHUNT_HOME 이 없는 실행도 찾게)
HOME_FILE = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "jobhunt", "home")


def _saved_home() -> str:
    try:
        with open(HOME_FILE, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


# 개인 자료(data/)의 부모 폴더: JOBHUNT_HOME > 저장소에서 돌면 저장소 루트 > 설치 때 고른 폴더 > ~/jobhunt
ROOT = os.path.abspath(os.path.expanduser(os.environ.get("JOBHUNT_HOME") or (RES if RES != _HERE else _saved_home() or "~/jobhunt")))
DATA = os.path.join(ROOT, "data")
P = dict(
    sources=os.path.join(DATA, "search", "sources.yaml"),
    targets=os.path.join(DATA, "profile", "targets.yaml"),
    profile=os.path.join(DATA, "profile", "profile.yaml"),
    brief=os.path.join(DATA, "profile", "brief.md"),
    projects=os.path.join(DATA, "experience", "project_index.yaml"),
    pipeline=os.path.join(DATA, "search", "pipeline.md"),
    history=os.path.join(DATA, "search", "scan-history.tsv"),
    blacklist=os.path.join(DATA, "search", "blacklist.md"),
    inbox=os.path.join(DATA, "search", "inbox"),
    reports=os.path.join(DATA, "search", "reports"),   # weekly.py 주간 보고서
    checks=os.path.join(DATA, "search", "manual-checks.yaml"),   # 스크립트가 못 도는 채널을 손으로 확인한 결과
    picks=os.path.join(DATA, "search", "picks.yaml"),            # 관심 공고 (pick.py)
    tracker=os.path.join(DATA, "applications", "tracker.md"),
    postings=os.path.join(DATA, "job_postings"),       # 공고 원문·평가·준비 자료 (prep_page.py)
)


class HistoryRow(TypedDict, total=False):
    """scan-history.tsv 한 줄. 읽은 줄은 모든 칸이 글자(빈 칸은 ""), 쓸 때는 없는 칸을 비워 둔다."""
    url: str
    first_seen: str
    portal: str
    title: str
    company: str
    status: str
    location: str
    fingerprint: str
    posted_at: str
    trust_score: str
    trust_flags: str
    normalized_company: str


HISTORY_COLS = list(HistoryRow.__annotations__)   # 파일의 열 순서
TODAY = date.today().isoformat()


# ── HTTP ──────────────────────────────────────────────
class _Redirect308(urllib.request.HTTPRedirectHandler):
    """파이썬 3.10 urllib 은 308 을 따라가지 않는다 (3.11부터 지원). 307 처럼 다룬다."""
    def http_error_308(self, req: urllib.request.Request, fp: IO[bytes], code: int, msg: str, headers: HTTPMessage) -> Any:
        return self.http_error_307(req, fp, code, msg, headers)

    def redirect_request(self, req: urllib.request.Request, fp: IO[bytes], code: int, msg: str, headers: HTTPMessage,
                         newurl: str) -> Optional[urllib.request.Request]:
        if code == 308:
            code = 307
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_Redirect308)
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
_last: Dict[str, float] = {}
_locks: Dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()
_KR_2LD = {"co", "or", "go", "ac", "ne", "re", "pe"}


def site(host: str) -> str:
    """요청 간격을 두는 단위. 등록 도메인으로 묶는다 (a.greetinghr.com · b.greetinghr.com → greetinghr.com)."""
    parts = host.split(":")[0].lower().split(".")
    n = 3 if len(parts) >= 3 and parts[-1] == "kr" and parts[-2] in _KR_2LD else 2
    return ".".join(parts[-n:])


def http_get(url: str, accept: str = "application/json", delay: float = 1.0, timeout: int = 20, headers: Optional[dict] = None,
             data: Optional[bytes] = None) -> Tuple[int, str]:
    """(status, text). 같은 사이트에는 한 번에 하나씩, 앞 요청이 끝난 뒤 delay 초 간격을 둔다 (references/sources.md 공통 규칙).
    스레드에서 동시에 불러도 지켜진다. data 가 있으면 POST. gzip 으로 받아 풀어서 돌려준다 (안 하는 사이트는 그대로)."""
    key = site(url.split("/")[2])
    with _locks_guard:
        lock = _locks.setdefault(key, threading.Lock())
    with lock:
        wait = _last.get(key, 0) + delay - time.time()
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept, "Accept-Encoding": "gzip", **(headers or {})},
                                     data=data)
        try:
            with _OPENER.open(req, timeout=timeout) as r:
                raw = r.read()
                if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
                    raw = gzip.decompress(raw)
                status, body = r.status, raw.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            status, body = e.code, ""
        finally:
            _last[key] = time.time()
    return status, body


def http_post(url: str, body: Union[dict, str], **kw: Any) -> Tuple[int, str]:
    """(status, text). body 가 dict 면 JSON, 문자열이면 폼(application/x-www-form-urlencoded)으로 보낸다."""
    is_json = not isinstance(body, str)
    ctype = "application/json" if is_json else "application/x-www-form-urlencoded; charset=UTF-8"
    data = (body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)).encode("utf-8")
    return http_get(url, headers={"Content-Type": ctype, **(kw.pop("headers", None) or {})}, data=data, **kw)


def get_json(url: str, **kw: Any) -> Any:
    status, body = http_get(url, **kw)
    if status != 200:
        raise status_error(status, f"HTTP {status}: {url}")
    try:
        return json.loads(body)
    except ValueError:
        raise ShapeError(f"JSON 아님: {url}")


class ShapeError(Exception):
    """응답 형식이 예상과 다름. 조용히 0건으로 넘기지 않고 보고한다."""


class Blocked(ShapeError):
    """HTTP 403·429: 사이트가 요청을 거절함. 응답 형식 변경이 아니라 차단됨·요청 제한으로 보고하고 우회하지 않는다.
    ShapeError 를 잇는 것은, 막히면 다른 방법을 쓰던 곳(except ShapeError)이 그대로 동작하게 하기 위해서다."""


class RateLimited(Blocked):
    """HTTP 429. 잠시 뒤 다시 받으면 되는 것이라, 받은 것이 있으면 실패로 치지 않는다."""


def status_error(status: int, what: str) -> ShapeError:
    """200 이 아닌 응답에 올릴 오류. what 에는 HTTP 번호와 무엇을 받다 그랬는지를 적는다."""
    if status == 403:
        return Blocked(f"차단됨(우회하지 않음): {what}")
    if status == 429:
        return RateLimited(f"요청 제한(잠시 뒤 다시): {what}")
    return ShapeError(what)


def describe(e: BaseException) -> str:
    """보고에 적을 오류 글. 차단은 글 자체가 설명이라 클래스 이름을 붙이지 않는다."""
    return str(e) if isinstance(e, Blocked) else f"{type(e).__name__}: {e}"


def url_part(pattern: str, url: str, group: int = 0) -> str:
    """주소에서 정규식에 맞는 부분 (group 번째 묶음). 맞지 않으면 ValueError:
    응답이 아니라 sources.yaml 이나 공고 주소가 예상과 다른 것이라 ShapeError 로 보고하지 않는다."""
    m = re.search(pattern, url or "")
    if not m:
        raise ValueError(f"주소 형식이 예상과 다름 ({pattern}): {url}")
    return m.group(group)


JOBKOREA_ID = re.compile(r"jobkorea\.co\.kr/Recruit/GI_Read/(\d+)", re.I)


def url_key(url: str) -> str:
    """같은 공고인지 비교할 때 쓰는 주소 열쇠. LinkedIn 은 공고 내용이 바뀌면 주소의 제목·회사 조각도 바꾸지만
    끝의 공고 번호는 그대로라 linkedin:{번호} 로 맞춘다. 잡코리아는 들어온 길에 따라 주소 꼬리(?Oem_Code=…)가 달라
    jobkorea:{번호} 로 맞춘다. 그 밖의 주소는 그대로. 기록하는 주소는 바꾸지 않는다."""
    jk = JOBKOREA_ID.search(url or "")
    if jk:
        return f"jobkorea:{jk.group(1)}"
    m = re.search(r"linkedin\.com/jobs/view/(?:[^/?#]*?-)?(\d{8,})(?:[/?#]|$)", url or "")
    return f"linkedin:{m.group(1)}" if m else url


class Partial(list):
    """일부만 받은 collect 결과 (요청 제한·차단으로 멈춤, 쪽수 상한). 받은 공고는 그대로 쓰고, why 는 수집 보고에 남긴다.
    broken 이면 실패해서 덜 받은 것이라 수집이 실패(종료 코드 1)로 끝난다."""

    def __init__(self, jobs: Iterable[Job], why: str, broken: bool = False) -> None:
        super().__init__(jobs)
        self.why = why
        self.broken = broken


def partial(jobs: List[Job], failed: Optional[BaseException] = None, *notes: str) -> List[Job]:
    """중간에 실패했거나(failed) 덜 받은 까닭(notes: 쪽수 상한·요청 제한 등)이 있으면 Partial, 아니면 그대로."""
    why = ([f"{describe(failed)} — 받은 것까지만 씀"] if failed else []) + [n for n in notes if n]
    broken = failed is not None and not isinstance(failed, RateLimited)
    return Partial(jobs, "; ".join(why), broken) if why else jobs


def cut_note(board: str, cuts: Sequence[Tuple[str, int, Optional[int]]]) -> str:
    """쪽수 상한 때문에 덜 받은 검색어 (검색어, 받은 수, 총건수) → 보고 글. 덜 받은 것이 없으면 빈 글."""
    if not cuts:
        return ""
    each = ", ".join(f"'{kw}' {total}건 중 {got}건" if total is not None else f"'{kw}' {got}건(총건수를 못 읽음, 더 있을 수 있음)"
                     for kw, got, total in cuts)
    return f"{each}만 받음 — 더 받으려면 sources.yaml boards.{board}.max_pages 를 늘림"


CAREERS = ("신입", "경력", "전체")


def board_career(cfg: dict, board: str) -> str:
    """sources.yaml boards.<board>.career. 없으면 경력."""
    v = cfg.get("career", "경력")
    if v not in CAREERS:
        raise ValueError(f"sources.yaml boards.{board}.career 는 {' | '.join(CAREERS)} 중 하나: {v!r}")
    return v


def max_pages(cfg: dict, where: str, default: int) -> int:
    """sources.yaml 의 <where>.max_pages. 없으면 default."""
    v = cfg.get("max_pages", default)
    if type(v) is not int or v < 1:          # true 는 int 의 하위 타입이라 type 으로 본다
        raise ValueError(f"sources.yaml {where}.max_pages 는 1 이상의 정수여야 함: {v!r}")
    return v


def config_list(cfg: dict, key: str, default: Sequence = ()) -> list:
    """sources.yaml 의 목록 값. 하나만 적은 값(keywords: 백엔드, job_ids: 678)은 글자마다 돌지 않게 한 칸짜리 목록으로 본다."""
    v = cfg.get(key)
    if v is None:
        return list(default)
    if v == "":
        return []
    return [v] if isinstance(v, (str, int)) else list(v)


def html_text(s: Optional[str]) -> str:
    if not s:
        return ""
    s = html.unescape(s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>|</div>", "\n", s)
    s = re.sub(r"(?i)<li[^>]*>", "• ", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("\r", "")
    return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t\xa0]+", " ", s)).strip()


IMAGE_BODY = "## 본문 이미지 (글자가 거의 없어 이미지를 읽어야 판정할 수 있음)"


def html_body(s: Optional[str]) -> str:
    """공고 본문 HTML → 글. 글자가 거의 없고 이미지만 있는 본문(사람인·나인하이어의 통이미지 공고)은
    이미지 주소를 덧붙여, 빈 본문으로 보여 판정 없이 남지 않게 한다."""
    text = html_text(re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", "", s or ""))
    imgs = list(dict.fromkeys(re.findall(r"""(?i)<img\b[^>]*?\bsrc=["']([^"']+)["']""", s or "")))
    if imgs and len(re.findall(r"[0-9A-Za-z가-힣]", text)) < 200:
        text += "\n\n" + IMAGE_BODY + "\n" + "\n".join(html.unescape(u) for u in imgs)
    return text


# ── 공고 ──────────────────────────────────────────────
@dataclass
class Job:
    source: str          # wanted / jumpit / greenhouse:daangn / toss / nhn / kakao / greetinghr:kurly
    id: str
    url: str
    company: str
    title: str
    location: str = ""
    posted_at: str = ""
    closes_at: str = ""
    text: str = ""       # 자격요건·우대·주요업무 본문 (없으면 detail 로 채운다)
    extra: dict = field(default_factory=dict)


def _norm_raw(s: str) -> str:
    return re.sub(r"\(.*?\)|㈜|주식회사|\s+", "", s or "").lower()


_ALIAS: Optional[Dict[str, str]] = None


def _aliases() -> Dict[str, str]:
    """sources.yaml company_aliases: {대표 이름: [다른 표기, …]} → 정규화 이름 → 대표 이름."""
    global _ALIAS
    if _ALIAS is None:
        alias = {}   # 다 채운 뒤에 넣는다 (수집 스레드가 채우는 중인 빈 dict 를 읽지 않게)
        for canon, names in (load_yaml(P["sources"]).get("company_aliases") or {}).items():
            for n in [canon] + list(names or []):
                alias[_norm_raw(n)] = _norm_raw(canon)
        _ALIAS = alias
    return _ALIAS


def norm_company(s: str) -> str:
    """회사 이름 비교용. 별칭 → 괄호 안 이름 → 공백으로 나눈 조각 순서로 대표 이름을 찾는다.
    예: "Ganada" → 가나다, "Toss Payments(토스페이먼츠)" → 토스페이먼츠, "TVING 티빙" → 티빙"""
    a = _aliases()
    raw = _norm_raw(s)
    if raw in a:
        return a[raw]
    for part in re.findall(r"\((.*?)\)", s or "") + (s or "").split():
        if _norm_raw(part) in a:
            return a[_norm_raw(part)]
    return raw


def load_yaml(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


# ── 필터 ──────────────────────────────────────────────
def _kw_hit(kw: str, title: str) -> bool:
    """title-keywords 규칙: 'word:X' 는 단어 단위, 2~3자 영문은 단어 단위, 그 외는 부분 문자열."""
    t = title.lower()
    if kw.startswith("word:") or re.fullmatch(r"[A-Za-z]{2,3}", kw.strip()):
        w = kw[5:] if kw.startswith("word:") else kw.strip()
        return re.search(rf"(?<![a-z]){re.escape(w.lower())}(?![a-z])", t) is not None
    return kw.lower() in t


def title_ok(title: str, tf: dict) -> Optional[str]:
    """통과면 None, 아니면 제외 사유."""
    def has(words: Optional[Sequence[str]]) -> bool:
        return any(_kw_hit(k, title) for k in words or [])

    def words_of(v: Any) -> List[str]:
        v = [] if v is None else [v] if isinstance(v, str) else v
        if not isinstance(v, list) or not all(isinstance(k, str) and k.strip() for k in v):   # 빈 낱말은 모든 제목에 걸린다
            raise ValueError("sources.yaml title_filter.negative_unless: words·unless 는 낱말 목록이어야 합니다")
        return v

    if has(tf.get("negative")):
        return "skipped_title"
    # 겸직·병기 제목(프론트엔드/백엔드, 신입/경력)은 내 쪽 말(unless)이 있으면 남긴다
    groups = tf.get("negative_unless") or []
    if not isinstance(groups, list) or not all(isinstance(g, dict) for g in groups):
        raise ValueError("sources.yaml title_filter.negative_unless: { words: [...], unless: [...] } 의 목록이어야 합니다")
    pairs = [(words_of(g.get("words")), words_of(g.get("unless"))) for g in groups]   # 걸리지 않는 묶음의 모양도 본다
    if any(has(words) and not has(unless) for words, unless in pairs):
        return "skipped_title"
    if tf.get("positive") and not any(_kw_hit(k, title) for k in tf["positive"]):
        return "skipped_title"
    return None


def location_check(loc: str, lf: dict) -> str:
    """'ok' / 'block' / 'unknown'."""
    l = (loc or "").lower()
    if any(k.lower() in l for k in lf.get("always_allow", [])):
        return "ok"
    if any(k.lower() in l for k in lf.get("block", [])):
        return "block"
    if any(k.lower() in l for k in lf.get("allow", [])):
        return "ok"
    return "unknown"


def career_check(career: Optional[Sequence[Any]], cf: dict) -> Optional[str]:
    """(최소, 최대) 연차가 있을 때만 판정. sources.yaml career_filter. 값이 없으면 통과."""
    if not cf or not career or career[0] in (None, ""):
        return None
    try:
        lo = int(career[0] or 0)
        hi = int(career[1]) if career[1] not in (None, "", 0, "0") else 100
    except (TypeError, ValueError):
        return None
    if "exclude_if_max_below" in cf and hi < cf["exclude_if_max_below"]:
        return "skipped_career"
    if "exclude_if_min_at_least" in cf and lo >= cf["exclude_if_min_at_least"]:
        return "skipped_career"
    return None


LANGS = ["Java", "Kotlin", "Python", "Go", "Golang", "C#", "C++", "Node", "TypeScript", "Ruby", "PHP", "Scala", "Rust"]
_REQ = re.compile(r"(필요해요|필요합니다|있어야|필수|능숙하신|능숙한 분|요구|이상인 분|하신 분|required|must)")
_PREF = re.compile(r"(좋아요|좋습니다|우대|더 좋|이면 좋|plus|preferred|nice to have)")


def stack_hint(text: str) -> str:
    """자격요건 문장에서 언어 언급을 필수/우대로 나눈 힌트. 거르지 않는다 — 판정은 evaluate/1차 선별에서."""
    req: set[str] = set()
    pref: set[str] = set()
    for sent in re.split(r"[\n•·]|(?<=[.!?요다])\s", text or ""):
        langs = [x for x in LANGS if re.search(rf"(?<![A-Za-z]){re.escape(x)}(?![A-Za-z#+])", sent)]
        if not langs:
            continue
        (pref if _PREF.search(sent) else req if _REQ.search(sent) else pref).update(langs)
    req -= {"Golang"}
    parts = []
    if req:
        parts.append("필수 추정 " + "/".join(sorted(req)))
    if pref - req:
        parts.append("우대·언급 " + "/".join(sorted(pref - req)))
    return "; ".join(parts) or "언어 언급 없음"


# ── 파일 ──────────────────────────────────────────────
def read_history() -> List[HistoryRow]:
    if not os.path.exists(P["history"]):
        return []
    rows: List[HistoryRow] = []
    with open(P["history"], encoding="utf-8") as f:
        head = f.readline().rstrip("\n").split("\t")
        for line in f:
            v = line.rstrip("\n").split("\t")
            rows.append(cast(HistoryRow, dict(zip(head, v + [""] * (len(head) - len(v))))))
    return rows


def append_history(rows: List[HistoryRow]) -> None:
    new = not os.path.exists(P["history"])
    with open(P["history"], "a", encoding="utf-8") as f:
        if new:
            f.write("\t".join(HISTORY_COLS) + "\n")
        for r in rows:
            f.write("\t".join(str(r.get(c, "")).replace("\t", " ").replace("\n", " ") for c in HISTORY_COLS) + "\n")


def read_text(path: str) -> str:
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as f:
        return f.read()


def write_text(path: str, s: str) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(s)
    os.replace(tmp, path)    # 중간에 끊겨도 원본이 반쯤 쓰이지 않게


URL_RE = re.compile(r"https?://[^\s|)>\];,]+")


def pipeline_urls() -> set:
    return set(URL_RE.findall(read_text(P["pipeline"])))


# 회사 이름이 아니라 법인 형태 표기. 괄호 안 조각을 회사 후보로 볼 때 뺀다 ("(주)가나" 의 "주")
_LEGAL = {"주", "유", "재", "사", "합", "주식회사", "유한회사", "유한책임회사", "합자회사", "합명회사", "재단법인", "사단법인"}


def _companies(company: str) -> set:
    """회사 이름 후보들. 괄호 안·밖 표기와 "A - B" 를 모두 후보로 ("에이비일팔공(AB180)" ↔ "AB180")."""
    s = company or ""
    parts = re.findall(r"\((.*?)\)", s) + re.split(r"\s+[-–|/]\s+", re.sub(r"\(.*?\)", "", s))   # "AB180 - 에이비일팔공" (LinkedIn)
    cos = {norm_company(s)} | {c for c in map(norm_company, parts) if len(c) > 1 and c not in _LEGAL}
    cos.discard("")
    return cos


def _title(t: str) -> str:
    """비교용 포지션. 기호·공백과 '채용·모집·영입'을 떼고 '개발자'는 '개발'로 ("백엔드 개발(3년)" ↔ "백엔드 개발자(3년)").
    <span> 은 예전에 받은 점핏 제목에 남아 있다 (#99)."""
    return re.sub(r"[^0-9a-z가-힣]", "", re.sub(r"</?span[^>]*>|채용|모집|영입", "", (t or "").lower())).replace("개발자", "개발")


def _strip_tag(company: str, title: str, cos: set) -> str:
    """맨 앞 [회사명] 꼬리표를 뗀 제목."""
    t = title or ""
    m = re.match(r"\s*\[([^\]]+)\]\s*", t)
    if m and (norm_company(m.group(1)) in cos or _norm_raw(m.group(1)) in _norm_raw(company)):
        t = t[m.end():]
    return t


def dup_keys(company: str, title: str) -> set:
    """같은 공고를 다른 사이트에서 만났는지 보는 (회사, 포지션) 키들.
    회사는 괄호 안·밖 표기를 모두 후보로 (법인 형태 표기는 빼고). 포지션은 _title 로 맞추고 맨 앞 [회사명] 꼬리표만 뗀다
    — 괄호 안 팀 이름은 남겨 다른 공고가 합쳐지지 않게."""
    cos = _companies(company)
    t = _title(_strip_tag(company, title, cos))
    return {(c, t) for c in cos}


class NearKey(NamedTuple):
    """near_dup 비교용 공고 열쇠."""
    companies: Set[str]   # 회사 이름 후보 (_companies)
    title: str            # 비교용 포지션 (_title)
    site: str             # 호스트 (점핏·사람인처럼 등록 도메인이 같아도 다른 사이트)


_GENERIC_TAG = re.compile(r"경력|신입|채용|모집|전형|정규|계약|인턴|계열사|급구|긴급|공동체|\d")


def near_key(company: str, title: str, url: str) -> NearKey:
    """제목 맨 앞 [꼬리표]가 회사·브랜드 이름이면 회사 후보로 본다: 리멤버·사람인은 법인 이름 옆에 서비스·계열사 이름을
    꼬리표로 붙인다 ("(주)비바리퍼블리카 | [토스뱅크] ML Backend Engineer" ↔ "토스뱅크 | ML Backend Engineer")."""
    cos = _companies(company)
    t = _strip_tag(company, title, cos)
    m = re.match(r"\s*\[([^\]]+)\]\s*", t)
    if m and not _GENERIC_TAG.search(m.group(1)):
        cos = cos | _companies(m.group(1))
        t = t[m.end():]
    return NearKey(cos, _title(t), urlsplit(url).netloc.lower().removeprefix("www."))


def near_dup(a: NearKey, b: NearKey) -> float:
    """dup_keys 로는 다르지만 같은 공고일 수 있는 정도 (0 = 아님). 다른 사이트끼리만 보고, 거르지 않고 표시만 한다.
    같은 회사면 포지션 유사도 0.9 이상 ("[경력] Backend Engineer (빗썸페이)" ↔ "Backend Engineer (빗썸페이)"),
    다른 회사면 포지션이 같고 회사 이름 앞 두 글자가 같을 때 (계열사 "토스" ↔ "토스페이먼츠", 바뀐 이름 "나무기술" ↔ "나무에이엑스").
    기준은 대기함 948줄에서 잰 값: 0.85 로 내리면 같은 회사의 다른 포지션(Staff ↔ Senior Staff)이 크게 는다."""
    (ca, ta, sa), (cb, tb, sb) = a, b
    if sa == sb or not ta or not tb:
        return 0
    if ca & cb:
        r = difflib.SequenceMatcher(None, ta, tb).ratio()
        return r if r >= 0.9 else 0
    return 1 if ta == tb and any(len(x) > 1 and x[:2] == y[:2] for x in ca for y in cb) else 0


class PipelineRow(NamedTuple):
    """pipeline.md 체크리스트 한 줄 ("- [ ] 주소 | 회사 | 포지션 | …"). 칸 수와 셋째 칸 뒤의 뜻은 섹션마다 다르다."""
    section: str        # 이 줄이 든 "## " 제목 줄 (앞이면 "")
    mark: str           # 체크 상자 안 글자: " " 선별 전·대기, "x" 제외, "-" 지원함
    url: str            # 첫 칸의 주소 (없으면 "")
    cells: List[str]    # " | " 로 나눈 칸. 0 은 체크 상자를 뗀 첫 칸
    line: str

    def cell(self, i: int) -> str:
        return self.cells[i] if len(self.cells) > i else ""

    @property
    def company(self) -> str:
        return self.cell(1)

    @property
    def title(self) -> str:
        return self.cell(2)


def read_pipeline(md: Optional[str] = None) -> List[PipelineRow]:
    """pipeline.md (또는 주어진 글) 의 체크리스트 줄. 칸을 읽는 곳은 모두 여기를 거친다."""
    rows, sec = [], ""
    for line in (read_text(P["pipeline"]) if md is None else md).split("\n"):
        if line.startswith("## "):
            sec = line.strip()
            continue
        m = re.match(r"\s*- \[(.)\]", line)
        if m:
            c = [x.strip() for x in line[m.end():].split(" | ")]
            u = URL_RE.search(c[0])
            rows.append(PipelineRow(sec, m.group(1), u.group(0) if u else "", c, line))
    return rows


def pipeline_rows() -> List[tuple]:
    """pipeline.md 체크리스트 줄의 (URL, 회사, 포지션)."""
    return [(r.url, r.company, r.title) for r in read_pipeline() if len(r.cells) > 2]


def pipeline_keys(open_only: bool = False) -> set:
    """pipeline.md 체크리스트 줄의 (회사, 포지션). 다른 사이트에 같은 공고가 올라온 경우를 거른다.
    open_only 면 "## 마감 확인" 줄은 빼서, 한 사이트에서 내려간 공고의 다른 사이트 사본이 걸러지지 않게 한다."""
    return {k for r in read_pipeline() if len(r.cells) > 2 and not (open_only and r.section.startswith("## 마감 확인"))
            for k in dup_keys(r.company, r.title)}


def insert_under(md: str, header: str, lines: List[str], before: Optional[str] = None) -> str:
    """header 섹션 맨 위에 lines 를 넣는다. 섹션이 없으면 before 섹션 앞(없으면 끝)에 만든다."""
    block = "\n".join(lines)
    m = re.search(rf"^{re.escape(header)}.*$", md, re.M)      # "## 지원 완료 — 재지원 쿨다운 (6개월)" 처럼 뒤에 붙은 말 허용
    if m:
        return md[:m.end()] + "\n\n" + block + md[m.end():]
    sec = f"{header}\n\n{block}\n\n"
    b = re.search(rf"^{re.escape(before)}", md, re.M) if before else None
    if b:
        return md[:b.start()] + sec + md[b.start():]
    return md.rstrip() + "\n\n" + sec


def move_line(md: str, url: str, header: str, suffix: str, before: Optional[str] = None) -> str:
    """url 이 든 체크리스트 줄을 header 섹션으로 옮기고 상태 표시를 [-] 로 바꾼다."""
    out, moved = [], None
    for line in md.split("\n"):
        if moved is None and url in line and line.lstrip().startswith("- ["):
            moved = re.sub(r"^(\s*)- \[.\]", r"\1- [-]", line) + f" | {suffix}"
            continue
        out.append(line)
    if moved is None:
        return md
    return insert_under("\n".join(out), header, [moved], before)


# ── 지원 현황 ──────────────────────────────────────────
STATES = ["평가함", "지원함", "서류합격", "면접", "최종합격", "입사", "불합격", "포기", "제외"]
TRACKER_HEAD = "| # | 날짜 | 회사 | 포지션 | 점수 | 상태 | PDF | 평가 | 메모 |"


class TrackerRow(TypedDict):
    """tracker.md 표 한 줄 (TRACKER_HEAD). raw 는 읽은 줄 그대로."""
    num: int
    date: str
    company: str
    role: str
    score: str
    state: str
    pdf: str
    eval: str
    memo: str
    raw: str


def read_tracker() -> List[TrackerRow]:
    rows: List[TrackerRow] = []
    for line in read_text(P["tracker"]).split("\n"):
        if not re.match(r"\|\s*\d+\s*\|", line):
            continue
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        rows.append(TrackerRow(num=int(c[0]), date=c[1], company=c[2], role=c[3], score=c[4], state=c[5],
                               pdf=c[6], eval=c[7], memo="|".join(c[8:]).strip(), raw=line))
    return rows


def tracker_line(r: TrackerRow) -> str:
    return (f"| {r['num']} | {r['date']} | {r['company']} | {r['role']} | {r['score']} | {r['state']} | "
            f"{r['pdf']} | {r['eval']} | {r['memo']} |")


def cooldown_companies(reapply_days: int) -> Dict[str, str]:
    """지원 이후 reapply_days 가 지나지 않은 회사 → 쿨다운 종료일."""
    out = {}
    for r in read_tracker():
        if r["state"] in ("지원함", "서류합격", "면접", "불합격") and "쿨다운 제외" not in r["memo"]:   # 다른 직무 재지원이 되는지 확인 중인 회사
            try:
                d = datetime.strptime(r["date"], "%Y-%m-%d").date()
            except ValueError:
                continue
            end = date.fromordinal(d.toordinal() + reapply_days)
            if end >= date.today():
                for name in re.split(r"[()]", r["company"]):
                    if name.strip():
                        out[norm_company(name)] = end.isoformat()
    return out


def blacklist_companies() -> set:
    out = set()
    for line in read_text(P["blacklist"]).split("\n"):
        m = re.match(r"\|\s*([^|]+?)\s*\|\s*\d{4}-", line)
        if m:
            out.add(norm_company(m.group(1)))
    return out


def company_in(company: str, names: Iterable[str], exact: bool = False) -> Optional[str]:
    """exact=True 면 정규화한 이름이 같을 때만 (쿨다운: '가나다증권' 지원이 '가나다' 공고까지 막지 않게)."""
    n = norm_company(company)
    for x in names:
        if x and (x == n if exact else (x in n or n in x)):
            return x
    return None
