# -*- coding: utf-8 -*-
"""C안: 경력 칸이 없으면 '기술'을 오른쪽에 띄우지 않고, 띄운 옆이 비게 되면 check 가 알린다."""
import unittest

from support import HERE  # noqa: F401  (scripts 경로)

import check
import render

SKILLS = [{"name": "Frontend", "items": "TypeScript · React"}]
EXP = [{"company": "가나다랩", "period": "2024.01 ~ 현재"}]
EXTRA = [{"title": "EDUCATION", "after": "skills", "items": ["한빛대학교 졸업"]}]


def html(design="C", **parts):
    return render.body_sections(dict(skills=SKILLS, **parts), design)


class SkillsAlone(unittest.TestCase):
    def test_without_experience(self):
        for parts in ({}, {"experience": []}, {"experience": EXP, "meta": {"omit_sections": ["experience"]}}):
            with self.subTest(parts=parts):
                self.assertIn('class="section s-skills solo"', html(**parts))

    def test_with_experience_or_other_design_is_unchanged(self):
        self.assertIn('class="section s-skills"', html(experience=EXP))
        self.assertNotIn("solo", html("D"))

    def test_css_releases_the_float(self):
        self.assertIn(".s-skills.solo { float:none; width:auto; }", render.CSS_C)


class GapWarning(unittest.TestCase):
    def kinds(self, **parts):
        return [i["kind"] for i in check.layout_issues(dict(skills=SKILLS, **parts))]

    def test_section_between_skills_and_experience(self):
        self.assertEqual(self.kinds(experience=EXP, extra_sections=EXTRA), ["빈칸"])

    def test_no_warning(self):
        for parts in ({"experience": EXP}, {"extra_sections": EXTRA},
                      {"experience": EXP, "extra_sections": EXTRA, "meta": {"design": "D"}},
                      {"experience": EXP, "extra_sections": EXTRA, "meta": {"omit_sections": ["skills"]}},
                      {"experience": EXP, "extra_sections": [dict(EXTRA[0], after="experience")]}):
            with self.subTest(parts=parts):
                self.assertEqual(self.kinds(**parts), [])


if __name__ == "__main__":
    unittest.main()
