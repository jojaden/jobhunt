# -*- coding: utf-8 -*-
"""scan.py --add: 손으로 찾은 공고도 중복 확인과 필터(제목 필터 빼고)를 거쳐 기록된다."""
import contextlib
import io
import os
import shutil
import unittest
from types import SimpleNamespace

import yaml

from support import TMP, K, providers, replay

import scan


class Add(unittest.TestCase):
    def setUp(self):
        with open(K.P["sources"], encoding="utf-8") as f:
            self.sources = f.read()
        with open(K.P["sources"], "a", encoding="utf-8") as f:
            f.write("title_filter: {positive: [백엔드, SRE], negative: [인턴]}\nlocation_filter: {allow: [서울], block: [부산]}\n")
        for key, text in (("tracker", ""), ("pipeline", "## 대기\n\n- [ ] https://a.example/dup | 바사아 | 백엔드 | 3.8\n")):
            with open(K.P[key], "w", encoding="utf-8") as f:
                f.write(text)
        if os.path.exists(K.P["history"]):
            os.remove(K.P["history"])

    def tearDown(self):
        with open(K.P["sources"], "w", encoding="utf-8") as f:
            f.write(self.sources)

    def test_add(self):
        path = os.path.join(TMP, "found.yaml")
        with open(path, "w", encoding="utf-8") as f:
            yaml.safe_dump([
                dict(url="https://a.example/dup", company="바사아", title="백엔드", source="jobkorea"),
                dict(url="https://a.example/busan", company="자차카", title="백엔드 개발자", source="jobkorea", location="부산 해운대구"),
                dict(url="https://a.example/web", company="하하하", title="백엔드 인턴 아닌 웹 애플리케이션 엔지니어", source="jobkorea"),
                dict(url="https://a.example/ok", company="타파하", title="SRE 엔지니어", source="firecrawl:타파하",
                     location="서울 강남구", career=[3, 7], closes_at="2026-12-31", text="자격요건\n- Go 3년 이상"),
            ], f, allow_unicode=True)
        self.assertEqual(scan.main(["--add", path]), 0)
        hist = {r["url"]: r["status"] for r in K.read_history()}
        # 이미 대기에 있는 공고는 다시 기록하지 않는다. 제목 필터(인턴 제외, 양성어 없음)는 걸지 않는다
        self.assertEqual(hist, {"https://a.example/busan": "skipped_location", "https://a.example/web": "added", "https://a.example/ok": "added"})
        md = K.read_text(K.P["pipeline"])
        line = next(l for l in md.split("\n") if "a.example/ok" in l)
        self.assertIn("| 타파하 | SRE 엔지니어 | 서울 강남구 | 선별 전 | firecrawl:타파하 · ", line)
        body = os.path.join(K.P["inbox"], os.path.basename(line.split("본문: ")[1]))
        self.assertIn("- Go 3년 이상", K.read_text(body))
        self.assertNotIn("busan", md)

    def test_linkedin_slug(self):
        """LinkedIn 이 주소의 제목 조각만 바꾼 공고는 이미 본 공고다 (#69)."""
        K.append_history([dict(url="https://kr.linkedin.com/jobs/view/devops-1%7E3-at-ganada-4469435378", company="가나다",
                               title="DevOps (1~3년)", status="added")])
        path = os.path.join(TMP, "found.yaml")
        with open(path, "w", encoding="utf-8") as f:
            yaml.safe_dump([dict(url="https://kr.linkedin.com/jobs/view/devops-0%7E3-at-ganada-4469435378", company="가나다",
                                 title="DevOps (0~3년)", source="linkedin")], f, allow_unicode=True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(scan.main(["--add", path]), 0)
        self.assertEqual(len(K.read_history()), 1)
        self.assertNotIn("4469435378", K.read_text(K.P["pipeline"]))

    def test_closed_copy_not_dup(self):
        """한 사이트에서 마감 확인된 공고는 다른 사이트의 열린 사본을 중복으로 거르지 않는다."""
        with open(K.P["pipeline"], "a", encoding="utf-8") as f:
            f.write("\n## 마감 확인 (2026-01-02)\n\n- [-] https://f.example/1 | 가나랩 | 클라우드 백엔드 개발자 | PASS 3.7 | 마감 확인 2026-01-02\n")
        path = os.path.join(TMP, "found.yaml")
        with open(path, "w", encoding="utf-8") as f:
            yaml.safe_dump([dict(url="https://g.example/1", company="(주)가나랩", title="클라우드 백엔드 개발자", source="jobkorea")], f, allow_unicode=True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(scan.main(["--add", path]), 0)
        self.assertIn("https://g.example/1", K.read_text(K.P["pipeline"]))

    def test_retitled(self):
        """제목 필터로 거른 공고의 제목이 바뀌어 지금 필터를 통과하면 다시 받는다 (기록 줄은 새 제목으로 바뀐다)."""
        K.append_history([dict(url="https://h.example/1", company="타파하", title="디자이너", status="skipped_title"),
                          dict(url="https://h.example/2", company="타파하", title="디자이너", status="skipped_title")])
        jobs = [K.Job("fake", "1", "https://h.example/1", "타파하", "백엔드 엔지니어", location="서울"),
                K.Job("fake", "2", "https://h.example/2", "타파하", "디자이너", location="서울")]
        mod = SimpleNamespace(__name__="fake", collect=lambda cfg: jobs, detail=lambda j: "")
        saved, scan.plan = scan.plan, lambda sources, only: ([("가짜", mod, {})], [])
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                scan.main(["--no-detail"])
        finally:
            scan.plan = saved
        self.assertIn("https://h.example/1 | 타파하 | 백엔드 엔지니어", K.read_text(K.P["pipeline"]))
        self.assertEqual([(r["url"], r["status"]) for r in K.read_history()],
                         [("https://h.example/2", "skipped_title"), ("https://h.example/1", "added")])

    def test_retitled_without_tags(self):
        """태그가 섞인 제목으로 걸러진 점핏 공고는 태그 없는 제목이 필터를 통과하면 다시 받는다 (#99)."""
        with open(K.P["sources"], "w", encoding="utf-8") as f:
            f.write("title_filter: {positive: [백엔드 개발]}\n")
        K.append_history([dict(url="https://h.example/3", company="타파하", title="<span>백엔드</span> 개발자", status="skipped_title")])
        mod = SimpleNamespace(__name__="fake", detail=lambda j: "",
                              collect=lambda cfg: [K.Job("fake", "3", "https://h.example/3", "타파하", "백엔드 개발자", location="서울")])
        saved, scan.plan = scan.plan, lambda sources, only: ([("가짜", mod, {})], [])
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                scan.main(["--no-detail"])
        finally:
            scan.plan = saved
        self.assertEqual([(r["title"], r["status"]) for r in K.read_history()], [("백엔드 개발자", "added")])

    def test_recheck_closed_copy(self):
        """같은 공고의 다른 사이트 사본이 마감 확인으로 갔으면, 그 중복으로 거른 공고를 다시 받게 지운다."""
        K.append_history([dict(url="https://l.example/1", company="타파하", title="백엔드", status="added"),
                          dict(url="https://t.example/1", company="타파하", title="백엔드", status="skipped_dup")])
        with open(K.P["pipeline"], "a", encoding="utf-8") as f:
            f.write("\n## 마감 확인 (2026-01-02)\n\n- [-] https://l.example/1 | 타파하 | 백엔드 | PASS 4.0 | 마감 확인 2026-01-02\n")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(scan.main(["--recheck"]), 0)
        self.assertEqual([r["url"] for r in K.read_history()], ["https://l.example/1"])

    def test_near_flag(self):
        """다른 사이트의 비슷한 공고는 거르지 않고 줄과 본문에 표시한다. "(주)" 만 같은 다른 회사는 표시도 안 한다 (#56)."""
        with open(K.P["pipeline"], "a", encoding="utf-8") as f:
            f.write("- [ ] https://b.example/1 | 사아자랩 | [경력] 백엔드 엔지니어 (결제) | 3.8\n"
                    "- [ ] https://b.example/2 | (주)다라테크 | 백엔드 개발자 채용 | 3.8\n")
        path = os.path.join(TMP, "found.yaml")
        with open(path, "w", encoding="utf-8") as f:
            yaml.safe_dump([dict(url="https://c.example/1", company="사아자랩(Saaja)", title="백엔드 엔지니어 (결제)", source="jobkorea"),
                            dict(url="https://c.example/2", company="(주)마바소프트", title="백엔드 개발자 채용", source="jobkorea")],
                           f, allow_unicode=True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(scan.main(["--add", path]), 0)
        lines = {l.split(" | ")[0][6:]: l for l in K.read_text(K.P["pipeline"]).split("\n") if "c.example" in l}
        self.assertIn("[같은 공고일 수 있음]", lines["https://c.example/1"])
        self.assertNotIn("b.example", lines["https://c.example/1"])          # 다른 줄 URL 은 본문에만
        body = os.path.join(K.P["inbox"], os.path.basename(lines["https://c.example/1"].split("본문: ")[1]))
        self.assertIn("- 같은 공고일 수 있음: https://b.example/1 (사아자랩 / [경력] 백엔드 엔지니어 (결제))", K.read_text(body))
        self.assertNotIn("같은 공고일 수 있음", lines["https://c.example/2"])

    def test_recheck_dups(self):
        """예전 버전이 "(주)" 로 잘못 거른 skipped_dup 줄만 지운다. 진짜 중복은 남긴다."""
        K.append_history([
            dict(url="https://d.example/1", company="(주)다라테크", title="백엔드 개발자 채용", status="added"),
            dict(url="https://d.example/2", company="(주)마바소프트", title="백엔드 개발자 채용", status="skipped_dup"),
            dict(url="https://d.example/3", company="바사아", title="[바사아] 백엔드", status="skipped_dup"),   # 대기의 바사아 / 백엔드
            dict(url="https://d.example/4", company="다라테크", title="백엔드 개발자", status="skipped_dup"),   # 1 번과 같은 공고
        ])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(scan.main(["--recheck-dups", "--dry-run"]), 0)
            self.assertEqual(len(K.read_history()), 4)
            self.assertEqual(scan.main(["--recheck-dups"]), 0)
        self.assertEqual([r["url"] for r in K.read_history()], ["https://d.example/1", "https://d.example/3", "https://d.example/4"])

    def test_recheck(self):
        """판정한 적 없이 본 것으로만 남은 줄을 지운다: seeded, 그 중복, 지금 제목 필터를 통과하는 skipped_title."""
        with open(K.P["sources"], "w", encoding="utf-8") as f:
            yaml.safe_dump({"title_filter": {"positive": ["Backend", "Kafka"]}}, f)
        K.append_history([
            dict(url="https://e.example/1", company="가나페이", title="Backend Engineer", status="added"),
            dict(url="https://e.example/2", company="가나페이", title="Backend Engineer", status="skipped_dup"),   # 1 번과 같은 공고
            dict(url="https://e.example/3", company="다라뱅크", title="Backend Engineer (Platform)", status="seeded"),
            dict(url="https://e.example/4", company="다라뱅크", title="Backend Engineer (Platform)", status="skipped_dup"),  # seeded 의 중복
            dict(url="https://e.example/5", company="다라뱅크", title="Kafka Engineer", status="skipped_title"),
            dict(url="https://e.example/6", company="다라뱅크", title="Designer", status="skipped_title"),
            dict(url="https://e.example/7", company="다라뱅크", title="Designer", status="skipped_dup"),   # 6 번에서 이미 거름
            dict(url="https://e.example/8", company="마바", title="Backend", status="seeded"),   # 대기함에서 판정함
        ])
        with open(K.P["pipeline"], "a", encoding="utf-8") as f:
            f.write("- [x] https://e.example/8 | 마바 | Backend | FAIL 2.5\n")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(scan.main(["--recheck", "--dry-run"]), 0)
            self.assertEqual(len(K.read_history()), 8)
            self.assertEqual(scan.main(["--recheck"]), 0)
        self.assertEqual([r["url"] for r in K.read_history()],
                         ["https://e.example/1", "https://e.example/2", "https://e.example/6", "https://e.example/7", "https://e.example/8"])


class Seen(unittest.TestCase):
    def test_hand_logged_jobkorea(self):
        """손으로 기록한 잡코리아 주소(검색 꼬리 포함)의 공고는 수집기가 다시 받아도 새 공고로 넣지 않는다."""
        url = "https://www.jobkorea.co.kr/Recruit/GI_Read/50000001"
        for path, text in (("tracker", ""), ("pipeline", "")):
            with open(K.P[path], "w", encoding="utf-8") as f:
                f.write(text)
        if os.path.exists(K.P["history"]):
            os.remove(K.P["history"])
        K.append_history([dict(url=url + "?Oem_Code=C1&logpath=1", company="옛회사", title="옛 제목", status="added")])
        job = K.Job("jobkorea", "50000001", url, "가나다랩", "백엔드 개발자")
        mod = SimpleNamespace(__name__="jobkorea", collect=lambda cfg: [job], detail=lambda j: "")
        saved, scan.plan = scan.plan, lambda sources, only: ([("jobkorea", mod, {})], [])
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                scan.main(["--no-detail"])
        finally:
            scan.plan = saved
        self.assertIn("새 공고 0", out.getvalue())
        self.assertEqual(len(K.read_history()), 1)


class JobkoreaWithoutKeywords(unittest.TestCase):
    """검색어 없이 jobkorea 를 켜 둔 기존 설정은 전처럼 직접 확인 채널이다."""

    def test_plan(self):
        for cfg in ({"enabled": True}, {"enabled": True, "keywords": []}):
            with self.subTest(cfg=cfg):
                self.assertEqual(scan.plan({"boards": {"jobkorea": cfg}}, None), ([], [("jobkorea", cfg)]))
        runs, manual = scan.plan({"boards": {"jobkorea": {"enabled": True, "keywords": "백엔드"}}}, None)
        self.assertEqual(([r[0] for r in runs], manual), (["jobkorea"], []))

    def test_hint_and_exit_code(self):
        with open(K.P["sources"], encoding="utf-8") as f:
            saved = f.read()
        out = io.StringIO()
        try:
            with open(K.P["sources"], "w", encoding="utf-8") as f:
                f.write("boards: {jobkorea: {enabled: true}}\n")
            with contextlib.redirect_stdout(out):
                self.assertEqual(scan.main(["--dry-run"]), 0)
        finally:
            with open(K.P["sources"], "w", encoding="utf-8") as f:
                f.write(saved)
        self.assertIn("boards.jobkorea.keywords 를 적으면 자동으로 모음", out.getvalue())


class Report(unittest.TestCase):
    def test_blocked(self):
        """403 은 응답 형식 변경이 아니라 차단됨으로 보고한다."""
        def collect(cfg):
            raise K.status_error(403, "가짜 목록 HTTP 403")
        mod = SimpleNamespace(__name__="fake", collect=collect, detail=lambda j: "")
        saved, scan.plan = scan.plan, lambda sources, only: ([("가짜", mod, {})], [])
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                self.assertEqual(scan.main(["--dry-run", "--no-detail"]), 1)
        finally:
            scan.plan = saved
        self.assertIn("✗ 차단됨(우회하지 않음): 가짜 목록 HTTP 403", out.getvalue())
        self.assertNotIn("ShapeError", out.getvalue())
        self.assertNotIn("Blocked:", out.getvalue())

    def test_partial_marked(self):
        """출처가 일부만 받았으면(Partial) 요약 줄에 이유를 남긴다."""
        mod = SimpleNamespace(__name__="fake", collect=lambda cfg: K.Partial([], "요청 제한(429)으로 못 받음: 'x' 2쪽부터"),
                              detail=lambda j: "")
        saved, scan.plan = scan.plan, lambda sources, only: ([("가짜", mod, {})], [])
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                scan.main(["--dry-run", "--no-detail"])
        finally:
            scan.plan = saved
        self.assertIn("가짜                     받음    0 · 새 공고 0 · ⚠ 일부만 — 요청 제한(429)으로 못 받음: 'x' 2쪽부터", out.getvalue())

    def test_exit_code_by_partial_cause(self):
        """중간에 실패해 덜 받았으면 종료 코드 1, 쪽수 상한·요청 제한(429)이면 0."""
        for label, jobs, code, mark in (
                ("403", K.partial([], K.status_error(403, "가짜 2쪽")), 1, "✗ 중간에 실패 — 차단됨"),
                ("형식 변경", K.partial([], K.ShapeError("가짜 2쪽에 목록 없음")), 1, "✗ 중간에 실패 — ShapeError"),
                ("연결", K.partial([], OSError("연결 끊김")), 1, "✗ 중간에 실패 — OSError"),
                ("429", K.partial([], K.status_error(429, "가짜 2쪽")), 0, "⚠ 일부만 — 요청 제한"),
                ("상한", K.partial([], None, "'x' 200건 중 100건만 받음"), 0, "⚠ 일부만 — 'x' 200건")):
            mod = SimpleNamespace(__name__="fake", collect=lambda cfg, jobs=jobs: jobs, detail=lambda j: "")
            saved, scan.plan = scan.plan, lambda sources, only, mod=mod: ([("가짜", mod, {})], [])
            out = io.StringIO()
            try:
                with self.subTest(label), contextlib.redirect_stdout(out):
                    self.assertEqual(scan.main(["--dry-run", "--no-detail"]), code)
                    self.assertIn(mark, out.getvalue())
            finally:
                scan.plan = saved

    def test_refusal_stays_with_its_board(self):
        """도메인이 같아도 다른 보드(사람인·점핏)의 거절로 본문을 거르지 않는다."""
        asked = []

        def refused(job):
            raise K.status_error(429, "가짜 본문 HTTP 429")

        def answered(job):
            asked.append(job.id)
            return "본문"
        first = SimpleNamespace(__name__="providers.first", detail=refused,
                                collect=lambda cfg: [K.Job("first", "1", "https://www.shared.example/1", "가회사", "백엔드 개발자")])
        second = SimpleNamespace(__name__="providers.second", detail=answered,
                                 collect=lambda cfg: [K.Job("second", "2", "https://two.shared.example/2", "나회사", "백엔드 개발자")])
        saved, scan.plan = scan.plan, lambda sources, only: ([("첫째", first, {}), ("둘째", second, {})], [])
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                scan.main(["--dry-run"])
        finally:
            scan.plan = saved
        self.assertEqual(asked, ["2"])
        self.assertIn("본문을 못 받은 공고 1건", out.getvalue())

    def test_body_failures_counted(self):
        """본문을 못 받은 공고는 요약에 건수를 남긴다."""
        def detail(job):
            raise K.status_error(403, "가짜 본문 HTTP 403")
        job = K.Job("fake", "1", "https://a.example/body-blocked", "본문못받음", "백엔드 개발자")
        mod = SimpleNamespace(__name__="fake", collect=lambda cfg: [job], detail=detail)
        saved, scan.plan = scan.plan, lambda sources, only: ([("가짜", mod, {})], [])
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                scan.main(["--dry-run"])
        finally:
            scan.plan = saved
        self.assertIn("본문을 못 받은 공고 1건 — 차단됨(우회하지 않음): 가짜 본문 HTTP 403", out.getvalue())


class BodyRefusal(unittest.TestCase):
    """본문을 거절당한 뒤: 429 는 요청하지 못한 공고를 다음 수집에 미루고,
    403 은 호스트마다 연속 두 번이면 멈추되 공고는 본문 없이 기록한다."""
    def setUp(self):
        for key in ("tracker", "pipeline"):
            with open(K.P[key], "w", encoding="utf-8") as f:
                f.write("")
        if os.path.exists(K.P["history"]):
            os.remove(K.P["history"])
        shutil.rmtree(K.P["inbox"], ignore_errors=True)

    def tearDown(self):
        self.setUp()    # 여기서 남긴 대기 줄 때문에 다른 테스트의 같은 회사·제목이 중복으로 걸러지지 않게

    def run_scan(self, *runs):
        saved, scan.plan = scan.plan, lambda sources, only: (list(runs), [])
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                code = scan.main([])
        finally:
            scan.plan = saved
        return code, out.getvalue()

    def test_rate_limit_defers_unrequested_postings(self):
        asked = []

        def detail(job):
            if job.text:
                return job.text
            asked.append(job.id)
            if job.id == "1":
                raise K.status_error(429, "가짜 본문 HTTP 429")
            job.extra["skip"] = "skipped_language"
            return "English only"

        def collect(cfg):
            return [K.Job("fake", i, f"https://www.a.example/rate/{i}", name, "백엔드 개발자", text=text)
                    for i, name, text in (("1", "가회사", ""), ("2", "나회사", ""), ("3", "다회사", "목록에서 받은 본문"))]
        run = ("링크", SimpleNamespace(__name__="fake", collect=collect, detail=detail), {})

        code, out = self.run_scan(run)
        self.assertEqual(code, 0)
        self.assertEqual(asked, ["1"])
        self.assertEqual([r["url"][-1] for r in K.read_history()], ["1", "3"])
        self.assertNotIn("rate/2", K.read_text(K.P["pipeline"]))
        self.assertEqual(sorted(os.listdir(K.P["inbox"])), [f"{K.TODAY}_fake_1.md", f"{K.TODAY}_fake_3.md"])
        self.assertIn("받음    3 · 새 공고 2", out)
        self.assertRegex(out, r"링크 +본문 요청 제한\(429\)으로 다음 수집에 미룬 공고 1건")
        self.assertIn("본문을 못 받은 공고 1건", out)
        self.assertIn("새로 추가: 2건", out)

        self.run_scan(run)
        self.assertEqual(asked, ["1", "2"])
        self.assertEqual({r["url"][-1]: r["status"] for r in K.read_history()},
                         {"1": "added", "2": "skipped_language", "3": "added"})

    def test_deferred_posting_is_not_pointed_at(self):
        """미룬 공고는 다른 공고의 "같은 공고일 수 있음"에도 남지 않는다."""
        def refused(job):
            raise K.status_error(429, "가짜 본문 HTTP 429")
        first = SimpleNamespace(__name__="first", detail=refused, collect=lambda cfg: [
            K.Job("first", "1", "https://one.example/1", "마바사", "프론트 개발자"),
            K.Job("first", "2", "https://one.example/2", "거너더랩", "백엔드 개발자")])
        second = SimpleNamespace(__name__="second", detail=lambda j: "본문", collect=lambda cfg: [
            K.Job("second", "3", "https://two.example/3", "거너더페이", "백엔드 개발자")])
        _, out = self.run_scan(("첫째", first, {}), ("둘째", second, {}))
        self.assertNotIn("같은 공고일 수 있음", out + K.read_text(K.P["pipeline"]))
        self.assertNotIn("one.example/2", K.read_text(K.P["pipeline"]))

    def test_403_stops_one_host_after_two_in_a_row(self):
        """한 회사의 403 은 같은 채용 시스템의 다른 회사에 번지지 않고, 공고 하나만 막은 403 은 나머지를 막지 않는다."""
        asked = []

        def detail(job):
            if job.text:
                return job.text
            asked.append(job.id)
            if job.extra["status"] != 200:
                raise K.status_error(job.extra["status"], f"가짜 본문 {job.id}")
            return "본문"

        def company(letter, *statuses):
            jobs = [K.Job("ats", f"{letter}{n}", f"https://{letter}.ats.example/{n}", f"{letter}회사", f"백엔드 개발자 {n}",
                          text="목록에서 받은 본문" if status == "listed" else "",
                          extra={"status": status}) for n, status in enumerate(statuses, 1)]
            return letter, SimpleNamespace(__name__="providers.ats", collect=lambda cfg: jobs, detail=detail), {}

        code, out = self.run_scan(company("a", 403, 403, "listed", 200), company("b", 403, 200, 403, 404, 403, 200))
        self.assertEqual(code, 0)
        self.assertEqual(asked, ["a1", "a2", "b1", "b2", "b3", "b4", "b5", "b6"])
        self.assertEqual([r["status"] for r in K.read_history()], ["added"] * 10)
        self.assertIn("본문을 못 받은 공고 7건", out)
        self.assertNotIn("미룬 공고", out)

    def test_ninehire_bot_block_does_not_hold_back_postings(self):
        """나인하이어의 공고 페이지 429 는 잠깐의 요청 제한이 아니라 봇 차단이라, 미루지 않고 본문 없이 기록한다."""
        ninehire = providers.ninehire
        responses, runs = {}, []
        for letter, company, count, page in (
                ("a", "너더식품", 4, {"status": 429, "html": "Too Many Requests"}),
                ("b", "러머물산", 2, {"next_data": {"props": {"pageProps": {"jobPosting": {"content": "<p>서버 개발</p>"}}}}})):
            results = [{"status": "in_progress", "recruitmentId": f"{letter}{n}", "addressKey": f"{letter}{n}",
                        "title": f"백엔드 개발자 {n}"} for n in range(1, count + 1)]
            responses[f"{ninehire.API}?companyId={letter}&page=1&countPerPage=50&order=created_at_desc"] = {
                "json": {"count": count, "results": results}}
            responses.update({f"https://{letter}.ninehire.site/job_posting/{r['addressKey']}": page for r in results})
            runs.append((company, ninehire, {"name": company, "careers_url": f"https://{letter}.ninehire.site", "company_id": letter}))

        with replay(responses) as fake:
            _, out = self.run_scan(*runs)
        self.assertEqual(sum("a.ninehire.site/job_posting/" in u for u, _ in fake.calls), 2)
        self.assertEqual([r["status"] for r in K.read_history()], ["added"] * 6)
        for name in ("b1", "b2"):
            self.assertIn("서버 개발", K.read_text(os.path.join(K.P["inbox"], f"{K.TODAY}_ninehire-b_{name}.md")))
        self.assertIn("본문을 못 받은 공고 4건", out)
        self.assertNotIn("미룬 공고", out)

    def test_rate_limit_stays_with_its_company(self):
        """같은 채용 시스템을 써도 한 회사의 429 로 다른 회사의 본문을 미루지 않는다."""
        greetinghr = providers.greetinghr
        query = {"queryKey": ["getOpeningById"], "state": {"data": {"data": {"openingsInfo": {"detail": "<p>서버 개발</p>"}}}}}
        page = {"next_data": {"props": {"pageProps": {"dehydratedState": {"queries": [query]}}}}}
        responses, runs = {}, []
        for letter, company, count, response in (("a", "너더식품", 3, {"status": 429}), ("b", "러머물산", 2, page)):
            jobs = [K.Job("greetinghr", f"{letter}{n}", f"https://{letter}.career.greetinghr.com/ko/o/{n}", company,
                          f"백엔드 개발자 {n}") for n in range(1, count + 1)]
            responses.update({j.url: response for j in jobs})
            mod = SimpleNamespace(__name__=greetinghr.__name__, detail=greetinghr.detail, collect=lambda cfg, jobs=jobs: jobs)
            runs.append((company, mod, {}))

        with replay(responses) as fake:
            _, out = self.run_scan(*runs)
        self.assertEqual([u for u, _ in fake.calls],
                         [f"https://{h}.career.greetinghr.com/ko/o/{n}" for h, n in (("a", 1), ("b", 1), ("b", 2))])
        self.assertEqual([r["url"][8] + r["url"][-1] for r in K.read_history()], ["a1", "b1", "b2"])
        self.assertRegex(out, r"너더식품 +본문 요청 제한\(429\)으로 다음 수집에 미룬 공고 2건")

    def test_rate_limit_covers_every_host_of_a_job_board(self):
        """공고 주소가 kr. 와 www. 로 갈려도 본문 요청은 한 곳으로 가므로, 429 뒤에는 더 요청하지 않는다."""
        linkedin = providers.linkedin
        jobs = [K.Job("linkedin", jid, f"https://{sub}.linkedin.com/jobs/view/{jid}", company, "백엔드 개발자")
                for jid, sub, company in (("11111111", "kr", "너더식품"), ("22222222", "www", "러머물산"), ("33333333", "kr", "버서상사"))]
        saved = linkedin.collect, linkedin.time.sleep
        linkedin.collect, linkedin.time.sleep = lambda cfg: jobs, lambda s: None
        try:
            with replay({f"{linkedin.BASE}/jobPosting/11111111": {"status": 429}}) as fake:
                _, out = self.run_scan(("linkedin", linkedin, {}))
        finally:
            linkedin.collect, linkedin.time.sleep = saved
        self.assertEqual({u for u, _ in fake.calls}, {f"{linkedin.BASE}/jobPosting/11111111"})
        self.assertEqual([r["url"][-8:] for r in K.read_history()], ["11111111"])
        self.assertIn("본문 요청 제한(429)으로 다음 수집에 미룬 공고 2건", out)


if __name__ == "__main__":
    unittest.main()
