import json

from guild import db, paths
from guild.cli import _build_context
from guild.commands import rebuild
from tests.mq_fixtures import OPEN_VIEW, TASKS_MD
from tests.testutil import GuildTestCase

_PARTY_ARGS = ["--reason", "test reason", "--goal", "test goal", "--done-when", "test done"]
_ADD_ARGS = ["--title", "Payments revamp", "--goal", "Ship the new flow", "--done-when", "All pieces merged"]


class DungeonTestCase(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.repo_dir = self.register_project("acme", ["acme/app"])
        self.sync_sdd(self.repo_dir, None, "acme", "demo-epic", TASKS_MD)
        self.cli(["party", "start", "alpha"] + _PARTY_ARGS, "sess-1")
        self.cli(["quest", "add", "demo", "--title", "Demo", "--no-epic"], "sess-1")
        self.cli(["task", "add", "demo/T01", "--title", "First", "--reason", "serves the goal"], "sess-1")
        self.write_gh_fixture("view_acme-app_1", OPEN_VIEW)
        self.cli(["pr", "track", "acme/app#1", "--task", "demo/T01", "--what", "x", "--waits", "review"], "sess-1")

    def cli(self, argv, session_id):
        return self.run_cli(argv, session_id, self.repo_dir)

    def add(self, slug, session_id):
        code, out, err = self.cli(["dungeon", "add", slug] + _ADD_ARGS, session_id)
        self.assertEqual(code, 0, err)

    def rows(self, sql):
        conn = db.connect(paths.db_path())
        self.addCleanup(conn.close)
        return conn.execute(sql).fetchall()

    def refused(self, argv, text):
        code, out, err = self.cli(argv, "sess-1")
        self.assertEqual(code, 1, out)
        self.assertIn(text, err)


class DungeonAddTests(DungeonTestCase):
    def test_add_records_a_local_event_and_the_row(self):
        code, out, err = self.cli(["dungeon", "add", "payments-revamp"] + _ADD_ARGS, "sess-1")
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "dungeon 'payments-revamp' added\n")
        row = self.rows("SELECT * FROM dungeons")[0]
        self.assertEqual(
            (row["slug"], row["project"], row["state"], row["created_by"]),
            ("payments-revamp", "acme", "open", "alpha"),
        )
        event = self.rows("SELECT * FROM events WHERE kind = 'dungeon.added'")[0]
        self.assertEqual(event["visibility"], "local")
        self.assertEqual(event["party"], "alpha")
        self.assertEqual(
            json.loads(event["payload"]),
            {
                "slug": "payments-revamp",
                "project": "acme",
                "title": "Payments revamp",
                "goal": "Ship the new flow",
                "done_when": "All pieces merged",
                "created_by": "alpha",
            },
        )

    def test_created_by_human_and_unbound_and_adventurer(self):
        self.add("by-human", None)
        self.add("by-unbound", "sess-unbound")
        self.cli(
            ["quest", "add", "chore", "--open", "--no-epic", "--title", "c", "--tasks", "T01", "--titles", "one"], None
        )
        self.cli(["adventurer", "start", "fix typo", "--task", "chore/T01", "--reason", "test reason"], "adv-1")
        self.add("by-adventurer", "adv-1")
        rows = self.rows("SELECT slug, created_by FROM dungeons ORDER BY slug")
        self.assertEqual(
            [(row["slug"], row["created_by"]) for row in rows],
            [("by-adventurer", "adventurer 1"), ("by-human", "human"), ("by-unbound", "unbound session")],
        )
        parties = self.rows("SELECT party FROM events WHERE kind = 'dungeon.added' ORDER BY seq")
        self.assertEqual([row["party"] for row in parties], [None, None, "adventurer 1"])

    def test_explicit_project(self):
        self.register_project("other", ["acme/other"])
        code, out, err = self.cli(["dungeon", "add", "x"] + _ADD_ARGS + ["--project", "other"], None)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.rows("SELECT project FROM dungeons")[0]["project"], "other")

    def test_duplicate_slug_is_refused(self):
        self.add("x", "sess-1")
        self.refused(["dungeon", "add", "x"] + _ADD_ARGS, "dungeon 'x' already exists")

    def test_bad_slug_is_refused(self):
        self.refused(["dungeon", "add", "bad slug"] + _ADD_ARGS, "invalid dungeon slug")

    def test_missing_flags_are_refused(self):
        for flag in ("--title", "--goal", "--done-when"):
            argv = ["dungeon", "add", "x"]
            for name, value in zip(_ADD_ARGS[::2], _ADD_ARGS[1::2], strict=True):
                if name != flag:
                    argv += [name, value]
            self.assertEqual(self.cli(argv, "sess-1")[0], 2)

    def test_text_is_validated(self):
        base = ["dungeon", "add", "x"]
        self.refused(base + ["--title", "a@b.io", "--goal", "g", "--done-when", "d"], "must not contain an email")
        self.refused(base + ["--title", "t", "--goal", "x" * 301, "--done-when", "d"], "maximum length of 300")
        self.refused(base + ["--title", "t", "--goal", "g", "--done-when", "  "], "must not be empty")
        self.refused(base + ["--title", "t", "--goal", "sk-abc123", "--done-when", "d"], "secret pattern")

    def test_project_patterns_are_enforced(self):
        config_file = self.config_home / "guild" / "projects" / "acme.json"
        data = json.loads(config_file.read_text())
        data["pii_patterns"] = ["forbidden"]
        config_file.write_text(json.dumps(data))
        self.refused(
            ["dungeon", "add", "x", "--title", "forbidden", "--goal", "g", "--done-when", "d"], "forbidden for"
        )


