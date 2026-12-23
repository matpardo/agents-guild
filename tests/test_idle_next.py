import os
from datetime import datetime, timedelta, timezone

from guild import db, events
from guild.cli import _build_context
from guild.commands import board
from guild.commands import party_recap as party_recap_commands
from tests.fake_tmux import NoTmux
from tests.mq_fixtures import MergeQueueTestCase

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _at(hours):
    return T0 + timedelta(hours=hours)


class IdleNextTests(MergeQueueTestCase):
    def setUp(self):
        super().setUp()
        self.start_party("alpha", "sess-1")
        self.ctx = _build_context(None, self.repo_dir)
        self.ctx.now = _at(100)
        self.addCleanup(self.ctx.conn.close)

    def row(self, party="alpha"):
        return self.ctx.conn.execute("SELECT * FROM parties WHERE name = ?", (party,)).fetchone()

    def emit(self, hours, kind, party):
        with db.writing(self.ctx.conn):
            events.record(self.ctx.conn, _at(hours), "test@host", party, None, "acme", kind, "local", {})

    def sql(self, statement, params=()):
        self.ctx.conn.execute(statement, params)
        self.ctx.conn.commit()

    def make_live(self, party="alpha", session_id="live-1", pid=None):
        self.sql("UPDATE parties SET leader_session_id = ? WHERE name = ?", (session_id, party))
        self.write_session(os.getpid() if pid is None else pid, session_id, "x")

    def stopped_at(self, hours, party="alpha"):
        self.sql("DELETE FROM events WHERE party = ?", (party,))
        self.sql("UPDATE leaders SET started_at = ? WHERE party = ?", (_at(hours).isoformat(), party))

    def test_stopped_party_label(self):
        self.stopped_at(52)
        self.assertEqual(party_recap_commands.idle_label(self.ctx, self.row()), "stopped 2d")

    def test_handed_off_party_label(self):
        self.stopped_at(28)
        self.sql("UPDATE parties SET state = 'awaiting-leader'")
        self.assertEqual(party_recap_commands.idle_label(self.ctx, self.row()), "handed off 3d")

    def test_parked_party_label(self):
        self.stopped_at(0)
        self.sql("UPDATE parties SET parked = 'legal', parked_at = ?", (_at(100 - 9 * 24).isoformat(),))
        self.assertEqual(party_recap_commands.idle_label(self.ctx, self.row()), "parked 9d")

    def test_live_and_closed_parties_have_no_label(self):
        self.make_live()
        self.assertIsNone(party_recap_commands.idle_label(self.ctx, self.row()))
        self.sql("UPDATE parties SET state = 'closed'")
        self.assertIsNone(party_recap_commands.idle_label(self.ctx, self.row()))

    def test_model_carries_label_and_next(self):
        self.stopped_at(52)
        self.sql("UPDATE leaders SET handoff_next = 'open the PR'")
        model = party_recap_commands.model(self.ctx, {}, self.row())
        self.assertEqual(model["idle_label"], "stopped 2d")
        self.assertEqual(model["next"], "open the PR")

    def test_model_next_is_none_without_a_handoff_next(self):
        self.stopped_at(52)
        self.assertIsNone(party_recap_commands.model(self.ctx, {}, self.row())["next"])

    def test_board_text_folds_idle_label_into_status_and_shows_next(self):
        self.sql("UPDATE leaders SET handoff_next = 'open the PR'")
        code, out, err = self.run_cli(["board"], None, None)
        self.assertRegex(out, r"  status: [^\n]* \| stopped \d+\w\n  next: open the PR\n")

    def test_board_text_without_next_has_no_next_line(self):
        code, out, err = self.run_cli(["board"], None, None)
        self.assertIn(" | stopped ", out)
        self.assertNotIn("  next:", out)

    def test_board_text_parked_line_is_unchanged(self):
        self.run_cli(["party", "park", "alpha", "--reason", "legal"], "sess-1", self.repo_dir)
        code, out, err = self.run_cli(["board"], None, None)
        status = [line for line in out.splitlines() if line.startswith("  status:")][0]
        self.assertNotIn("|", status)

    def test_board_text_live_party_has_no_idle_label(self):
        self.make_live()
        code, out, err = self.run_cli(["board"], None, None)
        self.assertNotIn(" | stopped", out)

    def party_order(self, out):
        return [
            line.replace("★", "").split()[1]
            for line in out.splitlines()
            if line.startswith("━━") and "project" not in line
        ]

    def test_board_text_orders_starred_then_live_then_idle_oldest_first(self):
        for name in ("beta", "gamma", "delta", "omega"):
            self.start_party(name, "sess-" + name)
        self.make_live("delta", "live-d")
        self.make_live("omega", "live-o", os.getppid())
        self.stopped_at(10, "alpha")
        self.stopped_at(5, "beta")
        self.stopped_at(20, "gamma")
        self.sql("UPDATE parties SET starred = 1 WHERE name = 'gamma'")
        code, out, err = self.run_cli(["board"], None, None)
        names = self.party_order(out)
        self.assertEqual(names, ["gamma", "delta", "omega", "beta", "alpha"])

    def test_revive_list_folds_label_and_prints_next(self):
        self.sql("UPDATE leaders SET handoff_next = 'open the PR'")
        code, out, err = self.run_cli(["revive", "--list"], None, None)
        self.assertRegex(out, r"   status: [^\n]*\| stopped \d+\w\n")
        self.assertIn("   next: open the PR\n", out)

    def test_revive_list_without_next_has_no_next_line(self):
        code, out, err = self.run_cli(["revive", "--list"], None, None)
        self.assertNotIn("   next:", out)

    def test_revive_list_live_party_has_no_next(self):
        self.sql("UPDATE leaders SET handoff_next = 'open the PR'")
        self.make_live()
        code, out, err = self.run_cli(["revive", "--list"], None, None)
        self.assertNotIn("next:", out)

    def test_board_json_orders_idle_parties_oldest_first(self):
        self.start_party("beta", "sess-b")
        self.stopped_at(10, "alpha")
        self.stopped_at(5, "beta")
        model = board.board_model(self.ctx, NoTmux())
        self.assertEqual([party["name"] for party in model["parties"]], ["beta", "alpha"])
