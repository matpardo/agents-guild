import json
import sqlite3

from guild import db, party_progress, paths
from guild.cli import _build_context
from guild.commands import rebuild
from tests.test_migration import _make_old_schema_db
from tests.test_web_write import WebWriteTestCase
from tests.testutil import GuildTestCase

_PARTY_ARGS = ["--reason", "test reason", "--goal", "test goal", "--done-when", "test done"]


class QuestOrderTestCase(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.repo_dir = self.register_project("acme", ["acme/app"])
        self._cli(["party", "start", "alpha"] + _PARTY_ARGS, "sess-1")
        for slug in ("a", "b", "c"):
            self._add(slug, "sess-1")

    def _cli(self, argv, session):
        return self.run_cli(argv, session, self.repo_dir)

    def _add(self, slug, session):
        self._cli(["quest", "add", slug, "--title", slug.upper(), "--no-epic"], session)
        self._cli(["task", "add", slug + "/T01", "--title", "step", "--reason", "serves the goal"], session)

    def _order(self, slug, *flags):
        return self._cli(["quest", "order", slug] + list(flags), "sess-1")

    def _after(self, slug):
        conn = db.connect(paths.db_path())
        row = conn.execute('SELECT "after" FROM quests WHERE slug = ?', (slug,)).fetchone()
        conn.close()
        return row["after"]

    def _refused(self, slug, after, text):
        code, out, err = self._order(slug, "--after", after)
        self.assertEqual(code, 1)
        self.assertIn(text, err)


class QuestOrderCommandTests(QuestOrderTestCase):
    def test_set_and_clear_record_local_events(self):
        code, out, err = self._order("b", "--after", "a")
        self.assertEqual(code, 0, err)
        self.assertIn("quest 'b' now runs after 'a'", out)
        self.assertEqual(self._after("b"), "a")
        code, out, err = self._order("b", "--no-after")
        self.assertEqual(code, 0, err)
        self.assertIn("quest 'b' order cleared", out)
        self.assertIsNone(self._after("b"))
        conn = db.connect(paths.db_path())
        rows = conn.execute(
            "SELECT visibility, payload FROM events WHERE kind = 'quest.ordered' ORDER BY seq"
        ).fetchall()
        conn.close()
        self.assertEqual([row["visibility"] for row in rows], ["local", "local"])
        self.assertEqual(json.loads(rows[0]["payload"]), {"slug": "b", "after": "a"})
        self.assertEqual(json.loads(rows[1]["payload"]), {"slug": "b", "after": None})

    def test_requires_exactly_one_flag(self):
        self.assertEqual(self._order("b")[0], 2)
        self.assertEqual(self._order("b", "--after", "a", "--no-after")[0], 2)

    def test_refuses_unknown_quest(self):
        code, out, err = self._order("ghost", "--after", "a")
        self.assertEqual(code, 1)
        self.assertIn("unknown quest 'ghost'", err)

    def test_refuses_unknown_predecessor(self):
        self._refused("b", "ghost", "unknown quest 'ghost'")

    def test_refuses_itself(self):
        self._refused("b", "b", "cannot run after itself")

    def test_refuses_cycles(self):
        self._order("b", "--after", "a")
        self._refused("a", "b", "would make a cycle")
        self._order("c", "--after", "b")
        self._refused("a", "c", "would make a cycle")
        self.assertIsNone(self._after("a"))

    def test_refuses_unbound_session(self):
        code, out, err = self._cli(["quest", "order", "b", "--after", "a"], "sess-9")
        self.assertEqual(code, 1)
        self.assertIn("not bound", err)

    def test_refuses_other_partys_quest_and_predecessor(self):
        self._cli(["party", "start", "beta"] + _PARTY_ARGS, "sess-2")
        self._add("x", "sess-2")
        self._refused("x", "a", "not owned by party 'alpha'")
        self.assertEqual(self._cli(["quest", "order", "x", "--after", "x"], "sess-2")[0], 1)
        self._refused("a", "x", "not owned by party 'alpha'")

    def test_refuses_open_quest(self):
        self._cli(["quest", "add", "pre", "--open", "--title", "Pre", "--no-epic", "--tasks", "T1"], "sess-1")
        self._refused("pre", "a", "not owned by party 'alpha'")
        self._refused("a", "pre", "not owned by party 'alpha'")

    def test_refuses_done_predecessor_and_done_quest(self):
        self._cli(["quest", "done", "a", "--force"], "sess-1")
        self._refused("b", "a", "already done")
        self._refused("a", "b", "already done")

    def test_rebuild_keeps_the_order(self):
        self._order("b", "--after", "a")
        self._order("c", "--after", "b")
        self._order("c", "--no-after")
        rebuild.run(_build_context("sess-1", self.repo_dir))
        self.assertEqual(self._after("b"), "a")
        self.assertIsNone(self._after("c"))

    def test_migration_adds_the_column_to_an_old_database(self):
        db_path = self.data_home / "old.db"
        _make_old_schema_db(db_path)
        raw = sqlite3.connect(str(db_path))
        raw.execute(
            "CREATE TABLE quests (slug TEXT PRIMARY KEY, project TEXT, party TEXT, epic TEXT, title TEXT NOT NULL, state TEXT NOT NULL)"
        )
        raw.commit()
        raw.close()
        conn = db.connect(db_path)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(quests)").fetchall()}
        conn.close()
        self.assertIn("after", columns)


class QuestOrderProgressTests(QuestOrderTestCase):
    def _progress(self):
        conn = db.connect(paths.db_path())
        order = party_progress.quest_order(conn, "alpha")
        conn.close()
        return order

    def test_unordered_party_has_no_order(self):
        self.assertIsNone(self._progress())

    def test_current_next_and_blocked(self):
        self._order("b", "--after", "a")
        self._order("c", "--after", "b")
        self.assertEqual(self._progress(), {"current": "a", "next": "b", "blocked": ["b", "c"]})
        self.assertEqual(party_progress.quest_order_text(self._progress()), "quest order: a → b")

    def test_done_predecessor_advances_the_order(self):
        self._order("b", "--after", "a")
        self._order("c", "--after", "b")
        self._cli(["quest", "done", "a", "--force"], "sess-1")
        self.assertEqual(self._progress(), {"current": "b", "next": "c", "blocked": ["c"]})
        self._cli(["quest", "done", "b", "--force"], "sess-1")
        self.assertEqual(self._progress(), {"current": "c", "next": None, "blocked": []})
        self.assertEqual(party_progress.quest_order_text(self._progress()), "quest order: c")

    def test_next_follows_the_order(self):
        self._order("a", "--after", "c")
        for done, expected in ((None, "b/T01"), ("b", "c/T01"), ("c", "a/T01")):
            if done is not None:
                self._cli(["quest", "done", done, "--force"], "sess-1")
            code, out, err = self._cli(["next"], "sess-1")
            self.assertEqual(code, 0, err)
            self.assertIn(expected, out)

    def test_next_skips_every_task_of_a_blocked_quest(self):
        self._order("a", "--after", "b")
        self._cli(["task", "start", "b/T01", "--summary", "go"], "sess-1")
        code, out, err = self._cli(["next", "--all"], "sess-1")
        self.assertNotIn("a/T01", out)
        self.assertIn("c/T01", out)

    def test_next_unordered_is_unchanged(self):
        code, out, err = self._cli(["next"], "sess-1")
        self.assertIn("a/T01", out)

    def test_brief_and_board_show_the_order(self):
        code, out, err = self._cli(["brief"], "sess-1")
        self.assertNotIn("quest order:", out)
        self._order("b", "--after", "a")
        code, out, err = self._cli(["brief"], "sess-1")
        self.assertIn("quest order: a → b", out)
        code, out, err = self._cli(["board"], "sess-1")
        self.assertIn("quest order: a → b", out)


class QuestOrderWebTests(WebWriteTestCase):
    def setUp(self):
        super().setUp()
        self.run_cli(["quest", "add", "other", "--title", "Other", "--no-epic"], "sess-1", self.repo_dir)

    def _quests(self):
        party = json.loads(self._get("/api/board", self._host())[1])["parties"][0]
        return party, {quest["slug"]: quest for quest in party["quests"]}

    def test_post_sets_and_clears_the_order(self):
        response, payload = self._post_json("/api/quests/other/order", self._good_headers(), {"after": "demo"})
        self.assertEqual(response.status, 200, payload)
        party, quests = self._quests()
        self.assertEqual(quests["other"]["after"], "demo")
        self.assertEqual(quests["other"]["order_options"], ["demo"])
        self.assertEqual(party["quest_order"], {"current": "demo", "next": "other", "blocked": ["other"]})
        response, payload = self._post_json("/api/quests/other/order", self._good_headers(), {"after": None})
        self.assertEqual(response.status, 200, payload)
        party, quests = self._quests()
        self.assertIsNone(quests["other"]["after"])
        self.assertIsNone(party["quest_order"])

    def test_post_without_token_is_refused(self):
        headers = self._good_headers()
        del headers["X-Guild-Token"]
        self.assertEqual(self._post_json("/api/quests/other/order", headers, {"after": "demo"})[0].status, 403)
        self.assertIsNone(self._quests()[1]["other"]["after"])

    def test_bad_payloads_are_400(self):
        self.assertEqual(self._post_json("/api/quests/other/order", self._good_headers(), {})[0].status, 400)
        self.assertEqual(self._post_json("/api/quests/other/order", self._good_headers(), {"after": 3})[0].status, 400)

    def test_refusals_are_422(self):
        self.assertEqual(
            self._post_json("/api/quests/other/order", self._good_headers(), {"after": "ghost"})[0].status, 422
        )
        self.assertEqual(
            self._post_json("/api/quests/ghost/order", self._good_headers(), {"after": "demo"})[0].status, 422
        )