class DungeonLinkTests(DungeonTestCase):
    def setUp(self):
        super().setUp()
        self.add("d", "sess-1")

    def link(self, ref, *extra):
        return self.cli(["dungeon", "link", "d", ref] + list(extra), "sess-1")

    def linked(self):
        return [(row["kind"], row["ref"]) for row in self.rows("SELECT * FROM dungeon_items ORDER BY kind, ref")]

    def test_list_shows_the_no_owner_count(self):
        self.link("epic:demo-epic")
        self.link("item:x", "--note", "X")
        out = self.cli(["dungeon", "list"], "sess-1")[1]
        self.assertEqual(out.splitlines(), ["d (open) 0/2 — Payments revamp [4 no owner]"])

    def test_links_every_kind(self):
        refs = ["quest:demo", "epic:demo-epic", "task:demo-epic/T01", "task:demo/T01", "pr:acme/app#1"]
        for ref in refs:
            code, out, err = self.link(ref)
            self.assertEqual(code, 0, err)
        code, out, err = self.link("item:docs", "--note", "Write the docs")
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "item 'docs' linked to dungeon 'd'\n")
        self.assertEqual(
            self.linked(),
            [
                ("epic", "demo-epic"),
                ("item", "docs"),
                ("pr", "acme/app#1"),
                ("quest", "demo"),
                ("task", "demo-epic/T01"),
                ("task", "demo/T01"),
            ],
        )

    def test_card_is_linked_when_the_key_matches(self):
        code, out, err = self.link("card:ABC-12")
        self.assertEqual(code, 0, err)

    def test_event_payload_carries_actor_and_note(self):
        self.link("item:docs", "--note", "Write the docs")
        event = self.rows("SELECT * FROM events WHERE kind = 'dungeon.linked'")[0]
        self.assertEqual(event["visibility"], "local")
        self.assertEqual(
            json.loads(event["payload"]),
            {"dungeon": "d", "kind": "item", "ref": "docs", "note": "Write the docs", "added_by": "alpha"},
        )

    def test_refusals(self):
        self.refused(["dungeon", "link", "d", "bogus"], "invalid dungeon ref 'bogus'")
        self.refused(["dungeon", "link", "d", "pr:nope"], "invalid PR ref")
        self.refused(["dungeon", "link", "d", "quest:two words"], "must not contain spaces")
        self.refused(["dungeon", "link", "d", "item:bad name", "--note", "n"], "invalid item ref")
        self.refused(["dungeon", "link", "ghost", "quest:demo"], "unknown dungeon 'ghost'")
        self.refused(["dungeon", "link", "d", "quest:ghost"], "unknown quest 'ghost'")
        self.refused(["dungeon", "link", "d", "epic:ghost"], "unknown epic 'ghost'")
        self.refused(["dungeon", "link", "d", "task:demo/T09"], "unknown task 'demo/T09'")
        self.refused(["dungeon", "link", "d", "pr:acme/app#9"], "is not tracked")
        self.refused(["dungeon", "link", "d", "card:zzz-1"], "unknown card 'zzz-1'")
        self.refused(["dungeon", "link", "d", "item:docs"], "an item needs --note")
        self.refused(["dungeon", "link", "d", "quest:demo", "--note", "a@b.io"], "email")

    def test_duplicate_is_refused(self):
        self.link("quest:demo")
        self.refused(["dungeon", "link", "d", "quest:demo"], "already linked")

    def test_cleared_dungeon_is_frozen(self):
        self.cli(["dungeon", "clear", "d"], "sess-1")
        self.refused(["dungeon", "link", "d", "quest:demo"], "dungeon 'd' is cleared")
        self.refused(["dungeon", "unlink", "d", "quest:demo"], "dungeon 'd' is cleared")
        self.refused(["dungeon", "set-item", "d", "item:x", "--state", "done"], "dungeon 'd' is cleared")


