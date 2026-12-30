import hashlib
import json
import sqlite3

from guild import db, events, paths, timeutil
from tests.migrate_case import TwoHomesCase

PLAYER = {"repo": "acme/app", "job": "red-main"}


class RestoreCase(TwoHomesCase):
    def setUp(self):
        super().setUp()
        self.make_source()
        self.add_machine_state()
        self.export()
        db.connect(self.root / "clean" / "guild.db").close()
        self.make_new_computer()

    def register(self):
        projects = self.home / ".config" / "guild" / "projects"
        projects.mkdir(parents=True, exist_ok=True)
        data = {"name": "acme", "paths": ["~/work/*"], "github": {"repos": ["acme/app"]}, "solo_players": [PLAYER]}
        (projects / "acme.json").write_text(json.dumps(data))

    def make_new_computer(self):
        self.use(self.new)
        self.make_repo()

    def record(self, party, session_id, kind, payload):
        conn = db.connect(paths.db_path())
        try:
            with db.writing(conn):
                events.record(conn, timeutil.utcnow(), "test@host", party, session_id, "acme", kind, "local", payload)
        finally:
            conn.close()

    def add_machine_state(self):
        self.record("alpha", None, "leader.window_recorded", {"party": "alpha", "generation": 1, "window_id": "@3"})
        self.record("alpha", "old-session", "session.working", {})
        claim = {"project": "acme", "area": "ci", "party": "alpha", "expires_at": "2099-01-01T00:00:00+00:00"}
        self.record("alpha", None, "claim.created", claim)
        self.record(None, "adventurer-session", "adventurer.started", {"id": 1, "job": "one job", "task": None})
        snapshot = {"handoff_path": str(paths.handoffs_dir() / "alpha-g1.md")}
        ask = {"id": 2, "party": "alpha", "question": "old?", "context": "", "refs": ["card:A-1"], "options": []}
        self.record("alpha", None, "ask.created", {**ask, "snapshot": snapshot})

    def database(self):
        return self.package / "guild.db"

    def change_database(self, *statements):
        conn = sqlite3.connect(str(self.database()))
        try:
            with conn:
                for statement in statements:
                    conn.execute(statement)
        finally:
            conn.close()
        self.seal()

    def files(self):
        folders = (self.home / ".local" / "share", self.home / ".config", self.repo)
        return {
            str(path.relative_to(self.home)): hashlib.sha256(path.read_bytes()).hexdigest()
            for folder in folders
            for path in folder.rglob("*")
            if path.is_file() and not path.name.endswith(("-wal", "-shm", ".lock"))
        }

    def guild_state(self):
        found = {
            name: digest for name, digest in self.files().items() if ".pre-import-" not in name and "/.git/" not in name
        }
        found.pop(".local/share/guild/guild.db", None)
        rows = self.query("SELECT * FROM events ORDER BY seq") if paths.db_path().exists() else []
        return found, rows

    def settle(self):
        self.cli("whoami")
