import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from guild import migrate_repos
from guild.errors import GuildError

_ODD_NAME = "año nuevo.txt"


class MigrateReposTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "my repo"
        self.output = self.root / "output"
        self.output.mkdir()
        self.bundle = self.output / "repo.bundle"
        environment = {key: value for key, value in os.environ.items() if not key.startswith(("GIT_", "XDG_"))}
        environment.update(HOME=str(self.root), GIT_CONFIG_NOSYSTEM="1")
        patcher = mock.patch.dict(os.environ, environment, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self._git(self.root, "init", "-q", "-b", "main", str(self.repo))

    def _git(self, directory, *args):
        identity = ["-c", "user.name=dev", "-c", "user.email=dev@example.com"]
        command = ["git", "-C", str(directory), *identity, *args]
        return subprocess.run(command, capture_output=True, check=True).stdout.decode()

    def _write(self, directory, name, text):
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def _commit(self, directory, name, text):
        self._write(directory, name, text)
        self._git(directory, "add", "-f", name)
        self._git(directory, "commit", "-qm", name)

    def _restore(self):
        clone = self.root / "restored.git"
        self._git(self.root, "init", "-q", "--bare", str(clone))
        self._git(clone, "fetch", "-q", str(self.bundle), "+refs/*:refs/*")
        return clone

    def _files(self, clone, ref):
        return set(self._git(clone, "ls-tree", "-r", "-z", "--name-only", ref).split("\0")) - {""}

    def _state(self):
        files = {
            str(path.relative_to(self.repo)): path.read_bytes()
            for path in sorted((self.repo / ".git").rglob("*"))
            if path.is_file()
        }
        return (
            files,
            self._git(self.repo, "--no-optional-locks", "status", "--porcelain"),
            self._git(self.repo, "stash", "list"),
        )

    def test_everything_travels_and_the_source_does_not_change(self):
        self._commit(self.repo, "file", "one")
        self._commit(self.repo, "gone", "bye")
        self._git(self.repo, "branch", "other")
        self._git(self.repo, "tag", "-am", "v1", "v1")
        self._git(self.repo, "update-ref", "refs/notes/mine", "HEAD")
        detached = self.root / "detached"
        self._git(self.repo, "worktree", "add", "-q", "--detach", str(detached))
        self._git(detached, "commit", "-qm", "loose", "--allow-empty")
        linked = self.repo / "trees" / "linked"
        self._git(self.repo, "worktree", "add", "-q", "-b", "linked", str(linked))
        self._write(linked, "from linked", "x")
        self._write(self.repo, "file", "stashed")
        self._git(self.repo, "stash", "push", "-q")
        self._write(self.repo, "file", "stashed again")
        self._write(self.repo, "stashed untracked", "u")
        self._git(self.repo, "stash", "push", "-q", "--include-untracked")
        self._write(self.repo, "file", "dirty")
        (self.repo / "gone").unlink()
        self._write(self.repo, "staged", "s")
        self._git(self.repo, "add", "staged")
        self._write(self.repo, _ODD_NAME, "odd")
        self._write(self.repo, "new\nline", "odd")
        before = self._state()

        packed = migrate_repos.pack_repo(self.repo, self.bundle)

        self.assertEqual(self._state(), before)
        self.assertEqual(packed.bundle, self.bundle)
        self.assertEqual(self.bundle.stat().st_mode & 0o777, 0o600)
        self.assertEqual(os.listdir(self.output), ["repo.bundle"])
        self.assertEqual(
            packed.refs,
            [
                "refs/heads/linked",
                "refs/heads/main",
                "refs/heads/other",
                "refs/notes/mine",
                "refs/packed/dirty/0",
                "refs/packed/dirty/2",
                "refs/packed/head/1",
                "refs/packed/stash/0",
                "refs/packed/stash/1",
                "refs/tags/v1",
            ],
        )
        self.assertEqual(packed.warnings, [])
        clone = self._restore()
        self.assertEqual(self._files(clone, "refs/packed/dirty/0"), {"file", "staged", _ODD_NAME, "new\nline"})
        self.assertEqual(self._git(clone, "show", "refs/packed/dirty/0:file"), "dirty")
        self.assertIn("worktree: .\n", self._git(clone, "log", "-1", "--format=%B", "refs/packed/dirty/0"))
        self.assertIn("worktree: trees/linked\n", self._git(clone, "log", "-1", "--format=%B", "refs/packed/dirty/2"))
        self.assertEqual(self._git(clone, "show", "refs/packed/stash/0^3:stashed untracked"), "u")

    def test_ignored_files_and_credentials_stay_out(self):
        self._commit(self.repo, ".gitignore", "ignored\n")
        self._commit(self.repo, "deploy/.env", "tracked")
        self._write(self.repo, ".git/info/exclude", "excluded\n")
        for name in ("ignored", "excluded", ".env", "app/server.key", "id_rsa", "staged.pem", ".env.example", "ok"):
            self._write(self.repo, name, "x")
        self._git(self.repo, "add", "staged.pem")

        packed = migrate_repos.pack_repo(self.repo, self.bundle)

        self.assertEqual(packed.left_out, {".": [".env", "app/server.key", "id_rsa", "staged.pem"]})
        clone = self._restore()
        self.assertEqual(self._files(clone, "refs/packed/dirty/0"), {".gitignore", "deploy/.env", ".env.example", "ok"})
        message = self._git(clone, "log", "-1", "--format=%B", "refs/packed/dirty/0")
        self.assertIn("left-out: app/server.key\n", message)

    def test_stashed_credential_is_warned(self):
        self._commit(self.repo, "file", "one")
        self._write(self.repo, ".env", "x")
        self._git(self.repo, "stash", "push", "-q", "--include-untracked")

        packed = migrate_repos.pack_repo(self.repo, self.bundle)

        self.assertEqual(len(packed.warnings), 1)
        self.assertIn(".env", packed.warnings[0])

    def test_commit_only_in_a_stale_remote_ref_is_packed(self):
        self._commit(self.repo, "file", "one")
        self._git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        self._git(self.repo, "switch", "-qc", "gone")
        self._commit(self.repo, "file", "two")
        self._git(self.repo, "update-ref", "refs/remotes/origin/gone", "HEAD")
        self._git(self.repo, "switch", "-q", "main")
        self._git(self.repo, "branch", "-qD", "gone")

        packed = migrate_repos.pack_repo(self.repo, self.bundle)

        self.assertEqual(packed.refs, ["refs/heads/main", "refs/packed/remotes/origin/gone"])

    def test_empty_repository_has_no_bundle(self):
        packed = migrate_repos.pack_repo(self.repo, self.bundle)

        self.assertIsNone(packed.bundle)
        self.assertEqual(os.listdir(self.output), [])

    def test_untracked_files_travel_from_a_repository_without_commits(self):
        self._write(self.repo, "new", "x")
        self._git(self.root, "init", "-q", str(self.repo / "nested"))

        packed = migrate_repos.pack_repo(self.repo, self.bundle)

        self.assertEqual(self._files(self._restore(), "refs/packed/dirty/0"), {"new"})
        self.assertEqual(packed.warnings, [f"embedded repository is not packed: {self.repo}/nested"])

    def test_conflicted_merge_is_snapshotted(self):
        self._commit(self.repo, "file", "one")
        self._git(self.repo, "switch", "-qc", "side")
        self._commit(self.repo, "file", "side")
        self._git(self.repo, "switch", "-q", "main")
        self._commit(self.repo, "file", "main")
        with self.assertRaises(subprocess.CalledProcessError):
            self._git(self.repo, "merge", "side")
        before = self._state()

        migrate_repos.pack_repo(self.repo, self.bundle)

        self.assertEqual(self._state(), before)
        self.assertIn("<<<<<<<", self._git(self._restore(), "show", "refs/packed/dirty/0:file"))

    def test_lfs_files_travel_with_their_content(self):
        self._commit(self.repo, ".gitattributes", "*.bin filter=lfs\n")
        self._git(self.repo, "config", "filter.lfs.clean", "echo pointer")
        self._write(self.repo, "big.bin", "content")

        packed = migrate_repos.pack_repo(self.repo, self.bundle)

        self.assertEqual(self._git(self._restore(), "show", "refs/packed/dirty/0:big.bin"), "content")
        self.assertEqual(packed.warnings, [])

    def test_missing_worktree_is_warned_and_its_commit_packed(self):
        self._commit(self.repo, "file", "one")
        detached = self.root / "detached"
        self._git(self.repo, "worktree", "add", "-q", "--detach", str(detached))
        self._git(detached, "commit", "-qm", "loose", "--allow-empty")
        detached.rename(self.root / "moved")

        packed = migrate_repos.pack_repo(self.repo, self.bundle)

        self.assertIn("refs/packed/head/1", packed.refs)
        self.assertEqual(len(packed.warnings), 1)
        self.assertIn("missing worktree", packed.warnings[0])

    def test_shallow_clone_is_refused(self):
        self._commit(self.repo, "file", "one")
        self._commit(self.repo, "file", "two")
        shallow = self.root / "shallow"
        self._git(self.root, "clone", "-q", "--depth", "1", f"file://{self.repo}", str(shallow))

        with self.assertRaisesRegex(GuildError, f"{shallow} is a shallow clone"):
            migrate_repos.pack_repo(shallow, self.bundle)

    def test_failing_git_leaves_nothing_behind(self):
        self._commit(self.repo, "file", "one")
        (self.repo / "unreadable").write_text("x")
        (self.repo / "unreadable").chmod(0)

        with self.assertRaisesRegex(GuildError, "git add -A failed"):
            migrate_repos.pack_repo(self.repo, self.bundle)

        self.assertEqual(os.listdir(self.output), [])
