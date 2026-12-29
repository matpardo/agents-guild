import hashlib
import os
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parent.parent / "check-move.sh"


class CheckMoveScriptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "home"
        self.package = Path(self.tmp.name) / "package"
        self.repo = self.home / "repo"
        for directory in (self.repo, self.package / "bundles", self.package / "patches"):
            directory.mkdir(parents=True)
        self.env = {key: value for key, value in os.environ.items() if not key.startswith(("GIT_", "XDG_"))}
        self.env.update(HOME=str(self.home), GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
        self._git("init", "-q")
        self._git("config", "user.email", "dev@example.com")
        self._git("config", "user.name", "dev")
        (self.repo / "file").write_text("one")
        self._git("add", "file")
        self._git("commit", "-qm", "first")

    def _git(self, *args):
        result = subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, env=self.env, check=True)
        return result.stdout

    def _bundle(self):
        self._git("bundle", "create", "-q", str(self.package / "bundles" / "repo.bundle"), "--branches")

    def _database(self, path, kinds):
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path)
        connection.execute("create table events (seq integer primary key, kind text)")
        connection.executemany("insert into events (kind) values (?)", [(kind,) for kind in kinds])
        connection.commit()
        connection.close()

    def _seal(self):
        files = [path for path in self.package.rglob("*") if path.is_file() and path.name != "SHA256SUMS"]
        lines = [
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(self.package)}\n" for path in files
        ]
        (self.package / "SHA256SUMS").write_text("".join(lines))

    def _run(self):
        return subprocess.run(["bash", str(_SCRIPT), str(self.package)], capture_output=True, text=True, env=self.env)

    def _assert_blocks(self, text):
        result = self._run()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(text, result.stdout)
        self.assertIn("do not wipe", result.stdout)

    def test_complete_package_does_not_block(self):
        self._bundle()
        self._seal()
        result = self._run()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("BLOCK", result.stdout)

    def test_missing_sums_is_a_usage_error(self):
        self.assertEqual(self._run().returncode, 2)

    def test_altered_package_blocks(self):
        self._bundle()
        self._seal()
        (self.package / "bundles" / "repo.bundle").write_text("broken")
        self._assert_blocks("does not match SHA256SUMS")

    def test_commit_outside_the_package_blocks(self):
        self._bundle()
        self._seal()
        self._git("commit", "-qm", "second", "--allow-empty")
        self._assert_blocks("1 commits are neither on a remote nor in the package")

    def test_detached_worktree_commit_blocks(self):
        self._bundle()
        self._seal()
        worktree = self.home / "detached"
        self._git("worktree", "add", "-q", "--detach", str(worktree))
        self._git("-C", str(worktree), "commit", "-qm", "loose", "--allow-empty")
        self._assert_blocks("1 commits are neither on a remote nor in the package")

    def test_untracked_file_blocks(self):
        self._bundle()
        self._seal()
        (self.repo / "new").write_text("x")
        self._assert_blocks("1 uncommitted or untracked files")

    def test_stash_blocks_until_its_patch_is_packaged(self):
        self._bundle()
        (self.repo / "file").write_text("two")
        self._git("stash", "-q")
        self._seal()
        self._assert_blocks("stash@{0} is not in the package")
        patch = self._git("stash", "show", "-p", "--binary", "stash@{0}")
        (self.package / "patches" / "repo-stash-0.patch").write_bytes(patch)
        self._seal()
        self.assertEqual(self._run().returncode, 0)

    def test_untracked_files_inside_a_stash_block(self):
        self._bundle()
        (self.repo / "file").write_text("two")
        (self.repo / "new").write_text("x")
        self._git("stash", "-q", "--include-untracked")
        self._seal()
        self._assert_blocks("stash@{0} also holds untracked files")

    def test_only_events_that_are_not_samples_block(self):
        self._bundle()
        live = self.home / ".local" / "share" / "guild" / "guild.db"
        self._database(self.package / "guild.db", ["quest.added"])
        self._database(live, ["quest.added", "pr.synced", "cost.sampled"])
        self._seal()
        self.assertEqual(self._run().returncode, 0)
        live.unlink()
        self._database(live, ["quest.added", "task.added"])
        self._assert_blocks("1 guild events are newer than the package")

    def test_database_missing_from_the_package_blocks(self):
        self._bundle()
        self._database(self.home / ".local" / "share" / "guild" / "guild.db", ["quest.added"])
        self._seal()
        self._assert_blocks("cannot compare guild.db")

    def test_memory_blocks_until_it_is_packaged(self):
        self._bundle()
        memory = self.home / ".claude" / "projects" / "demo" / "memory"
        memory.mkdir(parents=True)
        (memory / "fact.md").write_text("fact")
        self._seal()
        self._assert_blocks("memory of demo")
        copy = self.package / "claude-memory" / "demo"
        copy.mkdir(parents=True)
        (copy / "fact.md").write_text("fact")
        self._seal()
        self.assertEqual(self._run().returncode, 0)
