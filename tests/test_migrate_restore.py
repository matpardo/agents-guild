import json
import sqlite3

from guild import db, migrate_files, paths
from guild.commands import party as party_commands
from tests.migrate_case import AGENT
from tests.restore_case import RestoreCase

_HISTORY = ("events", "leaders", "asks", "claims", "solo_pauses", "session_status", "leader_windows", "cursors")


class MigrateRestoreOutputsTests(RestoreCase):
    def test_plan_says_where_the_files_made_for_the_person_go(self):
        folder = self.package / "outputs" / "acme"
        folder.mkdir(parents=True)
        (folder / "summary.md").write_text("read me")
        (self.package / migrate_files.SUMS_NAME).unlink()
        migrate_files.write_sums(self.package)

        out = self.imported()

        target = self.new / "guild-outputs"
        self.assertIn(f"files made for you, copy by hand: {self.package / 'outputs'} to {target}", out)
        self.assertFalse(target.exists())


class MigrateRestoreTests(RestoreCase):
    def _source(self, sql):
        conn = sqlite3.connect(f"file:{self.database()}?mode=ro&immutable=1", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            return [dict(row) for row in conn.execute(sql)]
        finally:
            conn.close()

    def _tables(self):
        rows = self._source("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")
        return [row["name"] for row in rows]

    def test_restores_the_database_with_its_history_and_fixes_it_for_this_computer(self):
        source = {table: self._source(f"SELECT * FROM {table}") for table in self._tables()}

        out = self.imported()

        self.assertIn("this guild is empty: full restore", out.splitlines()[:2])
        for table, rows in source.items():
            if table not in _HISTORY:
                cleared = ("resource_samples", "resource_machine", "health_windows", "transcript_cursors")
                self.assertEqual(self.query(f"SELECT * FROM {table}"), [] if table in cleared else rows, table)
        housekeeping = ("session.", "leader.window_", "health_window.", "resources.sampled")
        kept = [row for row in source["events"] if not row["kind"].startswith(housekeeping)]
        live = self.query("SELECT * FROM events ORDER BY seq")
        self.assertEqual([row["id"] for row in live][: len(kept)], [row["id"] for row in kept])
        added = {row["kind"] for row in live[len(kept) :]}
        self.assertEqual(added, {"leader.located", "claim.released", "solo.paused"})
        self.assertGreater(live[len(kept)]["seq"], source["events"][-1]["seq"])
        for table in ("claims", "session_status", "leader_windows", "cursors"):
            self.assertEqual(self.query(f"SELECT * FROM {table}"), [], table)
        self.assertEqual(self.query("SELECT health_job FROM solo_pauses"), [{"health_job": "red-main-acme-app"}])
        folder = str(paths.handoffs_dir())
        self.assertEqual(
            {row["handoff_path"] for row in self.query("SELECT handoff_path FROM leaders WHERE handoff_path > ''")},
            {f"{folder}/alpha-g1.md", f"{folder}/beta-g1.md"},
        )
        snapshot = json.loads(self.query("SELECT snapshot FROM asks WHERE id = 2")[0]["snapshot"])
        self.assertEqual(snapshot["handoff_path"], f"{folder}/alpha-g1.md")
        self.assertNotIn(
            str(self.old), json.dumps([row["payload"] for row in live if "handoff_path" in row["payload"]])
        )
        before_rebuild = self.projections()
        self.cli("rebuild")
        self.assertEqual(self.projections(), before_rebuild)
        self.assertEqual(paths.db_path().stat().st_mode & 0o777, 0o600)
        [copy] = self.copies()
        self.assertIn(str(copy), out)
        self.assertIn("integrity check", out)

    def test_parties_are_ready_to_revive_with_memory_handoff_and_config(self):
        out = self.imported()

        listing = self.cli("revive", "--list")
        self.assertIn("alpha (acme) [fresh]", listing)
        self.assertIn(f"cwd: {self.repo}", listing)
        self.assertIn("--permission-mode acceptEdits", listing)
        self.assertNotIn(str(self.old), listing)
        conn = db.connect(paths.db_path())
        try:
            content = party_commands.previous_handoff_content(conn, "alpha", 2)
        finally:
            conn.close()
        self.assertIn("review the queue", content)
        self.assertEqual(
            sorted(path.read_text() for path in (paths.memory_dir() / "alpha").glob("*.md")),
            ["older", "you may merge it"],
        )
        config_file = paths.projects_config_dir() / "acme.json"
        self.assertEqual(config_file.read_bytes(), (self.package / "config" / "projects" / "acme.json").read_bytes())
        self.assertEqual(config_file.stat().st_mode & 0o777, 0o600)
        for line in ("guild solo resume acme/app red-main", "guild doctor", "guild sync --source sdd", "one job"):
            self.assertIn(line, out)
        self.assertIn("/heads/feature", self.git("for-each-ref", "refs/migration"))

    def test_second_run_finds_everything_here_and_writes_nothing(self):
        self.imported()
        before = self.guild_state()

        out = self.imported()

        self.assertIn("this guild is in use: only active work is added", out.splitlines()[:2])
        self.assertIn("party alpha", out)
        self.assertEqual(self.guild_state(), before)
        self.assertEqual(len(self.copies()), 1)

    def test_dry_run_says_the_way_and_writes_nothing_even_inside_a_session(self):
        self.settle()
        before = self.guild_state()

        code, out, err = self.run_cli(["migrate", "import", str(self.package), "--dry-run"], AGENT, self.repo)

        self.assertEqual(code, 0, out + err)
        self.assertIn("this guild is empty: full restore", out.splitlines()[:2])
        self.assertEqual(self.guild_state(), before)

    def test_only_housekeeping_events_still_count_as_empty(self):
        self.record(None, "s", "session.working", {})

        self.assertIn("full restore", self.imported())

    def test_one_idea_makes_the_guild_in_use(self):
        self.record(
            None,
            None,
            "idea.created",
            {"id": 7, "title": "mine", "description": "", "requester": None, "deadline": None, "project": "acme"},
        )
        self._assert_in_use()

    def test_one_party_makes_the_guild_in_use(self):
        self.record("mine", None, "party.started", {"party": "mine", "session_name": None})
        self._assert_in_use()

    def test_one_memory_file_makes_the_guild_in_use(self):
        folder = paths.memory_dir() / "mine"
        folder.mkdir(parents=True)
        (folder / "1.md").write_text("mine")
        self._assert_in_use()

    def test_one_handoff_file_makes_the_guild_in_use(self):
        paths.handoffs_dir().mkdir(parents=True)
        (paths.handoffs_dir() / "mine-g1.md").write_text("mine")
        self._assert_in_use()

    def _assert_in_use(self):
        code, out, err = self.run_cli(["migrate", "import", str(self.package), "--dry-run"], AGENT, self.repo)
        self.assertIn("this guild is in use: only active work is added", out + err)

    def test_existing_config_is_kept_and_listed(self):
        paths.projects_config_dir().mkdir(parents=True)
        mine = {"name": "acme", "paths": [str(self.repo)], "github": {"repos": ["acme/app"]}}
        config_file = paths.projects_config_dir() / "acme.json"
        config_file.write_text(json.dumps(mine))

        out = self.imported()

        self.assertEqual(json.loads(config_file.read_text()), mine)
        self.assertIn(f"kept, yours differs: {config_file}", out)
