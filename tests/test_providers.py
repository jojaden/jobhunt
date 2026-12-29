# -*- coding: utf-8 -*-
"""공급원(scripts/providers) 고정 응답 테스트. 공급원마다 tests/fixtures/providers/<이름>.json.

고정 응답 파일 형식 (회사·공고 내용은 가상, 구조는 실제 응답과 같게):
  {"cases": [{
     "name": "무엇을 확인하는지",
     "cfg": {...},                              collect 에 넘길 설정 (sources.yaml 항목과 같은 꼴)
     "responses": {"<주소>": {"status": 200, "json"|"next_data"|"html": ...} 또는 [차례로 돌려줄 응답, ...]},
     "jobs": [{"<Job 필드>": 값, "text_has": [...], "text_lacks": [...]}],   collect 결과 (순서·개수까지)
     "error": "ShapeError",                     collect 가 이 오류를 내야 함 (jobs 대신)
     "detail": {"<id>": {"has": [...], "lacks": [...], "job": {detail 뒤 Job 필드}}},
     "alive": [["<공고 주소>", true | false | null]],
     "handles": [["<주소>", true | false]]
  }]}
요청마다 응답을 처음부터 다시 돌려준다 (collect · detail 하나 · alive 하나가 각각 따로).
"""
import dataclasses
import json
import os
import time
from datetime import datetime, timedelta, timezone
import unittest
import urllib.parse

from support import FIXTURES, K, load_fixture, providers, replay

import alive

NAMES = sorted(m.__name__.split(".")[-1] for m in providers.ALL)


def _plain(v):
    return json.loads(json.dumps(v, ensure_ascii=False))       # 튜플 → 목록 (JSON 기대값과 비교)


class ProviderFixtures(unittest.TestCase):
    maxDiff = None

    def test_every_provider_has_fixture(self):
        have = sorted(f[:-5] for f in os.listdir(os.path.join(FIXTURES, "providers")) if f.endswith(".json"))
        self.assertEqual(have, NAMES, "공급원마다 tests/fixtures/providers/<이름>.json 이 있어야 한다")

    def check_job(self, job, want: dict):
        got = _plain(dataclasses.asdict(job))
        for k, v in want.items():
            if k == "text_has":
                for s in v:
                    self.assertIn(s, job.text)
            elif k == "text_lacks":
                for s in v:
                    self.assertNotIn(s, job.text)
            elif k == "extra":
                self.assertEqual({x: got["extra"].get(x) for x in v}, v)
            else:
                self.assertEqual(got[k], v, f"Job.{k}")

    def run_case(self, mod, case: dict):
        res = case["responses"]
        jobs = []
        if "error" in case:
            with replay(res), self.assertRaises(getattr(K, case["error"])):
                mod.collect(case["cfg"])
        elif "jobs" in case:
            with replay(res):
                jobs = mod.collect(case["cfg"])
            self.assertEqual(len(jobs), len(case["jobs"]), [j.id for j in jobs])
            for job, want in zip(jobs, case["jobs"]):
                with self.subTest(job=job.id):
                    self.check_job(job, want)
        for jid, want in (case.get("detail") or {}).items():
            with self.subTest(detail=jid):
                job = next(j for j in jobs if str(j.id) == jid)
                with replay(res):
                    text = mod.detail(job)
                for s in want.get("has", []):
                    self.assertIn(s, text)
                for s in want.get("lacks", []):
                    self.assertNotIn(s, text)
                self.check_job(job, want.get("job") or {})
        for url, want in case.get("alive") or []:
            with self.subTest(alive=url), replay(res):
                self.assertIs(mod.alive(url), want)
        for url, want in case.get("handles") or []:
            with self.subTest(handles=url):
                self.assertIs(mod.handles(url), want)


def _make(name):
    def test(self):
        mod = getattr(providers, name)
        for case in load_fixture("providers", f"{name}.json")["cases"]:
            with self.subTest(case=case["name"]):
                self.run_case(mod, case)
    return test


for _n in NAMES:
    if os.path.exists(os.path.join(FIXTURES, "providers", f"{_n}.json")):
        setattr(ProviderFixtures, f"test_{_n}", _make(_n))


class GreetinghrSeen(unittest.TestCase):
    def test_links_skip_seen(self):
        """홈페이지 링크 방식: cfg 의 seen_urls(scan.py 가 넘김)에 있는 공고는 상세를 받지 않고 건너뛴다."""
        case = next(c for c in load_fixture("providers", "greetinghr.json")["cases"] if "링크" in c["name"])
        seen_url = "https://rabaso.career.greetinghr.com/ko/o/201"
        responses = {u: r for u, r in case["responses"].items() if u != seen_url}
        with replay(responses) as fake:
            jobs = providers.greetinghr.collect(dict(case["cfg"], seen_urls=frozenset([seen_url])))
        self.assertNotIn(seen_url, [u for u, _ in fake.calls])
        self.assertNotIn(seen_url, [j.url for j in jobs])


