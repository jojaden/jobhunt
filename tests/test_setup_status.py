# -*- coding: utf-8 -*-
"""설정 상태(setup_status.py): 예시 그대로 · 덜 채움 · 없음 판정과 scan · score · report 의 알림."""
import contextlib
import io
import os
import shutil
import unittest

from support import FIXTURES, K

import score
import setup_status as status

ITEM = {i.key: i for i in status.ITEMS}
MINE = {
    "profile": "name: 김가나\nemail: gana@example.org\nphone: 010-1111-2222\n",
    "projects": "- {id: a, title: 가상 프로젝트, status: confirmed}\n",
    "targets": "roles: [{name: 프론트엔드, fit: primary}]\nscoring: {}\n",
    "brief": "# 1차 선별 요약\n\n프론트엔드 3년차\n",
    "sources": "title_filter: {positive: [프론트엔드]}\n",
}


class Status(unittest.TestCase):
    def setUp(self):
        self.addCleanup(self.reset)
        self.reset()

    def reset(self):
        for k in ITEM:
            if os.path.exists(K.P[k]):
                os.remove(K.P[k])
        shutil.copy(os.path.join(FIXTURES, "sources.yaml"), K.P["sources"])

    def put(self, key, text):
        K.write_text(K.P[key], text)

    def state(self, key):
        return status.check(ITEM[key])

    def out(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(status.main([]), 0)
        return buf.getvalue()

    def test_missing(self):
        os.remove(K.P["sources"])
        self.assertEqual({self.state(k)[0] for k in ITEM}, {status.MISSING})
        self.assertIn('다음 할 일: 이력서를 에이전트에게 주고 "처음 설정해줘"', self.out())

    def test_copied_example(self):
        for k, item in ITEM.items():
            shutil.copy(status.example_path(item), K.P[k])
            self.assertEqual(self.state(k)[0], status.EXAMPLE, k)

    def test_filled(self):
        for k, text in MINE.items():
            self.put(k, text)
            self.assertEqual(self.state(k)[0], status.DONE, k)
        self.assertIn("공고 찾아줘", self.out())

    def test_partial(self):
        self.put("profile", "name: 김가나\n")
        self.assertEqual(self.state("profile"), (status.PARTIAL, "빈 칸: email"))
        self.put("projects", "- {id: a, status: needs_check}\n")
        self.assertEqual(self.state("projects")[0], status.PARTIAL)
        self.put("targets", "roles: [{name: 프론트엔드}]\n")
        self.assertIn("예시 인물의 선호", self.state("targets")[1])
        self.put("targets", "scoring: {}\n")
        self.assertEqual(self.state("targets")[0], status.PARTIAL)

    def test_broken_file(self):
        """깨진 yaml 이나 다른 형식이어도 멈추지 않고 어디가 틀렸는지 알린다."""
        self.put("targets", "roles: [\n")
        self.assertIn("yaml 형식", self.state("targets")[1])
        for text in ("projects: []\n", "- 글만 적은 줄\n"):
            self.put("projects", text)
            self.assertEqual(self.state("projects")[0], status.PARTIAL)

    def test_score_warns_on_stderr(self):
        """점수 표(표준 출력)는 그대로 두고 알림은 표준 오류로."""
        path = os.path.join(os.path.dirname(K.P["targets"]), "judgment.yaml")
        self.addCleanup(lambda: os.remove(path))
        K.write_text(path, "company: 가나다랩\nrole: 백엔드\nurl: https://example.com/1\nrequired: []\npreferred: []\n")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            score.main([path, "--json"])
        self.assertNotIn("설정이 덜 끝나", out.getvalue())
        self.assertIn("목표·조건 없음", err.getvalue())
        self.put("targets", MINE["targets"])
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            score.main([path, "--json"])
        self.assertEqual(err.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
