import json

from guild import db, paths, schema
from tests.testutil import GuildTestCase


def _dump_projections(conn):
    return {
        table: [dict(row) for row in conn.execute("SELECT * FROM {} ORDER BY rowid".format(table))]
        for table in schema.PROJECTION_TABLES
    }


class SeedPartyTests(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.repo = self.register_project("acme", ["acme/app"])
        self._seed({"parties": [{"name": "alpha", "project": "acme"}]})
        code, _, err = self.run_cli(
            ["quest", "add", "followups", "--open", "--no-epic", "--title", "F", "--tasks", "T01", "--titles", "one"],
            None,
            self.repo,
        )
        self.assertEqual(code, 0, err)

    def _seed(self, data):
        seed_file = self.root / "seed.json"
        seed_file.write_text(json.dumps(data))
        return self.run_cli(["seed", str(seed_file)], None, None)

    def _party(self, name, **keys):
        return {"name": name, "project": "acme", **keys}

    def _full_party(self):
        return self._party(
            "beta",
            goal="ship billing",
            done_when="all merged",
            reason="moved",
            cwd=str(self.repo),
            permission_mode="acceptEdits",
            next="check the open work",
            memory=["older fact", "newer fact"],
            take=["followups"],
        )

    def _query(self, sql):
        conn = db.connect(paths.db_path())
        try:
            return [dict(row) for row in conn.execute(sql)]
        finally:
            conn.close()

    def test_no_sdd_task_without_title_and_blocked_pr_without_lifecycle(self):
        quest = {"slug": "house", "project": "acme", "party": "alpha", "title": "H"}
        pr = {"repo": "acme/app", "number": 1, "party": "alpha", "what": "w", "blocked_external": "legal"}

        code, _, err = self._seed({"quests": [{**quest, "tasks": [{"tid": "T01", "no_sdd": True}]}], "prs": [pr]})

        self.assertEqual(code, 0, err)
        self.assertEqual(
            self._query("SELECT title, no_sdd FROM quest_tasks WHERE quest = 'house'"), [{"title": "T01", "no_sdd": 1}]
        )
        self.assertEqual(self._query("SELECT blocked_external FROM prs"), [{"blocked_external": "legal"}])

    def test_full_party_is_ready_to_revive(self):
        code, _, err = self._seed({"parties": [self._full_party()]})
        self.assertEqual(code, 0, err)

        code, out, err = self.run_cli(["revive", "--list"], None, None)
        self.assertEqual(code, 0, err)
        self.assertIn("1. alpha", out)
        beta = out[out.index("2. beta") :]
        self.assertIn("goal: ship billing", beta)
        self.assertIn("next: check the open work", beta)
        self.assertIn("cwd: {}".format(self.repo), beta)
        self.assertIn("tab: ", beta)
        self.assertIn("--permission-mode acceptEdits", beta)
        self.assertNotIn("live", beta)
        self.assertEqual(self._query("SELECT party FROM quests WHERE slug = 'followups'"), [{"party": "beta"}])
        code, out, err = self.run_cli(["memory", "list", "--party", "beta"], None, None)
        self.assertLess(out.index("newer fact"), out.index("older fact"))

        before = _dump_projections(db.connect(paths.db_path()))
        code, _, err = self.run_cli(["rebuild"], None, None)
        self.assertEqual(code, 0, err)
        self.assertEqual(before, _dump_projections(db.connect(paths.db_path())))

        code, out, err = self.run_cli(["party", "resume", "beta"], "session-1", self.repo)
        self.assertEqual(code, 0, err)
        self.assertIn("generation 2", out)
        self.assertIn("# Handoff: beta (generation 1)", out)
        self.assertIn("check the open work", out)

    def test_party_without_next_starts_fresh(self):
        code, _, err = self._seed({"parties": [self._party("beta", cwd=str(self.repo))]})
        self.assertEqual(code, 0, err)

        self.assertEqual(self._query("SELECT state FROM parties WHERE name = 'beta'"), [{"state": "active"}])
        code, out, err = self.run_cli(["revive", "--list"], None, None)
        beta = out[out.index("2. beta") :]
        self.assertIn("[fresh]", beta)
        self.assertIn("GUILD_RESUME=beta", beta)

    def _assert_refused(self, parties, message):
        code, _, err = self._seed({"parties": parties})
        self.assertEqual(code, 1, message)
        self.assertIn(message, err)
        self.assertEqual(self._query("SELECT name FROM parties"), [{"name": "alpha"}])
        self.assertEqual(self._query("SELECT party FROM quests WHERE slug = 'followups'"), [{"party": None}])
        self.assertEqual(list(paths.memory_dir().rglob("*.md")), [])
        self.assertEqual(list(paths.handoffs_dir().glob("*.md")), [])

    def test_refusals_leave_nothing(self):
        refused = [
            ({"donewhen": "x"}, "seed party 'beta': unknown key 'donewhen'"),
            ({"goal": " "}, "seed party 'beta': goal must not be empty"),
            ({"done_when": 3}, "seed party 'beta': done_when must be a string"),
            ({"reason": "a@b.co"}, "seed party 'beta': reason must not contain an email"),
            ({"next": "one\ntwo"}, "seed party 'beta': --next must be one line"),
            ({"next": "x" * 301}, "seed party 'beta': next exceeds"),
            ({"memory": "fact"}, "seed party 'beta': memory must be a list"),
            ({"memory": ["x" * 501]}, "seed party 'beta': memory exceeds"),
            ({"take": [1]}, "seed party 'beta': take must be a list"),
            ({"cwd": "relative"}, "seed party 'beta': cwd must be"),
            ({"cwd": None, "permission_mode": "plan"}, "seed party 'beta': permission_mode needs cwd"),
            ({"cwd": str(self.repo), "permission_mode": "bypassPermissions"}, "permission_mode must be one of"),
            ({"project": "nope", "goal": "g"}, "seed party 'beta': unknown project"),
            ({"project": 3}, "seed party 'beta': project must be a string"),
        ]
        for keys, message in refused:
            with self.subTest(message=message):
                self._assert_refused([{**self._full_party(), "take": [], **keys}], message)

    def test_bad_later_party_leaves_nothing(self):
        for later, message in (
            (self._party("gamma", take=["missing"]), "seed party 'gamma': unknown quest 'missing'"),
            (self._party("alpha"), "seed party 'alpha': party 'alpha' already exists"),
            (self._party("beta"), "seed party 'beta': name is repeated"),
            ("gamma", "every seed party must be an object"),
        ):
            with self.subTest(message=message):
                self._assert_refused([self._full_party(), later], message)

    def test_leftover_memory_is_refused(self):
        leftover = paths.memory_dir() / "beta" / "1.md"
        leftover.parent.mkdir(parents=True)
        leftover.write_text("old")

        code, _, err = self._seed({"parties": [self._party("beta", memory=["new"])]})

        self.assertEqual(code, 1)
        self.assertIn("memory files already exist", err)
        self.assertEqual(list(paths.memory_dir().rglob("*.md")), [leftover])

    def test_unregistered_project_still_seeds(self):
        code, _, err = self._seed({"parties": [{"name": "beta", "project": "nope"}]})
        self.assertEqual(code, 0, err)

    def test_party_without_project_can_hand_off(self):
        code, _, err = self._seed({"parties": [{"name": "beta", "cwd": str(self.repo), "next": "go on"}]})
        self.assertEqual(code, 0, err)

        code, out, err = self.run_cli(["revive", "--list"], None, None)
        self.assertEqual(code, 0, err)
        self.assertIn("next: go on", out)
