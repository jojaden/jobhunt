# -*- coding: utf-8 -*-
"""프로젝트끼리 틀이 같은지, 비교 칸에 장점·단점·보완이 있는지 (check.layout_issues)."""
import os
import unittest

import yaml

from support import HERE

import check

KPI = {"label": "결과", "kpis": [{"value": "4.1초 → 1.6초", "label": "첫 화면"}]}
OPT = {"label": "고민한 선택", "options": [
    {"title": "① 이미지 줄이기", "adopted": False, "body": "**장점** 바로 적용. **단점** 화질이 떨어짐"},
    {"title": "② 크기별로 내려주기", "adopted": True, "body": "**장점** 화질 유지. **단점** 저장 공간. **보완** 자주 쓰는 크기만"}]}
DID = {"label": "한 일", "bullets": ["크기 3종으로 나눠 저장"]}


def found(*projects):
    return [(i["where"], i["kind"]) for i in check.layout_issues({"projects": [{"title": "t", "rows": list(r)} for r in projects]})]


class Layout(unittest.TestCase):
    def test_same_layout_passes(self):
        self.assertEqual(found([KPI, OPT, DID], [KPI, OPT, DID]), [])
        self.assertEqual(found([KPI, DID]), [])
        self.assertEqual(check.layout_issues({}), [])

    def test_different_layout_is_named(self):
        text = {"label": "결과", "text": "첫 화면이 빨라짐"}
        for other in ([OPT, KPI, DID], [KPI, DID], [text, OPT, DID], []):
            with self.subTest(other=other):
                self.assertEqual(found([KPI, OPT, DID], [KPI, OPT, DID], other), [("projects[2].rows", "프로젝트 틀")])

    def test_group_and_sub_are_not_part_of_the_layout(self):
        self.assertEqual(found([KPI, DID], [KPI, {"sub": {"title": "A"}}, DID]), [])

    def test_option_without_cost(self):
        bare = {"label": "고민한 선택", "options": [
            {"title": "① 이미지 줄이기", "adopted": False, "body": "**단점** 화질이 떨어짐"},
            {"title": "② 크기별로 내려주기", "adopted": True, "body": "**장점** 화질 유지. **단점** 저장 공간"}]}
        self.assertEqual(found([KPI, OPT], [KPI, bare]),
                         [("projects[1].rows[1].options[0]", "비교 칸"), ("projects[1].rows[1].options[1]", "비교 칸")])

    def test_options_written_as_prose_are_left_alone(self):
        prose = {"label": "선택지", "options": [{"title": "① 캐시", "adopted": True, "body": "빠르지만 값이 어긋날 수 있음"}]}
        self.assertEqual(found([prose]), [])

    def test_example_has_one_layout(self):
        with open(os.path.join(os.path.dirname(HERE), "examples", "example.yaml"), encoding="utf-8") as f:
            self.assertEqual(check.layout_issues(yaml.safe_load(f)), [])


if __name__ == "__main__":
    unittest.main()
