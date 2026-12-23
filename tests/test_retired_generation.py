import json
import os
import subprocess

from guild import context, db, paths, timeutil
from guild.commands import board as board_commands
from tests.fake_tmux import NoTmux
from tests.testutil import GuildTestCase

_START = ["party", "start", "alpha", "--reason", "test reason", "--goal", "test goal", "--done-when", "test done"]


class RetiredGenerationTests(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.repo_dir = self.register_project("acme", ["acme/app"])
        subprocess.run(["git", "init", "-q", "-b", "feature/x"], cwd=str(self.repo_dir), check=True)
        self.run_cli(_START, "sess-1", self.repo_dir)
        self.run_cli(["handoff", "--in-flight", "x", "--learned", "y", "--next", "x"], "sess-1", self.repo_dir)

    def _hand_over(self):
        code, out, err = self.run_cli(["party", "resume", "alpha"], "sess-2", self.repo_dir)
        self.assertEqual(code, 0, err)

    def _model_party(self):
        conn = db.connect(paths.db_path())
        self.addCleanup(conn.close)
        ctx = context.RunContext(
            conn,
            None,
            None,
            timeutil.utcnow(),
            None,
            paths.claude_sessions_dir(),
            paths.projects_config_dir(),
            paths.state_dir(),
        )
        return board_commands.board_model(ctx, NoTmux())["parties"][0]

    def test_state_command_refuses_retired_session(self):
        self._hand_over()
        code, out, err = self.run_cli(["next"], "sess-1", self.repo_dir)
        self.assertEqual(code, 1)
        self.assertIn("retired", err)
        self.assertIn("alpha-g2", err)
        self.assertIn("/goal clear", err)

    def test_handoff_without_new_generation_keeps_session_unretired(self):
        code, out, err = self.run_cli(["next"], "sess-1", self.repo_dir)
        self.assertNotIn("retired", err)
        code, out, err = self.run_cli(["party", "resume", "alpha"], "sess-1", self.repo_dir)
        self.assertEqual(code, 0, err)

    def test_retired_session_cannot_start_a_party(self):
        self._hand_over()
        start_beta = ["party", "start", "beta"] + _START[3:]
        code, out, err = self.run_cli(start_beta, "sess-1", self.repo_dir)
        self.assertEqual(code, 1)
        self.assertIn("retired", err)

    def test_retired_session_cannot_start_an_adventurer(self):
        self._hand_over()
        code, out, err = self.run_cli(
            ["adventurer", "start", "job", "--task", "demo/T01", "--reason", "r"], "sess-1", self.repo_dir
        )
        self.assertEqual(code, 1)
        self.assertIn("retired", err)

    def test_resume_refused_while_leader_is_live(self):
        self._hand_over()
        self.write_session(os.getpid(), "sess-2", "alpha-g2")
        code, out, err = self.run_cli(["party", "resume", "alpha"], "sess-1", self.repo_dir)
        self.assertEqual(code, 1)
        self.assertIn("alpha-g2", err)
        self.assertIn("live", err)

    def test_resume_allowed_when_leader_is_gone(self):
        self._hand_over()
        code, out, err = self.run_cli(["party", "resume", "alpha"], "sess-1", self.repo_dir)
        self.assertEqual(code, 0, err)
        self.assertIn("generation 3", out)

    def test_retired_push_asks_human(self):
        self._hand_over()
        code, out, err = self.run_hook(
            "pre-pr-owner",
            {
                "session_id": "sess-1",
                "cwd": str(self.repo_dir),
                "tool_name": "Bash",
                "tool_input": {"command": "git push origin feature/x"},
            },
        )
        decision = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "ask")
        self.assertIn("alpha-g2", decision["permissionDecisionReason"])

    def test_retired_read_command_is_silent(self):
        self._hand_over()
        code, out, err = self.run_hook(
            "pre-pr-owner",
            {
                "session_id": "sess-1",
                "cwd": str(self.repo_dir),
                "tool_name": "Bash",
                "tool_input": {"command": "git status"},
            },
        )
        self.assertEqual((code, out), (0, ""))

    def test_prompt_submit_tells_retired_session_to_stop(self):
        self._hand_over()
        payload = {"session_id": "sess-1", "cwd": str(self.repo_dir)}
        for _ in range(2):
            code, out, err = self.run_hook("prompt-submit", payload)
            self.assertIn("retired", out)
            self.assertNotIn("session not bound", out)

    def test_board_flags_live_stale_generation(self):
        self._hand_over()
        self.write_session(os.getpid(), "sess-2", "alpha-g2")
        self.assertFalse(self._model_party()["stale_generation_live"])
        self.write_session(os.getppid(), "sess-1", "alpha-g1")
        self.assertTrue(self._model_party()["stale_generation_live"])
        code, out, err = self.run_cli(["board"], None, None)
        self.assertIn("stale generation active", out)
