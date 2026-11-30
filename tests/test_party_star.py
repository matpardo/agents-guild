import sqlite3

from guild import paths
from tests.testutil import GuildTestCase


class PartyStarTests(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.repo_dir = self.register_project("acme", ["acme/app"])
        for name in ("alpha", "beta"):
            self.run_cli(
                ["party", "start", name, "--reason", "r", "--goal", "g", "--done-when", "d"],
                "sess-" + name,
                self.repo_dir,
            )

    def _starred(self, name):
        conn = sqlite3.connect(str(paths.db_path()))
        row = conn.execute("SELECT starred FROM parties WHERE name = ?", (name,)).fetchone()
        conn.close()
        return row[0]

    def _event_types(self):
        conn = sqlite3.connect(str(paths.db_path()))
        rows = conn.execute("SELECT kind FROM events WHERE kind LIKE 'party.%starred'").fetchall()
        conn.close()
        return [row[0] for row in rows]

    def test_star_and_unstar(self):
        code, out, err = self.run_cli(["party", "star", "alpha"], None, None)
        self.assertEqual(code, 0, err)
        self.assertIn("party 'alpha' starred", out)
        self.assertEqual(self._starred("alpha"), 1)
        code, out, err = self.run_cli(["party", "unstar", "alpha"], None, None)
        self.assertEqual(code, 0, err)
        self.assertIn("party 'alpha' unstarred", out)
        self.assertEqual(self._starred("alpha"), 0)
        self.assertEqual(self._event_types(), ["party.starred", "party.unstarred"])

    def test_star_twice_is_refused(self):
        self.run_cli(["party", "star", "alpha"], None, None)
        code, out, err = self.run_cli(["party", "star", "alpha"], None, None)
        self.assertEqual(code, 1)
        self.assertIn("already starred", err)

    def test_unstar_when_not_starred_is_refused(self):
        code, out, err = self.run_cli(["party", "unstar", "alpha"], None, None)
        self.assertEqual(code, 1)
        self.assertIn("not starred", err)

    def test_unknown_party_is_refused(self):
        code, out, err = self.run_cli(["party", "star", "ghost"], None, None)
        self.assertEqual(code, 1)
        self.assertIn("unknown party", err)

    def test_closed_party_is_refused(self):
        self.run_cli(["party", "close", "--pending", "none"], "sess-alpha", self.repo_dir)
        code, out, err = self.run_cli(["party", "star", "alpha"], None, None)
        self.assertEqual(code, 1)
        self.assertIn("is closed", err)

    def test_rebuild_replays_star(self):
        self.run_cli(["party", "star", "alpha"], None, None)
        self.run_cli(["rebuild"], None, None)
        self.assertEqual(self._starred("alpha"), 1)
        self.run_cli(["party", "unstar", "alpha"], None, None)
        self.run_cli(["rebuild"], None, None)
        self.assertEqual(self._starred("alpha"), 0)

    def test_board_text_puts_starred_party_first_with_a_star(self):
        self.run_cli(["party", "star", "beta"], None, None)
        code, out, err = self.run_cli(["board"], None, None)
        self.assertLess(out.index("★ beta"), out.index("alpha  "))
        self.assertNotIn("★ alpha", out)