class LinkedinRateLimit(unittest.TestCase):
    def test_partial_on_429(self):
        """429 가 두 번 나면 그 키워드는 멈추고, 받은 공고와 멈춘 곳을 Partial 로 돌려준다."""
        case = next(c for c in load_fixture("providers", "linkedin.json")["cases"] if c["name"].startswith("검색 카드"))
        first = next(iter(case["responses"]))
        nxt = first.replace("keywords=backend", "keywords=server")
        responses = dict(case["responses"], **{nxt: {"status": 429, "html": ""}})
        saved, providers.linkedin.time.sleep = providers.linkedin.time.sleep, lambda s: None
        try:
            with replay(responses):
                jobs = providers.linkedin.collect(dict(case["cfg"], keywords=["backend", "server"], max_pages=1))
        finally:
            providers.linkedin.time.sleep = saved
        self.assertIsInstance(jobs, K.Partial)
        self.assertEqual(len(jobs), len(case["jobs"]))
        self.assertIn("'server' 1쪽부터", jobs.why)


class RememberCategories(unittest.TestCase):
    URL = "https://career-api.rememberapp.co.kr/job_postings/search"

    def page(self, cats):
        return {"json": {"data": [{"id": 1, "title": "백엔드", "job_category_ids": cats, "organization": {"name": "가나다"}}],
                         "meta": {"total_pages": 1}}}

    def test_categories(self):
        """직군으로 찾는다. 키워드가 있으면 키워드마다 직군과 함께."""
        with replay({self.URL: self.page([310, 312])}) as fake:
            self.assertEqual(len(providers.remember.collect({"job_category_ids": [310, 323]})), 1)
            providers.remember.collect({"job_category_ids": [310], "keywords": ["Go", "서버"]})
        sent = [json.loads(d)["search"] for _, d in fake.calls]
        self.assertEqual(sent, [{"job_category_ids": [310, 323]},
                                {"job_category_ids": [310], "keywords": ["Go"]}, {"job_category_ids": [310], "keywords": ["서버"]}])

    def test_unknown_category(self):
        """모르는 직군 번호는 전체 공고가 나와서, 받은 공고에 그 직군이 없으면 멈춘다."""
        with replay({self.URL: self.page([161])}), self.assertRaisesRegex(ValueError, "직군 번호"):
            providers.remember.collect({"job_category_ids": [99999]})

    def test_neighbor_categories(self):
        """검색이 가까운 직군까지 넓혀 찾아, 찾은 직군이 없는 공고가 섞여도 첫 쪽의 절반 이상이 맞으면 받는다."""
        def mixed(cats_list, pages):
            return {"json": {"data": [{"id": i, "title": "백엔드", "job_category_ids": c, "organization": {"name": "가나다"}}
                                      for i, c in cats_list], "meta": {"total_pages": pages}}}
        first = mixed([(1, [326]), (2, [310]), (3, [323])], 2)
        second = mixed([(4, [333])], 2)
        with replay({self.URL: [first, second]}):
            self.assertEqual(len(providers.remember.collect({"job_category_ids": [310, 323]})), 4)

    def test_partial_on_429(self):
        """429 가 나면 그 검색은 멈추고, 받은 공고와 멈춘 곳을 Partial 로 돌려준다 (형식 변경으로 보고하지 않음)."""
        first = {"json": dict(self.page([310])["json"], meta={"total_pages": 3})}
        with replay({self.URL: [first, {"status": 429, "html": ""}]}):
            jobs = providers.remember.collect({"job_category_ids": [310]})
        self.assertIsInstance(jobs, K.Partial)
        self.assertEqual([j.id for j in jobs], ["1"])
        self.assertIn("'직군' 2쪽부터", jobs.why)


def _saramin_page(ids, total=None):
    blocks = "".join(f'<div class="item_recruit" value="{i}"><h2 class="job_tit"><a title="백엔드 {i}"></a></h2>'
                     f'<strong class="corp_name"><a>가나다랩</a></strong></div>' for i in ids)
    head = f'<span class="cnt_result">총 {total:,}건</span>' if total is not None else ""
    return {"html": head + blocks + ("" if ids else "검색결과가 없습니다")}


