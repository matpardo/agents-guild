import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from guild import migrate_repos, reducers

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

    def _add_remote(self):
        remote = Path(self.tmp.name) / "remote.git"
        self._git("init", "-q", "--bare", str(remote))
        self._git("remote", "add", "origin", str(remote))
        self._git("push", "-q", "origin", "HEAD:refs/heads/main")
        return remote

    def _passes(self):
        result = self._run()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_housekeeping_events_do_not_block_and_the_others_are_named(self):
        self._bundle()
        live = self.home / ".local" / "share" / "guild" / "guild.db"
        self._database(self.package / "guild.db", [])
        housekeeping = ["session.waiting", "session.stopped", "lifecycle.ran", "db.compacted", "notice.seen"]
        self._database(live, housekeeping)
        self._seal()
        self._passes()
        live.unlink()
        self._database(live, [*housekeeping, "task.added", "quest.added", "unknown.synced"])
        self._assert_blocks("3 guild events are newer than the package: task.added 1, quest.added 1, unknown.synced 1")

    def test_housekeeping_kinds_are_known_events(self):
        listed = re.search(r"^housekeeping=\((.*?)\)", _SCRIPT.read_text(), re.MULTILINE | re.DOTALL)
        self.assertIsNotNone(listed)
        self.assertEqual(set(listed.group(1).split()) - set(reducers._REDUCERS), set())

    def test_branch_deleted_on_the_remote_blocks(self):
        remote = self._add_remote()
        self._bundle()
        self._seal()
        self._git("switch", "-qc", "gone")
        self._git("commit", "-qm", "second", "--allow-empty")
        self._git("push", "-q", "origin", "gone")
        self._git("-C", str(remote), "branch", "-qD", "gone")
        self._assert_blocks("1 commits are neither on a remote nor in the package: refs/heads/gone 1")

    def test_commit_only_in_a_stale_remote_ref_blocks_on_every_run(self):
        remote = self._add_remote()
        self._bundle()
        self._seal()
        self._git("config", "fetch.prune", "true")
        first = self._git("branch", "--show-current").decode().strip()
        self._git("switch", "-qc", "gone")
        self._git("commit", "-qm", "second", "--allow-empty")
        self._git("push", "-q", "origin", "gone")
        self._git("switch", "-q", first)
        self._git("branch", "-qD", "gone")
        self._git("-C", str(remote), "branch", "-qD", "gone")
        for _ in range(2):
            self._assert_blocks("1 commits are neither on a remote nor in the package: refs/remotes/origin/gone 1")

    def test_unreachable_remote_is_not_counted_as_safe(self):
        remote = self._add_remote()
        self._git("fetch", "-q", "origin")
        shutil.rmtree(remote)
        (self.package / "START-HERE.md").write_text("notes")
        self._seal()
        self._assert_blocks("commits are neither on a remote nor in the package")
        self.assertIn("could not be refreshed", self._run().stdout)
        self._bundle()
        self._seal()
        self.assertIn("REVIEW origin of", self._passes())

    def test_fetch_never_touches_local_branches(self):
        self._add_remote()
        self._git("config", "remote.origin.fetch", "+refs/heads/*:refs/heads/*")
        self._git("config", "remote.origin.prune", "true")
        self._git("branch", "mine")
        self._bundle()
        self._seal()
        self._passes()
        self.assertIn(b"mine", self._git("branch", "--list", "mine"))

    def test_pending_commits_name_their_refs(self):
        self._bundle()
        self._seal()
        first = self._git("branch", "--show-current").decode().strip()
        for branch in ("a", "b"):
            self._git("switch", "-qc", branch, first)
            self._git("commit", "-qm", branch, "--allow-empty")
        self._assert_blocks("2 commits are neither on a remote nor in the package: refs/heads/a 1, refs/heads/b 1")

    def test_repository_without_commits_does_not_block(self):
        self._bundle()
        self._git("init", "-q", str(self.home / "empty"))
        self._seal()
        self._passes()

    def test_ignored_files_are_listed_for_review_without_caches(self):
        (self.repo / ".gitignore").write_text("secret*\n.env*\nnode_modules/\n*.pyc\ndist/\n")
        self._git("add", ".gitignore")
        self._git("commit", "-qm", "ignore")
        self._bundle()
        self._seal()
        worktree = self.home / "other"
        self._git("worktree", "add", "-q", "--detach", str(worktree))
        for name in ("secret key", "node_modules/x", "src/node_modules/x", "a.pyc", "dist/x", ".env", "app/.env.local"):
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text("x")
        (worktree / ".env").write_text("x")
        output = self._passes()
        self.assertIn(f"REVIEW ignored: {self.repo}/secret key\n", output)
        self.assertIn(f"REVIEW ignored: {self.repo}/dist\n", output)
        self.assertIn(f"REVIEW 3 ignored .env files in {self.repo}: .env, app/.env.local\n", output)
        self.assertNotIn(f"{self.repo}/node_modules", output)
        self.assertNotIn("a.pyc", output)
        self.assertNotIn("src/node_modules", output)

    def test_deep_repository_without_remote_is_found(self):
        self._bundle()
        deep = self.home.joinpath(*"abcdefghij")
        self._git("init", "-q", str(deep))
        self._seal()
        output = self._passes()
        self.assertIn(f"- {deep}\n", output)
        self.assertIn(f"REVIEW {deep} has no remote", output)
        self.assertIn("not searched:", output)

    def test_home_is_listed_by_size_for_review(self):
        self._bundle()
        (self.home / ".ssh").mkdir()
        (self.home / "loose file").write_text("x" * 100_000)
        stubs = Path(self.tmp.name) / "stubs"
        stubs.mkdir()
        (stubs / "lsblk").write_text("#!/bin/sh\nexit 1\n")
        (stubs / "lsblk").chmod(0o755)
        self.env["PATH"] = f"{stubs}:{self.env['PATH']}"
        self._seal()
        output = self._passes()
        by_hand = output[output.index("== By hand") :]
        self.assertLess(by_hand.index(f"{self.home}/loose file"), by_hand.index(f"{self.home}/.ssh"))
        self.assertRegex(by_hand, r"REVIEW \S+\s+~/\.ssh\n")
        self.assertNotIn("~/.gnupg", by_hand)
        self.assertIn("other disks", by_hand)
        self.assertIn("guild solo list", by_hand)

    def _pack(self):
        with mock.patch.dict(os.environ, self.env, clear=True):
            migrate_repos.pack_repo(self.repo, self.package / "bundles" / "repo.bundle")
        self._seal()

    def _dirty_repo_with_stashes(self):
        (self.repo / "file").write_text("two")
        self._git("stash", "-q")
        (self.repo / "file").write_text("three")
        (self.repo / "stashed new").write_text("x")
        self._git("stash", "-q", "--include-untracked")
        (self.repo / "file").write_text("dirty")
        (self.repo / "año\nnuevo").write_text("x")
        worktree = self.home / 'linked "tree"'
        self._git("worktree", "add", "-q", "--detach", str(worktree))
        (worktree / "file").write_text("linked")
        return worktree

    def test_packed_stashes_and_dirty_worktrees_do_not_block(self):
        self._dirty_repo_with_stashes()
        self._pack()
        index = (self.repo / ".git" / "index").read_bytes()
        output = self._passes()
        self.assertNotIn("BLOCK", output)
        self.assertEqual((self.repo / ".git" / "index").read_bytes(), index)

    def test_worktree_changed_after_packing_blocks(self):
        worktree = self._dirty_repo_with_stashes()
        self._pack()
        (worktree / "file").write_text("edited")
        self._assert_blocks(
            f"1 uncommitted or untracked files in {worktree}: changed after the package was made: file\n"
        )

    def test_left_out_credential_is_listed_for_review(self):
        (self.repo / "server.key").write_text("x")
        self._pack()
        self.assertIn(f"REVIEW {self.repo}/server.key is NOT in the package", self._passes())

    def test_embedded_repository_is_checked_on_its_own(self):
        self._git("init", "-q", str(self.repo / "nested"))
        (self.repo / "file").write_text("dirty")
        self._pack()
        self.assertIn(f"- {self.repo}/nested\n", self._passes())

    def test_dirty_submodule_still_blocks(self):
        source = Path(self.tmp.name) / "source"
        self._git("init", "-q", str(source))
        self._git("-C", str(source), "config", "user.email", "dev@example.com")
        self._git("-C", str(source), "config", "user.name", "dev")
        (source / "inner").write_text("x")
        self._git("-C", str(source), "add", "inner")
        self._git("-C", str(source), "commit", "-qm", "inner")
        self._git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(source), "sub")
        self._git("commit", "-qm", "sub")
        (self.repo / "sub" / "inner").write_text("dirty")
        self._pack()
        self._assert_blocks(f"1 uncommitted or untracked files in {self.repo}")

    def _configure(self, state_paths):
        projects = self.home / ".config" / "guild" / "projects"
        projects.mkdir(parents=True, exist_ok=True)
        (projects / "acme.json").write_text(json.dumps({"state_paths": state_paths}))

    def test_package_without_state_json_blocks_each_configured_state_path(self):
        (self.home / "queue").mkdir()
        self._configure(["~/queue", "~/missing"])
        self._bundle()
        self._seal()

        self._assert_blocks(f"{self.home}/queue: the package has no state.json")
        self.assertNotIn(f"{self.home}/missing", self._run().stdout)

    def test_no_configured_state_paths_blocks_nothing(self):
        self._configure([])
        self._bundle()
        self._seal()

        result = self._run()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("== Project state", result.stdout)
