import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from guild import context, db, paths, session_info, timeutil, tmux_windows
from guild.commands import board as board_commands
from guild.commands import board_text
from tests.fake_tmux import NoTmux
from tests.testutil import GuildTestCase

_START = ["party", "start", "alpha", "--reason", "test reason", "--goal", "test goal", "--done-when", "test done"]


class PanesTmux:
    def __init__(self, returncode, output):
        self._returncode = returncode
        self._output = output

    def installed(self):
        return True

    def run(self, args):
        assert args[0] == "list-panes"
        return self._returncode, self._output


class TmuxPaneOfTests(unittest.TestCase):
    def _proc(self, environ):
        proc = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(proc))
        (proc / "42").mkdir()
        if environ is not None:
            (proc / "42" / "environ").write_bytes(environ)
        patcher = mock.patch.object(session_info, "_PROC", proc)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_reads_the_pane_from_the_environment(self):
        self._proc(b"HOME=/h\0TMUX_PANE=%7\0PATH=/bin\0")
        self.assertEqual(session_info.tmux_pane_of(42), "%7")

    def test_none_without_the_variable(self):
        self._proc(b"HOME=/h\0")
        self.assertIsNone(session_info.tmux_pane_of(42))

    def test_none_when_the_environment_is_unreadable(self):
        self._proc(None)
        self.assertIsNone(session_info.tmux_pane_of(42))


class PaneTargetsTests(unittest.TestCase):
    def test_parses_one_target_per_pane(self):
        tmux = PanesTmux(0, "%1\tguild:3\talpha\n%2\tguild:7\tbeta\nbroken\n")
        self.assertEqual(tmux_windows.pane_targets(tmux), {"%1": ("guild:3", "alpha"), "%2": ("guild:7", "beta")})

    def test_empty_when_tmux_fails(self):
        self.assertEqual(tmux_windows.pane_targets(PanesTmux(1, "")), {})

    def test_empty_when_tmux_missing(self):
        self.assertEqual(tmux_windows.pane_targets(NoTmux()), {})


class PartyWindowsTests(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.repo_dir = self.register_project("acme", ["acme/app"])
        subprocess.run(["git", "init", "-q", "-b", "feature/x"], cwd=str(self.repo_dir), check=True)
        self.run_cli(_START, "sess-1", self.repo_dir)
        self.run_cli(["handoff", "--in-flight", "x", "--learned", "y", "--next", "x"], "sess-1", self.repo_dir)
        code, out, err = self.run_cli(["party", "resume", "alpha"], "sess-2", self.repo_dir)
        self.assertEqual(code, 0, err)
        proc = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(proc))
        self.proc = proc
        patcher = mock.patch.object(session_info, "_PROC", proc)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _run_in_pane(self, pid, session_id, name, pane):
        self.write_session(pid, session_id, name)
        (self.proc / str(pid)).mkdir(exist_ok=True)
        (self.proc / str(pid) / "environ").write_bytes(b"TMUX_PANE=" + pane.encode() + b"\0")

    def _ctx(self):
        conn = db.connect(paths.db_path())
        self.addCleanup(conn.close)
        return context.RunContext(
            conn,
            None,
            None,
            timeutil.utcnow(),
            None,
            paths.claude_sessions_dir(),
            paths.projects_config_dir(),
            paths.state_dir(),
        )

    def _party(self, tmux):
        return board_commands.board_model(self._ctx(), tmux)["parties"][0]

    def _board_text(self, tmux):
        return "\n".join(board_text.render_board(self._ctx(), tmux, None, None, False, 100))

    def test_two_generations_in_two_windows_are_listed_and_flagged(self):
        self._run_in_pane(os.getppid(), "sess-1", "alpha-g1", "%1")
        self._run_in_pane(os.getpid(), "sess-2", "alpha-g2", "%2")
        tmux = PanesTmux(0, "%1\tguild:3\talpha\n%2\tguild:7\talpha\n")
        windows = self._party(tmux)["tmux_windows"]
        self.assertEqual(
            [(w["target"], w["generation"], w["current"]) for w in windows],
            [("guild:3", 1, False), ("guild:7", 2, True)],
        )
        self.assertIn("in 2 tmux windows: guild:3 (gen 1), guild:7 (gen 2)", self._board_text(tmux))

    def test_two_generations_in_one_window_list_it_once(self):
        self._run_in_pane(os.getppid(), "sess-1", "alpha-g1", "%1")
        self._run_in_pane(os.getpid(), "sess-2", "alpha-g2", "%2")
        tmux = PanesTmux(0, "%1\tguild:3\talpha\n%2\tguild:3\talpha\n")
        self.assertEqual([w["target"] for w in self._party(tmux)["tmux_windows"]], ["guild:3"])
        text = self._board_text(tmux)
        self.assertIn("  tmux: guild:3\n", text + "\n")
        self.assertNotIn("tmux windows", text)

    def test_window_name_shown_when_it_differs_from_the_party(self):
        self._run_in_pane(os.getpid(), "sess-2", "alpha-g2", "%2")
        text = self._board_text(PanesTmux(0, "%2\tguild:4\tother\n"))
        self.assertIn('tmux: guild:4 (window "other")', text)

    def test_nothing_without_tmux_information(self):
        self._run_in_pane(os.getpid(), "sess-2", "alpha-g2", "%2")
        self.assertEqual(self._party(NoTmux())["tmux_windows"], [])
        self.assertNotIn("tmux", self._board_text(NoTmux()))

    def test_session_outside_tmux_is_not_listed(self):
        self._run_in_pane(os.getpid(), "sess-2", "alpha-g2", "%9")
        self.assertEqual(self._party(PanesTmux(0, "%2\tguild:7\talpha\n"))["tmux_windows"], [])