class Saramin(unittest.TestCase):
    URL = "https://www.saramin.co.kr/zf_user/search/recruit?searchword=go&recruitPageCount=100{}&sort=reg_dt"

    def collect(self, responses, **cfg):
        with replay(responses) as fake:
            jobs = providers.saramin.collect(dict(keywords=["go"], **cfg))
        return jobs, [u for u, _ in fake.calls]

    def test_default_one_page_with_warning(self):
        """설정이 없으면 예전과 같은 요청 하나(경력, 100건)를 보내고, 총건수보다 덜 받으면 알린다."""
        url = self.URL.format("&exp_cd=2")
        jobs, calls = self.collect({url: _saramin_page(range(100), 1531)})
        self.assertEqual(calls, [url])
        self.assertIsInstance(jobs, K.Partial)
        self.assertIn("'go' 1531건 중 100건", jobs.why)
        self.assertIn("boards.saramin.max_pages", jobs.why)

    def test_pages_stop_at_total(self):
        """max_pages 안에서 총건수만큼만 받는다 (끝을 넘겨 요청하면 다른 목록이 온다)."""
        url = self.URL.format("&exp_cd=2")
        jobs, calls = self.collect({url: _saramin_page(range(100), 150),
                                    url + "&recruitPage=2": _saramin_page(range(100, 150), 150)}, max_pages=5)
        self.assertEqual((len(jobs), len(calls)), (150, 2))
        self.assertNotIsInstance(jobs, K.Partial)

    def test_unreadable_total_stops_after_first_page(self):
        """총건수를 못 읽으면 끝을 알 수 없어(넘겨 요청하면 다른 목록이 온다) 1쪽에서 멈추고 알린다."""
        url = self.URL.format("&exp_cd=2")
        jobs, calls = self.collect({url: _saramin_page(range(100))}, max_pages=3)
        self.assertEqual((len(jobs), calls), (100, [url]))
        self.assertIn("'go' 총건수를 못 읽어 1쪽만 받음", jobs.why)
        self.assertNotIn("max_pages", jobs.why)          # 늘려도 더 받지 않는다
        self.assertFalse(jobs.broken)
        jobs, _ = self.collect({url: _saramin_page(range(30))}, max_pages=3)
        self.assertNotIsInstance(jobs, K.Partial)

    def test_career(self):
        for career, part in (("신입", "&exp_cd=1"), ("전체", ""), ("경력", "&exp_cd=2")):
            with self.subTest(career=career):
                jobs, calls = self.collect({self.URL.format(part): _saramin_page([1], 1)}, career=career)
                self.assertEqual(calls, [self.URL.format(part)])
        with self.assertRaisesRegex(ValueError, "boards.saramin.career"):
            providers.saramin.collect({"keywords": ["go"], "career": "인턴"})

    def test_later_page_blocked_keeps_jobs(self):
        url = self.URL.format("&exp_cd=2")
        jobs, _ = self.collect({url: _saramin_page(range(100), 300), url + "&recruitPage=2": {"status": 403}}, max_pages=3)
        self.assertIsInstance(jobs, K.Partial)
        self.assertEqual(len(jobs), 100)
        self.assertIn("차단됨", jobs.why)

    def test_first_page_blocked(self):
        with self.assertRaisesRegex(K.Blocked, "차단됨"), replay({self.URL.format("&exp_cd=2"): {"status": 403}}):
            providers.saramin.collect({"keywords": ["go"]})


class Jumpit(unittest.TestCase):
    URL = "https://jumpit-api.saramin.co.kr/api/positions?keyword=go&sort=reg_dt&page={}"

    def page(self, ids, total):
        return {"json": {"result": {"totalCount": total, "positions": [{"id": i, "title": "백엔드", "companyName": "가나다랩"} for i in ids]}}}

    def test_default_requests(self):
        """새 키가 없으면 예전과 같은 주소를, 쪽이 덜 찰 때까지 차례로 요청한다."""
        sizes = {1: range(16), 2: range(16, 32), 3: range(32, 40)}
        with replay({self.URL.format(n): self.page(ids, 40) for n, ids in sizes.items()}) as fake:
            providers.jumpit.collect({"keywords": ["go"]})
        self.assertEqual([u for u, _ in fake.calls], [self.URL.format(n) for n in (1, 2, 3)])

    def test_cap_warning(self):
        responses = {self.URL.format(1): self.page(range(16), 40), self.URL.format(2): self.page(range(16, 32), 40)}
        with replay(responses):
            jobs = providers.jumpit.collect({"keywords": ["go"], "max_pages": 2})
        self.assertIsInstance(jobs, K.Partial)
        self.assertIn("'go' 40건 중 32건", jobs.why)
        self.assertIn("boards.jumpit.max_pages", jobs.why)

    def test_all_received_no_warning(self):
        """마지막 쪽은 totalCount 가 0 이라 첫 쪽의 총건수로 본다."""
        responses = {self.URL.format(1): self.page(range(16), 20), self.URL.format(2): self.page(range(16, 20), 20)}
        with replay(responses):
            jobs = providers.jumpit.collect({"keywords": ["go"]})
        self.assertNotIsInstance(jobs, K.Partial)

    def test_later_page_fails_keeps_jobs(self):
        for status, text in ((403, "차단됨"), (429, "요청 제한"), (500, "HTTP 500")):
            with self.subTest(status=status), replay({self.URL.format(1): self.page(range(16), 40),
                                                      self.URL.format(2): {"status": status}}):
                jobs = providers.jumpit.collect({"keywords": ["go"]})
                self.assertEqual(len(jobs), 16)
                self.assertIn(text, jobs.why)


