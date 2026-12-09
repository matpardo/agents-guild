import os
import subprocess
import tempfile
import unittest
from pathlib import Path

_SOURCE_SCRIPT = Path(__file__).resolve().parent.parent / "update.sh"


def _git(cwd, *args):
    return subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True).stdout


class UpdateScriptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.home = root / "home"
        self.home.mkdir()
        self.dev = root / "dev"
        self.dev.mkdir()
        _git(self.dev, "init", "-q", "-b", "main")
        _git(self.dev, "config", "user.email", "t@t.com")
        _git(self.dev, "config", "user.name", "t")
        (self.dev / "install.sh").write_text("#!/usr/bin/env bash\necho installed\n")
        (self.dev / "bin").mkdir()
        (self.dev / "bin" / "guild").write_text(
            "#!/usr/bin/env bash\n"
            'if [ "$1" = web ] && [ "$2" = url ]; then exit "$WEB_URL_EXIT"; fi\n'
            'if [ "$1" = web ]; then echo "web $2 ran"; exit "$WEB_RESTART_EXIT"; fi\n'
            'echo "doctor says ${DOCTOR_EXIT:-0}"\nexit ${DOCTOR_EXIT:-0}\n'
        )
        (self.dev / "update.sh").write_text(_SOURCE_SCRIPT.read_text())
        os.chmod(self.dev / "update.sh", 0o755)
        os.chmod(self.dev / "install.sh", 0o755)
        os.chmod(self.dev / "bin" / "guild", 0o755)
        _git(self.dev, "add", "-A")
        _git(self.dev, "commit", "-q", "-m", "first")
        self.origin = root / "origin.git"
        _git(root, "clone", "-q", "--bare", str(self.dev), str(self.origin))
        _git(self.dev, "remote", "add", "origin", str(self.origin))
        _git(self.dev, "fetch", "-q", "origin")
        self.base = root / "base"
        _git(root, "clone", "-q", str(self.origin), str(self.base))
        (self.dev / "feature.txt").write_text("new")
        _git(self.dev, "add", "-A")
        _git(self.dev, "commit", "-q", "-m", "feat: second")
        _git(self.dev, "push", "-q", "origin", "main")

    def _run(self, args, doctor_exit):
        return self._run_with_web(args, doctor_exit, 1, 0)

    def _run_with_web(self, args, doctor_exit, web_url_exit, web_restart_exit):
        env = dict(
            os.environ,
            HOME=str(self.home),
            DOCTOR_EXIT=str(doctor_exit),
            WEB_URL_EXIT=str(web_url_exit),
            WEB_RESTART_EXIT=str(web_restart_exit),
        )
        return subprocess.run(["bash", str(self.base / "update.sh"), *args], capture_output=True, text=True, env=env)

    def test_fast_forwards_the_base_clone_to_origin_main_and_lists_changes(self):
        result = self._run([], 0)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(_git(self.base, "rev-parse", "HEAD"), _git(self.dev, "rev-parse", "origin/main"))
        self.assertIn("feat: second", result.stdout)
        self.assertIn("installed", result.stdout)
        self.assertIn("doctor says 0", result.stdout)

    def test_fast_forwards_while_a_concurrent_fetch_adds_a_branch_to_fetch_head(self):
        hook = self.base / ".git" / "hooks" / "reference-transaction"
        hook.write_text(
            "#!/usr/bin/env bash\n"
            '[ "$1" = committed ] || exit 0\n'
            "grep -q refs/remotes/origin/main || exit 0\n"
            'printf "%s\\t\\tbranch other of origin\\n" "$(git rev-parse HEAD)" >> "$(git rev-parse --git-dir)/FETCH_HEAD"\n'
        )
        os.chmod(hook, 0o755)
        result = self._run([], 0)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(_git(self.base, "rev-parse", "HEAD"), _git(self.dev, "rev-parse", "origin/main"))

    def test_already_up_to_date_is_reported(self):
        self._run([], 0)
        result = self._run([], 0)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("already at", result.stdout)

    def test_refuses_a_base_clone_that_left_main(self):
        _git(self.base, "checkout", "-q", "-b", "feat/x")
        before = _git(self.base, "rev-parse", "HEAD")
        result = self._run([], 0)
        self.assertEqual(result.returncode, 1)
        self.assertIn("is not on main", result.stdout + result.stderr)
        self.assertEqual(_git(self.base, "rev-parse", "HEAD"), before)

    def test_refuses_a_dirty_worktree(self):
        (self.base / "local.txt").write_text("edit")
        before = _git(self.base, "rev-parse", "HEAD")
        result = self._run([], 0)
        self.assertEqual(result.returncode, 1)
        self.assertIn("has local changes", result.stdout + result.stderr)
        self.assertEqual(_git(self.base, "rev-parse", "HEAD"), before)

    def test_doctor_findings_are_shown_without_failing_the_update(self):
        result = self._run([], 1)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("need attention", result.stdout)

    def test_restarts_a_running_web_board(self):
        result = self._run_with_web([], 0, 0, 0)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("web restart ran", result.stdout)
        self.assertIn("doctor says 0", result.stdout)

    def test_leaves_a_stopped_web_board_alone(self):
        result = self._run([], 0)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("web restart ran", result.stdout)

    def test_failed_web_restart_still_runs_the_checks(self):
        result = self._run_with_web([], 0, 0, 1)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("did not restart", result.stdout)
        self.assertIn("doctor says 0", result.stdout)

    def test_rejects_any_argument(self):
        result = self._run([str(self.base)], 0)
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
