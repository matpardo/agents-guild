import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path
from unittest import mock

from guild import db, migrate_repos, paths
from guild.errors import GuildError
from tests.testutil import GuildTestCase

_SCRIPT = Path(__file__).resolve().parent.parent / "check-move.sh"
_AGENT = "agent-session"
_PLANTED = "ghp_plantedsecretvalue123"


class MigrateExportTests(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.home = self.root / "home"
        self.data_home = self.home / ".local" / "share"
        self.config_home = self.home / ".config"
        self.claude_projects_dir = self.home / ".claude" / "projects"
        os.environ.update(
            HOME=str(self.home),
            XDG_DATA_HOME=str(self.data_home),
            XDG_CONFIG_HOME=str(self.config_home),
            XDG_STATE_HOME=str(self.home / ".local" / "state"),
            GUILD_CLAUDE_PROJECTS_DIR=str(self.claude_projects_dir),
            GIT_CONFIG_GLOBAL="/dev/null",
            GIT_CONFIG_SYSTEM="/dev/null",
        )
        self.package = self.root / "usb drive" / "paquete año"
        self.package.parent.mkdir()
        self.repo = self.home / "work" / "app"
        self._make_repo(self.repo)
        self._register([str(self.home / "work" / "*")])
        self.memory = self.claude_projects_dir / "demo" / "memory"
        self.memory.mkdir(parents=True)
        (self.memory / "fact.md").write_text("a fact\n")

    def _git(self, directory, *args):
        identity = ["-c", "user.name=dev", "-c", "user.email=dev@example.com"]
        subprocess.run(["git", "-C", str(directory), *identity, *args], capture_output=True, check=True)

    def _make_repo(self, repo):
        repo.mkdir(parents=True)
        self._git(repo, "init", "-q", "-b", "main")
        self._git(repo, "remote", "add", "origin", "https://github.com/acme/app.git")
        self._git(repo, "config", "url.file:///nowhere/.insteadOf", "https://github.com/")
        (repo / "file").write_text("one")
        self._git(repo, "add", "file")
        self._git(repo, "commit", "-qm", "first")

    def _configure(self, extra):
        config_file = self.config_home / "guild" / "projects" / "acme.json"
        config_file.write_text(json.dumps({**json.loads(config_file.read_text()), **extra}))

    def _make_state(self):
        folder = self.home / "tool state"
        (folder / "queue").mkdir(parents=True)
        (folder / "queue" / "finding.json").write_text("pending\n")
        (folder / "deploy.env.local").write_text("env-value")
        single = self.home / "single.db"
        single.write_bytes(b"\x00\xff binary")
        link = self.home / "link"
        link.symlink_to(folder / "queue")
        return folder, single, link

    def _register(self, patterns):
        projects = self.config_home / "guild" / "projects"
        projects.mkdir(parents=True, exist_ok=True)
        data = {"name": "acme", "paths": patterns, "github": {"repos": ["acme/app"]}}
        (projects / "acme.json").write_text(json.dumps(data))

    def _export(self, *flags):
        return self.run_cli(["migrate", "export", str(self.package), *flags], _AGENT, self.home)

    def _exported(self, *flags):
        code, out, err = self._export(*flags)
        self.assertEqual(code, 0, out + err)
        return out

    def _state(self):
        return json.loads((self.package / "state.json").read_text())

    def _check_move(self):
        return subprocess.run(["bash", str(_SCRIPT), str(self.package)], capture_output=True, text=True)

    def _package_bytes(self):
        return b"".join(path.read_bytes() for path in self.package.rglob("*") if path.is_file())

    def _seed_party(self):
        path = self.root / "seed.json"
        path.write_text(json.dumps({"parties": [{"name": "alpha", "project": "acme", "next": "go"}]}))
        code, out, err = self.run_cli(["seed", str(path)], None, self.home)
        self.assertEqual(code, 0, out + err)

    def _leftovers(self):
        return [name for name in os.listdir(self.package.parent) if name != self.package.name]

    def _events(self):
        conn = db.connect(paths.db_path())
        try:
            return [tuple(row) for row in conn.execute("SELECT * FROM events ORDER BY seq")]
        finally:
            conn.close()

    def _hashes(self):
        folders = (self.data_home, self.config_home, self.home / ".claude")
        return {
            str(path): hashlib.sha256(path.read_bytes()).hexdigest()
            for folder in folders
            for path in folder.rglob("*")
            if path.is_file() and not path.name.endswith(("-wal", "-shm"))
        }

    def test_check_move_accepts_the_package_and_blocks_when_something_is_missing(self):
        self._seed_party()
        (self.repo / "file").write_text("stashed")
        (self.repo / "extra").write_text("untracked in stash")
        self._git(self.repo, "stash", "push", "-q", "--include-untracked")
        (self.repo / "file").write_text("dirty")
        worktree = self.home / "work" / "tree"
        self._git(self.repo, "worktree", "add", "-q", "--detach", str(worktree))
        (worktree / "new").write_text("in worktree")

        out = self._exported()

        self.assertIn("complete: yes", out)
        self.assertIn("next: run ./check-move.sh", out)
        sums = subprocess.run(["sha256sum", "-c", "--quiet", "SHA256SUMS"], cwd=self.package, capture_output=True)
        self.assertEqual(sums.returncode, 0, sums.stdout)
        checked = self._check_move()
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        state = self._state()
        self.assertEqual(state["bundles"][0]["bundle"], "bundles/acme-app.bundle")
        self.assertTrue((self.package / "handoffs" / "alpha-g1.md").is_file())
        copy = sqlite3.connect(f"file:{self.package / 'guild.db'}?mode=ro&immutable=1", uri=True)
        self.addCleanup(copy.close)
        self.assertEqual(copy.execute("SELECT MAX(seq) FROM events").fetchone()[0], state["last_seq"])

        (self.memory / "fact.md").write_text("changed\n")
        self.assertIn("memory of demo", self._check_move().stdout)
        (self.memory / "fact.md").write_text("a fact\n")
        (self.package / "bundles" / "acme-app.bundle").unlink()
        removed = self._check_move()
        self.assertEqual(removed.returncode, 1)
        self.assertIn("does not match SHA256SUMS", removed.stdout)

    def test_export_reads_and_changes_nothing(self):
        self._seed_party()
        self.run_cli(["board"], None, self.home)
        events = self._events()
        before = self._hashes()

        self._exported()

        self.assertEqual(self._events(), events)
        self.assertEqual(self._hashes(), before)

    def test_repeat_replaces_the_package(self):
        self._exported()
        (self.memory / "fact.md").unlink()

        self._exported()

        self.assertFalse((self.package / "claude-memory" / "demo").exists())
        self.assertEqual(self._leftovers(), [])

    def test_package_with_added_or_edited_files_is_not_replaced(self):
        self._exported()
        added = self.package / "rescued" / "a\nfile"
        added.parent.mkdir()
        added.write_text("keep")
        code, _, err = self._export()
        self.assertEqual(code, 1)
        self.assertIn("rescued", err)
        self.assertEqual(added.read_text(), "keep")
        shutil.rmtree(added.parent)
        (self.package / "START-HERE.md").write_text("my notes")
        code, _, err = self._export()
        self.assertEqual(code, 1)
        self.assertIn("START-HERE.md", err)
        self.assertEqual((self.package / "START-HERE.md").read_text(), "my notes")

    def test_failure_keeps_the_earlier_package(self):
        self._exported()
        earlier = self._package_bytes()

        with mock.patch("guild.compact.copy_database", side_effect=sqlite3.OperationalError("disk I/O error")):
            code, _, err = self._export()

        self.assertEqual(code, 1)
        self.assertIn("nothing was replaced", err)
        self.assertEqual(self._package_bytes(), earlier)
        self.assertEqual(self._leftovers(), [])

    def test_failed_swap_restores_the_earlier_package(self):
        self._exported()
        earlier = self._package_bytes()
        rename = os.rename

        def failing(source, target):
            if ".new-" in str(source):
                raise OSError("swap failed")
            rename(source, target)

        with mock.patch("guild.commands.migrate.os.rename", failing):
            code, _, _ = self._export()

        self.assertEqual(code, 1)
        self.assertEqual(self._package_bytes(), earlier)
        self.assertEqual(self._leftovers(), [])

    def test_foreign_folder_is_refused(self):
        self.package.mkdir()
        (self.package / "mine").write_text("keep")

        code, _, err = self._export()

        self.assertEqual(code, 1)
        self.assertIn("not a migration package", err)
        self.assertEqual(os.listdir(self.package), ["mine"])

    def test_destination_inside_protected_folders_is_refused(self):
        for folder in (self.repo, self.data_home / "guild", self.config_home / "guild", self.home / ".claude"):
            self.package = folder / "package"

            code, _, err = self._export()

            self.assertEqual(code, 1)
            self.assertIn("cannot export to", err)
            self.assertFalse(self.package.exists())

    def test_not_enough_space_is_refused(self):
        usage = shutil.disk_usage(self.root)._replace(free=1)

        with mock.patch("guild.commands.migrate.shutil.disk_usage", return_value=usage):
            code, _, err = self._export()

        self.assertEqual(code, 1)
        self.assertIn("1 are free", err)
        self.assertEqual(os.listdir(self.package.parent), [])

    def test_live_session_is_refused_unless_allowed(self):
        self._seed_party()
        self.write_session(os.getpid(), "other-session", "someone")

        code, _, err = self._export()

        self.assertEqual(code, 1)
        self.assertIn("session someone", err)
        self.assertIn("guild handoff", err)
        self.assertFalse(self.package.exists())
        self._exported("--allow-live")
        self.assertIn("Live sessions during the export", (self.package / "REPORT.md").read_text())

    def test_unpackable_clone_gives_an_incomplete_package(self):
        other = self.home / "work" / "second"
        self._make_repo(other)
        pack = migrate_repos.pack_repo

        def failing(repo, destination):
            if repo == str(other):
                raise GuildError("unreadable file", 1)
            return pack(repo, destination)

        with mock.patch("guild.migrate_repos.pack_repo", failing):
            code, out, _ = self._export()

        self.assertEqual(code, 1)
        self.assertIn("complete: NO, 1 repositories", out)
        state = self._state()
        self.assertFalse(state["complete"])
        self.assertEqual(
            sorted((entry["bundle"] or "", entry["error"] or "") for entry in state["bundles"]),
            [("", "unreadable file"), ("bundles/acme-app.bundle", "")],
        )
        self.assertIn("NOT PACKED", (self.package / "REPORT.md").read_text())

    def test_credentials_are_left_out(self):
        config = self.config_home / "guild"
        (config / "realm.json").write_text('{"token": "realm-token-value"}')
        (config / "realm-hub.json").write_text('{"token": "hub-token-value"}')
        (config / "realm-hub").mkdir()
        (config / "realm-hub" / "server.crt").write_text("pki-value")
        (config / "deploy.env.local").write_text("env-value")
        (self.repo / ".env").write_text("dotenv-value")

        self._exported()

        content = self._package_bytes()
        for value in (b"realm-token-value", b"hub-token-value", b"pki-value", b"env-value", b"dotenv-value"):
            self.assertNotIn(value, content)
        self.assertTrue((self.package / "config" / "projects" / "acme.json").is_file())
        report = (self.package / "REPORT.md").read_text()
        self.assertIn("realm.json", report.replace("\\", ""))

    def test_secret_is_reported_by_file_and_line_without_its_value(self):
        (self.memory / "fact.md").write_text(f"a fact\ntoken {_PLANTED}\n")

        out = self._exported()

        self.assertIn("possible secrets: 1", out)
        report = (self.package / "REPORT.md").read_text()
        self.assertIn("claude-memory/demo/fact.md: line 2", report.replace("\\", ""))
        self.assertNotIn(_PLANTED, report + out)

    def test_symlinks_are_not_followed(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "private").write_text("outside-value")
        (self.memory / "link").symlink_to(outside)
        (self.config_home / "guild" / "file-link").symlink_to(outside / "private")

        out = self._exported()

        self.assertNotIn(b"outside-value", self._package_bytes())
        self.assertIn("warnings:", out)
        self.assertIn("symbolic link", (self.package / "REPORT.md").read_text())

    def test_odd_file_names_pass_the_sums(self):
        (self.memory / "a\\b\nc.md").write_text("odd\n")

        self._exported()

        sums = subprocess.run(["sha256sum", "-c", "--quiet", "SHA256SUMS"], cwd=self.package, capture_output=True)
        self.assertEqual(sums.returncode, 0, sums.stderr)

    def test_state_paths_are_copied_and_reported(self):
        folder, single, link = self._make_state()
        (folder / "queue" / "note").write_text(f"token {_PLANTED}\n")
        secret = self.home / ".netrc"
        secret.write_text("netrc-value")
        missing = self.home / "missing"
        self._configure({"state_paths": ["~/tool state", str(single), "~/link", "~/.netrc", str(missing)]})

        out = self._exported()

        self.assertIn("complete: yes", out)
        self.assertIn("possible secrets: 2", out)
        base = "project-state/acme"
        state = self._state()
        self.assertEqual(
            state["projects"][0]["state_paths"],
            [
                {"path": str(folder), "copy": f"{base}/1/tool state", "exists": True},
                {"path": str(single), "copy": f"{base}/2/single.db", "exists": True},
                {"path": str(folder / "queue"), "copy": f"{base}/3/queue", "exists": True},
                {"path": str(secret), "copy": None, "exists": True},
                {"path": str(missing), "copy": None, "exists": False},
            ],
        )
        self.assertEqual((self.package / base / "1" / "tool state" / "queue" / "finding.json").read_text(), "pending\n")
        self.assertEqual((self.package / base / "2" / "single.db").read_bytes(), single.read_bytes())
        self.assertEqual((self.package / base / "3" / "queue" / "finding.json").read_text(), "pending\n")
        content = self._package_bytes()
        self.assertNotIn(b"env-value", content)
        self.assertNotIn(b"netrc-value", content)
        self.assertIn(str(secret), state["files_left_out"])
        self.assertTrue(any(str(missing) in warning for warning in state["warnings"]))
        report = (self.package / "REPORT.md").read_text().replace("\\", "")
        self.assertIn(f"{base}/2/single.db", report)
        self.assertNotIn("keep state outside guild", report)
        sums = subprocess.run(["sha256sum", "-c", "--quiet", "SHA256SUMS"], cwd=self.package, capture_output=True)
        self.assertEqual(sums.returncode, 0, sums.stdout)

    def _make_outputs(self):
        folder = self.home / "guild-outputs"
        os.environ["GUILD_OUTPUTS_DIR"] = str(folder)
        owner = folder / "acme" / "alpha"
        owner.mkdir(parents=True)
        (owner / "summary año.md").write_text("read me\n")
        (owner / "deploy.env.local").write_text("env-value")
        (owner / "link").symlink_to(self.repo)
        return folder, owner

    def test_files_made_for_the_person_are_copied_and_compared(self):
        folder, owner = self._make_outputs()
        (owner / "notes.md").write_text(f"token {_PLANTED}\n")

        out = self._exported()

        self.assertIn("possible secrets: 1", out)
        copy = self.package / "outputs" / "acme" / "alpha"
        self.assertEqual((copy / "summary año.md").read_text(), "read me\n")
        self.assertEqual(sorted(path.name for path in copy.iterdir()), ["notes.md", "summary año.md"])
        self.assertEqual(self._state()["outputs"], {"path": str(folder), "copy": "outputs", "exists": True})
        self.assertIn("2 files", (self.package / "REPORT.md").read_text().replace("\\", ""))
        checked = self._check_move()
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertIn("deploy.env.local is NOT in the package", checked.stdout)

        (owner / "later.md").write_text("made after the export")
        self._assert_state_blocks("acme/alpha/later.md")

    def test_check_move_finds_the_outputs_folder_of_the_config(self):
        os.environ.pop("GUILD_OUTPUTS_DIR")
        (self.config_home / "guild" / "guild.json").write_text('{"outputs_dir": "~/documents"}')
        (self.home / "documents").mkdir()
        self._exported()

        (self.home / "documents" / "new.md").write_text("x")

        self._assert_state_blocks("documents/new.md")

    def test_missing_outputs_folder_is_fine(self):
        os.environ["GUILD_OUTPUTS_DIR"] = str(self.home / "none")

        self._exported()

        self.assertFalse((self.package / "outputs").exists())
        self.assertEqual(self._check_move().returncode, 0)

    def test_report_asks_about_state_when_none_is_configured(self):
        self._configure({"health_jobs": [{"name": "sweep", "command": "/sweep", "every": "1d"}]})

        self._exported()

        report = (self.package / "REPORT.md").read_text().replace("\\", "")
        self.assertIn("health job sweep every 1d: /sweep", report)
        self.assertIn("keep state outside guild", report)
        self.assertIn("state_paths", report)

    def test_state_path_over_guild_folders_or_destination_is_refused(self):
        guild_link = self.home / "guild-link"
        guild_link.symlink_to(self.data_home / "guild")
        refused = (
            self.data_home / "guild" / "outputs",
            self.config_home / "guild",
            self.data_home,
            self.package / "inside",
            self.package.parent,
            guild_link,
        )
        for path in refused:
            self._configure({"state_paths": [str(path)]})

            code, _, err = self._export()

            self.assertEqual(code, 1, path)
            self.assertIn("state path", err)
            self.assertEqual(os.listdir(self.package.parent), [])

    def test_state_paths_count_in_the_free_space_check(self):
        big = self.home / "big"
        big.write_bytes(b"x" * 1_000_000)
        self._configure({"state_paths": [str(big)]})
        usage = shutil.disk_usage(self.root)._replace(free=500_000)

        with mock.patch("guild.commands.migrate.shutil.disk_usage", return_value=usage):
            code, _, err = self._export()

        self.assertEqual(code, 1)
        self.assertIn("500000 are free", err)

    def test_check_move_compares_project_state(self):
        folder, single, link = self._make_state()
        (folder / "queue" / "alias").symlink_to(single)
        later = self.home / "later"
        self._configure({"state_paths": [str(folder), str(single), "~/link", str(later)]})
        self._exported()

        checked = self._check_move()

        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertIn(f"{folder}/deploy.env.local is NOT in the package: it looks like a credential", checked.stdout)
        self.assertIn(f"{folder}/queue/alias is NOT in the package", checked.stdout)

        finding = folder / "queue" / "finding.json"
        finding.write_text("changed\n")
        self._assert_state_blocks(f"differences between {folder} and the package")
        finding.write_text("pending\n")
        added = folder / "queue" / "added"
        added.write_text("new")
        self._assert_state_blocks("queue/added")
        added.unlink()
        finding.unlink()
        self._assert_state_blocks("queue/finding.json")
        finding.write_text("pending\n")
        single.write_bytes(b"other")
        self._assert_state_blocks(f"differences between {single} and the package")
        single.write_bytes(b"\x00\xff binary")
        later.write_text("made after the export")
        self._assert_state_blocks(f"{later} is not in the package")
        later.unlink()
        shutil.rmtree(self.package / "project-state" / "acme" / "2")
        self._assert_state_blocks(f"{single} is not in the package")

    def test_check_move_blocks_on_a_config_it_cannot_read(self):
        self._exported()
        (self.config_home / "guild" / "projects" / "broken.json").write_text("{")

        self._assert_state_blocks("broken.json")

    def _assert_state_blocks(self, text):
        checked = self._check_move()
        self.assertEqual(checked.returncode, 1, checked.stdout + checked.stderr)
        blocked = [line for line in checked.stdout.splitlines() if "BLOCK" in line]
        self.assertTrue(any(text in line for line in blocked), checked.stdout)
