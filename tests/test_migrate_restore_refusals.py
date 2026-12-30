from guild import paths
from tests.migrate_case import AGENT
from tests.restore_case import RestoreCase


class MigrateRestoreRefusalTests(RestoreCase):
    def _assert_refused(self, *expected):
        self.settle()
        before = self.guild_state()

        code, out, err = self.run_import()

        self.assertEqual(code, 1, out + err)
        for text in expected:
            self.assertIn(text, err)
        self.assertEqual(self.guild_state(), before)
        self.assertEqual(self.copies(), [])
        self.assertEqual(self.event_count(), 0)

    def test_missing_clone_names_what_to_clone_and_where(self):
        (self.repo / ".git").rename(self.repo / "not-git")

        self._assert_refused("clone acme/app", "~/work/*")

    def test_corrupt_database(self):
        self.database().write_bytes(b"not a database" * 100)
        self.seal()

        self._assert_refused("guild.db", "cannot be read")

    def test_database_with_a_trigger(self):
        self.change_database("CREATE TRIGGER t AFTER INSERT ON events BEGIN DELETE FROM parties; END")

        self._assert_refused("only tables and indexes")

    def test_database_with_a_view(self):
        self.change_database("CREATE VIEW v AS SELECT 1")

        self._assert_refused("only tables and indexes")

    def test_database_that_is_not_the_one_of_the_state(self):
        self.rewrite(lambda state: state.update(last_seq=state["last_seq"] + 1))

        self._assert_refused("last event")

    def test_unknown_event_kind_means_a_newer_guild(self):
        self.change_database("UPDATE events SET kind = 'later.kind' WHERE seq = 1")

        self._assert_refused("update guild here first", "later.kind")

    def test_every_problem_is_listed_at_once(self):
        (self.repo / ".git").rename(self.repo / "not-git")
        (self.package / "config" / "projects" / "bad.json").write_text("{}")
        self.seal()

        self._assert_refused("clone acme/app", "bad.json")

    def test_rename_is_refused(self):
        code, out, err = self.run_import("--rename", "alpha=other")

        self.assertEqual(code, 1, out + err)
        self.assertIn("--rename", err)
        self.assertEqual(self.event_count(), 0)

    def test_session_and_unconfirmed_runs_are_refused(self):
        code, _, err = self.run_cli(["migrate", "import", str(self.package)], AGENT, self.repo)
        self.assertEqual(code, 1, err)
        code, _, err = self.run_answering("yes")
        self.assertIn("not confirmed", err)
        self.assertEqual(self.event_count(), 0)
        self.assertEqual(list(paths.memory_dir().rglob("*.md")), [])