class Jobkorea(unittest.TestCase):
    URL = "https://www.jobkorea.co.kr/Search/?stext=go&careerType=2,4&Page_No={}"

    def setUp(self):
        self.case = load_fixture("providers", "jobkorea.json")["cases"][0]

    def page(self, ids, total, pages):
        jobs = {"pageSize": 20, "totalElements": total, "totalPages": pages,
                "content": [{"id": str(i), "title": "백엔드", "companyName": "가나다랩", "careerType": "2", "careerRange": 3} for i in ids]}
        return {"next_flight": [{"resultCount": total}, {"data": jobs}]}

    def test_cap_warning(self):
        with replay({self.URL.format(1): self.page(range(20), 90, 5), self.URL.format(2): self.page(range(20, 40), 90, 5)}):
            jobs = providers.jobkorea.collect({"keywords": ["go"], "max_pages": 2})
        self.assertIsInstance(jobs, K.Partial)
        self.assertIn("'go' 90건 중 40건", jobs.why)
        self.assertIn("boards.jobkorea.max_pages", jobs.why)

    def test_later_page_blocked_keeps_jobs(self):
        with replay({self.URL.format(1): self.page(range(20), 90, 5), self.URL.format(2): {"status": 403}}):
            jobs = providers.jobkorea.collect({"keywords": ["go"]})
        self.assertEqual(len(jobs), 20)
        self.assertIn("차단됨", jobs.why)

    def test_first_page_blocked(self):
        with self.assertRaisesRegex(K.Blocked, "차단됨"), replay({self.URL.format(1): {"status": 403}}):
            providers.jobkorea.collect({"keywords": ["go"]})

    def test_alive_unknown_state(self):
        """상태 값이 없거나 모르는 값이면 마감으로 읽지 않는다."""
        url = "https://www.jobkorea.co.kr/Recruit/GI_Read/1"
        for base in ({"jobHubId": "X1"}, {"jobHubId": "X1", "statusType": "RENAMED"}):
            page = {providers.jobkorea.READ.format(1): {"next_flight": [{"base": base}]}}
            with self.subTest(base=base), replay(page):
                self.assertIsNone(providers.jobkorea.alive(url))

    def test_broken_flight_is_shape_error(self):
        body = 'self.__next_f.push([1,"\\x41"])'
        with self.assertRaises(K.ShapeError), replay({self.URL.format(1): {"html": body}}):
            providers.jobkorea.collect({"keywords": ["go"]})

    def test_no_keywords(self):
        """검색어가 없으면 조용히 0건이 아니라 알린다."""
        with self.assertRaisesRegex(ValueError, "boards.jobkorea.keywords"):
            providers.jobkorea.collect({})

    def test_alive_reads_only_gi_read_numbers(self):
        """손으로 적은 옛 형식 주소(?Gno=)의 번호는 공고 번호인지 알 수 없어, 묻지 않고 마감으로 보지 않는다."""
        for url in ("https://www.jobkorea.co.kr/Recruit/GI_Read?Gno=50000001",
                    "http://www.jobkorea.co.kr/Recruit/GI_Read.asp?Gno=50000001",
                    "https://www.jobkorea.co.kr/Recruit/GI_Read/?Gno=50000001"):
            with self.subTest(url), replay({}) as fake:
                self.assertEqual(alive.check(url), (None, "판정 방법 없음"))
                self.assertEqual(fake.calls, [])
        read = providers.jobkorea.READ.format(50000001)
        with replay({read: {"status": 404}}):
            self.assertEqual(alive.check(read), (False, "jobkorea"))

    def test_url_matches_hand_logged(self):
        """손으로 기록해 둔 주소(검색어·위치 꼬리가 붙은 것 포함)와 같은 공고로 본다."""
        with replay(self.case["responses"]):
            url = providers.jobkorea.collect(self.case["cfg"])[0].url
        for logged in ("https://www.jobkorea.co.kr/Recruit/GI_Read/50000001",
                       "https://www.jobkorea.co.kr/Recruit/GI_Read/50000001?Oem_Code=C1&logpath=1&stext=go",
                       "https://m.jobkorea.co.kr/Recruit/GI_Read/50000001"):
            self.assertEqual(K.url_key(url), K.url_key(logged))


class JobkoreaDeadline(unittest.TestCase):
    """마감 시각은 컴퓨터의 시간대와 상관없이 같게 판정한다. 시간대를 안 적은 값은 한국 시각이다."""
    KST = timezone(timedelta(hours=9))

    def alive_at(self, hour, minute, end, state="POSTING", other=None, tz="UTC"):
        now = datetime(2026, 12, 29, hour, minute, tzinfo=self.KST).timestamp()

        class Fixed(datetime):
            @classmethod
            def now(cls, zone=None):
                return datetime.fromtimestamp(now, zone)

        base = {"jobHubId": "X1", "statusType": state, "post": {"postingEndAt": end},
                "overview": {"recruitment": {"applicationEndAt": other}}}
        page = {providers.jobkorea.READ.format(1): {"next_flight": [{"base": base}]}}
        saved, providers.jobkorea.datetime = providers.jobkorea.datetime, Fixed
        old = os.environ.get("TZ")
        os.environ["TZ"] = tz
        time.tzset()
        try:
            with replay(page):
                return providers.jobkorea.alive("https://www.jobkorea.co.kr/Recruit/GI_Read/1")
        finally:
            providers.jobkorea.datetime = saved
            os.environ.pop("TZ") if old is None else os.environ.__setitem__("TZ", old)
            time.tzset()

    def test_deadline_in_any_timezone(self):
        for tz in ("UTC", "Pacific/Auckland"):
            for end in ("2026-12-29T18:00:00", "2026-12-29T18:00:00+09:00", "2026-12-29T09:00:00Z",
                        "2026-12-29T18:00:00.1234567+09:00"):
                with self.subTest(tz=tz, end=end):
                    self.assertTrue(self.alive_at(17, 30, end, tz=tz))
                    self.assertFalse(self.alive_at(18, 30, end, tz=tz))

    def test_date_only_deadline_lasts_the_whole_day(self):
        for tz in ("UTC", "Pacific/Auckland"):
            with self.subTest(tz=tz):
                self.assertTrue(self.alive_at(23, 30, "2026-12-29", tz=tz))
                self.assertFalse(self.alive_at(0, 30, "2026-12-28", tz=tz))

    def test_unreadable_deadline_is_unknown(self):
        for end in ("채용시까지", 20261229):
            with self.subTest(end=end):
                self.assertIsNone(self.alive_at(12, 0, end))
                self.assertFalse(self.alive_at(12, 0, end, state="CLOSE"))
                self.assertFalse(self.alive_at(12, 0, end, other="2026-12-01T00:00:00+09:00"))


