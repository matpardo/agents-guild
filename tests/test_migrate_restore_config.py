import json
import os
import shutil
from unittest import mock

from guild import config, paths
from tests.restore_case import RestoreCase

_HOOK = {"on_pr_merged": {"command": ["run-me"], "timeout_minutes": 1}}


class MigrateRestoreConfigTests(RestoreCase):
    def _add(self, relative, data):
        target = self.package / "config" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data))
        self.seal()

    def _project(self, name):
        return {"name": name, "paths": ["~/work/*"], "github": {"repos": []}, "lifecycle": _HOOK}

    def test_outputs_dir_is_not_restored_and_the_plan_says_so(self):
        self._add("guild.json", {"name": "forge", "outputs_dir": "~/work"})

        out = self.imported()

        self.assertEqual(json.loads(paths.global_config_path().read_text()), {"name": "forge"})
        self.assertIn("outputs_dir", out)

    def test_only_the_global_and_named_project_files_are_restored(self):
        odd = ("projects/.json", "projects/.hidden.json", "projects/sub/x.json", "extra.json", "projects/a.txt")
        for relative in odd:
            self._add(relative, self._project("sneaky"))
        self._add("projects/other.json", self._project("other"))

        out = self.imported()

        loaded = sorted(paths.projects_config_dir().glob("*.json"))
        self.assertEqual([path.name for path in loaded], ["acme.json", "other.json"])
        self.assertEqual(len(config.load_all_projects(paths.projects_config_dir())), len(loaded))
        for relative in odd:
            self.assertIn(f"not restored: {relative}", out)
            self.assertFalse((paths.config_dir() / relative).exists(), relative)
        self.assertIn("other.json lifecycle on_pr_merged: run-me", out)
        self.assertIn("other.json paths: ~/work/*", out)

    def test_state_paths_and_commands_of_an_identical_config_are_listed(self):
        self._add("projects/other.json", {**self._project("other"), "state_paths": ["~/queue"]})
        paths.projects_config_dir().mkdir(parents=True)
        shutil.copyfile(self.package / "config" / "projects" / "other.json", paths.projects_config_dir() / "other.json")

        out = self.imported()

        self.assertIn("other.json lifecycle on_pr_merged: run-me", out)
        self.assertIn("other.json state_paths: ~/queue", out)

    def test_files_left_by_a_killed_run_do_not_make_the_guild_in_use(self):
        shutil.copytree(self.package / "memory", paths.memory_dir())
        shutil.copytree(self.package / "handoffs", paths.handoffs_dir())
        shutil.copytree(self.package / "config", paths.config_dir())
        (paths.memory_dir() / "alpha" / ".restore-9.md").write_text("half")

        out = self.imported()

        self.assertIn("full restore", out)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM parties"), [{"n": 2}])

    def test_background_syncs_still_count_as_empty(self):
        self.record(None, None, "main.status_synced", {"repo": "acme/app", "red": 0, "reason": None})
        self.record(None, None, "dependabot.announced", {"repo": "acme/app", "number": 1})

        self.assertIn("full restore", self.imported())

    def test_a_half_written_file_is_never_one_that_guild_reads(self):
        parts = []
        real = os.link

        def link(source, target):
            parts.append(source)
            real(source, target)

        with mock.patch("guild.commands.migrate_restore.os.link", side_effect=link):
            self.imported()

        self.assertEqual({part.suffix for part in parts}, {".part"})
