from guild import db, paths
from guild.cli import _build_context
from guild.commands import rebuild
from tests.testutil import GuildTestCase

_PARTY_ARGS = ["--reason", "test reason", "--goal", "test goal", "--done-when", "test done"]
_DUNGEON_ARGS = ["--title", "Payments revamp", "--goal", "Ship the new flow", "--done-when", "All pieces merged"]


class LootTestCase(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.repo_dir = self.register_project("acme", ["acme/app"])
        self.cli(["party", "start", "alpha"] + _PARTY_ARGS, "sess-1")
        self.cli(["quest", "add", "demo", "--title", "Demo", "--no-epic", "--tasks", "T01"], "sess-1")
        self.cli(["dungeon", "add", "d"] + _DUNGEON_ARGS, "sess-1")

    def cli(self, argv, session_id):
        return self.run_cli(argv, session_id, self.repo_dir)

    def rows(self, sql):
        conn = db.connect(paths.db_path())
        self.addCleanup(conn.close)
        return conn.execute(sql).fetchall()

    def refused(self, argv, text):
        code, out, err = self.cli(argv, "sess-1")
        self.assertEqual(code, 1, out)
        self.assertIn(text, err)

    def ok(self, argv):
        code, out, err = self.cli(argv, "sess-1")
        self.assertEqual(code, 0, err)
        return out


class LootAddTests(LootTestCase):
    def test_add_to_a_quest_and_a_dungeon(self):
        self.assertEqual(
            self.ok(["loot", "add", "quest:demo", "--kind", "unlocks", "two new reports"]),
            "loot #1 added to quest 'demo'\n",
        )
        self.assertEqual(
            self.ok(["loot", "add", "dungeon:d", "--kind", "delivers", "the new flow"]),
            "loot #2 added to dungeon 'd'\n",
        )
        rows = self.rows("SELECT * FROM loot ORDER BY id")
        self.assertEqual(
            [(r["owner_kind"], r["owner"], r["project"], r["kind"], r["state"], r["added_by"]) for r in rows],
            [
                ("quest", "demo", "acme", "unlocks", "promised", "alpha"),
                ("dungeon", "d", "acme", "delivers", "promised", "alpha"),
            ],
        )
        self.assertEqual(self.rows("SELECT visibility FROM events WHERE kind = 'loot.added'")[0][0], "local")

    def test_refuses_an_unknown_owner(self):
        self.refused(["loot", "add", "quest:nope", "--kind", "unlocks", "x"], "unknown quest 'nope'")
        self.refused(["loot", "add", "dungeon:nope", "--kind", "unlocks", "x"], "unknown dungeon 'nope'")
        self.refused(["loot", "add", "epic:demo", "--kind", "unlocks", "x"], "invalid loot owner")

    def test_refuses_an_empty_text(self):
        self.refused(["loot", "add", "quest:demo", "--kind", "unlocks", "  "], "loot text must not be empty")

    def test_refuses_a_bad_kind(self):
        code, out, err = self.cli(["loot", "add", "quest:demo", "--kind", "wins", "x"], "sess-1")
        self.assertEqual(code, 2)

    def test_refuses_a_cleared_dungeon(self):
        self.ok(["dungeon", "clear", "d", "--force"])
        self.refused(["loot", "add", "dungeon:d", "--kind", "unlocks", "x"], "dungeon 'd' is cleared")

    def test_a_done_quest_takes_loot_already_dropped(self):
        self.ok(["task", "start", "demo/T01"])
        self.ok(["task", "done", "demo/T01"])
        self.ok(["quest", "done", "demo"])
        self.ok(["loot", "add", "quest:demo", "--kind", "unlocks", "x"])
        out = self.ok(["loot", "list", "quest:demo"])
        self.assertIn("unlocks dropped", out)

    def test_refuses_an_email_in_the_text(self):
        self.refused(["loot", "add", "quest:demo", "--kind", "unlocks", "mail a@b.co"], "loot text")


class LootStateTests(LootTestCase):
    def test_quest_loot_drops_when_the_quest_is_done(self):
        self.ok(["loot", "add", "quest:demo", "--kind", "removes", "manual exports"])
        self.assertIn("removes promised", self.ok(["loot", "list", "quest:demo"]))
        self.ok(["task", "start", "demo/T01"])
        self.ok(["task", "done", "demo/T01"])
        self.ok(["quest", "done", "demo"])
        self.assertEqual(self.ok(["loot", "list", "quest:demo"]), "#1 quest:demo removes dropped — manual exports\n")
        self.assertEqual(self.rows("SELECT state FROM loot")[0][0], "promised")

    def test_set_on_dungeon_loot(self):
        self.ok(["loot", "add", "dungeon:d", "--kind", "delivers", "the flow"])
        self.assertEqual(self.ok(["loot", "set", "1", "dropped"]), "loot #1 is dropped\n")
        self.assertIn("delivers dropped", self.ok(["loot", "list", "dungeon:d"]))
        self.ok(["loot", "set", "1", "promised"])
        self.assertIn("delivers promised", self.ok(["loot", "list", "dungeon:d"]))

    def test_set_is_refused_on_quest_loot(self):
        self.ok(["loot", "add", "quest:demo", "--kind", "unlocks", "x"])
        self.refused(["loot", "set", "1", "dropped"], "loot #1 follows its quest")

    def test_set_refuses_unknown_loot(self):
        self.refused(["loot", "set", "9", "dropped"], "unknown loot #9")

    def test_discard_hides_the_loot(self):
        self.ok(["loot", "add", "dungeon:d", "--kind", "delivers", "the flow"])
        self.assertEqual(self.ok(["loot", "discard", "1", "--reason", "not needed"]), "loot #1 discarded\n")
        self.assertEqual(self.ok(["loot", "list"]), "none\n")
        self.refused(["loot", "discard", "1", "--reason", "again"], "unknown loot #1")

    def test_discard_needs_a_reason(self):
        self.ok(["loot", "add", "dungeon:d", "--kind", "delivers", "the flow"])
        self.refused(["loot", "discard", "1", "--reason", " "], "--reason must not be empty")

    def test_list_filters_by_owner_and_project(self):
        self.ok(["loot", "add", "quest:demo", "--kind", "unlocks", "a"])
        self.ok(["loot", "add", "dungeon:d", "--kind", "delivers", "b"])
        self.assertEqual(len(self.ok(["loot", "list"]).splitlines()), 2)
        self.assertEqual(len(self.ok(["loot", "list", "dungeon:d"]).splitlines()), 1)
        self.assertEqual(len(self.ok(["loot", "list", "--project", "acme"]).splitlines()), 2)


class QuestAddLootTests(LootTestCase):
    def test_quest_add_records_every_loot(self):
        self.ok(["quest", "add", "next", "--title", "Next", "--no-epic", "--loot", "unlocks:a", "--loot", "delivers:b"])
        rows = self.rows("SELECT owner, kind, text FROM loot ORDER BY id")
        self.assertEqual([tuple(r) for r in rows], [("next", "unlocks", "a"), ("next", "delivers", "b")])

    def test_a_bad_loot_writes_nothing(self):
        self.refused(
            ["quest", "add", "next", "--title", "Next", "--no-epic", "--loot", "unlocks:a", "--loot", "wins:b"],
            "invalid loot kind 'wins'",
        )
        self.assertEqual(self.rows("SELECT slug FROM quests WHERE slug = 'next'"), [])
        self.assertEqual(self.rows("SELECT id FROM loot"), [])

    def test_a_loot_without_a_colon_is_refused(self):
        self.refused(
            ["quest", "add", "next", "--title", "Next", "--no-epic", "--loot", "plain"], "expected <kind>:<text>"
        )


class LootRebuildTests(LootTestCase):
    def test_rebuild_replays_the_events(self):
        self.ok(["loot", "add", "quest:demo", "--kind", "unlocks", "a"])
        self.ok(["loot", "add", "dungeon:d", "--kind", "delivers", "b"])
        self.ok(["loot", "add", "dungeon:d", "--kind", "removes", "c"])
        self.ok(["loot", "set", "2", "dropped"])
        self.ok(["loot", "discard", "3", "--reason", "gone"])
        before = [tuple(r) for r in self.rows("SELECT * FROM loot ORDER BY id")]
        rebuild.run(_build_context("sess-1", self.repo_dir))
        self.assertEqual([tuple(r) for r in self.rows("SELECT * FROM loot ORDER BY id")], before)
        self.assertEqual([r[6] for r in before], ["promised", "dropped", "discarded"])
