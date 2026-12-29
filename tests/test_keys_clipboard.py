# -*- coding: utf-8 -*-
"""keys set --clipboard: 가짜 클립보드 명령과 가짜 키로만 돈다. 진짜 클립보드는 읽지 않는다 (PATH 를 임시 폴더로 바꾼다)."""
import contextlib
import io
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from unittest import mock

from support import HERE, K  # noqa: F401  (scripts 경로와 임시 keys.FILE)

import dart
import keys
import nps

DART = "0123456789abcdef0123456789abcdef01234567"
NPS = "Fake+Key/" * 9 + "abc=="
OLD = "f" * 40


class Clipboard(unittest.TestCase):
    def setUp(self):
        self.bin = tempfile.mkdtemp(prefix="jobhunt-clip-")
        self.addCleanup(shutil.rmtree, self.bin, True)
        self.addCleanup(lambda: os.path.exists(keys.FILE) and os.remove(keys.FILE))
        env = mock.patch.dict(os.environ, {"PATH": self.bin})
        env.start()
        self.addCleanup(env.stop)

    def tool(self, name, text="", code=0):
        """클립보드 명령 흉내. 내용은 파일에서 읽어 명령 인자에는 나오지 않는다."""
        with open(os.path.join(self.bin, name + ".txt"), "w", encoding="utf-8", newline="") as f:
            f.write(text)
        path = os.path.join(self.bin, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(f'#!/bin/sh\n/bin/cat "$0.txt"\nexit {code}\n')
        os.chmod(path, 0o755)

    def run_set(self, name="dart"):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(keys, "ping") as ping, mock.patch.object(subprocess, "run", wraps=subprocess.run) as run, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = keys.main(["set", name, "--clipboard"])
        self.argv = [c.args[0] for c in run.call_args_list]
        self.ping = ping
        return code, out.getvalue() + err.getvalue()

    def assert_saved(self, name, key):
        code, text = self.run_set(name)
        self.assertEqual(code, 0, text)
        self.assertEqual(keys._read_file()[name], key)
        self.assertEqual(stat.S_IMODE(os.stat(keys.FILE).st_mode), 0o600)
        self.assertNotIn(key, text)
        self.assertNotIn(key, str(self.argv))
        self.ping.assert_called_once_with(name, key)

    def test_macos(self):
        self.tool("pbpaste", DART + "\n")
        self.assert_saved("dart", DART)

    def test_windows_clipboard_first_on_wsl(self):
        self.tool("powershell.exe", NPS + "\r\n")
        self.tool("xclip", "엉뚱한 글")
        self.assert_saved("data_go_kr", NPS)

    def test_next_tool_when_one_fails(self):
        self.tool("wl-paste", code=1)
        self.tool("xclip", DART)
        self.assert_saved("dart", DART)

    def test_no_linux_fallback_when_windows_fails(self):
        self.tool("powershell.exe", code=1)
        self.tool("xclip", DART)                       # 사용자가 방금 복사한 곳이 아니다
        code, shown = self.run_set()
        self.assertEqual(code, 1)
        self.assertNotIn(DART, shown)
        self.assertFalse(os.path.exists(keys.FILE))

    def test_refuses_without_showing(self):
        for name, text in (("dart", "비밀 메모 " + DART), ("dart", DART[:-1]), ("dart", DART + "\n" + DART),
                           ("data_go_kr", "https://example.com/" + DART), ("data_go_kr", "짧음"),
                           ("data_go_kr", DART)):       # 앞서 복사한 DART 키가 남아 있는 경우
            with self.subTest(name=name, text=text):
                self.tool("pbpaste", text)
                code, shown = self.run_set(name)
                self.assertEqual(code, 1)
                self.assertNotIn(text, shown)
                self.assertNotIn(DART[:-1], shown)
                self.assertIn("클립보드", shown)
                self.assertFalse(os.path.exists(keys.FILE))
                self.ping.assert_not_called()

    def test_no_tool(self):
        code, shown = self.run_set()
        self.assertEqual(code, 1)
        self.assertIn("jobhunt keys set dart", shown)
        self.assertFalse(os.path.exists(keys.FILE))

    def test_key_not_shown_when_check_fails(self):
        self.tool("pbpaste", DART)
        out = io.StringIO()
        with mock.patch.object(keys, "ping", side_effect=RuntimeError("DART 오류 010")), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            self.assertEqual(keys.main(["set", "dart", "--clipboard"]), 1)
        self.assertNotIn(DART, out.getvalue())

    # ── 이미 저장한 키가 있을 때: 클립보드의 엉뚱한 글이 쓰던 키를 지우지 않는다
    def replace(self, pings, env=None):
        """pings: 키 값 → ping 이 낼 예외 (None 이면 성공)."""
        keys.save("dart", OLD)
        self.tool("pbpaste", DART)

        def ping(name, key):
            if pings.get(key):
                raise pings[key]
        out = io.StringIO()
        with mock.patch.object(keys, "ping", side_effect=ping), mock.patch.dict(os.environ, env or {}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = keys.main(["set", "dart", "--clipboard"])
        for key in (DART, OLD, *(env or {}).values()):
            self.assertNotIn(key, out.getvalue())
        return code, keys._read_file()["dart"], out.getvalue()

    def test_old_key_kept_when_new_is_rejected(self):
        code, stored, shown = self.replace({DART: RuntimeError(dart.KEY_HELP)})
        self.assertEqual((code, stored), (1, OLD))
        self.assertIn("그대로", shown)

    def test_new_key_kept_when_old_is_rejected_too(self):
        code, stored, _ = self.replace({DART: RuntimeError(dart.KEY_HELP), OLD: RuntimeError(dart.KEY_HELP)})
        self.assertEqual((code, stored), (1, DART))

    def test_old_key_kept_when_check_says_nothing(self):
        for failure in (OSError("x"), RuntimeError("DART 요청 제한 (하루 2만 건): 내일 다시")):
            with self.subTest(failure=type(failure).__name__):
                code, stored, _ = self.replace({DART: failure, OLD: failure})
                self.assertEqual((code, stored), (1, OLD))

    def test_blocked_ip_is_not_a_rejection(self):
        """DART 012 는 접속한 곳의 문제다. 다른 곳에서는 써지는 키를 지우지 않는다."""
        with self.assertRaises(RuntimeError) as cm:
            dart._fail("012", "접근할 수 없는 IP", "기업개황")
        self.assertNotEqual(str(cm.exception), dart.KEY_HELP)
        self.assertEqual(self.replace({DART: cm.exception, OLD: cm.exception})[:2], (1, OLD))

    def test_data_go_kr_rejected_old_key_is_replaced(self):
        keys.save("data_go_kr", "o" * 64)
        self.tool("pbpaste", NPS)
        with mock.patch.object(keys, "ping", side_effect=RuntimeError(nps.KEY_HELP)), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(keys.main(["set", "data_go_kr", "--clipboard"]), 1)
        self.assertEqual(keys._read_file()["data_go_kr"], NPS)
        self.assertIn("새 값으로 바꿨습니다", out.getvalue())

    def test_nps_403_on_both_keeps_new(self):
        """공공데이터포털은 틀린 키에도 아직 활성화 안 된 키에도 403 을 준다. ping 을 흉내 내지 않고 nps 의 판정을 지난다."""
        keys.save("data_go_kr", "o" * 64)
        self.tool("pbpaste", NPS)
        with mock.patch.object(K, "http_get", return_value=(403, "")), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(keys.main(["set", "data_go_kr", "--clipboard"]), 1)
        self.assertEqual(keys._read_file()["data_go_kr"], NPS)
        self.assertNotIn(NPS, out.getvalue())

    def test_unchecked_new_key_is_said_so(self):
        for failure in (OSError("x"), RuntimeError("DART 요청 제한 (하루 2만 건): 내일 다시")):
            with self.subTest(failure=type(failure).__name__):
                _, stored, shown = self.replace({DART: failure, OLD: RuntimeError(dart.KEY_HELP)})
                self.assertEqual(stored, DART)
                self.assertIn("확인하지 못한 채 저장", shown)
                self.assertNotIn("키도 거절", shown)

    def test_passing_key_replaces_old(self):
        self.assertEqual(self.replace({})[:2], (0, DART))

    def test_checks_the_stored_value_not_the_environment(self):
        code, stored, shown = self.replace({DART: RuntimeError(dart.KEY_HELP)}, env={"JOBHUNT_DART_KEY": "e" * 40})
        self.assertEqual((code, stored), (1, OLD))
        self.tool("pbpaste", DART)
        os.remove(keys.FILE)
        with mock.patch.object(keys, "ping") as ping, mock.patch.dict(os.environ, {"JOBHUNT_DART_KEY": "e" * 40}), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(keys.main(["set", "dart", "--clipboard"]), 0)
        ping.assert_called_once_with("dart", DART)
        self.assertIn("JOBHUNT_DART_KEY", out.getvalue())

    def test_bom_and_refusal_names_the_fallback(self):
        self.tool("pbpaste", "\ufeff" + DART + "\r\n")
        self.assert_saved("dart", DART)
        for text in ("", "\ufeff", "메모"):
            self.tool("pbpaste", text)
            code, shown = self.run_set()
            self.assertEqual(code, 1)
            self.assertIn("jobhunt keys set dart 로", shown)


class Guide(unittest.TestCase):
    def test_dart_form_and_renewal(self):
        text = keys.guide("dart")
        self.assertIn("확인 URL", text)
        self.assertIn("2년", text)
        self.assertIn("--clipboard", text)


if __name__ == "__main__":
    unittest.main()