class DungeonUnlinkAndItemTests(DungeonTestCase):
    def setUp(self):
        super().setUp()
        self.add("d", "sess-1")
        self.cli(["dungeon", "link", "d", "item:docs", "--note", "Write the docs"], "sess-1")
        self.cli(["dungeon", "link", "d", "quest:demo"], "sess-1")

    def test_set_item_upserts_the_state(self):
        for state in ("doing", "done"):
            code, out, err = self.cli(["dungeon", "set-item", "d", "item:docs", "--state", state], "sess-1")
            self.assertEqual(code, 0, err)
        self.assertEqual(out, "item 'docs' is done\n")
        rows = self.rows("SELECT ref, state FROM dungeon_item_state")
        self.assertEqual([(row["ref"], row["state"]) for row in rows], [("docs", "done")])

    def test_set_item_refusals(self):
        self.refused(["dungeon", "set-item", "d", "quest:demo", "--state", "done"], "only items have a manual state")
        self.refused(["dungeon", "set-item", "d", "item:ghost", "--state", "done"], "is not linked")
        self.assertEqual(self.cli(["dungeon", "set-item", "d", "item:docs", "--state", "blocked"], "sess-1")[0], 2)
        self.assertEqual(self.cli(["dungeon", "set-item", "d", "item:docs"], "sess-1")[0], 2)

    def test_unlink_removes_the_piece_and_the_item_state(self):
        self.cli(["dungeon", "set-item", "d", "item:docs", "--state", "done"], "sess-1")
        code, out, err = self.cli(["dungeon", "unlink", "d", "item:docs"], "sess-1")
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "item 'docs' unlinked from dungeon 'd'\n")
        self.assertEqual([row["ref"] for row in self.rows("SELECT ref FROM dungeon_items")], ["demo"])
        self.assertEqual(self.rows("SELECT * FROM dungeon_item_state"), [])

    def test_unlink_refuses_a_piece_that_is_not_linked(self):
        self.refused(["dungeon", "unlink", "d", "epic:demo-epic"], "is not linked")


