from tests.mq_fixtures import TASKS_MD
from tests.testutil import GuildTestCase

_PARTY_ARGS = ["--reason", "test reason", "--goal", "test goal", "--done-when", "test done"]


class DungeonHintTestCase(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.repo_dir = self.register_project("acme", ["acme/app"])
        self.sync_sdd(self.repo_dir, None, "acme", "demo-epic", TASKS_MD)
        self.cli(["party", "start", "alpha"] + _PARTY_ARGS)

    def cli(self, argv):
        code, out, err = self.run_cli(argv, "sess-1", self.repo_dir)
        self.assertEqual(code, 0, err)
        return out.rstrip("\n").split("\n")

    def dungeon(self, slug, title):
        self.cli(["dungeon", "add", slug, "--title", title, "--goal", "g", "--done-when", "w"])


class QuestHintTests(DungeonHintTestCase):
    def test_no_dungeons_prints_only_the_message(self):
        self.assertEqual(self.cli(["quest", "add", "x", "--title", "X", "--no-epic"]), ["quest 'x' added"])

    def test_cleared_dungeon_prints_nothing_extra(self):
        self.dungeon("d", "D")
        self.cli(["dungeon", "clear", "d"])
        self.assertEqual(self.cli(["quest", "add", "x", "--title", "X", "--no-epic"]), ["quest 'x' added"])

    def test_open_dungeon_is_listed_for_a_free_quest(self):
        self.dungeon("d", "Title D")
        self.assertEqual(
            self.cli(["quest", "add", "x", "--title", "X", "--no-epic"]),
            ["quest 'x' added", "open dungeons: d (Title D); link with: guild dungeon link <dungeon> quest:x"],
        )

    def test_open_quest_gets_the_hint(self):
        self.dungeon("d", "Title D")
        out = self.cli(["quest", "add", "x", "--title", "X", "--no-epic", "--open"])
        self.assertEqual(out[1:], ["open dungeons: d (Title D); link with: guild dungeon link <dungeon> quest:x"])

    def test_open_dungeons_are_sorted(self):
        self.dungeon("b", "B title")
        self.dungeon("a", "A title")
        out = self.cli(["quest", "add", "x", "--title", "X", "--no-epic"])
        self.assertIn("open dungeons: a (A title), b (B title);", out[1])

    def test_epic_linked_dungeon_covers_the_quest(self):
        self.dungeon("d", "D")
        self.cli(["dungeon", "link", "d", "epic:demo-epic"])
        out = self.cli(["quest", "add", "x", "--title", "X", "--epic", "demo-epic", "--tasks", "T01"])
        self.assertEqual(out, ["quest 'x' added", "covered by dungeon d through epic demo-epic"])


class TaskHintTests(DungeonHintTestCase):
    def setUp(self):
        super().setUp()
        self.cli(["quest", "add", "x", "--title", "X", "--no-epic"])

    def add_task(self):
        return self.cli(["task", "add", "x/T01", "--title", "T", "--reason", "serves"])

    def test_no_dungeons_prints_only_the_message(self):
        self.assertEqual(self.add_task(), ["task 'x/T01' added"])

    def test_not_covered_lists_open_dungeons(self):
        self.dungeon("d", "D")
        self.assertEqual(
            self.add_task()[1:], ["open dungeons: d (D); link with: guild dungeon link <dungeon> task:x/T01"]
        )

    def test_quest_link_covers_the_task(self):
        self.dungeon("d", "D")
        self.cli(["dungeon", "link", "d", "quest:x"])
        self.assertEqual(self.add_task()[1:], ["covered by dungeon d through quest x"])

    def test_epic_link_covers_the_task_and_hint_follows_sdd_hint(self):
        self.cli(["quest", "add", "e", "--title", "E", "--epic", "demo-epic", "--tasks", "T01"])
        self.dungeon("d", "D")
        self.cli(["dungeon", "link", "d", "epic:demo-epic"])
        out = self.cli(["task", "add", "e/T09", "--title", "T", "--reason", "serves"])
        self.assertEqual(out[1], "add T09 to demo-epic tasks.md in the SDD")
        self.assertEqual(out[2], "covered by dungeon d through epic demo-epic")

    def test_no_sdd_keeps_the_hint(self):
        self.dungeon("d", "D")
        out = self.cli(["task", "add", "x/T01", "--title", "T", "--reason", "serves", "--no-sdd"])
        self.assertEqual(len(out), 2)
