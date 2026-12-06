from guild import dungeon_tree
from tests import test_dungeon_tree


class LootRollupTestCase(test_dungeon_tree.DungeonTreeTestCase):
    def setUp(self):
        super().setUp()
        self.cli(["dungeon", "link", "d", "quest:demo"], "sess-1")
        self.cli(["loot", "add", "quest:demo", "--kind", "unlocks", "two reports"], "sess-1")
        self.cli(["loot", "add", "dungeon:d", "--kind", "delivers", "the flow"], "sess-1")

    def finish_quest(self):
        for tid in ("T01", "T02", "T03", "T04"):
            self.cli(["task", "start", "demo/" + tid], "sess-1")
            self.cli(["task", "done", "demo/" + tid], "sess-1")
        return self.cli(["quest", "done", "demo"], "sess-1")


class TreeTests(LootRollupTestCase):
    def test_nodes_and_dungeon_carry_loot(self):
        tree = dungeon_tree.build(self.conn, "d")
        self.assertEqual(
            tree["nodes"][0]["loot"], [{"id": 1, "kind": "unlocks", "text": "two reports", "state": "promised"}]
        )
        self.assertEqual(
            [(e["source"], e["kind"]) for e in tree["loot"]], [("dungeon", "delivers"), ("quest:demo", "unlocks")]
        )
        self.assertEqual(tree["loot_counts"]["promised"], 2)
        self.assertEqual(tree["loot_counts"]["unlocks"], {"dropped": 0, "promised": 1})

    def test_done_quest_drops_its_loot(self):
        self.finish_quest()
        tree = dungeon_tree.build(self.conn, "d")
        self.assertEqual(tree["loot_counts"]["dropped"], 1)
        self.assertEqual(tree["loot_counts"]["promised"], 1)


class SurfaceTests(LootRollupTestCase):
    def test_show_list_and_tree(self):
        out = self.cli(["dungeon", "show", "d"], "sess-1")
        self.assertIn("quest demo: ", out)
        self.assertIn(", loot 0/1", out)
        self.assertIn("Loot\n  unlocks\n    ◇ two reports [quest:demo]\n  delivers\n    ◇ the flow [dungeon]", out)
        self.assertIn("loot 0/2", self.cli(["dungeon", "list"], "sess-1"))
        self.assertIn("loot 0/1", self.cli(["dungeon", "show", "d", "--tree"], "sess-1"))

    def test_no_loot_block_without_loot(self):
        self.cli(["loot", "discard", "1", "--reason", "dropped idea"], "sess-1")
        self.cli(["loot", "discard", "2", "--reason", "dropped idea"], "sess-1")
        out = self.cli(["dungeon", "show", "d"], "sess-1")
        self.assertNotIn("Loot", out)
        self.assertNotIn("loot", self.cli(["dungeon", "list"], "sess-1"))

    def test_brief_shows_promised_loot(self):
        self.assertIn("  promised loot: unlocks: two reports", self.cli(["brief"], "sess-1"))

    def test_quest_done_lists_dropped_loot(self):
        self.assertEqual(self.finish_quest(), "quest 'demo' done\ndropped loot:\n  unlocks: two reports\n")
        self.assertNotIn("promised loot", self.cli(["brief"], "sess-1"))

    def test_final_report_lists_dropped_loot(self):
        self.finish_quest()
        out = self.cli(["party", "close", "alpha", "--pending", "none"], "sess-1")
        self.assertIn("loot dropped by demo: unlocks: two reports", out)