class CapsAndBlocks(unittest.TestCase):
    """총건수를 주는 곳(리멤버)과 다음 쪽만 주는 곳(원티드·링크드인)의 상한·차단."""
    WANTED = ("https://www.wanted.co.kr/api/chaos/navigation/v1/results?job_group_id=518&job_ids=872"
              "&country=kr&job_sort=job.latest_order&years=-1&locations=all&limit=30&offset=0")
    NEXT = "/api/chaos/navigation/v1/results?offset=30"
    LINKEDIN = ("https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords=go"
                "&location=Seoul%2C%20South%20Korea&f_TPR=r2592000&start={}")
    REMEMBER = RememberCategories.URL

    def wanted_page(self, nxt):
        item = {"id": 1, "company": {"name": "가나다랩"}, "position": "백엔드"}
        return {"json": {"data": [item], "links": {"next": nxt}}}

    def linkedin_page(self):
        cards = "".join(f'<div data-entity-urn="urn:li:jobPosting:{4000000000 + i}"></div>' for i in range(10))
        return {"html": cards}

    def remember_page(self):
        return {"json": {"data": [{"id": 1, "title": "백엔드", "organization": {"name": "가나다"}}],
                         "meta": {"total_count": 120, "total_pages": 3}}}

    def test_cap_warnings(self):
        with replay({self.WANTED: self.wanted_page(self.NEXT)}):
            jobs = providers.wanted.collect({"job_ids": [872], "max_pages": 1})
        self.assertIn("boards.wanted.max_pages", jobs.why)
        self.assertFalse(jobs.broken)
        with replay({self.LINKEDIN.format(0): self.linkedin_page()}):
            jobs = providers.linkedin.collect({"keywords": ["go"], "max_pages": 1})
        self.assertIn("boards.linkedin.max_pages", jobs.why)
        with replay({self.REMEMBER: self.remember_page()}):
            jobs = providers.remember.collect({"keywords": ["go"], "max_pages": 1})
        self.assertIn("'go' 120건 중 1건", jobs.why)
        self.assertIn("boards.remember.max_pages", jobs.why)

    def test_later_block_keeps_jobs(self):
        blocked = {"status": 403}
        for name, cfg, responses in (
                ("wanted", {"job_ids": [872]}, {self.WANTED: self.wanted_page(self.NEXT),
                                                "https://www.wanted.co.kr" + self.NEXT: blocked}),
                ("linkedin", {"keywords": ["go"]}, {self.LINKEDIN.format(0): self.linkedin_page(), self.LINKEDIN.format(10): blocked}),
                ("remember", {"keywords": ["go"]}, {self.REMEMBER: [self.remember_page(), blocked]})):
            with self.subTest(name), replay(responses):
                jobs = getattr(providers, name).collect(cfg)
                self.assertIsInstance(jobs, K.Partial)
                self.assertTrue(len(jobs))
                self.assertIn("차단됨", jobs.why)
                self.assertTrue(jobs.broken)

    def test_rate_limit_is_not_a_failure(self):
        limited = {"status": 429}
        second = self.LINKEDIN.format(0).replace("keywords=go", "keywords=java")
        for name, cfg, responses in (
                ("wanted", {"job_ids": [872]}, {self.WANTED: self.wanted_page(self.NEXT), "https://www.wanted.co.kr" + self.NEXT: limited}),
                ("remember", {"keywords": ["go"]}, {self.REMEMBER: [self.remember_page(), limited]})):
            with self.subTest(name), replay(responses):
                self.assertFalse(getattr(providers, name).collect(cfg).broken)
        saved, providers.linkedin.time.sleep = providers.linkedin.time.sleep, lambda s: None
        try:
            stopped = {self.LINKEDIN.format(0): self.linkedin_page(), self.LINKEDIN.format(10): limited}
            with replay(stopped):
                self.assertFalse(providers.linkedin.collect({"keywords": ["go"]}).broken)
            with replay(dict(stopped, **{second: {"status": 403}})):      # 429 로 멈춘 뒤 다른 검색어가 막히면 실패
                jobs = providers.linkedin.collect({"keywords": ["go", "java"]})
            self.assertTrue(jobs.broken)
            self.assertIn("429", jobs.why)
            self.assertIn("차단됨", jobs.why)
        finally:
            providers.linkedin.time.sleep = saved

    def test_first_block_raises(self):
        for name, cfg, url in (("wanted", {"job_ids": [872]}, self.WANTED), ("linkedin", {"keywords": ["go"]}, self.LINKEDIN.format(0)),
                               ("remember", {"keywords": ["go"]}, self.REMEMBER)):
            with self.subTest(name), replay({url: {"status": 403}}), self.assertRaises(K.Blocked):
                getattr(providers, name).collect(cfg)


class _Always(dict):
    """어느 주소든 같은 응답."""

    def __init__(self, response):
        super().__init__()
        self.response = response

    def get(self, key, default=None):
        return [self.response]


