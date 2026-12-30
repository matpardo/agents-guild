from guild.commands import memory as memory_commands
from tests.migrate_case import TwoHomesCase
from tests.restore_case import RestoreCase
from tests.web_migrate_case import WebMigrateMixin


class WebMigrateIntoAGuildInUseTests(WebMigrateMixin, TwoHomesCase):
    def test_two_parties_their_memories_and_an_open_quest_arrive_ready_and_not_running(self):
        self.make_source()
        memory_commands.write_item("beta", "beta note")
        self.serve()
        exported = self.export_by_web()
        self.assertTrue(exported["ok"], exported["text"])
        self.assertIn("complete: yes", exported["text"])
        self.make_destination()

        previewed = self.preview([])

        self.assertTrue(previewed["ok"], previewed["text"])
        printed = self.cli("migrate", "import", str(self.package), "--dry-run")
        self.assertEqual(previewed["text"], printed.rstrip("\n"))

        applied = self.apply([], "import", previewed["plan"])

        self.assertTrue(applied["ok"], applied["text"])
        listing = self.cli("revive", "--list")
        self.assertIn("alpha (acme) [fresh]", listing)
        self.assertIn("beta (acme) [fresh]", listing)
        self.assertNotIn("live", listing)
        self.assertEqual(len(memory_commands.list_items("alpha")), 2)
        self.assertEqual(len(memory_commands.list_items("beta")), 1)
        board = self.board()
        self.assertLessEqual({"alpha", "beta", "gamma"}, {party["name"] for party in board["parties"]})
        open_quests = [quest["slug"] for project in board["quest_boards"] for quest in project["open_quests"]]
        self.assertIn("followup", open_quests)

    def test_a_name_clash_is_a_clean_error_and_renames_reach_the_plan(self):
        self.make_source()
        self.export()
        self.make_destination()
        self.open_quest("billing")
        self.serve()

        clashed = self.preview([])

        self.assertFalse(clashed["ok"])
        self.assertIn("billing", clashed["text"])
        self.assertNotIn("Traceback", clashed["text"])

        renamed = self.preview(["billing=invoicing"])

        self.assertTrue(renamed["ok"], renamed["text"])
        self.assertIn("quest billing -> invoicing", renamed["text"])


class WebRestoreTests(WebMigrateMixin, RestoreCase):
    def test_a_full_restore_shows_the_parties_without_restarting_the_server(self):
        self.serve()
        self.assertEqual(self.board()["parties"], [])
        previewed = self.preview([])
        self.assertIn("this guild is empty: full restore", previewed["text"])

        applied = self.apply([], "import", previewed["plan"])

        self.assertTrue(applied["ok"], applied["text"])
        self.assertIn("integrity check", applied["text"])
        board = self.board()
        self.assertEqual({"alpha", "beta"}, {party["name"] for party in board["parties"]})
        self.assertIn("acme", board["project_names"])
        self.assertIn("alpha (acme) [fresh]", self.cli("revive", "--list"))
