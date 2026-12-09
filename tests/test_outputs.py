import json
import os
from datetime import timedelta

from guild import config, handoff_prune, outputs, paths
from guild.commands import board as board_commands
from guild.errors import GuildError
from tests.fake_tmux import NoTmux
from tests.test_handoff_prune import PruneFixture


class OutputsFixture(PruneFixture):
    def cli(self, argv, session):
        code, out, err = self.run_cli(argv, session, self.repo_dir)
        self.assertEqual(code, 0, err)
        return out

    def party_dir(self):
        return outputs.base_dir() / "acme" / "alpha"

    def write(self, directory, name, text):
        directory.mkdir(parents=True, exist_ok=True)
        (directory / name).write_text(text)

    def close_party(self):
        self.cli(["party", "close", "--force", "--pending", "none"], "sess-1")

    def start_adventurer(self):
        self.cli(
            ["quest", "add", "loose", "--open", "--no-epic", "--title", "L", "--tasks", "T01", "--titles", "x"], None
        )
        self.cli(["adventurer", "start", "job", "--task", "loose/T01", "--reason", "test reason"], "adv-1")
        return outputs.base_dir() / "acme" / "adventurer-1"

    def outputs_actions(self, days_later):
        _, plan = self._plan(self._ctx().now + timedelta(days=days_later))
        return [(a.verb, a.label, a.reason) for a in plan.actions if a.kind == "outputs"]


class OutputsCoreTests(OutputsFixture):
    def test_files_skip_symlinks_and_list_nested_names(self):
        directory = self.party_dir()
        self.write(directory / "notes", "a.md", "abc")
        self.write(directory, "b.md", "x")
        os.symlink(directory / "b.md", directory / "link.md")
        self.assertEqual(outputs.files(directory), [{"name": "b.md", "size": 1}, {"name": "notes/a.md", "size": 3}])

    def test_owner_dir_refuses_traversal(self):
        with self.assertRaises(GuildError):
            outputs.owner_dir(outputs.base_dir(), "acme", "..")

    def test_adventurer_owner_round_trip(self):
        self.assertEqual(outputs.adventurer_id(outputs.adventurer_owner(7)), 7)
        self.assertIsNone(outputs.adventurer_id("alpha"))
        self.assertIsNone(outputs.adventurer_id("adventurer-x"))

    def test_global_config_dir_is_used_and_validated(self):
        os.environ.pop("GUILD_OUTPUTS_DIR")
        config_file = paths.global_config_path()
        config_file.parent.mkdir(parents=True, exist_ok=True)
        config_file.write_text(json.dumps({"outputs_dir": str(self.root / "mine")}))
        self.assertEqual(outputs.base_dir(), self.root / "mine")
        for bad in ("", "relative/dir", 3):
            config_file.write_text(json.dumps({"outputs_dir": bad}))
            with self.assertRaises(GuildError):
                config.load_global(config_file)


class OutputsCommandTests(OutputsFixture):
    def test_path_creates_the_party_folder(self):
        self.assertEqual(self.cli(["outputs", "path"], "sess-1").strip(), str(self.party_dir()))
        self.assertTrue(self.party_dir().is_dir())

    def test_path_of_an_adventurer(self):
        expected = self.start_adventurer()
        self.assertEqual(self.cli(["outputs", "path"], "adv-1").strip(), str(expected))

    def test_path_refuses_an_unbound_session(self):
        code, _, err = self.run_cli(["outputs", "path"], "stranger", self.repo_dir)
        self.assertNotEqual(code, 0)
        self.assertIn("not bound", err)

    def test_list_shows_folders_and_files(self):
        self.write(self.party_dir(), "brief.md", "x" * 2048)
        out = self.cli(["outputs"], None)
        self.assertIn("acme/alpha · 1 file(s) · {}".format(self.party_dir()), out)
        self.assertIn("  brief.md (2 KB)", out)
        self.assertIn("no output folders", self.cli(["outputs", "--owner", "beta"], None))

    def test_board_model_lists_party_files(self):
        self.write(self.party_dir(), "brief.md", "x")
        ctx = self._ctx()
        party = [p for p in board_commands.board_model(ctx, NoTmux())["parties"] if p["name"] == "alpha"][0]
        ctx.conn.close()
        self.assertEqual(party["outputs"], {"dir": str(self.party_dir()), "files": [{"name": "brief.md", "size": 1}]})

    def test_cli_board_names_party_and_adventurer_folders(self):
        self.write(self.party_dir(), "brief.md", "x")
        adventurer_dir = self.start_adventurer()
        self.write(adventurer_dir, "a.md", "x")
        out = self.cli(["board"], None)
        self.assertIn("outputs: 1 file(s) in {}".format(self.party_dir()), out)
        self.assertIn("outputs: 1 file(s) in {}".format(adventurer_dir), out)


class OutputsPruneTests(OutputsFixture):
    def test_open_party_folder_is_kept(self):
        self.write(self.party_dir(), "a.md", "x")
        self._set_retention(1)
        self.assertEqual(self.outputs_actions(5), [])

    def test_closed_party_without_retention_is_kept(self):
        self.write(self.party_dir(), "a.md", "x")
        self.close_party()
        self.assertEqual(self.outputs_actions(400), [])

    def test_closed_party_past_retention_is_deleted(self):
        self.write(self.party_dir(), "a.md", "x")
        self.close_party()
        self._set_retention(3)
        self.assertEqual(self.outputs_actions(1), [])
        self.assertEqual(self.outputs_actions(4), [("delete", "acme/alpha", "closed party, retention 3d expired")])
        ctx, plan = self._plan(self._ctx().now + timedelta(days=4))
        self.assertIn(", 1 output folders", handoff_prune.report_lines(plan, True)[0])
        handoff_prune.apply(ctx, plan.actions)
        self.assertFalse(self.party_dir().exists())

    def test_dismissed_adventurer_past_retention_is_deleted(self):
        directory = self.start_adventurer()
        self.write(directory, "a.md", "x")
        self._set_retention(2)
        self.cli(["adventurer", "done", "--pending", "none"], "adv-1")
        self.assertEqual(self.outputs_actions(5), [])
        self.cli(["adventurer", "dismiss", "1"], None)
        self.assertEqual(
            self.outputs_actions(5), [("delete", "acme/adventurer-1", "dismissed adventurer, retention 2d expired")]
        )

    def test_symlinked_owner_folder_is_skipped(self):
        target = self.root / "elsewhere"
        target.mkdir()
        self.party_dir().parent.mkdir(parents=True)
        os.symlink(target, self.party_dir())
        self.close_party()
        self._set_retention(1)
        self.assertEqual(self.outputs_actions(5), [("skip", str(self.party_dir()), "symlink")])