class EveryProviderBlocked(unittest.TestCase):
    def test_403_is_reported_as_blocked(self):
        """어느 공급원이든 목록이 403 이면 응답 형식 변경이 아니라 차단됨으로 올린다."""
        for mod in providers.ALL:
            name = mod.__name__.rsplit(".", 1)[-1]
            cfg = next(c for c in load_fixture("providers", f"{name}.json")["cases"] if c.get("jobs"))["cfg"]
            with self.subTest(name), replay({}) as fake:
                fake.queues = _Always({"status": 403})
                with self.assertRaisesRegex(K.Blocked, "차단됨"):
                    mod.collect(cfg)

    BASE = "https://careers.example/jobs"

    def htmllinks(self, *statuses):
        """공고 링크를 상태 값 수만큼 걸고, 쪽마다 그 상태를 돌려준다. (결과, 요청한 공고 번호)"""
        links = "".join(f'<a href="/jobs/{i}">x</a>' for i in range(1, len(statuses) + 1))
        responses = {self.BASE: {"html": f"<title>채용</title>{links}"}}
        for i, status in enumerate(statuses, 1):
            responses[f"{self.BASE}/{i}"] = {"status": status, "html": "<title>백엔드 개발자</title>"}
        cfg = {"careers_url": self.BASE, "links": r"/jobs/\d+", "name": "가나다랩"}
        with replay(responses) as fake:
            try:
                return providers.htmllinks.collect(cfg), [u.rsplit("/", 1)[1] for u, _ in fake.calls[1:]]
            except K.Blocked as e:
                return e, [u.rsplit("/", 1)[1] for u, _ in fake.calls[1:]]

    def test_htmllinks_one_refused_page_is_skipped(self):
        """공고 쪽 하나의 403 은 그 공고만 빼고, 주소를 알린다."""
        jobs, asked = self.htmllinks(403, 200, 200)
        self.assertEqual(([j.id for j in jobs], asked), (["2", "3"], ["1", "2", "3"]))
        self.assertFalse(jobs.broken)
        self.assertIn(f"{self.BASE}/1", jobs.why)
        self.assertIn("403", jobs.why)

    def test_htmllinks_two_refusals_in_a_row_stop(self):
        jobs, asked = self.htmllinks(403, 200, 403, 403, 200)
        self.assertEqual(([j.id for j in jobs], asked), (["2"], ["1", "2", "3", "4"]))
        self.assertTrue(jobs.broken)
        self.assertIn("차단됨", jobs.why)
        self.assertIn(f"{self.BASE}/1", jobs.why)

    def test_htmllinks_rate_limit_stops_at_once(self):
        jobs, asked = self.htmllinks(200, 429, 200)
        self.assertEqual(([j.id for j in jobs], asked), (["1"], ["1", "2"]))
        self.assertFalse(jobs.broken)
        self.assertIn("요청 제한", jobs.why)

    def test_htmllinks_nothing_received_raises(self):
        for statuses, count in (((403, 403, 200), 2), ((403, 404, 403), 3), ((429, 200), 1)):
            with self.subTest(statuses):
                error, asked = self.htmllinks(*statuses)
                self.assertIsInstance(error, K.Blocked)
                self.assertEqual(len(asked), count)