class DungeonShowAndListTests(DungeonTestCase):
    def test_show_empty(self):
        self.add("d", "sess-1")
        code, out, err = self.cli(["dungeon", "show", "d"], "sess-1")
        self.assertEqual(code, 0, err)
        self.assertEqual(
            out.splitlines(),
            [
                "dungeon d (acme, open): Payments revamp",
                "goal: Ship the new flow",
                "done when: All pieces merged",
                "progress: none linked",
                "verdict: run in parallel — at most one owner holds the open pieces",
            ],
        )

    def test_show_lists_top_level_pieces(self):
        self.add("d", "sess-1")
        self.cli(["dungeon", "link", "d", "quest:demo"], "sess-1")
        self.cli(["dungeon", "link", "d", "epic:demo-epic"], "sess-1")
        self.cli(["dungeon", "link", "d", "item:docs", "--note", "Write the docs"], "sess-1")
        self.cli(["task", "start", "demo/T01"], "sess-1")
        code, out, err = self.cli(["dungeon", "show", "d"], "sess-1")
        self.assertEqual(code, 0, err)
        self.assertEqual(
            out.splitlines()[3:],
            [
                "progress: 0/3 done, 1 doing, 2 todo, 4 no owner",
                "verdict: run in parallel — at most one owner holds the open pieces",
                "quest demo: doing, alpha, 0/1",
                "epic demo-epic: todo, no owner, 0/3",
                "item docs: todo — Write the docs",
            ],
        )

    def test_show_tree_nests_tasks_and_prs(self):
        self.add("d", "sess-1")
        self.cli(["dungeon", "link", "d", "quest:demo"], "sess-1")
        self.cli(["dungeon", "link", "d", "item:docs", "--note", "Write the docs"], "sess-1")
        code, out, err = self.cli(["dungeon", "show", "d", "--tree"], "sess-1")
        self.assertEqual(code, 0, err)
        self.assertEqual(
            out.splitlines()[3:],
            [
                "progress: 0/2 done, 2 todo",
                "verdict: run in parallel — at most one owner holds the open pieces",
                "├── ○ quest demo: Demo [alpha] 0/1",
                "│   ├── ○ task demo/T01: First [alpha]",
                "│   └── ▶ pr acme/app#1: t [alpha] — review",
                "└── ○ item docs: Write the docs",
            ],
        )
        self.assertNotIn("\x1b", out)

    def test_show_open_hides_done_pieces_in_both_views(self):
        self.add("d", "sess-1")
        self.cli(["dungeon", "link", "d", "item:docs", "--note", "Write the docs"], "sess-1")
        self.cli(["dungeon", "link", "d", "item:ship", "--note", "Ship it"], "sess-1")
        self.cli(["dungeon", "set-item", "d", "item:docs", "--state", "done"], "sess-1")
        for argv in (["--open"], ["--tree", "--open"]):
            with self.subTest(argv=argv):
                code, out, err = self.cli(["dungeon", "show", "d"] + argv, "sess-1")
                self.assertEqual(code, 0, err)
                self.assertNotIn("docs", out)
                self.assertIn("ship", out)

    def test_show_unknown_dungeon_is_refused(self):
        self.refused(["dungeon", "show", "ghost"], "unknown dungeon 'ghost'")

    def test_list(self):
        self.assertEqual(self.cli(["dungeon", "list"], "sess-1")[1], "none\n")
        self.add("b-one", "sess-1")
        self.add("a-two", "sess-1")
        self.cli(["dungeon", "link", "b-one", "item:x", "--note", "X"], "sess-1")
        self.cli(["dungeon", "set-item", "b-one", "item:x", "--state", "done"], "sess-1")
        self.cli(["dungeon", "clear", "a-two"], "sess-1")
        code, out, err = self.cli(["dungeon", "list", "--project", "acme"], "sess-1")
        self.assertEqual(code, 0, err)
        self.assertEqual(
            out.splitlines(),
            ["a-two (cleared) 0/0 — Payments revamp", "b-one (open) 1/1 — Payments revamp"],
        )


