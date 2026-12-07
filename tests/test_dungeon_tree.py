import json
from unittest import mock

from guild import db, dungeon_tree, paths
from tests.mq_fixtures import OPEN_VIEW, TASKS_MD
from tests.testutil import GuildTestCase

_PARTY_ARGS = ["--reason", "test reason", "--goal", "test goal", "--done-when", "test done"]
_TREE_KEYS = {
    "slug",
    "project",
    "title",
    "goal",
    "done_when",
    "state",
    "created_by",
    "created_at",
    "counts",
    "loot",
    "loot_counts",
    "verdict",
    "nodes",
}
_NODE_KEYS = {
    "kind",
    "ref",
    "title",
    "note",
    "state",
    "owner",
    "asks",
    "progress",
    "next_step",
    "added_by",
    "added_at",
    "loot",
    "after",
    "children",
}
_COUNT_KEYS = {"total", "done", "doing", "blocked", "waiting", "todo", "unknown", "no_owner"}


class DungeonTreeTestCase(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.repo_dir = self.register_project("acme", ["acme/app"])
        self.sync_sdd(self.repo_dir, None, "acme", "demo-epic", TASKS_MD)
        self.cli(["party", "start", "alpha"] + _PARTY_ARGS, "sess-1")
        self.cli(["quest", "add", "demo", "--title", "Demo", "--no-epic"], "sess-1")
        for tid in ("T01", "T02", "T03", "T04"):
            self.cli(["task", "add", "demo/" + tid, "--title", "Step " + tid, "--reason", "serves the goal"], "sess-1")
        self.cli(["dungeon", "add", "d", "--title", "D", "--goal", "g", "--done-when", "w"], "sess-1")
        self.conn = db.connect(paths.db_path())
        self.addCleanup(self.conn.close)

    def cli(self, argv, session_id):
        code, out, err = self.run_cli(argv, session_id, self.repo_dir)
        self.assertEqual(code, 0, err)
        return out

    def link(self, *refs):
        for ref in refs:
            note = ["--note", "Note of " + ref] if ref.startswith("item:") else []
            self.cli(["dungeon", "link", "d", ref] + note, "sess-1")

    def sql(self, statement, params):
        with db.writing(self.conn):
            self.conn.execute(statement, params)

    def tree(self):
        return dungeon_tree.build(self.conn, "d")

    def node(self, index):
        return self.tree()["nodes"][index]

    def track_pr(self, number, task):
        self.write_gh_fixture("view_acme-app_{}".format(number), OPEN_VIEW)
        self.cli(
            ["pr", "track", "acme/app#{}".format(number), "--task", task, "--what", "x", "--waits", "review"], "sess-1"
        )

    def ask(self, ref, question):
        self.cli(["ask", question, "--context", "c", "--ref", ref, "--option", "a", "--option", "b"], "sess-1")


class TreeShapeTests(DungeonTreeTestCase):
    def test_exact_key_sets(self):
        self.link("quest:demo")
        tree = self.tree()
        self.assertEqual(set(tree), _TREE_KEYS)
        self.assertEqual(set(tree["counts"]), _COUNT_KEYS)
        self.assertEqual(set(tree["nodes"][0]), _NODE_KEYS)
        self.assertEqual(set(tree["nodes"][0]["children"][0]), _NODE_KEYS)

    def test_unknown_dungeon_is_none(self):
        self.assertIsNone(dungeon_tree.build(self.conn, "ghost"))

    def test_children_only_for_quest_and_epic(self):
        self.track_pr(1, "demo/T01")
        self.link("quest:demo", "epic:demo-epic", "task:demo/T01", "pr:acme/app#1", "item:docs")
        with_children = {node["kind"] for node in self.tree()["nodes"] if node["children"]}
        self.assertEqual(with_children, {"quest", "epic"})

    def test_nodes_are_ordered_by_added_at_kind_ref(self):
        self.link("quest:demo", "epic:demo-epic")
        self.sql("UPDATE dungeon_items SET added_at = '2026-01-01T00:00:00Z'", ())
        self.assertEqual([node["kind"] for node in self.tree()["nodes"]], ["epic", "quest"])

    def test_missing_pieces_are_unknown_with_ref_as_title(self):
        self.track_pr(7, "demo/T01")
        self.link("quest:demo", "pr:acme/app#7", "card:ABC-1", "task:demo/T01")
        self.sql("DELETE FROM quests", ())
        self.sql("DELETE FROM prs", ())
        self.sql("DELETE FROM quest_tasks", ())
        for node in self.tree()["nodes"]:
            self.assertEqual((node["state"], node["title"], node["owner"]), ("unknown", node["ref"], None))


class TreeQuestAndTaskTests(DungeonTreeTestCase):
    def test_task_states_and_owner(self):
        self.cli(["task", "start", "demo/T01"], "sess-1")
        self.cli(["task", "done", "demo/T02"], "sess-1")
        self.cli(["task", "block", "demo/T03", "--reason", "waiting on vendor"], "sess-1")
        self.link("task:demo/T01", "task:demo/T02", "task:demo/T03", "task:demo/T04")
        nodes = self.tree()["nodes"]
        self.assertEqual([node["state"] for node in nodes], ["doing", "done", "blocked", "todo"])
        self.assertEqual({node["owner"] for node in nodes}, {"alpha"})
        self.assertEqual(nodes[2]["next_step"], "waiting on vendor")
        self.assertEqual(nodes[0]["title"], "Step T01")

    def test_discarded_task_is_unknown(self):
        self.sql("UPDATE quest_tasks SET state = 'discarded' WHERE tid = 'T04'", ())
        self.link("task:demo/T04")
        self.assertEqual(self.node(0)["state"], "unknown")

    def test_quest_rollup_children_progress_and_prs(self):
        self.cli(["task", "start", "demo/T01"], "sess-1")
        self.track_pr(1, "demo/T02")
        self.link("quest:demo")
        node = self.node(0)
        self.assertEqual((node["state"], node["owner"], node["progress"]), ("doing", "alpha", {"done": 0, "total": 4}))
        self.assertEqual(
            [(child["kind"], child["ref"]) for child in node["children"]],
            [
                ("task", "demo/T01"),
                ("task", "demo/T02"),
                ("task", "demo/T03"),
                ("task", "demo/T04"),
                ("pr", "acme/app#1"),
            ],
        )

    def test_quest_done_state_wins(self):
        self.sql("UPDATE quests SET state = 'done'", ())
        self.link("quest:demo")
        self.assertEqual(self.node(0)["state"], "done")

    def test_rollup_rules(self):
        rollup = dungeon_tree._rollup
        self.assertEqual(rollup([]), "unknown")
        self.assertEqual(rollup(["done", "done"]), "done")
        self.assertEqual(rollup(["todo", "doing", "blocked"]), "doing")
        self.assertEqual(rollup(["todo", "blocked"]), "blocked")
        self.assertEqual(rollup(["done", "todo"]), "doing")
        self.assertEqual(rollup(["todo", "todo"]), "todo")

    def test_task_source_prefers_quest_then_epic(self):
        self.assertEqual(dungeon_tree.task_source(self.conn, "acme", "demo", "T01"), "quest")
        self.assertEqual(dungeon_tree.task_source(self.conn, "acme", "demo-epic", "T01"), "epic")
        self.assertIsNone(dungeon_tree.task_source(self.conn, "acme", "demo", "T09"))


class TreeEpicTests(DungeonTreeTestCase):
    def test_uncovered_epic_is_todo_without_owner(self):
        self.link("epic:demo-epic")
        node = self.node(0)
        self.assertEqual((node["state"], node["owner"], node["title"]), ("todo", None, "demo-epic"))
        self.assertEqual(node["progress"], {"done": 0, "total": 3})
        self.assertEqual([child["owner"] for child in node["children"]], [None, None, None])
        self.assertEqual(self.tree()["counts"]["no_owner"], 4)

    def test_sdd_done_task_counts_done(self):
        self.sql("UPDATE tasks SET sdd_status = 'done'", ())
        self.link("epic:demo-epic")
        node = self.node(0)
        self.assertEqual((node["state"], node["progress"]), ("done", {"done": 3, "total": 3}))

    def test_quest_coverage_gives_state_and_owner(self):
        self.cli(["quest", "add", "cover", "--title", "C", "--epic", "demo-epic", "--tasks", "T01"], "sess-1")
        self.cli(["task", "start", "cover/T01"], "sess-1")
        self.link("epic:demo-epic")
        node = self.node(0)
        first = node["children"][0]
        self.assertEqual((first["ref"], first["state"], first["owner"]), ("demo-epic/T01", "doing", "alpha"))
        self.assertEqual((node["state"], node["owner"]), ("doing", "alpha"))

    def test_adventurer_holds_an_uncovered_task(self):
        self.cli(["adventurer", "start", "fix typo", "--task", "demo-epic/T02", "--reason", "test reason"], "adv-1")
        self.link("task:demo-epic/T02")
        node = self.node(0)
        self.assertEqual((node["state"], node["owner"]), ("todo", "adventurer 1"))

    def test_epic_without_a_row_is_unknown(self):
        self.link("epic:demo-epic")
        self.sql("DELETE FROM epics", ())
        self.assertEqual(self.node(0)["state"], "unknown")


class TreePrCardItemTests(DungeonTreeTestCase):
    def pr_state(self, **fields):
        assignments = ", ".join("{} = ?".format(name) for name in fields)
        self.sql("UPDATE prs SET {}".format(assignments), tuple(fields.values()))
        return self.node(0)

    def setUp(self):
        super().setUp()
        self.track_pr(1, "demo/T01")
        self.link("pr:acme/app#1")

    def test_lifecycles(self):
        self.assertEqual(self.pr_state(lifecycle="draft")["state"], "doing")
        self.assertEqual(self.pr_state(lifecycle="converging")["state"], "doing")
        self.assertEqual(self.pr_state(lifecycle="ready")["state"], "waiting")
        self.assertEqual(self.pr_state(lifecycle="ready", blocked_external="legal")["state"], "blocked")
        self.assertEqual(self.pr_state(lifecycle="merged", blocked_external=None)["state"], "done")
        self.assertEqual(self.pr_state(lifecycle="ready", gh_state="MERGED")["state"], "done")

    def test_closed_without_merge(self):
        node = self.pr_state(lifecycle="closed", gh_state="CLOSED")
        self.assertEqual((node["state"], node["next_step"]), ("unknown", "closed without merge"))

    def test_owner_waits_and_title(self):
        node = self.pr_state(title="Add retries")
        self.assertEqual((node["owner"], node["next_step"], node["title"]), ("alpha", "review", "Add retries"))

    def test_adventurer_owner_when_party_is_empty(self):
        node = self.pr_state(party="", adventurer=3)
        self.assertEqual(node["owner"], "adventurer 3")
        self.assertEqual(self.pr_state(party="", adventurer=None)["owner"], None)

    def test_card_states(self):
        self.sql("DELETE FROM dungeon_items", ())
        self.link("card:ABC-1", "card:ABC-2", "card:ABC-3")
        for key, category in (("ABC-1", "done"), ("ABC-2", "new"), ("ABC-3", "indeterminate")):
            self.sql("INSERT INTO cards VALUES ('acme', ?, 's', ?, 'Task', NULL)", (key, category))
        nodes = self.tree()["nodes"]
        self.assertEqual([node["state"] for node in nodes], ["done", "todo", "doing"])
        self.assertEqual([node["owner"] for node in nodes], [None, None, None])
        self.assertEqual(self.tree()["counts"]["no_owner"], 0)

    def test_item_state_and_title(self):
        self.cli(["dungeon", "link", "d", "item:docs", "--note", "Write docs"], "sess-1")
        item = self.tree()["nodes"][1]
        self.assertEqual(
            (item["state"], item["title"], item["owner"], item["note"]), ("todo", "Write docs", None, "Write docs")
        )
        self.cli(["dungeon", "set-item", "d", "item:docs", "--state", "waiting"], "sess-1")
        self.assertEqual(self.tree()["nodes"][1]["state"], "waiting")


class TreeAsksAndCountsTests(DungeonTreeTestCase):
    def test_asks_attach_by_ref_and_roll_up(self):
        self.track_pr(1, "demo/T01")
        self.ask("task:demo/T01", "First question?")
        self.ask("pr:acme/app#1", "Second question?")
        self.ask("task:demo/T01", "Third question?")
        self.link("quest:demo", "task:demo/T01", "pr:acme/app#1")
        quest, task, pr = self.tree()["nodes"]
        self.assertEqual(task["asks"], [1, 3])
        self.assertEqual(pr["asks"], [2])
        self.assertEqual(quest["asks"], [1, 2, 3])
        self.assertEqual(task["next_step"], "ask #1 #3 open")
        self.assertEqual(pr["next_step"], "ask #2 open")

    def test_answered_asks_are_ignored(self):
        self.ask("task:demo/T01", "First question?")
        self.sql("UPDATE asks SET state = 'answered'", ())
        self.link("task:demo/T01")
        self.assertEqual(self.node(0)["asks"], [])

    def test_blocked_reason_beats_asks_and_asks_beat_waits(self):
        self.track_pr(1, "demo/T01")
        self.cli(["task", "block", "demo/T01", "--reason", "vendor"], "sess-1")
        self.ask("task:demo/T01", "Question?")
        self.ask("pr:acme/app#1", "Other question?")
        self.link("task:demo/T01", "pr:acme/app#1")
        task, pr = self.tree()["nodes"]
        self.assertEqual(task["next_step"], "vendor")
        self.assertEqual(pr["next_step"], "ask #2 open")

    def test_counts_and_no_owner(self):
        self.cli(["task", "done", "demo/T01"], "sess-1")
        self.cli(["dungeon", "link", "d", "item:docs", "--note", "Docs"], "sess-1")
        self.link("task:demo/T01", "task:demo/T02", "epic:demo-epic", "card:ABC-1")
        self.sql("INSERT INTO cards VALUES ('acme', 'ABC-1', 's', 'new', 'Task', NULL)", ())
        self.assertEqual(
            self.tree()["counts"],
            {"total": 5, "done": 1, "doing": 0, "blocked": 0, "waiting": 0, "todo": 4, "unknown": 0, "no_owner": 4},
        )


class TreeLookupTests(DungeonTreeTestCase):
    def test_slugs_for_party_needs_an_active_quest_of_that_party(self):
        self.assertEqual(dungeon_tree.slugs_for_party(self.conn, "alpha"), [])
        self.link("quest:demo", "item:x")
        self.assertEqual(dungeon_tree.slugs_for_party(self.conn, "alpha"), ["d"])
        self.assertEqual(dungeon_tree.slugs_for_party(self.conn, "beta"), [])
        self.sql("UPDATE quests SET state = 'done'", ())
        self.assertEqual(dungeon_tree.slugs_for_party(self.conn, "alpha"), [])

    def test_dungeons_by_quest_lists_open_dungeons_only(self):
        self.link("quest:demo")
        self.assertEqual(dungeon_tree.dungeons_by_quest(self.conn), {"demo": ["d"]})
        self.sql("UPDATE dungeons SET state = 'cleared'", ())
        self.assertEqual(dungeon_tree.dungeons_by_quest(self.conn), {})

    def test_tree_is_json_serializable(self):
        self.link("quest:demo", "epic:demo-epic")
        json.dumps(self.tree())

    def test_models_lists_open_dungeons_first_then_cleared_by_slug(self):
        for slug in ("c", "a", "b"):
            self.cli(["dungeon", "add", slug, "--title", "T", "--goal", "g", "--done-when", "w"], "sess-1")
        self.sql("UPDATE dungeons SET state = 'cleared' WHERE slug IN ('a', 'd')", ())
        slugs = [model["slug"] for model in dungeon_tree.models(self.conn, ["acme"])]
        self.assertEqual(slugs, ["b", "c", "a", "d"])

    def test_models_skips_other_projects_and_is_json_serializable(self):
        self.link("quest:demo")
        self.assertEqual(dungeon_tree.models(self.conn, ["other"]), [])
        json.dumps(dungeon_tree.models(self.conn, ["acme"]))


class CachedModelsTests(DungeonTreeTestCase):
    def test_reuses_models_while_no_event_is_recorded(self):
        first = dungeon_tree.cached_models(self.conn, ["acme"])
        with mock.patch.object(dungeon_tree, "build", side_effect=AssertionError("rebuilt")):
            self.assertIs(dungeon_tree.cached_models(self.conn, ["acme"]), first)

    def test_rebuilds_after_a_new_event(self):
        before = dungeon_tree.cached_models(self.conn, ["acme"])
        self.link("quest:demo")
        after = dungeon_tree.cached_models(self.conn, ["acme"])
        self.assertEqual([len(model["nodes"]) for model in before["dungeons"]], [0])
        self.assertEqual([len(model["nodes"]) for model in after["dungeons"]], [1])

    def test_keys_by_project_names(self):
        self.assertEqual(len(dungeon_tree.cached_models(self.conn, ["acme"])["dungeons"]), 1)
        self.assertEqual(dungeon_tree.cached_models(self.conn, ["other"])["dungeons"], [])

    def test_carries_dungeons_and_suggestions(self):
        cached = dungeon_tree.cached_models(self.conn, ["acme"])
        self.assertEqual(cached["dungeons"], dungeon_tree.models(self.conn, ["acme"]))
        self.assertEqual(cached["suggestions"], dungeon_tree.suggestion_models(self.conn, ["acme"]))


class TreeOrderAndVerdictTests(DungeonTreeTestCase):
    def setUp(self):
        super().setUp()
        self.cli(["party", "start", "beta"] + _PARTY_ARGS, "sess-2")
        self.cli(["quest", "add", "other", "--title", "Other", "--no-epic"], "sess-2")
        self.cli(["task", "add", "other/T01", "--title", "Other step", "--reason", "serves the goal"], "sess-2")

    def verdict(self):
        return self.tree()["verdict"]

    def test_quest_after_another_piece_is_listed_after_it(self):
        self.link("quest:other", "quest:demo")
        self.sql('UPDATE quests SET "after" = ? WHERE slug = ?', ("demo", "other"))
        nodes = self.tree()["nodes"]
        self.assertEqual([(node["ref"], node["after"]) for node in nodes], [("demo", None), ("other", "demo")])

    def test_single_owner_runs_in_parallel(self):
        self.link("quest:demo", "item:docs")
        self.assertEqual(self.verdict(), {"mode": "parallel", "reason": "at most one owner holds the open pieces"})

    def test_owners_without_shared_order_or_files_run_in_parallel(self):
        self.link("quest:demo", "quest:other")
        self.assertEqual(self.verdict()["mode"], "parallel")

    def test_order_between_owners_calls_for_a_raid(self):
        self.link("quest:demo", "quest:other")
        self.sql('UPDATE quests SET "after" = ? WHERE slug = ?', ("demo", "other"))
        self.assertEqual(self.verdict(), {"mode": "raid", "reason": "quest other (beta) runs after quest demo (alpha)"})

    def test_done_predecessor_is_no_reason_for_a_raid(self):
        self.link("quest:demo", "quest:other")
        self.sql('UPDATE quests SET "after" = ? WHERE slug = ?', ("demo", "other"))
        self.sql("UPDATE quests SET state = 'done' WHERE slug = 'demo'", ())
        self.assertEqual(self.verdict()["mode"], "parallel")

    def test_shared_file_between_owners_calls_for_a_raid(self):
        self.track_pr(1, "demo/T01")
        self.write_gh_fixture("view_acme-app_2", OPEN_VIEW)
        self.cli(["pr", "track", "acme/app#2", "--task", "other/T01", "--what", "x", "--waits", "review"], "sess-2")
        for number in (1, 2):
            self.sql("INSERT INTO pr_files (repo, number, path) VALUES ('acme/app', ?, 'api/schema.py')", (number,))
        self.link("quest:demo", "pr:acme/app#2")
        self.assertEqual(
            self.verdict(), {"mode": "raid", "reason": "acme/app#2 and acme/app#1 both touch api/schema.py"}
        )
