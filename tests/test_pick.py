# -*- coding: utf-8 -*-
"""pick: 관심 공고 넣기·빼기, 현황표에서 대기 줄·같은 공고·마감된 공고와 잇기, 회사 이름 버튼 상태."""
import contextlib
import io
import os
import unittest
from datetime import date

from support import K

import pick
import report_html

PIPE = """# 공고 대기함

## 대기

- [ ] https://www.linkedin.com/jobs/view/server-at-ganadalab-4100000001 | 가나다랩 | 서버 개발자 | 서울 | triage: PASS 4.2/5
- [ ] https://example.com/jobs/1?gh_jid=7&x=1 | 다라마 | 백엔드 개발자 | 서울 | triage: PASS 4.0/5

## 마감 확인 (2026-12-20)

- [-] https://example.com/jobs/2 | 바사아 | 플랫폼 개발자 | 서울 | 마감 확인 2026-12-20 (greeting)
"""


def quiet(fn, *a):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return fn(*a)


class Pick(unittest.TestCase):
    def setUp(self):
        K.write_text(K.P["pipeline"], PIPE)

    def tearDown(self):
        for k in ("pipeline", "picks"):
            if os.path.exists(K.P[k]):
                os.remove(K.P[k])

    def test_add_remove(self):
        self.assertEqual(quiet(pick.main, ["https://example.com/jobs/1?gh_jid=7&x=1"]), 0)
        [p] = pick.load()
        self.assertEqual((p["company"], p["title"]), ("다라마", "백엔드 개발자"))
        # 다시 넣어도 줄은 늘지 않는다
        quiet(pick.main, ["https://example.com/jobs/1?gh_jid=7&x=1"])
        self.assertEqual(len(pick.load()), 1)
        self.assertEqual(quiet(pick.main, ["--remove", "https://example.com/jobs/1?gh_jid=7&x=1"]), 0)
        self.assertEqual(pick.load(), [])

    def test_unknown_url(self):
        self.assertEqual(quiet(pick.main, ["https://example.com/nowhere"]), 1)
        self.assertEqual(pick.load(), [])

    def test_linkedin_slug(self):
        # LinkedIn 은 같은 공고의 제목 조각을 바꾼다: 공고 번호로 찾고 뺀다
        quiet(pick.main, ["https://kr.linkedin.com/jobs/view/backend-at-ganadalab-4100000001"])
        [p] = pick.load()
        self.assertEqual((p["company"], p["url"]), ("가나다랩", "https://www.linkedin.com/jobs/view/server-at-ganadalab-4100000001"))
        quiet(pick.main, ["--remove", "https://www.linkedin.com/jobs/view/server-at-ganadalab-4100000001"])
        self.assertEqual(pick.load(), [])

    def test_report(self):
        quiet(pick.main, ["https://example.com/jobs/1?gh_jid=7&x=1", "https://example.com/jobs/2"])
        data = report_html.collect(date(2026, 12, 22), "2026-12-15")
        by = {p["company"]: p for p in data["picks"]}
        self.assertFalse(by["다라마"]["gone"])
        # 마감 확인으로 옮겨진 공고도 관심 공고에 남고, 끝에 선다
        self.assertEqual((by["바사아"]["gone"], by["바사아"]["state"]), (True, "마감 확인"))
        self.assertEqual(data["picks"][-1]["company"], "바사아")
        html = report_html.body(data)
        self.assertIn('id="picks"', html)
        self.assertIn('data-url="https://example.com/jobs/1?gh_jid=7&amp;x=1" data-key="https://example.com/jobs/1?gh_jid=7&amp;x=1" data-init="1" aria-pressed="true"', html)
        # 관심 공고로 올라간 공고는 아래 판정 구간에서 빠진다
        self.assertEqual(html.count('data-url="https://example.com/jobs/1?gh_jid=7&amp;x=1"'), 1)
        self.assertIn('data-url="https://www.linkedin.com/jobs/view/server-at-ganadalab-4100000001" data-key="linkedin:4100000001" data-init="0"', html)

    def test_merged_row(self):
        # 고른 주소가 다른 사이트의 같은 공고로 합쳐져도(also) 그 줄에 고름이 남는다
        rows = [dict(url="https://example.com/jobs/1", company="다라마", title="백엔드", verdict="지원 권장", score=4.0, closes="",
                     also=[("원티드", "https://example.com/jobs/9")])]
        picks = [pick.Pick(url="https://example.com/jobs/9", company="다라마", title="백엔드", picked="2026-12-20")]
        [p] = report_html.picked(rows, [], picks, [], date(2026, 12, 22))
        self.assertEqual((p["gone"], p["href"]), (False, "https://example.com/jobs/1"))

    def test_tracker_states(self):
        """지원 상태는 끝난 것(포기·입사 등)까지 그대로 보이고, 지원 기록 장에는 최종합격·입사도 남는다."""
        url = "https://example.com/jobs/1?gh_jid=7&x=1"
        quiet(pick.main, [url])
        self.addCleanup(lambda: os.path.exists(K.P["tracker"]) and os.remove(K.P["tracker"]))
        for state, gone, listed in (("지원함", False, True), ("최종합격", True, True), ("입사", True, True),
                                    ("포기", True, False), ("제외", True, False)):
            K.write_text(K.P["tracker"], f"{K.TRACKER_HEAD}\n|---|---|---|---|---|---|---|---|---|\n"
                                         f"| 1 | 2026-12-20 | 다라마 | 백엔드 개발자 | 4.0/5 | {state} | ❌ | | {url} |\n")
            data = report_html.collect(date(2026, 12, 22), "2026-12-15")
            [p] = data["picks"]
            self.assertEqual((p["state"], p["gone"], bool(data["apps"])), (state, gone, listed))

    def test_no_picks(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(pick.main([]), 0)
        self.assertIn("관심 공고 없음", out.getvalue())


if __name__ == "__main__":
    unittest.main()
