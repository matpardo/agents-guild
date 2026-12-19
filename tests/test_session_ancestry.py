import os
import subprocess
import sys
import unittest
from pathlib import Path

from guild import due_jobs, session_info
from tests.testutil import GuildTestCase, write_fake_claude

_GUILD = Path(__file__).resolve().parents[1] / "bin" / "guild"
_RUN_ARGV = "import subprocess, sys; sys.exit(subprocess.run(sys.argv[1:]).returncode)"


@unittest.skipUnless(Path("/proc/self/stat").exists(), "needs /proc")
class SessionAncestryTests(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.claude = write_fake_claude(self.bin_dir)

    def _under_claude(self, argv):
        return subprocess.run(
            [str(self.claude), "-c", _RUN_ARGV, *argv], capture_output=True, text=True, timeout=60, check=False
        )

    def test_human_identity_is_refused_under_claude_code(self):
        result = self._under_claude([str(_GUILD), "whoami"])
        self.assertEqual(result.returncode, 1)
        self.assertIn(session_info.UNIDENTIFIED_SESSION, result.stderr)

    def test_refusal_reaches_through_intermediate_processes(self):
        result = self._under_claude([sys.executable, "-c", _RUN_ARGV, str(_GUILD), "whoami"])
        self.assertEqual(result.returncode, 1)

    def test_a_session_with_its_id_still_works(self):
        os.environ["CLAUDE_CODE_SESSION_ID"] = "sess-1"
        result = self._under_claude([str(_GUILD), "whoami"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("session: sess-1", result.stdout)

    def test_statusline_names_its_session_so_it_still_works(self):
        result = self._under_claude([str(_GUILD), "statusline", "--session", "sess-1"])
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_detached_jobs_leave_the_session_tree(self):
        result = self._under_claude(due_jobs.launcher_argv(["whoami"]))
        self.assertIn("session: (none, human)", result.stdout, result.stderr)


@unittest.skipUnless(Path("/proc/self/stat").exists(), "needs /proc")
class RunsUnderClaudeCodeTests(unittest.TestCase):
    def test_a_recorded_session_pid_counts_whatever_its_name(self):
        self.assertTrue(session_info.runs_under_claude_code(os.getpid(), {os.getppid()}))

    def test_an_unreadable_process_is_not_claude_code(self):
        self.assertFalse(session_info.runs_under_claude_code(2**31 - 1, set()))


class ParentAndNameTests(unittest.TestCase):
    def test_name_with_spaces_and_parens(self):
        self.assertEqual(session_info._parent_and_name("12 (a b) c) S 7 1 1"), (7, "a b) c"))

    def test_garbage_returns_none(self):
        self.assertIsNone(session_info._parent_and_name("no parens"))
        self.assertIsNone(session_info._parent_and_name("1 (x) S"))
