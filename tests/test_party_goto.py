import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from guild import context, db, paths, session_info, timeutil, tmux_windows
from guild.commands import party_goto, web_actions
from guild.errors import GuildError
from tests.testutil import GuildTestCase

_START = ["party", "start", "alpha", "--reason", "test reason", "--goal", "test goal", "--done-when", "test done"]
_PANES = "%1\tguild:3\talpha\n%2\tguild:7\talpha\n"


class GotoTmux:
    def __init__(self, panes, clients):
        self._panes = panes
        self._clients = clients
        self.switches = []

    def installed(self):
        return True

    def run(self, args):
        if args[0] == "list-panes":
            return 0, self._panes
        if args[0] == "list-clients":
            return (0 if self._clients is not None else 1), self._clients or ""
        if args[0] == "switch-client":
            self.switches.append(args)
            return 0, ""
        raise AssertionError(args)


class LatestClientTests(unittest.TestCase):
    def test_picks_the_most_recent_activity(self):
        tmux = GotoTmux("", "90\t/dev/pts/1\n1000\t/dev/pts/2\n300\t/dev/pts/3\nbroken\n")
        self.assertEqual(tmux_windows.latest_client(tmux), "/dev/pts/2")

    def test_none_without_clients(self):
        self.assertIsNone(tmux_windows.latest_client(GotoTmux("", "")))

    def test_none_when_tmux_fails(self):
        self.assertIsNone(tmux_windows.latest_client(GotoTmux("", None)))


class PartyGotoTests(GuildTestCase):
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
        self._run_in_pane(os.getppid(), "sess-1", "alpha-g1", "%1")
        self._run_in_pane(os.getpid(), "sess-2", "alpha-g2", "%2")

    def _run_in_pane(self, pid, session_id, name, pane):
        self.write_session(pid, session_id, name)
        (self.proc / str(pid)).mkdir(exist_ok=True)
        (self.proc / str(pid) / "environ").write_bytes(b"TMUX_PANE=" + pane.encode() + b"\0")

    def _ctx(self, session_id):
        conn = db.connect(paths.db_path())
        self.addCleanup(conn.close)
        return context.RunContext(
            conn,
            session_id,
            None,
            timeutil.utcnow(),
            None,
            paths.claude_sessions_dir(),
            paths.projects_config_dir(),
            paths.state_dir(),
        )

    def test_board_switches_the_latest_client(self):
        tmux = GotoTmux(_PANES, "10\tc1\n20\tc2\n")
        message = party_goto.goto_from_board(self._ctx(None), "alpha", "guild:3", tmux)
        self.assertEqual(message, "switched to guild:3")
        self.assertEqual(tmux.switches, [["switch-client", "-c", "c2", "-t", "guild:3"]])

    def test_board_without_a_client_fails(self):
        tmux = GotoTmux(_PANES, "")
        with self.assertRaises(GuildError) as raised:
            party_goto.goto_from_board(self._ctx(None), "alpha", "guild:3", tmux)
        self.assertEqual(raised.exception.message, "no tmux client attached: run tmux attach -t guild")
        self.assertEqual(tmux.switches, [])

    def test_board_refuses_a_window_the_party_is_not_in(self):
        tmux = GotoTmux(_PANES, "10\tc1\n")
        with self.assertRaises(GuildError) as raised:
            party_goto.goto_from_board(self._ctx(None), "alpha", "guild:9", tmux)
        self.assertEqual(raised.exception.message, "party alpha is not in window guild:9; refresh")
        self.assertEqual(tmux.switches, [])

    def test_unknown_party_fails(self):
        with self.assertRaises(GuildError) as raised:
            party_goto.goto_from_board(self._ctx(None), "nope", "guild:3", GotoTmux(_PANES, "10\tc1\n"))
        self.assertEqual(raised.exception.message, "unknown party 'nope'")

    def test_terminal_inside_tmux_switches_the_current_client_to_the_current_generation(self):
        tmux = GotoTmux(_PANES, "")
        message = party_goto.goto_from_terminal(self._ctx(None), "alpha", None, tmux, True)
        self.assertEqual(message, "switched to guild:7")
        self.assertEqual(tmux.switches, [["switch-client", "-t", "guild:7"]])

    def test_terminal_honors_an_explicit_window(self):
        tmux = GotoTmux(_PANES, "")
        party_goto.goto_from_terminal(self._ctx(None), "alpha", "guild:3", tmux, True)
        self.assertEqual(tmux.switches, [["switch-client", "-t", "guild:3"]])

    def test_terminal_outside_tmux_prints_the_attach_command(self):
        tmux = GotoTmux(_PANES, "")
        message = party_goto.goto_from_terminal(self._ctx(None), "alpha", None, tmux, False)
        self.assertEqual(message, "tmux attach -t guild:7")
        self.assertEqual(tmux.switches, [])

    def test_terminal_without_a_live_window_fails(self):
        with self.assertRaises(GuildError) as raised:
            party_goto.goto_from_terminal(self._ctx(None), "alpha", None, GotoTmux("", ""), True)
        self.assertEqual(raised.exception.message, "party alpha has no live tmux window")

    def test_terminal_refuses_a_claude_session(self):
        tmux = GotoTmux(_PANES, "")
        with self.assertRaises(GuildError) as raised:
            party_goto.goto_from_terminal(self._ctx("sess-2"), "alpha", None, tmux, True)
        self.assertIn("not inside a Claude Code session", raised.exception.message)
        self.assertEqual(tmux.switches, [])

    def test_cli_command_reads_the_tmux_environment(self):
        tmux = GotoTmux(_PANES, "")
        with mock.patch.object(tmux_windows, "Tmux", return_value=tmux), mock.patch.dict(os.environ, {"TMUX": "x"}):
            code, out, err = self.run_cli(["party", "goto", "alpha", "--window", "guild:3"], None, self.repo_dir)
        self.assertEqual((code, out.strip()), (0, "switched to guild:3"), err)
        with mock.patch.object(tmux_windows, "Tmux", return_value=tmux), mock.patch.dict(os.environ, {"TMUX": ""}):
            code, out, err = self.run_cli(["party", "goto", "alpha"], None, self.repo_dir)
        self.assertEqual((code, out.strip()), (0, "tmux attach -t guild:7"), err)

    def test_web_action_switches_the_latest_client(self):
        tmux = GotoTmux(_PANES, "10\tc1\n")
        with mock.patch.object(tmux_windows, "Tmux", return_value=tmux):
            message = web_actions.run_party_goto("alpha", "guild:7")
        self.assertEqual(message, "switched to guild:7")
        self.assertEqual(tmux.switches, [["switch-client", "-c", "c1", "-t", "guild:7"]])
