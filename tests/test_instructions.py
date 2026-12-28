# -*- coding: utf-8 -*-
"""지침 파일 사이의 연결: 모델에 따라 고르는 이력서 지침, 문서가 가리키는 파일, 문서 속 yaml 견본."""
import fnmatch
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

    def test_guides_are_in_the_wheel_file_list(self):
        """pyproject.toml 의 include 가 두 지침을 고르고 exclude 가 빼지 않는다 (tomllib 은 3.11 부터라 직접 읽는다)."""
        toml = read("pyproject.toml").split("[tool.hatch.build.targets.wheel]", 1)[1].split("\n[", 1)[0]
        lists = {k: re.findall(r'"([^"]+)"', v) for k, v in re.findall(r"^(include|exclude) = \[(.*?)\]", toml, re.M | re.S)}
        for path in glob.glob(os.path.join(REPO, "references", "resume_guide_*.md")):
            name = "references/" + os.path.basename(path)
            with self.subTest(path=name):
                self.assertTrue(any(fnmatch.fnmatch(name, p) for p in lists["include"]))
                self.assertFalse(any(fnmatch.fnmatch(name, p) for p in lists["exclude"]))

    def test_model_versions_in_one_place(self):
        """기준 버전은 tailor.md 에만 있다. 새 모델이 나오면 한 곳만 고친다."""
        version = re.compile(r"\b(?:claude(?! code)|fable|opus|sonnet|haiku|gpt|codex(?! cli))[^\n|.\d]{0,12}\d{1,2}[.-]\d{1,2}(?!\.?\d)", re.I)
        for text in ("gpt-6.3-codex", "Codex 6.3", "Claude는 5.6 이상", "claude-opus-5-6", "Claude Fable 5.2"):
            self.assertRegex(text, version)
        for text in ("Claude Code 2.1.275 이상", "Claude Code 2.1 이상", "Codex 2026-12-28", "GPT 모델 3개"):
            self.assertNotRegex(text, version)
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
