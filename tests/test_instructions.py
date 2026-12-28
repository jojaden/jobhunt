# -*- coding: utf-8 -*-
"""지침 파일 사이의 연결: 모델에 따라 고르는 이력서 지침, 문서가 가리키는 파일, 문서 속 yaml 견본."""
import glob
import os
import re
import unittest

import yaml

from support import HERE

import check

REPO = os.path.dirname(HERE)
TAILOR = os.path.join("modes", "tailor.md")


def read(path):
    with open(os.path.join(REPO, path), encoding="utf-8") as f:
        return f.read()


def documents():
    names = ["SKILL.md", "AGENTS.md", "README.md", "README.en.md"]
    for folder in ("modes", "references"):
        names += [os.path.relpath(p, REPO) for p in sorted(glob.glob(os.path.join(REPO, folder, "*.md")))]
    return names


class Instructions(unittest.TestCase):
    def test_model_table_covers_every_resume_guide(self):
        """tailor.md 의 표가 고르는 파일 = references/ 에 있는 이력서 지침. 지침끼리는 서로 가리키지 않는다 (하나만 읽으므로)."""
        chosen = re.findall(r"^\|[^|]+\| `(references/resume_guide_\w+\.md)` \|$", read(TAILOR), re.M)
        there = ["references/" + os.path.basename(p) for p in glob.glob(os.path.join(REPO, "references", "resume_guide*.md"))]
        self.assertEqual(len(chosen), 2)
        self.assertEqual(sorted(chosen), sorted(there))
        for path in chosen:
            self.assertNotIn("resume_guide_", read(path))

    def test_guides_are_packaged(self):
        toml = read("pyproject.toml")
        self.assertIn('"references/**"', toml)
        self.assertIn('"references" = "jobhunt/references"', toml)

    def test_model_versions_in_one_place(self):
        """기준 버전은 tailor.md 에만 있다. 새 모델이 나오면 한 곳만 고친다."""
        version = re.compile(r"\b(?:Claude|Fable|Opus|Sonnet|Haiku|GPT)[ -]?(?:[A-Z][a-z]+ )?\d+[.-]\d+")
        self.assertEqual([p for p in documents() if version.search(read(p))], [TAILOR])

    def test_named_files_exist(self):
        for doc in documents():
            for path in set(re.findall(r"(?<![\w/.])(?:modes|references)/\w+\.(?:md|yaml|json)", read(doc))):
                with self.subTest(doc=doc, path=path):
                    self.assertTrue(os.path.exists(os.path.join(REPO, path)))

    def test_detailed_guide_sample_fits_the_format(self):
        block = read("references/resume_guide_detailed.md").split("```yaml", 1)[1].split("```", 1)[0]
        self.assertEqual(check.schema_issues({"projects": [{"title": "t", **yaml.safe_load(block)}]}), [])


if __name__ == "__main__":
    unittest.main()