class LaterPageKeepsJobs(unittest.TestCase):
    """회사 채용 사이트도 다음 쪽이 막히면 받은 공고를 남긴다."""
    def check(self, mod, cfg, responses):
        with replay(responses):
            jobs = mod.collect(cfg)
        self.assertEqual(len(jobs), 1)
        self.assertIn("차단됨", jobs.why)
        self.assertTrue(jobs.broken)

    def test_kakao(self):
        api = providers.kakao.API
        first = {"json": {"totalPage": 2, "jobList": [{"realId": "P-1", "jobOfferTitle": "백엔드"}]}}
        self.check(providers.kakao, {}, {api.format(1): first, api.format(2): {"status": 403}})

    def test_woowa(self):
        url = providers.woowa.BASE + "/w1/recruits?page={}&size=50"
        first = {"json": {"data": {"totalPageNumber": 2, "list": [{"recruitNumber": "R1", "recruitName": "백엔드"}]}}}
        self.check(providers.woowa, {}, {url.format(0): first, url.format(1): {"status": 403}})

    def test_naver(self):
        cfg = next(c for c in load_fixture("providers", "naver.json")["cases"] if c.get("jobs"))["cfg"]
        url = f"https://{providers.naver._host(cfg['careers_url'])}/" + providers.naver.Q
        first = {"json": {"totalSize": 20, "list": [{"annoId": 1, "annoSubject": "백엔드"}]}}
        self.check(providers.naver, cfg, {url.format(0): first, url.format(10): {"status": 403}})

    def test_ninehire(self):
        url = providers.ninehire.API + "?companyId=c1&page={}&countPerPage=50&order=created_at_desc"
        first = {"json": {"count": 51, "results": [{"status": "in_progress", "recruitmentId": "r1", "addressKey": "a1", "title": "백엔드"}]}}
        self.check(providers.ninehire, {"careers_url": "https://ganadalab.ninehire.site", "company_id": "c1"},
                   {url.format(1): first, url.format(2): {"status": 403}})

    def test_jsonapi(self):
        api = "https://careers.example.com/api"
        cfg = {"name": "가나다랩", "careers_url": "https://careers.example.com",
               "jsonapi": {"list": api, "items": "items", "total": "total", "offset": "offset", "post": {"offset": 0},
                           "id": "id", "title": "title", "url": "https://careers.example.com/{id}"}}
        first = {"json": {"total": 2, "items": [{"id": 1, "title": "백엔드"}]}}
        self.check(providers.jsonapi, cfg, {api: [first, {"status": 403}]})

    def test_greetinghr_link_pages(self):
        """첫 화면 링크로 모을 때 한 공고가 거절되면 거기서 멈추고 앞의 공고는 남긴다."""
        base = "https://careers.example.com"
        links = [f"https://ganadalab.career.greetinghr.com/ko/o/{i}" for i in (1, 2)]
        nd = {"props": {"pageProps": {"dehydratedState": {"queries": [
            {"queryKey": ["getOpeningById"], "state": {"data": {"data": {"openingsInfo": {"status": "OPEN", "title": "백엔드"}}}}}]}}}}
        first = {"html": f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(nd)}</script>'}
        gone = {"status": 404}
        self.check(providers.greetinghr, {"careers_url": base + "/jobs"},
                   {base + "/ko/home": gone, base: gone, base + "/jobs": [gone, {"html": " ".join(links)}],
                    links[0]: first, links[1]: {"status": 403}})

    def test_greetinghr_failure_outlasts_rate_limit(self):
        """공고 하나가 형식 변경으로 실패한 뒤 429 로 멈춰도 실패로 남는다."""
        base = "https://careers.example.com"
        links = [f"https://ganadalab.career.greetinghr.com/ko/o/{i}" for i in (1, 2, 3)]
        nd = {"props": {"pageProps": {"dehydratedState": {"queries": [
            {"queryKey": ["getOpeningById"], "state": {"data": {"data": {"openingsInfo": {"status": "OPEN", "title": "백엔드"}}}}}]}}}}
        first = {"html": f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(nd)}</script>'}
        gone = {"status": 404}
        with replay({base + "/ko/home": gone, base: gone, base + "/jobs": [gone, {"html": " ".join(links)}],
                     links[0]: first, links[1]: {"html": "<html></html>"}, links[2]: {"status": 429}}):
            jobs = providers.greetinghr.collect({"careers_url": base + "/jobs"})
        self.assertEqual(len(jobs), 1)
        self.assertTrue(jobs.broken)

    def test_greetinghr_later_refusal_is_named(self):
        """공고 하나가 형식 변경으로 실패한 뒤 403 을 받으면 차단됨을 알린다."""
        base = "https://careers.example.com"
        links = [f"https://ganadalab.career.greetinghr.com/ko/o/{i}" for i in (1, 2, 3)]
        nd = {"props": {"pageProps": {"dehydratedState": {"queries": [
            {"queryKey": ["getOpeningById"], "state": {"data": {"data": {"openingsInfo": {"status": "OPEN", "title": "백엔드"}}}}}]}}}}
        first = {"html": f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(nd)}</script>'}
        gone = {"status": 404}
        with replay({base + "/ko/home": gone, base: gone, base + "/jobs": [gone, {"html": " ".join(links)}],
                     links[0]: first, links[1]: {"html": "<html></html>"}, links[2]: {"status": 403}}):
            jobs = providers.greetinghr.collect({"careers_url": base + "/jobs"})
        self.assertIn("차단됨", jobs.why)
        self.assertTrue(jobs.broken)

    def test_broken_json_on_later_page(self):
        """다음 쪽이 200 인데 JSON 이 아니어도(점검 화면·잘린 응답) 받은 공고는 남긴다."""
        url = providers.ninehire.API + "?companyId=c1&page={}&countPerPage=50&order=created_at_desc"
        first = {"json": {"count": 51, "results": [{"status": "in_progress", "recruitmentId": "r1", "addressKey": "a1", "title": "백엔드"}]}}
        api = "https://careers.example.com/api"
        cfg = {"name": "가나다랩", "careers_url": "https://careers.example.com",
               "jsonapi": {"list": api, "items": "items", "total": "total", "offset": "offset", "post": {"offset": 0},
                           "id": "id", "title": "title", "url": "https://careers.example.com/{id}"}}
        for mod, c, responses in (
                (providers.ninehire, {"careers_url": "https://ganadalab.ninehire.site", "company_id": "c1"},
                 {url.format(1): first, url.format(2): {"html": "<html>점검 중</html>"}}),
                (providers.jsonapi, cfg, {api: [{"json": {"total": 2, "items": [{"id": 1, "title": "백엔드"}]}}, {"html": '{"items": ['}]})):
            with self.subTest(mod.__name__), replay(responses):
                jobs = mod.collect(c)
                self.assertEqual(len(jobs), 1)
                self.assertIn("ShapeError", jobs.why)

    def test_later_shape_change_is_named(self):
        """중간 쪽의 형식 변경은 ⚠ 로 남아도 형식 변경(ShapeError)인 것이 보인다."""
        with replay({Jumpit.URL.format(1): Jumpit().page(range(16), 40), Jumpit.URL.format(2): {"json": {"result": {}}}}):
            jobs = providers.jumpit.collect({"keywords": ["go"]})
        self.assertIn("ShapeError", jobs.why)
        self.assertNotIn("다음 실행", jobs.why)


