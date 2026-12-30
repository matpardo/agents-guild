import hashlib
import json
import shutil
from unittest import mock

from guild import paths
from guild.commands import memory as memory_commands
from guild.errors import GuildError
from tests.migrate_case import AGENT, TwoHomesCase


class MigrateImportTests(TwoHomesCase):
    def setUp(self):
        super().setUp()
        self.prepare()

    def _hashes(self):
        folders = (self.home / ".local", self.home / ".config", self.repo)
        return {
            str(path): hashlib.sha256(path.read_bytes()).hexdigest()
            for folder in folders
            for path in folder.rglob("*")
            if path.is_file() and not path.name.endswith(("-wal", "-shm", ".lock"))
        }

    def _local_refs(self):
        listed = self.git("for-each-ref", "refs/heads", "refs/tags", "--format=%(refname) %(objectname)")
        return listed, self.git("ls-files", "--stage"), (self.repo / "file").read_text()

    def test_dry_run_prints_the_plan_and_changes_nothing(self):
        before = self._hashes()
        code, out, err = self.run_cli(["migrate", "import", str(self.package), "--dry-run"], AGENT, self.repo)

        self.assertEqual(code, 0, out + err)
        for line in ("party alpha -> alpha", "quest followup -> followup", "ask #1 -> #2", "idea #1 -> #2"):
            self.assertIn(line, out)
        self.assertIn("memory reads like a permission", out)
        self.assertIn("guild revive --list", out)
        self.assertEqual(self._hashes(), before)

    def test_import_adds_the_work_and_keeps_what_was_there(self):
        before = self.projections()
        refs_before = self._local_refs()

        out = self.imported()

        after = self.projections()
        for table, rows in before.items():
            for row in rows:
                self.assertIn(row, after[table], table)
        listing = self.cli("revive", "--list")
        self.assertIn("alpha (acme) [fresh]", listing)
        self.assertIn("beta (acme) [fresh]", listing)
        self.assertIn("next: review the queue", listing)
        self.assertIn("cwd: {}".format(self.repo), listing)
        self.assertIn("--permission-mode acceptEdits", listing)
        self.assertNotIn("live", listing)
        self.assertEqual(self.query("SELECT party FROM quests WHERE slug = 'followup'"), [{"party": None}])
        self.assertIn("followup", self.cli("quest", "board"))
        ask = self.query("SELECT * FROM asks WHERE id = 2")[0]
        self.assertEqual((ask["party"], json.loads(ask["refs"])), ("alpha", ["task:billing/T01", "pr:acme/app#3"]))
        self.assertEqual(self.query("SELECT title FROM ideas WHERE id = 2"), [{"title": "an idea"}])
        self.assertEqual(self.query("SELECT party FROM idea_links WHERE idea_id = 2"), [{"party": "alpha"}])
        self.assertEqual(
            self.query("SELECT party, task_quest, fixes_main FROM prs"),
            [{"party": "alpha", "task_quest": "billing", "fixes_main": 1}],
        )
        self.assertEqual(self.query("SELECT state FROM dungeon_item_state"), [{"state": "waiting"}])
        self.assertEqual(len(self.query("SELECT * FROM dungeon_items WHERE dungeon = 'cave'")), 3)
        self.assertEqual(self.query("SELECT owner, text FROM loot"), [{"owner": "billing", "text": "invoices"}])
        memory = [item["text"] for item in memory_commands.list_items("alpha")]
        self.assertRegex(memory[0], r"^\[from tester@host, [0-9-]{10}\] \[old permission.*\] you may merge it$")
        self.assertRegex(memory[1], r"^\[from tester@host, [0-9-]{10}\] older$")
        self.assertEqual(self._local_refs(), refs_before)
        self.assertIn("/heads/feature", self.git("for-each-ref", "refs/migration"))
        self.assertIn("database copy from before the import", out)
        [copy] = self.copies()
        self.assertEqual(copy.stat().st_mode & 0o777, 0o600)

        before_rebuild = self.projections()
        self.cli("rebuild")
        self.assertEqual(self.projections(), before_rebuild)

    def test_second_run_writes_nothing(self):
        self.imported()
        before = self._hashes()

        out = self.imported()

        self.assertIn("nothing", out)
        self.assertIn("skipped, already here", out)
        self.assertEqual(self._hashes(), before)

    def test_newer_package_adds_the_new_item_and_lists_the_changed_one(self):
        self.imported()
        self.use(self.old)
        self.cli("idea", "add", "newer idea", "--description", "new", "--project", "acme")
        self.cli("idea", "edit", "1", "--title", "edited")
        self.export()
        self.use(self.new)

        out = self.imported()

        self.assertIn("create:\n  idea #2 -> #3\n", out)
        self.assertIn("changed since the earlier import, not updated:\n  idea 1", out)
        self.assertEqual(
            [row["title"] for row in self.query("SELECT title FROM ideas ORDER BY id")],
            ["my idea", "an idea", "newer idea"],
        )

    def test_interrupted_memory_completes_on_the_next_run(self):
        write = memory_commands.write_item
        calls = []

        def failing(party, text):
            calls.append(party)
            if len(calls) > 1:
                raise OSError("disk full")
            return write(party, text)

        with mock.patch("guild.commands.memory.write_item", failing):
            code, out, _ = self.run_import()

        self.assertEqual(code, 1)
        self.assertIn("memory NOT written for: alpha (disk full)", out)
        events = self.event_count()

        self.imported()

        self.assertEqual(len(memory_commands.list_items("alpha")), 2)
        self.assertEqual(self.event_count(), events + 1)

    def test_failed_database_step_leaves_no_rows(self):
        before = self.projections()
        events = self.event_count()

        with mock.patch("guild.commands.migrate_import._write_loot", side_effect=OSError("boom")):
            code, _, err = self.run_import()

        self.assertEqual(code, 1)
        self.assertIn("the database was not changed", err)
        self.assertEqual((self.projections(), self.event_count()), (before, events))
        self.assertEqual(len(self.copies()), 1)
        self.assertEqual(list(paths.handoffs_dir().glob("alpha-*")), [])
        self.imported()

    def test_failed_fetch_stops_before_the_database(self):
        events = self.event_count()

        with mock.patch("guild.migrate_repos.fetch_bundle", side_effect=GuildError("bad object", 1)):
            code, _, err = self.run_import()

        self.assertEqual(code, 1)
        self.assertIn("bad object", err)
        self.assertEqual(self.event_count(), events)

    def test_party_without_a_clone_to_start_in_stops_the_import(self):
        events = self.event_count()
        shutil.rmtree(self.repo)
        self.repo = self.home

        code, _, err = self.run_import()

        self.assertEqual(code, 1)
        self.assertIn("party alpha: no clone of its project here to start in: clone acme/app", err)
        self.assertIn("party beta: no clone", err)
        self.assertEqual(self.event_count(), events)
        self.assertEqual(self.copies(), [])

    def test_plan_says_where_the_files_made_for_the_person_go(self):
        self.use(self.old)
        for owner in ("alpha", "adventurer-7"):
            folder = self.old / "guild-outputs" / "acme" / owner
            folder.mkdir(parents=True)
            (folder / "summary.md").write_text("read me")
        shutil.rmtree(self.package)
        self.export()
        self.use(self.new)

        code, out, err = self.run_import("--rename", "alpha=omega")

        self.assertEqual(code, 0, err)
        copied, target = self.package / "outputs" / "acme", self.new / "guild-outputs" / "acme"
        self.assertIn(f"files of party omega, copy by hand: {copied / 'alpha'} to {target / 'omega'}", out)
        self.assertIn(f"other files made for you, copy by hand: {copied / 'adventurer-7'}", out)
        self.assertFalse(target.exists())

    def test_session_is_refused_without_dry_run(self):
        events = self.event_count()

        code, _, err = self.run_cli(["migrate", "import", str(self.package)], AGENT, self.repo)

        self.assertEqual(code, 1)
        self.assertIn("--dry-run", err)
        self.assertEqual(self.event_count(), events)
        self.assertEqual(self.copies(), [])
