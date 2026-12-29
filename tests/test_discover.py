# -*- coding: utf-8 -*-
"""discover.py 원티드 회사 찾기: 30개씩 요청, 개발 직군 전체, 0곳·차단 알림 (네트워크 없음)."""
import contextlib
import io
import unittest
import urllib.parse

from support import K, providers  # noqa: F401  (임시 data/ 폴더)

import discover

LIST = "https://www.wanted.co.kr/api/chaos/navigation/v1/results?"


class Wanted(unittest.TestCase):
    def setUp(self):
        with open(K.P["sources"], encoding="utf-8") as f:
            self.sources = f.read()

    def tearDown(self):
        with open(K.P["sources"], "w", encoding="utf-8") as f:
            f.write(self.sources)

    def run_wanted(self, answer):
        calls = []

        def fake(url, **kw):
            calls.append(url)
            return answer(url)

        saved, K.http_get = K.http_get, fake
        reg, err = {}, io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                n = discover.from_wanted(reg)
        finally:
            K.http_get = saved
        return n, reg, calls, err.getvalue()

    @staticmethod
    def one_company(url):
        if "/companies/" in url:
            return 200, '{"company": {"founded_year": 2020}}'
        return 200, '{"data": [{"company": {"id": 7, "name": "가나다랩"}}], "links": {}}'

    def job_ids(self, calls):
        return [urllib.parse.parse_qs(u.split("?")[1])["job_ids"] for u in calls if u.startswith(LIST)]

    def test_default_covers_developer_roles(self):
        with open(K.P["sources"], "w", encoding="utf-8") as f:
            f.write("boards: {}\n")
        n, reg, calls, _ = self.run_wanted(self.one_company)
        self.assertEqual(n, 1)
        asked = {i for ids in self.job_ids(calls) for i in ids}
        for code in ("872", "669", "677", "678", "655", "658", "676", "1634"):   # 서버·프론트·안드로이드·iOS·데이터·임베디드·QA·AI
            self.assertIn(code, asked)
        self.assertNotIn("876", asked)      # 프로덕트 매니저는 개발 직군이 아니다
        for url in calls:
            if url.startswith(LIST):
                self.assertIn("limit=30&", url)
        self.assertIn("가나다랩", [c["name"] for c in reg.values()])

    def test_user_job_ids(self):
        with open(K.P["sources"], "w", encoding="utf-8") as f:
            f.write("boards: {wanted: {enabled: false, job_ids: [669]}}\n")
        _, _, calls, _ = self.run_wanted(self.one_company)
        self.assertEqual(self.job_ids(calls), [["669"]])

    def test_single_job_id(self):
        with open(K.P["sources"], "w", encoding="utf-8") as f:
            f.write("boards: {wanted: {job_ids: 678}}\n")
        _, _, calls, _ = self.run_wanted(self.one_company)
        self.assertEqual(self.job_ids(calls), [["678"]])

    def test_none_found_reported(self):
        with self.assertRaisesRegex(K.ShapeError, "0곳"):
            self.run_wanted(lambda url: (200, '{"data": [], "links": {}}'))

    def two_job_ids(self, status):
        """두 번째 직군의 목록이 status 로 답할 때."""
        with open(K.P["sources"], "w", encoding="utf-8") as f:
            f.write("boards: {wanted: {job_ids: [669, 872]}}\n")

        def answer(url):
            if "job_ids=872" in url:
                return status, ""
            return self.one_company(url)

        return self.run_wanted(answer)

    def test_blocked_stops_and_keeps(self):
        """목록이 거절되면 회사 상세도 요청하지 않고, 받은 회사는 이름으로 담는다."""
        for status, word in ((403, "차단됨"), (429, "요청 제한")):
            with self.subTest(status):
                n, reg, calls, err = self.two_job_ids(status)
                self.assertEqual(n, 1)
                self.assertIn(word, err)
                self.assertEqual(len(self.job_ids(calls)), 2)
                self.assertEqual([u for u in calls if "/companies/" in u], [])
                self.assertEqual([c["name"] for c in reg.values()], ["가나다랩"])
                self.assertIsNone(next(iter(reg.values()))["signals"].get("wanted_id"))   # 다음 실행에 상세를 받는다

    def test_broken_list_still_reads_details(self):
        _, reg, calls, _ = self.two_job_ids(500)
        self.assertEqual(len([u for u in calls if "/companies/" in u]), 1)
        self.assertEqual(next(iter(reg.values()))["signals"].get("wanted_id"), 7)


class WantedDetailBlocked(unittest.TestCase):
    run_wanted = Wanted.run_wanted
    setUp = Wanted.setUp
    tearDown = Wanted.tearDown

    def test_companies_are_kept_by_name(self):
        """회사 상세가 거절되면 요청을 멈추되 남은 회사는 이름으로 담고, 다음 실행에 상세를 다시 받게 둔다."""
        with open(K.P["sources"], "w", encoding="utf-8") as f:
            f.write("boards: {wanted: {job_ids: [669]}}\n")
        rows = ",".join(f'{{"company": {{"id": {i}, "name": "{n}랩"}}}}' for i, n in ((1, "가나다"), (2, "라마바"), (3, "사아자")))

        def answer(url):
            if url.endswith("/companies/1"):
                return 200, '{"company": {"founded_year": 2020}}'
            if "/companies/" in url:
                return 403, ""
            return 200, f'{{"data": [{rows}], "links": {{}}}}'

        n, reg, calls, err = self.run_wanted(answer)
        self.assertEqual(n, 3)
        self.assertEqual(sorted(c["name"] for c in reg.values()), ["가나다랩", "라마바랩", "사아자랩"])
        self.assertEqual([c["signals"].get("wanted_id") for c in reg.values()].count(None), 2)
        self.assertEqual(len([u for u in calls if "/companies/" in u]), 2)
        self.assertIn("2곳", err)


class Jobs(unittest.TestCase):
    def run_jobs(self, status, body):
        saved, K.http_get = K.http_get, lambda url, **kw: (status, body)
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                discover.main(["jobs"])
        finally:
            K.http_get = saved
        return out.getvalue()

    def test_lists_developer_jobs(self):
        body = ('{"data": [{"id": 507, "title": "경영", "sub_tags": [{"id": 1, "title": "기획"}]},'
                ' {"id": 518, "title": "개발", "sub_tags": [{"id": 872, "title": "서버 개발자"}, {"id": 669, "title": "프론트엔드 개발자"}]}]}')
        self.assertEqual(self.run_jobs(200, body), "872\t서버 개발자\n669\t프론트엔드 개발자\n")

    def test_failures_reported(self):
        for status, body, text in ((403, "", "차단됨"), (500, "", "HTTP 500"), (200, '{"data": []}', "518")):
            with self.subTest(status=status), self.assertRaises(SystemExit) as e:
                self.run_jobs(status, body)
            self.assertIn(text, str(e.exception.code))


if __name__ == "__main__":
    unittest.main()
