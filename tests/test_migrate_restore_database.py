import json
import sqlite3

from guild import db, paths
from tests.restore_case import RestoreCase

_ESCAPE = "a" + chr(27) + "]0;title" + chr(7) + "b" + chr(27) + "[31mc" + chr(0x9B) + chr(0x202E)


class MigrateRestoreDatabaseTests(RestoreCase):
    def _master(self, path):
        conn = db.connect(path)
        try:
            rows = conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name").fetchall()
            return [tuple(row) for row in rows]
        finally:
            conn.close()

    def _schema_edit(self, *statements):
        self.change_database("PRAGMA writable_schema=ON", *statements)

    def _assert_refused(self, *expected):
        self.settle()
        before = self.guild_state()

        code, out, err = self.run_import()

        self.assertEqual(code, 1, out + err)
        for text in expected:
            self.assertIn(text, err)
        self.assertEqual(self.guild_state(), before)
        self.assertEqual(self.copies(), [])

    def test_trigger_with_an_upper_case_type_is_refused(self):
        self.change_database("CREATE TRIGGER t AFTER INSERT ON events BEGIN DELETE FROM parties; END")
        self._schema_edit("UPDATE sqlite_master SET type = 'TRIGGER' WHERE name = 't'")

        self._assert_refused("only tables and indexes")

    def test_the_schema_of_the_package_is_not_adopted(self):
        self._schema_edit(
            "UPDATE sqlite_master SET sql = replace(sql, 'state TEXT NOT NULL',"
            " 'state TEXT NOT NULL CHECK (state != ''closed'')') WHERE name = 'parties'",
            "UPDATE sqlite_master SET sql = sql || ' WHERE kind != ''x''' WHERE name = 'idx_events_kind_project'",
        )
        self._schema_edit("REINDEX")

        self.imported()

        self.assertEqual(self._master(paths.db_path()), self._master(self.root / "clean" / "guild.db"))

    def test_a_generated_column_is_refused(self):
        self.change_database("ALTER TABLE parties ADD COLUMN later TEXT GENERATED ALWAYS AS (name) VIRTUAL")

        self._assert_refused("generated")

    def test_another_page_size_restores_and_the_live_one_stays(self):
        self.settle()
        page_size = self.query("PRAGMA page_size")
        conn = sqlite3.connect(str(self.database()), isolation_level=None)
        conn.execute("PRAGMA journal_mode=DELETE")
        conn.execute("PRAGMA page_size=8192")
        conn.execute("VACUUM")
        conn.close()
        self.seal()

        self.imported()

        self.assertEqual(self.query("PRAGMA page_size"), page_size)
        self.assertEqual(self.query("PRAGMA journal_mode"), [{"journal_mode": "wal"}])

    def test_unknown_things_without_data_and_retired_ones_are_ignored(self):
        self.change_database(
            "ALTER TABLE prs ADD COLUMN pr_type TEXT",
            "CREATE TABLE later (x)",
            "CREATE TABLE dispatch_pause (x)",
            "INSERT INTO dispatch_pause VALUES (1)",
            "ALTER TABLE parties ADD COLUMN keeper TEXT",
            "UPDATE parties SET keeper = 'old'",
        )

        self.imported()

        columns = {row["name"] for row in self.query("PRAGMA table_info(prs)")}
        self.assertNotIn("pr_type", columns)
        self.assertEqual(self.query("SELECT name FROM sqlite_master WHERE name IN ('later', 'dispatch_pause')"), [])

    def test_an_unknown_column_with_data_means_a_newer_guild(self):
        self.change_database("ALTER TABLE parties ADD COLUMN later TEXT", "UPDATE parties SET later = 'x'")

        self._assert_refused("update guild here first", "parties.later")

    def test_an_unknown_table_with_data_means_a_newer_guild(self):
        self.change_database("CREATE TABLE later (x)", "INSERT INTO later VALUES (1)")

        self._assert_refused("update guild here first", "table later")

    def test_an_older_schema_restores(self):
        self.change_database("ALTER TABLE parties DROP COLUMN goal", "DROP TABLE findings")

        self.imported()

        self.assertEqual(self.query("SELECT DISTINCT goal FROM parties"), [{"goal": None}])
        self.assertEqual(self.query("SELECT * FROM findings"), [])

    def test_control_characters_never_reach_the_live_database(self):
        conn = sqlite3.connect(str(self.database()))
        with conn:
            conn.execute("UPDATE parties SET goal = ?", (_ESCAPE,))
            conn.execute("UPDATE asks SET options = ?", (json.dumps([_ESCAPE]),))
            for seq, payload in conn.execute("SELECT seq, payload FROM events WHERE kind = 'party.started'").fetchall():
                changed = json.dumps({**json.loads(payload), "goal": _ESCAPE})
                conn.execute("UPDATE events SET payload = ? WHERE seq = ?", (changed, seq))
        conn.close()
        self.seal()

        self.imported()

        self.assertEqual(self.query("SELECT DISTINCT goal FROM parties"), [{"goal": "abc"}])
        self.assertEqual(json.loads(self.query("SELECT options FROM asks WHERE id = 1")[0]["options"]), ["abc"])
        payloads = self.query("SELECT payload FROM events WHERE kind = 'party.started'")
        self.assertEqual({json.loads(row["payload"])["goal"] for row in payloads}, {"abc"})
        before_rebuild = self.projections()
        self.cli("rebuild")
        self.assertEqual(self.projections()["parties"], before_rebuild["parties"])

    def test_an_escaped_handoff_path_key_is_rewritten_too(self):
        self.change_database(
            "UPDATE events SET payload = replace(payload, 'handoff_path', 'handoff\\u005fpath')"
            " WHERE kind = 'party.handed_off'"
        )

        self.imported()

        payloads = self.query("SELECT payload FROM events WHERE kind = 'party.handed_off'")
        for row in payloads:
            self.assertTrue(json.loads(row["payload"])["handoff_path"].startswith(str(paths.handoffs_dir())))

    def test_two_parties_with_one_handoff_file_name_are_a_problem(self):
        self.change_database("UPDATE leaders SET handoff_path = '/x/alpha-g1.md' WHERE party = 'beta'")

        self._assert_refused("alpha-g1.md")
