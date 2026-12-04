from guild import db, dungeon_tree, paths
from tests.mq_fixtures import TASKS_MD
from tests.testutil import GuildTestCase

_PARTY_ARGS = ["--reason", "test reason", "--goal", "test goal", "--done-when", "test done"]


class DungeonSuggestTestCase(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.repo_dir = self.register_project("acme", ["acme/app"])
        self.sync_sdd(self.repo_dir, None, "acme", "demo-epic", TASKS_MD)
        self.cli(["party", "start", "alpha"] + _PARTY_ARGS, "sess-1")
        self.conn = db.connect(paths.db_path())
        self.addCleanup(self.conn.close)

    def cli(self, argv, session_id):
        code, out, err = self.run_cli(argv, session_id, self.repo_dir)
        self.assertEqual(code, 0, err)
        return out.rstrip("\n").split("\n")

    def suggest(self):
        return self.cli(["dungeon", "suggest"], "sess-1")

    def sql(self, statement, params):
        with db.writing(self.conn):
            self.conn.execute(statement, params)

    def add_card(self, key, parent, category):
        self.sql("INSERT INTO cards VALUES ('acme', ?, 'st', ?, 'Task', ?)", (key, category, parent))

    def second_party(self):
        self.cli(["party", "start", "beta"] + _PARTY_ARGS, "sess-2")

    def epic_quests(self):
        self.second_party()
        self.cli(["quest", "add", "q1", "--title", "Q1", "--epic", "demo-epic", "--tasks", "T01"], "sess-1")
        self.cli(["quest", "add", "q2", "--title", "Q2", "--epic", "demo-epic", "--tasks", "T02"], "sess-2")

    def dungeon(self, *refs):
        self.cli(["dungeon", "add", "d", "--title", "D", "--goal", "g", "--done-when", "w"], "sess-1")
        for ref in refs:
            self.cli(["dungeon", "link", "d", ref], "sess-1")


class EpicSuggestTests(DungeonSuggestTestCase):
    def test_epic_spanning_two_parties(self):
        self.epic_quests()
        self.assertEqual(self.suggest(), ["possible dungeon: epic demo-epic spans parties alpha, beta"])

    def test_one_party_is_not_enough(self):
        self.cli(["quest", "add", "q1", "--title", "Q1", "--epic", "demo-epic", "--tasks", "T01"], "sess-1")
        self.cli(["quest", "add", "q2", "--title", "Q2", "--epic", "demo-epic", "--tasks", "T02"], "sess-1")
        self.assertEqual(self.suggest(), ["none"])

    def test_open_quests_have_no_party_and_do_not_count(self):
        self.cli(["quest", "add", "q1", "--title", "Q1", "--epic", "demo-epic", "--tasks", "T01"], "sess-1")
        self.cli(["quest", "add", "q2", "--title", "Q2", "--epic", "demo-epic", "--tasks", "T02", "--open"], "sess-1")
        self.assertEqual(self.suggest(), ["none"])

    def test_linked_epic_is_excluded(self):
        self.epic_quests()
        self.dungeon("epic:demo-epic")
        self.assertEqual(self.suggest(), ["none"])

    def test_epic_linked_only_in_a_cleared_dungeon_is_still_suggested(self):
        self.epic_quests()
        self.dungeon("epic:demo-epic")
        self.cli(["dungeon", "clear", "d", "--force"], "sess-1")
        self.assertEqual(len(self.suggest()), 1)


class CardSuggestTests(DungeonSuggestTestCase):
    def test_parent_with_two_open_children(self):
        self.add_card("AB-2", "AB-1", "new")
        self.add_card("AB-3", "AB-1", "indeterminate")
        self.assertEqual(self.suggest(), ["possible dungeon: cards under AB-1: AB-2, AB-3"])

    def test_done_children_do_not_count(self):
        self.add_card("AB-2", "AB-1", "new")
        self.add_card("AB-3", "AB-1", "done")
        self.assertEqual(self.suggest(), ["none"])

    def test_linked_parent_is_excluded(self):
        self.add_card("AB-1", None, "new")
        self.add_card("AB-2", "AB-1", "new")
        self.add_card("AB-3", "AB-1", "new")
        self.dungeon("card:AB-1")
        self.assertEqual(self.suggest(), ["none"])

    def test_linked_children_are_excluded(self):
        self.add_card("AB-2", "AB-1", "new")
        self.add_card("AB-3", "AB-1", "new")
        self.dungeon("card:AB-2")
        self.assertEqual(self.suggest(), ["none"])


class LooseSuggestTests(DungeonSuggestTestCase):
    def test_loose_quests_with_task_counts(self):
        self.cli(["quest", "add", "x", "--title", "X", "--no-epic", "--tasks", "T01,T02"], "sess-1")
        self.cli(["quest", "add", "y", "--title", "Y", "--no-epic", "--tasks", "T01"], "sess-1")
        self.assertEqual(self.suggest(), ["ungrouped loose work: quest x (2 tasks), quest y (1 task)"])

    def test_discarded_tasks_are_not_counted(self):
        self.cli(["quest", "add", "x", "--title", "X", "--no-epic", "--tasks", "T01,T02"], "sess-1")
        self.cli(["task", "discard", "x/T02", "--reason", "gone"], "sess-1")
        self.assertEqual(self.suggest(), ["ungrouped loose work: quest x (1 task)"])

    def test_open_quests_are_included(self):
        self.cli(["quest", "add", "x", "--title", "X", "--no-epic", "--tasks", "T01", "--open"], "sess-1")
        self.assertEqual(self.suggest(), ["ungrouped loose work: quest x (1 task)"])

    def test_linked_quest_is_excluded(self):
        self.cli(["quest", "add", "x", "--title", "X", "--no-epic", "--tasks", "T01"], "sess-1")
        self.dungeon("quest:x")
        self.assertEqual(self.suggest(), ["none"])

    def test_quest_linked_in_a_cleared_dungeon_is_still_suggested(self):
        self.cli(["quest", "add", "x", "--title", "X", "--no-epic", "--tasks", "T01"], "sess-1")
        self.dungeon("quest:x")
        self.cli(["dungeon", "clear", "d", "--force"], "sess-1")
        self.assertEqual(len(self.suggest()), 1)

    def test_done_quest_is_excluded(self):
        self.cli(["quest", "add", "x", "--title", "X", "--no-epic", "--tasks", "T01"], "sess-1")
        self.cli(["task", "done", "x/T01"], "sess-1")
        self.cli(["quest", "done", "x"], "sess-1")
        self.assertEqual(self.suggest(), ["none"])


class ScopeTests(DungeonSuggestTestCase):
    def test_other_project_is_not_mixed_in(self):
        other_dir = self.register_project("beta-proj", ["acme/other"])
        self.cli(["quest", "add", "x", "--title", "X", "--no-epic", "--tasks", "T01"], "sess-1")
        code, out, err = self.run_cli(["dungeon", "suggest", "--project", "beta-proj"], "sess-1", other_dir)
        self.assertEqual((code, out.strip()), (0, "none"), err)
        code, out, err = self.run_cli(["dungeon", "suggest", "--project", "acme"], "sess-1", other_dir)
        self.assertEqual((code, out.strip()), (0, "ungrouped loose work: quest x (1 task)"), err)

    def test_next_all_shows_the_suggestions(self):
        self.cli(["quest", "add", "x", "--title", "X", "--no-epic", "--tasks", "T01"], "sess-1")
        self.assertIn("ungrouped loose work: quest x (1 task)", self.cli(["next", "--all"], "sess-1"))

    def test_next_all_has_no_suggestion_without_loose_work(self):
        self.assertNotIn("none", self.cli(["next", "--all"], "sess-1"))

    def test_suggestion_models(self):
        self.cli(["quest", "add", "x", "--title", "X", "--no-epic", "--tasks", "T01"], "sess-1")
        self.assertEqual(
            dungeon_tree.suggestion_models(self.conn, ["acme"]),
            [{"project": "acme", "lines": ["ungrouped loose work: quest x (1 task)"]}],
        )
        self.assertEqual(dungeon_tree.suggestion_models(self.conn, []), [])