class DungeonClearTests(DungeonTestCase):
    def setUp(self):
        super().setUp()
        self.add("d", "sess-1")
        self.cli(["dungeon", "link", "d", "item:docs", "--note", "Write the docs"], "sess-1")
        self.cli(["dungeon", "link", "d", "quest:demo"], "sess-1")

    def state(self):
        return self.rows("SELECT state FROM dungeons")[0]["state"]

    def test_open_pieces_refuse_clear(self):
        code, out, err = self.cli(["dungeon", "clear", "d"], "sess-1")
        self.assertEqual(code, 1)
        self.assertIn("dungeon 'd' has open pieces", err)
        self.assertIn("  item docs: todo", err)
        self.assertIn("  quest demo: todo", err)
        self.assertEqual(self.state(), "open")

    def test_force_clears_and_lists_the_open_pieces(self):
        code, out, err = self.cli(["dungeon", "clear", "d", "--force"], "sess-1")
        self.assertEqual(code, 0, err)
        self.assertEqual(
            out.splitlines(),
            ["dungeon 'd' cleared with 2 open pieces:", "  item docs: todo", "  quest demo: todo"],
        )
        self.assertEqual(self.state(), "cleared")
        self.assertEqual(self.rows("SELECT visibility FROM events WHERE kind = 'dungeon.cleared'")[0][0], "local")

    def test_all_done_clears_without_force(self):
        self.cli(["dungeon", "unlink", "d", "quest:demo"], "sess-1")
        self.cli(["dungeon", "set-item", "d", "item:docs", "--state", "done"], "sess-1")
        code, out, err = self.cli(["dungeon", "clear", "d"], "sess-1")
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "dungeon 'd' cleared\n")

    def test_already_cleared_is_refused(self):
        self.cli(["dungeon", "clear", "d", "--force"], "sess-1")
        self.refused(["dungeon", "clear", "d"], "dungeon 'd' is cleared")

    def test_unknown_is_refused(self):
        self.refused(["dungeon", "clear", "ghost"], "unknown dungeon 'ghost'")


class DungeonRebuildTests(DungeonTestCase):
    def snapshot(self):
        return {
            table: [tuple(row) for row in self.rows("SELECT * FROM {} ORDER BY 1, 2, 3".format(table))]
            for table in ("dungeons", "dungeon_items", "dungeon_item_state")
        }

    def test_rebuild_replays_the_events(self):
        self.add("d", "sess-1")
        self.cli(["dungeon", "link", "d", "item:docs", "--note", "Write the docs"], "sess-1")
        self.cli(["dungeon", "link", "d", "item:gone", "--note", "Drop it"], "sess-1")
        self.cli(["dungeon", "link", "d", "quest:demo"], "sess-1")
        self.cli(["dungeon", "set-item", "d", "item:docs", "--state", "waiting"], "sess-1")
        self.cli(["dungeon", "set-item", "d", "item:gone", "--state", "done"], "sess-1")
        self.cli(["dungeon", "unlink", "d", "item:gone"], "sess-1")
        before = self.snapshot()
        rebuild.run(_build_context("sess-1", self.repo_dir))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(before["dungeon_item_state"]), 1)


class DungeonIntegrationTests(DungeonTestCase):
    def test_brief_shows_the_dungeon_of_the_party_quest(self):
        self.add("d", "sess-1")
        self.cli(["dungeon", "link", "d", "quest:demo"], "sess-1")
        self.cli(["dungeon", "link", "d", "item:docs", "--note", "n"], "sess-1")
        self.cli(["dungeon", "set-item", "d", "item:docs", "--state", "done"], "sess-1")
        code, out, err = self.cli(["brief"], "sess-1")
        self.assertEqual(code, 0, err)
        self.assertIn("dungeon: d 1/2", out.splitlines())

    def test_brief_without_a_dungeon_has_no_line(self):
        self.assertNotIn("dungeon:", self.cli(["brief"], "sess-1")[1])

    def test_open_quest_is_tagged_in_the_board_and_next(self):
        self.cli(
            ["quest", "add", "spare", "--open", "--no-epic", "--title", "Spare", "--tasks", "T01", "--titles", "one"],
            None,
        )
        self.add("d", "sess-1")
        self.add("e", "sess-1")
        self.cli(["dungeon", "link", "d", "quest:spare"], "sess-1")
        self.cli(["dungeon", "link", "e", "quest:spare"], "sess-1")
        code, board, err = self.cli(["quest", "board"], "sess-1")
        self.assertEqual(code, 0, err)
        self.assertIn("Spare [dungeon d, e]", board)
        code, out, err = self.cli(["next", "--all"], "sess-1")
        self.assertEqual(code, 0, err)
        self.assertIn("[dungeon d, e]", out)
        self.cli(["dungeon", "clear", "e", "--force"], "sess-1")
        self.assertIn("Spare [dungeon d]", self.cli(["quest", "board"], "sess-1")[1])
