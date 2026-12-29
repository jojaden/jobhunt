# -*- coding: utf-8 -*-
"""C·D안이 비교 본문의 장점·단점·보완과 결과 값의 전후를 나누되 글자를 잃지 않는지."""
import re
import unittest

import support  # noqa: F401

import render


def text(h):
    return re.sub(r"\s+", "", re.sub(r"<[^>]+>", "", h))


class DesignD(unittest.TestCase):
    def test_points_split_only_on_the_three_marks(self):
        self.assertEqual(render.points("**장점** 빠름. **단점** 비쌈. **보완** 캐시"), [("장점", "빠름"), ("단점", "비쌈"), ("보완", "캐시")])
        self.assertEqual(render.points("먼저 적은 글. **장점** 빠름"), [("", "먼저 적은 글."), ("장점", "빠름")])
        self.assertEqual(render.points("**빠르지만** 장점 하나"), [("", "**빠르지만** 장점 하나")])
        self.assertEqual(render.points(None), [])

    def test_last_period_goes_only_from_a_single_phrase(self):
        for raw, shown in (("왕복 0.5초.", "왕복 0.5초"), ("한 번. 두 번.", "한 번. 두 번."), ("등등...", "등등..."), ("먼저 확인", "먼저 확인")):
            with self.subTest(raw=raw):
                self.assertEqual(render.points("**장점** " + raw), [("장점", shown)])

    def test_result_stays_with_the_next_row(self):
        kpi, did = {"label": "결과", "kpis": [{"value": "1"}]}, {"label": "한 일", "bullets": ["가"]}
        self.assertEqual([text(h) for h in render.rows_d([kpi, did, did])], ["결과1한일가", "한일가"])
        self.assertEqual([text(h) for h in render.rows_d([did, kpi])], ["한일가", "결과1"])
        self.assertEqual(len(render.rows_d([kpi, {"sub": {"title": "나"}}, did])), 3)

    def test_only_the_adopted_option_is_marked(self):
        h = render.options_d([{"title": "① 가", "adopted": False, "body": "글"}, {"title": "② 나", "adopted": True}])
        self.assertEqual(text(h), "①가글②나채택")
        self.assertEqual(h.count("opt adopted"), 1)

    def test_kpi_values_keep_their_text(self):
        for v, after in (("820ms → 240ms", ["→ 240ms"]), ("3 → 2 → 1", ["→ 1"]), ("장애 없음", ["장애 없음"])):
            with self.subTest(value=v):
                h = render.kpis_d([{"value": v, "label": "라벨"}])
                self.assertEqual(text(h), text(render.md(v)) + "라벨")
                self.assertEqual(re.findall(r'class="to">(.*?)<', h), after)

    def test_c_keeps_every_part_of_a_project(self):
        p = {"title": "제목", "period": "2025", "role": "설계", "techs": ["Go"], "summary": "요약", "rows": [
            {"label": "결과", "kpis": [{"value": "3 → 1", "label": "회"}]},
            {"label": "묶음", "options": [{"title": "가", "body": "**장점** 빠름"}, {"title": "나", "adopted": True}]},
            {"group": {"title": "하위", "rows": [{"label": "배운 점", "text": "끝"}]}}]}
        self.assertEqual(text(render.project(1, p, "C")), "01제목설계·Go2025요약결과3→1회묶음가장점빠름나채택하위배운점끝")

    def test_name_cannot_break_the_page_style(self):
        self.assertNotIn("</style", render.running_head('홍"길동</style>'))


if __name__ == "__main__":
    unittest.main()
