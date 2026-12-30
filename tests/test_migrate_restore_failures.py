import sqlite3
from unittest import mock

from guild import db, paths
from guild.commands import migrate_restore
from guild.errors import GuildError
from tests.restore_case import RestoreCase

_MODULE = "guild.commands.migrate_restore"


class MigrateRestoreFailureTests(RestoreCase):
    def setUp(self):
        super().setUp()
        self.settle()
        self.before = self.guild_state()

    def run_import(self, *flags):
        try:
            return super().run_import(*flags)
        except KeyboardInterrupt:
            self.fail("the interrupt escaped")

    def _assert_as_before(self, expected):
        code, out, err = self.run_import()

        self.assertEqual(code, 1, out + err)
        self.assertIn(expected, err)
        self.assertEqual(self.guild_state(), self.before)
        self.assertEqual(list(paths.memory_dir().iterdir()), [])
        self.assertEqual(list(paths.handoffs_dir().iterdir()), [])
        return err

    def test_failed_database_copy(self):
        with mock.patch("guild.compact.copy_database", side_effect=OSError("boom")):
            self._assert_as_before("boom")

    def test_failed_fetch(self):
        with mock.patch("guild.migrate_repos.fetch_bundle", side_effect=OSError("boom")):
            err = self._assert_as_before("boom")
        self.assertIn(str(self.copies()[0]), err)

    def test_failed_file(self):
        real = __import__("os").fdopen

        def fail(descriptor, mode):
            writer = real(descriptor, mode)
            if len(list(paths.data_dir().rglob("*.md"))) == 2:
                writer.close()
                raise OSError("boom")
            return writer

        with mock.patch(f"{_MODULE}.os.fdopen", side_effect=fail):
            err = self._assert_as_before("boom")
        self.assertIn(str(self.copies()[0]), err)

    def test_database_load_that_breaks_half_way(self):
        with mock.patch(f"{_MODULE}._require_still_empty", side_effect=sqlite3.OperationalError("boom")):
            err = self._assert_as_before("boom")
        self.assertIn("the database was not changed", err)
        self.assertIn(str(self.copies()[0]), err)

    def test_interrupted_load_leaves_everything_as_it_was(self):
        with mock.patch(f"{_MODULE}._require_still_empty", side_effect=KeyboardInterrupt):
            err = self._assert_as_before("interrupted")
        self.assertIn("the database was not changed", err)

    def _assert_kept(self, err):
        self.assertIn(str(self.copies()[0]), err)
        self.assertNotIn("was not changed", err)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM parties"), [{"n": 2}])
        self.assertEqual(len(list(paths.memory_dir().rglob("*.md"))), 2)

    def test_failed_check_after_the_load_keeps_what_was_loaded(self):
        with mock.patch(f"{_MODULE}._verify", side_effect=GuildError("boom", 1)):
            code, out, err = self.run_import()

        self.assertEqual(code, 1, out + err)
        self.assertIn("boom", err)
        self._assert_kept(err)

    def test_interrupted_after_the_commit_keeps_what_was_loaded(self):
        real = migrate_restore._load_into

        def load_and_interrupt(source, target):
            real(source, target)
            raise KeyboardInterrupt

        with mock.patch(f"{_MODULE}._load_into", side_effect=load_and_interrupt):
            code, out, err = self.run_import()

        self.assertEqual(code, 1, out + err)
        self._assert_kept(err)

    def test_nothing_is_read_after_the_check_that_could_undo_the_restore(self):
        real = migrate_restore._verify
        late = mock.patch(f"{_MODULE}.events.max_seq", side_effect=KeyboardInterrupt)
        self.addCleanup(late.stop)

        def verify_and_interrupt_later(source, target):
            real(source, target)
            late.start()

        with mock.patch(f"{_MODULE}._verify", side_effect=verify_and_interrupt_later):
            code, out, err = self.run_import()

        late.stop()
        self.assertEqual(code, 0, out + err)
        self.assertIn("restored: the database passes", out)
        self.assertEqual(len(list(paths.memory_dir().rglob("*.md"))), 2)

    def test_compaction_and_new_events_after_the_load_are_not_a_failure(self):
        real = migrate_restore._load_into

        def load_and_compact(source, target):
            real(source, target)
            target.execute("DELETE FROM events WHERE seq = 1")
            self.record(None, "s", "session.working", {})

        with mock.patch(f"{_MODULE}._load_into", side_effect=load_and_compact):
            self.imported()

    def test_a_database_that_stays_locked_is_given_up(self):
        holder = sqlite3.connect(str(paths.db_path()), isolation_level=None)
        self.addCleanup(holder.close)
        real = migrate_restore._create_files

        def create_and_lock(files, created):
            real(files, created)
            holder.execute("BEGIN IMMEDIATE")

        deadline = mock.patch(f"{_MODULE}._LOCK_DEADLINE_SECONDS", 0.1)
        with deadline, mock.patch(f"{_MODULE}._create_files", side_effect=create_and_lock):
            code, out, err = self.run_import()

        self.assertEqual(code, 1, out + err)
        self.assertIn("stayed locked", err)
        self.assertEqual(list(paths.memory_dir().rglob("*.md")), [])

    def test_cleanup_keeps_changed_files_and_the_first_error(self):
        def change_and_fail(source, target):
            (paths.memory_dir() / "alpha" / "1.md").write_text("changed meanwhile")
            (paths.memory_dir() / "alpha" / "2.md").unlink()
            raise sqlite3.OperationalError("boom")

        with mock.patch(f"{_MODULE}._load_into", side_effect=change_and_fail):
            code, out, err = self.run_import()

        self.assertEqual(code, 1, out + err)
        self.assertIn("boom", err)
        self.assertIn(str(paths.memory_dir() / "alpha" / "1.md"), err)
        self.assertEqual((paths.memory_dir() / "alpha" / "1.md").read_text(), "changed meanwhile")
        self.assertEqual(list(paths.handoffs_dir().iterdir()), [])

    def test_guild_used_while_restoring_is_not_overwritten(self):
        def write_first(files, created):
            self.record("mine", None, "party.started", {"party": "mine", "session_name": None})

        with mock.patch(f"{_MODULE}._create_files", side_effect=write_first):
            code, out, err = self.run_import()

        self.assertEqual(code, 1, out + err)
        self.assertIn("no longer empty", err)
        self.assertEqual(self.query("SELECT name FROM parties"), [{"name": "mine"}])

    def test_an_open_connection_keeps_working_and_sees_the_restore(self):
        other = db.connect(paths.db_path())
        self.addCleanup(other.close)
        self.assertEqual(other.execute("SELECT COUNT(*) FROM parties").fetchone()[0], 0)

        self.imported()

        self.assertEqual(other.execute("SELECT COUNT(*) FROM parties").fetchone()[0], 2)
        with db.writing(other):
            other.execute("INSERT INTO cursors (session_id, last_seq) VALUES ('s', 1)")
