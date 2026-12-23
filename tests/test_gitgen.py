"""진짜 키와 인터넷 없이 하는 검사. 실행: python3 -m unittest discover tests"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from gitgen import polish, safe  # noqa: E402
from gitgen.convention import Convention  # noqa: E402

KEY = "fake-key-for-test"
COMMIT = {"title": "feat: 인사 추가", "bullets": ["hello.py에 인사 추가"]}
PR = {"title": "feat: 인사 추가", "why": ["필요해서"], "what": ["인사 추가"], "how_to_test": ["python3 hello.py"]}


class FakeAI(BaseHTTPRequestHandler):
    status, answer, reason, calls = 200, {}, "STOP", []

    def do_POST(self):
        FakeAI.calls.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(FakeAI.status)
        self.end_headers()
        if FakeAI.status == 200:
            part = {"text": json.dumps(FakeAI.answer, ensure_ascii=False)}
            body = {"candidates": [{"content": {"parts": [part]}, "finishReason": FakeAI.reason}], "usageMetadata": {"totalTokenCount": 7}}
        else:
            body = {"error": {"message": f"bad key {KEY}"}}
        self.wfile.write(json.dumps(body).encode())

    def log_message(self, *args):
        pass


class CliTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), FakeAI)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        FakeAI.status, FakeAI.answer, FakeAI.reason, FakeAI.calls = 200, COMMIT, "STOP", []
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name)
        self.git("init", "-q", "-b", "main")
        self.write("hello.py", "print('hi')\n")

    def git(self, *args):
        who = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", *who, *args], cwd=self.repo, check=True, capture_output=True)

    def write(self, name, text):
        (self.repo / name).write_text(text, encoding="utf-8")

    def commit_all(self):
        self.git("add", ".")
        self.git("commit", "-qm", "x")

    def run_cli(self, *args, key=KEY, cwd=None):
        env = {**os.environ, "PYTHONUTF8": "1", "AI_API_KEY": key, "AI_API_BASE": f"http://127.0.0.1:{self.server.server_port}"}
        return subprocess.run([sys.executable, str(ROOT / "main.py"), *args], cwd=cwd or self.repo, env=env, capture_output=True, text=True, encoding="utf-8")

    def sent(self):
        return FakeAI.calls[0]["contents"][0]["parts"][0]["text"]

    def test_no_changes(self):
        self.commit_all()
        done = self.run_cli("commit")
        self.assertEqual((done.returncode, FakeAI.calls), (0, []))
        self.assertIn("변경 사항이 없습니다", done.stderr)

    def test_new_file_needs_git_add(self):
        done = self.run_cli("commit")
        self.assertIn("git add", done.stderr)
        self.assertEqual(FakeAI.calls, [])

    def test_first_commit_is_supported(self):
        self.git("add", ".")
        done = self.run_cli("commit")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("feat: 인사 추가\n\n- hello.py", done.stdout)
        self.assertEqual(len(FakeAI.calls), 1)

    def test_staged_changes_only(self):
        self.write("한글.txt", "a\n")
        self.commit_all()
        self.write("hello.py", "STAGED\n")
        self.git("add", "hello.py")
        self.write("한글.txt", "UNSTAGED\n")
        self.run_cli("commit")
        self.assertIn("STAGED", self.sent())
        self.assertNotIn("UNSTAGED", self.sent())
        self.assertNotIn("한글.txt", self.sent())

    def test_pr_sees_branch_commits(self):
        self.commit_all()
        self.git("switch", "-qc", "feature/x")
        self.write("hello.py", "IN_BRANCH\n")
        self.commit_all()
        FakeAI.answer = PR
        done = self.run_cli("pr")
        self.assertIn("IN_BRANCH", self.sent())
        for text in ("--- PR Title ---", "## Why\n- ", "## What\n- ", "## How to Test\n- "):
            self.assertIn(text, done.stdout)

    def test_pr_with_wrong_base(self):
        self.commit_all()
        done = self.run_cli("pr", "--base", "nope")
        self.assertEqual(done.returncode, 1)
        self.assertIn("--base", done.stderr)

    def test_options_reach_the_api(self):
        self.git("add", ".")
        self.run_cli("commit", "--temperature", "1.2", "-max-tokens", "99", "--why", "이유다")
        config = FakeAI.calls[0]["generationConfig"]
        self.assertEqual((config["temperature"], config["maxOutputTokens"]), (1.2, 99))
        self.assertIn("이유다", self.sent())

    def test_missing_key(self):
        self.git("add", ".")
        done = self.run_cli("commit", key="")
        self.assertEqual(done.returncode, 1)
        self.assertIn("AI_API_KEY", done.stderr)

    def test_api_error_shows_reason_but_not_key(self):
        self.git("add", ".")
        FakeAI.status = 401
        done = self.run_cli("commit")
        self.assertEqual(done.returncode, 1)
        self.assertIn("401", done.stderr)
        self.assertNotIn(KEY, done.stderr)

    def test_cut_answer_is_explained(self):
        self.git("add", ".")
        FakeAI.reason = "MAX_TOKENS"
        self.assertIn("--max-tokens", self.run_cli("commit").stderr)

    def test_not_at_repo_root(self):
        (self.repo / "sub").mkdir()
        self.assertEqual(self.run_cli("commit", cwd=self.repo / "sub").returncode, 1)

    def test_safe_mode_on_and_off(self):
        self.write("a.py", 'password = "hunter2"\nmail = "me@example.com"\n')
        self.write(".env", "AI_API_KEY=topsecret\n")
        self.git("add", ".")
        on = self.run_cli("commit", "--dry-run").stdout
        off = self.run_cli("commit", "--dry-run", "--no-safe-mode").stdout
        for secret in ("hunter2", "me@example.com", "topsecret"):
            self.assertNotIn(secret, on)
            self.assertIn(secret, off)
        self.assertEqual(FakeAI.calls, [])

    def test_convention_file(self):
        self.write(".ai-gitgen.json", '{"prefixes": ["Feat"], "checklist": ["확인했나"]}')
        self.commit_all()
        self.write("hello.py", "x\n")
        FakeAI.answer = PR
        done = self.run_cli("pr")
        self.assertIn("- [ ] 확인했나", done.stdout)
        self.assertIn("규칙에 없습니다", done.stderr)
        self.write(".ai-gitgen.json", '{"prefix": ["Feat"]}')
        self.assertIn("모르는 항목", self.run_cli("pr").stderr)


class SafeTest(unittest.TestCase):
    def check(self, text, secret):
        self.assertNotIn(secret, safe.mask(text, [], safe.Report()))

    def test_secrets_are_masked(self):
        for text, secret in [
            ("k = AIza" + "a" * 35, "AIza"), ("ghp_" + "b" * 36, "bbbb"), ("AKIA" + "C" * 16, "CCCC"),
            ("+-----BEGIN PRIVATE KEY-----\n+abc\n+-----END PRIVATE KEY-----", "abc"),
            ("postgres://user:pw123@host/db", "pw123"), ("010-1234-5678", "1234"), ("900101-1234567", "1234567"),
            ("+DB_PASSWORD=plain", "plain"), ('"api_key": "zzz"', "zzz"),
        ]:
            with self.subTest(text=text[:20]):
                self.check(text, secret)

    def test_ordinary_code_is_kept(self):
        code = "+token = read_token()\n+max_tokens = 200\n+key = os.environ['AI_API_KEY']\n+x = 2026-12-23\n"
        self.assertEqual(safe.mask(code, [], safe.Report()), code)

    def test_limits(self):
        one = "diff --git a/{0} b/{0}\n+1\n+2\n"
        text, report = safe.protect("".join(one.format(name) for name in "abc"), 2, 4, [])
        self.assertEqual((report.files_sent, report.lines_sent, len(text.splitlines())), (2, 4, 4))
        self.assertTrue(report.cut)


class PolishTest(unittest.TestCase):
    def test_long_title_is_cut_at_a_word(self):
        head, _, notes = polish.commit({"title": "feat: " + "가나다 " * 40}, Convention())
        self.assertLessEqual(len(head), 72)
        self.assertTrue(head.endswith("가나다"))
        self.assertTrue(notes)

    def test_newline_and_bullet_marks(self):
        head, body, _ = polish.commit({"title": "fix: 하나\n둘.", "bullets": ["- 셋", "", "넷"]}, Convention())
        self.assertEqual((head, body), ("fix: 하나 둘", "- 셋\n- 넷"))

    def test_empty_section_gets_a_visible_blank(self):
        _, body, notes = polish.pull_request({"title": "feat: a", "why": [], "what": ["b"], "how_to_test": ["c"]}, Convention())
        self.assertIn("## Why\n- (AI가", body)
        self.assertTrue(notes)


if __name__ == "__main__":
    unittest.main()
