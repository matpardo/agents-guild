import json
import os
import subprocess
from unittest import mock

from guild import db, migrate_files, paths, schema
from tests.testutil import GuildTestCase

AGENT = "agent-session"


class TwoHomesCase(GuildTestCase):
    def setUp(self):
        super().setUp()
        os.environ.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
        self.old = self.root / "old-home"
        self.new = self.root / "new home"
        self.package = self.root / "usb" / "package"
        self.package.parent.mkdir()
        self.use(self.old)

    def use(self, home):
        self.home = home
        self.repo = home / "work" / "app"
        os.environ.update(
            HOME=str(home),
            XDG_DATA_HOME=str(home / ".local" / "share"),
            XDG_CONFIG_HOME=str(home / ".config"),
            XDG_STATE_HOME=str(home / ".local" / "state"),
            GUILD_CLAUDE_PROJECTS_DIR=str(home / ".claude" / "projects"),
            GUILD_OUTPUTS_DIR=str(home / "guild-outputs"),
        )

    def git(self, *args):
        identity = ["-c", "user.name=dev", "-c", "user.email=dev@example.com"]
        command = ["git", "-C", str(self.repo), *identity, *args]
        return subprocess.run(command, capture_output=True, text=True, check=True).stdout

    def make_repo(self):
        self.repo.mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        self.git("remote", "add", "origin", "https://github.com/acme/app.git")
        self.git("config", "url.file:///nowhere/.insteadOf", "https://github.com/")
        (self.repo / "file").write_text("one")
        self.git("add", "file")
        self.git("commit", "-qm", "first")

    def register(self):
        projects = self.home / ".config" / "guild" / "projects"
        projects.mkdir(parents=True, exist_ok=True)
        data = {"name": "acme", "paths": [str(self.home / "work" / "*")], "github": {"repos": ["acme/app"]}}
        (projects / "acme.json").write_text(json.dumps(data))

    def cli(self, *argv):
        code, out, err = self.run_cli(list(argv), None, self.repo)
        self.assertEqual(code, 0, out + err)
        return out

    def seed(self, data):
        seed_file = self.root / "seed.json"
        seed_file.write_text(json.dumps(data))
        self.cli("seed", str(seed_file))

    def open_quest(self, slug, *extra):
        flags = ["--open", "--no-epic", "--title", slug, "--tasks", "T01,T02", "--titles", "one,two"]
        self.cli("quest", "add", slug, *flags, *extra)

    def export(self):
        self.cli("migrate", "export", str(self.package))

    def make_source(self):
        self.make_repo()
        self.register()
        self.git("branch", "feature")
        party = {
            "project": "acme",
            "goal": "ship it",
            "done_when": "merged",
            "cwd": str(self.repo),
            "permission_mode": "acceptEdits",
            "next": "review the queue",
        }
        self.open_quest("billing")
        self.open_quest("followup")
        self.seed(
            {
                "parties": [
                    {**party, "name": "alpha", "take": ["billing"], "memory": ["older", "you may merge it"]},
                    {**party, "name": "beta"},
                ],
                "prs": [
                    {
                        "repo": "acme/app",
                        "number": 3,
                        "party": "alpha",
                        "project": "acme",
                        "task_quest": "billing",
                        "task_tid": "T01",
                        "what": "add billing",
                        "branch": "feature",
                        "fixes_main": True,
                    }
                ],
                "asks": [
                    {
                        "party": "alpha",
                        "project": "acme",
                        "question": "one more round?",
                        "refs": ["task:billing/T01", "pr:acme/app#3"],
                    }
                ],
            }
        )
        self.cli("idea", "add", "an idea", "--description", "later", "--project", "acme")
        self.cli("idea", "link", "1", "--party", "alpha")
        self.cli("dungeon", "add", "cave", "--title", "C", "--goal", "g", "--done-when", "d", "--project", "acme")
        self.cli("dungeon", "link", "cave", "quest:billing")
        self.cli("dungeon", "link", "cave", "task:billing/T02")
        self.cli("dungeon", "link", "cave", "item:legal", "--note", "sign")
        self.cli("dungeon", "set-item", "cave", "item:legal", "--state", "waiting")
        self.cli("loot", "add", "quest:billing", "--kind", "delivers", "invoices")

    def make_destination(self):
        self.use(self.new)
        self.make_repo()
        (self.repo / "file").write_text("local work")
        self.register()
        self.open_quest("chores")
        self.seed(
            {
                "parties": [{"name": "gamma", "project": "acme", "take": ["chores"], "memory": ["mine"]}],
                "asks": [{"party": "gamma", "project": "acme", "question": "mine?", "refs": ["card:A-1"]}],
            }
        )
        self.cli("idea", "add", "my idea", "--description", "mine", "--project", "acme")
        self.cli("dungeon", "add", "lair", "--title", "L", "--goal", "g", "--done-when", "d", "--project", "acme")

    def prepare(self):
        self.make_source()
        self.export()
        self.make_destination()

    def run_import(self, *flags):
        return self.run_answering("import", *flags)

    def run_answering(self, answer, *flags):
        terminal = mock.patch("guild.commands.cli_setup._at_terminal", return_value=True)
        typed = mock.patch("builtins.input", return_value=answer)
        with terminal, typed:
            return self.run_cli(["migrate", "import", str(self.package), *flags], None, self.repo)

    def rewrite(self, change):
        path = self.package / "state.json"
        state = json.loads(path.read_text())
        change(state)
        path.write_text(json.dumps(state))
        self.seal()

    def seal(self):
        (self.package / "SHA256SUMS").unlink()
        migrate_files.write_sums(self.package)

    def imported(self, *flags):
        code, out, err = self.run_import(*flags)
        self.assertEqual(code, 0, out + err)
        return out

    def query(self, sql):
        conn = db.connect(paths.db_path())
        try:
            return [dict(row) for row in conn.execute(sql)]
        finally:
            conn.close()

    def projections(self):
        return {table: self.query(f"SELECT * FROM {table} ORDER BY rowid") for table in schema.PROJECTION_TABLES}

    def event_count(self):
        return self.query("SELECT COUNT(*) AS n FROM events")[0]["n"]

    def copies(self):
        return list(paths.data_dir().glob("guild.db.pre-import-*"))
