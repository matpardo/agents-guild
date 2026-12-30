import json

from guild import db, events, migrate_state, paths, timeutil
from guild.commands import memory as memory_commands
from guild.errors import GuildError
from tests.testutil import GuildTestCase


def memory_of(party):
    return list(reversed(memory_commands.list_items(party)))


class MigrateStateTests(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.repo_dir = self.register_project("acme", ["acme/app"])
        self.workdir = self.root / "work dir"
        self.workdir.mkdir()

    def _run(self, *argv, session_id):
        code, out, err = self.run_cli(list(argv), session_id, self.repo_dir)
        self.assertEqual(code, 0, out + err)
        return out

    def _seed(self, data):
        path = self.root / "seed.json"
        path.write_text(json.dumps(data))
        self._run("seed", str(path), session_id=None)

    def _read(self):
        conn = db.connect(paths.db_path())
        self.addCleanup(conn.close)
        return migrate_state.read(conn, [], memory_of)

    def _creation_ids(self, kind):
        conn = db.connect(paths.db_path())
        self.addCleanup(conn.close)
        return [row["id"] for row in conn.execute("SELECT id FROM events WHERE kind = ? ORDER BY seq", (kind,))]

    def _build(self):
        self._seed(
            {
                "parties": [
                    {
                        "name": "alpha",
                        "project": "acme",
                        "goal": "ship it",
                        "done_when": "merged",
                        "reason": "test",
                        "cwd": str(self.workdir),
                        "permission_mode": "acceptEdits",
                        "next": "start T02",
                        "memory": ["first", "second"],
                    },
                    {"name": "beta", "project": "acme"},
                    {"name": "gone", "project": "acme"},
                ],
                "quests": [
                    {
                        "slug": "wave",
                        "project": "acme",
                        "party": "alpha",
                        "title": "Wave",
                        "tasks": [
                            {"tid": "T01", "state": "done", "summary": "ok"},
                            {"tid": "T02", "state": "blocked", "reason": "waits legal"},
                        ],
                    },
                    {
                        "slug": "loose",
                        "project": "acme",
                        "party": None,
                        "title": "Open work",
                        "tasks": [{"tid": "T01"}],
                    },
                    {"slug": "spare", "project": "acme", "party": None, "title": "Spare", "tasks": [{"tid": "T01"}]},
                    {"slug": "old", "project": "acme", "party": "gone", "title": "Old", "tasks": [{"tid": "T01"}]},
                ],
                "prs": [
                    {"repo": "acme/app", "number": 1, "party": "alpha", "what": "open one", "fixes_main": True},
                    {"repo": "acme/app", "number": 2, "party": "alpha", "what": "merged", "lifecycle": "merged"},
                ],
                "asks": [{"party": "beta", "project": "acme", "question": "ship?", "options": ["yes", "no"]}],
            }
        )
        self._run("party", "close", "gone", "--pending", "none", "--force", session_id=None)
        self._run("idea", "add", "later", "--description", "some idea", "--project", "acme", session_id=None)
        self._run("idea", "link", "1", "--party", "alpha", session_id=None)
        self._run("adventurer", "start", "fix a bug", "--task", "loose/T01", "--reason", "one job", session_id="adv-1")
        self._run("adventurer", "done", "--pending", "merge the PR", session_id="adv-1")
        self._run(
            "dungeon",
            "add",
            "big",
            "--project",
            "acme",
            "--title",
            "Big",
            "--goal",
            "g",
            "--done-when",
            "d",
            session_id=None,
        )
        self._run("dungeon", "link", "big", "quest:wave", session_id=None)
        self._run("loot", "add", "quest:wave", "--kind", "delivers", "a thing", session_id=None)

    def test_state_holds_the_active_work(self):
        self._build()

        state = self._read()

        alpha, beta = state["parties"]
        self.assertEqual((alpha["name"], beta["name"]), ("alpha", "beta"))
        self.assertEqual((alpha["goal"], alpha["done_when"], alpha["reason"]), ("ship it", "merged", "test"))
        self.assertEqual((alpha["cwd"], alpha["permission_mode"]), (str(self.workdir), "acceptEdits"))
        self.assertEqual((alpha["next"], alpha["handoff"]), ("start T02", "alpha-g1.md"))
        self.assertEqual([item["text"] for item in alpha["memory"]], ["first", "second"])
        self.assertEqual([quest["slug"] for quest in state["quests"]], ["spare", "wave"])
        self.assertIsNone(state["quests"][0]["party"])
        self.assertEqual(state["quests"][1]["tasks"][1]["blocked_reason"], "waits legal")
        self.assertEqual([(pr["number"], pr["fixes_main"]) for pr in state["prs"]], [(1, 1)])
        self.assertEqual(state["asks"][0]["options"], ["yes", "no"])
        self.assertEqual(state["ideas"][0]["parties"], ["alpha"])
        self.assertEqual(state["adventurers"][0]["pending"], "merge the PR")
        self.assertEqual(state["dungeons"][0]["items"][0]["ref"], "wave")
        self.assertEqual(state["loot"][0]["text"], "a thing")
        self.assertIn({"kind": "task", "ref": "old/T01", "reason": "its quest is closed"}, state["left_out"])

    def test_uids_are_the_creation_event_ids(self):
        self._build()

        state = self._read()

        self.assertIn(state["parties"][0]["uid"], self._creation_ids("party.started"))
        self.assertIn(state["quests"][0]["uid"], self._creation_ids("quest.added"))
        self.assertEqual([state["prs"][0]["uid"]], self._creation_ids("pr.tracked")[:1])
        self.assertEqual([state["asks"][0]["uid"]], self._creation_ids("ask.created"))
        self.assertEqual([state["ideas"][0]["uid"]], self._creation_ids("idea.created"))
        self.assertEqual([state["adventurers"][0]["uid"]], self._creation_ids("adventurer.started"))
        self.assertEqual([state["dungeons"][0]["uid"]], self._creation_ids("dungeon.added"))
        self.assertEqual([state["loot"][0]["uid"]], self._creation_ids("loot.added"))

    def test_item_without_a_creation_event_fails(self):
        conn = db.connect(paths.db_path())
        self.addCleanup(conn.close)
        with db.writing(conn):
            events.record(
                conn,
                timeutil.utcnow(),
                "test@host",
                "alpha",
                None,
                "acme",
                "party.started",
                "local",
                {"party": "alpha", "session_name": None},
            )
            conn.execute("DELETE FROM events")

        with self.assertRaisesRegex(GuildError, "no creation event for party alpha"):
            migrate_state.read(conn, [], memory_of)
