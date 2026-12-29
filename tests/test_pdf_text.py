# -*- coding: utf-8 -*-
"""PDF 에서 글자로 뽑히지 않는 문자를 잡는지, 이력서 CSS 가 그런 문자를 만들지 않는지."""
import unittest

import support  # noqa: F401

import check
import render


class PdfText(unittest.TestCase):
    def test_private_use_characters_are_counted(self):
        self.assertEqual(check.unreadable_chars("010-0000-0000 · 820ms → 240ms ① 한글"), 0)
        self.assertEqual(check.unreadable_chars("\ue071\ue070 회"), 2)
        self.assertEqual(check.unreadable_chars(None), 0)

    def test_designs_use_no_alternate_glyphs(self):
        for name, css in render.DESIGNS.items():
            with self.subTest(design=name):
                self.assertNotIn("font-variant-numeric", css)
                self.assertNotIn("font-feature-settings", css)


if __name__ == "__main__":
    unittest.main()
