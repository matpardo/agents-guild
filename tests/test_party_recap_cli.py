import os

from guild import db, paths
from guild.commands import party_recap as party_recap_commands
from tests.mq_fixtures import TASKS_MD, MergeQueueTestCase


class PartyRecapCliTests(MergeQueueTestCase):
    def setUp(self):
        super().setUp()
        self.start_party("alpha", "sess-1")
        self.conn = db.connect(paths.db_path())
        self.addCleanup(self.conn.close)

    def event_count(self):
        return self.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]

    def test_recap_prints_header_and_no_cost(self):
        code, out, err = self.run_cli(["party", "recap", "alpha"], None, self.repo_dir)
        self.assertEqual(code, 0, err)
        self.assertTrue(
            out.startswith("since you left alpha (stopped, 0s ago):\n  nothing changed\nresume cost: none"), out
        )

    def test_recap_header_says_parked(self):
        self.run_cli(["party", "park", "alpha", "--reason", "legal"], "sess-1", self.repo_dir)
        code, out, err = self.run_cli(["party", "recap", "alpha"], None, self.repo_dir)
        self.assertIn("since you left alpha (parked,", out)

    def test_recap_is_read_only(self):
        before = self.event_count()
        self.run_cli(["party", "recap", "alpha"], None, self.repo_dir)
        self.assertEqual(self.event_count(), before)

    def test_unknown_party_refused(self):
        code, out, err = self.run_cli(["party", "recap", "ghost"], None, self.repo_dir)
        self.assertEqual(code, 1)
        self.assertIn("unknown party 'ghost'", err)

    def test_closed_party_refused(self):
        self.conn.execute("UPDATE parties SET state = 'closed'")
        self.conn.commit()
        code, out, err = self.run_cli(["party", "recap", "alpha"], None, self.repo_dir)
        self.assertEqual(code, 1)
        self.assertIn("is closed", err)

    def make_live(self):
        self.conn.execute("UPDATE parties SET leader_session_id = 'live-1'")
        self.conn.commit()
        self.write_session(os.getpid(), "live-1", "x")

    def test_live_party_refused(self):
        self.make_live()
        code, out, err = self.run_cli(["party", "recap", "alpha"], None, self.repo_dir)
        self.assertEqual(code, 1)
        self.assertIn("party 'alpha' has a live session", err)

    def test_revive_list_shows_since_line(self):
        code, out, err = self.run_cli(["revive", "--list"], None, self.repo_dir)
        self.assertIn("   since: no changes since you left", out)

    def test_revive_list_since_line_carries_the_ready_flag(self):
        code, out, err = self.sync_sdd(self.repo_dir, "sess-1", "acme", "demo-epic", TASKS_MD)
        self.assertEqual(code, 0, err)
        self.add_quest("sess-1", "qa", "demo-epic", "T01,T02,T03")
        self.track("sess-1", 1, "qa/T02", "draft")
        self.conn.execute("UPDATE prs SET lifecycle = 'merged', last_activity_at = '2999-01-01T00:00:00+00:00'")
        self.conn.commit()
        code, out, err = self.run_cli(["revive", "--list"], None, self.repo_dir)
        self.assertIn("may be ready to resume", out)

    def test_revive_list_has_no_since_line_for_a_live_party(self):
        self.make_live()
        code, out, err = self.run_cli(["revive", "--list"], None, self.repo_dir)
        self.assertNotIn("since:", out)

    def recap(self, lines, more, cost):
        return {
            "state": "parked",
            "since_label": "3d ago",
            "lines": lines,
            "more": more,
            "cost": cost,
            "ready_to_resume": False,
        }

    def test_render_with_changes_more_and_cost(self):
        text = party_recap_commands.render(
            "alpha",
            self.recap(
                ["pr acme/api#12 merged", "ask #4 answered"],
                3,
                [{"ref": "acme/api#13", "parts": ["4 behind main", "merge conflict", "checks failing (2)"]}],
            ),
        )
        self.assertEqual(
            text,
            "since you left alpha (parked, 3d ago):\n"
            "  pr acme/api#12 merged\n"
            "  ask #4 answered\n"
            "  +3 more\n"
            "resume cost:\n"
            "  acme/api#13: 4 behind main, merge conflict, checks failing (2)",
        )

    def test_ready_flag_in_summary_and_render(self):
        recap = dict(self.recap([], 0, []), ready_to_resume=True)
        self.assertEqual(party_recap_commands.summary_line(recap), "no changes since you left — may be ready to resume")
        self.assertEqual(party_recap_commands.render("alpha", recap).splitlines()[1], "  may be ready to resume")

    def test_summary_line(self):
        cost = [{"ref": "a#1", "parts": ["merge conflict"]}]
        self.assertEqual(
            party_recap_commands.summary_line(self.recap(["x", "y"], 1, cost)),
            "3 changes since you left, 1 PR to unblock",
        )
        self.assertEqual(party_recap_commands.summary_line(self.recap(["x"], 0, [])), "1 change since you left")
        self.assertEqual(party_recap_commands.summary_line(self.recap([], 0, [])), "no changes since you left")