class SilentCaps(unittest.TestCase):
    """쪽수 상한에서 멈추면 알린다."""
    def test_kakao(self):
        api = providers.kakao.API
        first = {"json": {"totalPage": 3, "jobList": [{"realId": "P-1", "jobOfferTitle": "백엔드"}]}}
        with replay({api.format(1): first}):
            jobs = providers.kakao.collect({"max_pages": 1})
        self.assertIn("3쪽 중 1쪽", jobs.why)
        self.assertIn("max_pages", jobs.why)

    def test_nhn(self):
        item = {"id": 1, "name": "백엔드", "finishYn": "N", "postingYn": "Y", "applicationUseYn": "Y"}
        url = providers.nhn.API + "?page=0&size=100"
        with replay({url: {"json": {"totalCount": 130, "result": [item]}}}):
            jobs = providers.nhn.collect({})
        self.assertIn("130건 중 1건", jobs.why)


class ConfigValues(unittest.TestCase):
    """sources.yaml 에 적은 값의 확인: 잘못된 값은 요청 전에 키 이름을 알리고, 값 하나는 목록 하나로 본다."""
    PAGED = (("wanted", {}, "boards.wanted"), ("jumpit", {}, "boards.jumpit"), ("saramin", {"keywords": ["go"]}, "boards.saramin"),
             ("jobkorea", {"keywords": ["go"]}, "boards.jobkorea"), ("linkedin", {}, "boards.linkedin"), ("remember", {}, "boards.remember"),
             ("kakao", {"name": "가나다랩"}, "companies 의 '가나다랩'"))

    def test_bad_max_pages(self):
        for name, cfg, where in self.PAGED:
            for value in ("3", None, 0, -2, True, 1.5):
                with self.subTest(name=name, value=value), replay({}) as fake:
                    with self.assertRaisesRegex(ValueError, f"{where}.max_pages"):
                        getattr(providers, name).collect(dict(cfg, max_pages=value))
                    self.assertEqual(fake.calls, [])

    def test_empty_career(self):
        for name in ("saramin", "jobkorea"):
            for value in ("", 0, None, "인턴"):
                with self.subTest(name=name, value=value), replay({}) as fake:
                    with self.assertRaisesRegex(ValueError, f"boards.{name}.career 는"):
                        getattr(providers, name).collect({"keywords": ["go"], "career": value})
                    self.assertEqual(fake.calls, [])

    def first_request(self, name, cfg):
        with replay({}) as fake:
            fake.queues = _Always({"status": 403})
            with self.assertRaises(K.Blocked):
                getattr(providers, name).collect(cfg)
        url, data = fake.calls[0]
        return urllib.parse.unquote(url) + (data or b"").decode()

    def test_empty_keyword_sends_nothing(self):
        for name in ("jumpit", "saramin", "linkedin"):
            with self.subTest(name), replay({}) as fake:
                self.assertEqual(list(getattr(providers, name).collect({"keywords": ""})), [])
                self.assertEqual(fake.calls, [])

    def test_single_job_category_id(self):
        for value in (310, "310"):
            with self.subTest(value=value):
                sent = self.first_request("remember", {"job_category_ids": value})
                self.assertRegex(sent, r'"job_category_ids": \["?310"?\]')

    def test_single_value_is_one_item(self):
        """keywords: 백엔드 를 글자마다, job_ids: 678 을 숫자마다 돌지 않는다."""
        for name in ("jumpit", "saramin", "jobkorea", "linkedin"):
            with self.subTest(name):
                sent = self.first_request(name, {"keywords": "백엔드"})
                self.assertIn("백엔드", sent)
        self.assertIn('"keywords": ["백엔드"]', self.first_request("remember", {"keywords": "백엔드"}))
        for value in (678, "678"):
            with self.subTest(value):
                self.assertIn("job_ids=678&country", self.first_request("wanted", {"job_ids": value}))


class NinehireBotBlock(unittest.TestCase):
    def test_posting_page_429_is_a_standing_refusal(self):
        """목록은 열어 두고 공고 페이지만 429 로 막는 회사가 있어, 잠시 뒤 다시 받으라고 하지 않는다."""
        url = "https://ganadalab.ninehire.site/job_posting/AbCd1234"
        job = K.Job("ninehire", "r1", url, "가나다랩", "백엔드 개발자")
        with replay({url: {"status": 429}}), self.assertRaises(K.Blocked) as caught:
            providers.ninehire.detail(job)
        self.assertNotIsInstance(caught.exception, K.RateLimited)
        self.assertIn(f"나인하이어 HTTP 429: {url}", str(caught.exception))
        self.assertNotIn("잠시 뒤", str(caught.exception))


class Blocked(unittest.TestCase):
    def test_status_error(self):
        """403·429 는 응답 형식 변경이 아니다. 형식 변경을 잡던 곳은 그대로 잡는다."""
        self.assertIsInstance(K.status_error(403, "x"), K.Blocked)
        self.assertIsInstance(K.status_error(429, "x"), K.Blocked)
        self.assertIsInstance(K.status_error(403, "x"), K.ShapeError)
        self.assertNotIsInstance(K.status_error(500, "x"), K.Blocked)


if __name__ == "__main__":
    unittest.main()
