import json

from guild import migrate_files, pii
from tests.migrate_case import AGENT, TwoHomesCase


class MigrateProblemTests(TwoHomesCase):
    def setUp(self):
        super().setUp()
        self.prepare()

    def _clash(self):
        self.seed({"parties": [{"name": "alpha", "project": "acme"}]})
        self.open_quest("billing")
        self.cli("dungeon", "add", "cave", "--title", "X", "--goal", "g", "--done-when", "d", "--project", "acme")

    def _refused(self, *flags):
        before = (self.projections(), self.event_count())
        refs = self.git("for-each-ref")

        code, _, err = self.run_import(*flags)

        self.assertEqual(code, 1, err)
        self.assertNotIn("Traceback", err)
        self.assertEqual((self.projections(), self.event_count()), before)
        self.assertEqual((self.git("for-each-ref"), self.copies()), (refs, []))
        return err

    def test_every_problem_is_listed_at_once(self):
        self._clash()
        memory = self.home / ".local" / "share" / "guild" / "memory" / "beta"
        memory.mkdir(parents=True)
        (memory / "1.md").write_text("left")
        (self.home / ".config" / "guild" / "projects" / "acme.json").unlink()

        err = self._refused()

        for expected in (
            "party 'alpha' already exists",
            "quest 'billing' already exists",
            "dungeon 'cave' already exists",
            "memory files are left over",
            "project 'acme' is not registered here",
            "guild init-project acme",
        ):
            self.assertIn(expected, err)

    def test_registered_project_without_the_repo(self):
        config = self.home / ".config" / "guild" / "projects" / "acme.json"
        data = json.loads(config.read_text())
        config.write_text(json.dumps({**data, "github": {"repos": ["acme/other"]}}))

        self.assertIn("project 'acme' lacks acme/app", self._refused())

    def test_renames_solve_clashes_and_rewrite_refs(self):
        self._clash()

        self.imported("--rename", "alpha=alpha2", "--rename", "quest:billing=billing2", "--rename", "cave=cave2")

        self.assertEqual(
            self.query("SELECT party, task_quest FROM prs"), [{"party": "alpha2", "task_quest": "billing2"}]
        )
        ask = self.query("SELECT party, refs FROM asks WHERE id = 2")[0]
        self.assertEqual((ask["party"], json.loads(ask["refs"])[0]), ("alpha2", "task:billing2/T01"))
        refs = [row["ref"] for row in self.query("SELECT ref FROM dungeon_items WHERE dungeon = 'cave2' ORDER BY ref")]
        self.assertEqual(refs, ["billing2", "billing2/T02", "legal"])
        self.assertEqual(self.query("SELECT owner FROM loot"), [{"owner": "billing2"}])
        again = self.imported("--rename", "alpha=alpha2")
        self.assertIn("create:\n  nothing", again)

    def test_bad_renames_are_refused(self):
        for flags, message in (
            (("--rename", "nothing=x"), "matches nothing"),
            (("--rename", "alpha=gamma"), "party 'gamma' already exists"),
            (("--rename", "alpha=beta"), "would be created twice"),
            (("--rename", "alpha=../x"), "invalid new name"),
            (("--rename", "alpha"), "invalid --rename"),
        ):
            with self.subTest(flags=flags):
                self.assertIn(message, self._refused(*flags))

    def test_shared_name_needs_a_prefix(self):
        self.rewrite(lambda state: state["dungeons"][0].update(slug="alpha"))

        self.assertIn("is ambiguous", self._refused("--rename", "alpha=omega"))
        self.imported("--rename", "party:alpha=omega")
        self.assertEqual(self.query("SELECT slug FROM dungeons ORDER BY slug")[0], {"slug": "alpha"})

    def test_tampered_extra_and_symlinked_files_are_refused(self):
        state = self.package / "state.json"
        original = state.read_bytes()
        state.write_bytes(original + b" ")
        self.assertIn("do not match SHA256SUMS", self._refused())
        state.write_bytes(original)
        extra = self.package / "extra"
        extra.write_text("x")
        self.assertIn("do not match SHA256SUMS", self._refused())
        extra.unlink()
        extra.symlink_to(state)
        self.assertIn("symbolic link", self._refused())
        extra.unlink()
        (self.package / "REPORT.md").unlink()
        self.assertIn("a listed file is missing", self._refused())

    def test_hostile_state_is_refused(self):
        path = self.package / "state.json"
        original = path.read_text()
        changes = (
            lambda state: state.update(format="guild-migration/9"),
            lambda state: state.update(parties={}),
            lambda state: state["parties"][0].update(name="../escape"),
            lambda state: state["parties"][0].update(handoff="../../state.json"),
            lambda state: state["parties"][0].update(starred="yes"),
            lambda state: state["parties"][0].update(goal="a\x00b"),
            lambda state: state["parties"][0].update(goal="\ud800"),
            lambda state: state["quests"][0].update(slug=5),
            lambda state: state["quests"][0].update(after=state["quests"][0]["slug"]),
            lambda state: state["quests"].append(state["quests"][0]),
            lambda state: state["prs"][0].update(repo="--upload-pack=x/y"),
            lambda state: state["prs"][0].update(branch="--output=x"),
            lambda state: state["prs"][0].update(number=2**70),
            lambda state: state["bundles"][0].update(bundle="bundles/../state.json"),
            lambda state: state["bundles"][0].update(bundle="bundles/none.bundle"),
            lambda state: state["asks"][0].update(refs=["nope"]),
            lambda state: state["ideas"][0].update(deadline="soon"),
            lambda state: state["loot"][0].update(owner="ghost"),
            lambda state: state["dungeons"][0]["items"][0].update(ref="a b"),
            lambda state: state.pop("asks"),
        )
        for number, change in enumerate(changes):
            with self.subTest(number=number):
                path.write_text(original)
                self.rewrite(change)
                self.assertIn("cannot import", self._refused().replace("state.json:", "cannot import"))

    def test_party_folder_outside_the_clone_is_not_used(self):
        outside = self.root / "outside"
        outside.mkdir()

        def change(state):
            state["parties"][0]["cwd_in_repo"]["path"] = "../../../outside"
            state["parties"][1].update(cwd_in_repo=None, cwd=str(outside), permission_mode="bypassPermissions")

        self.rewrite(change)

        out = self.imported()

        self.assertIn("permission mode bypassPermissions is not carried over", out)
        cwds = self.query("SELECT party, cwd, permission_mode FROM leaders WHERE party IN ('alpha', 'beta') ORDER BY 1")
        self.assertEqual(cwds[0]["cwd"], str(self.repo))
        self.assertEqual((cwds[1]["cwd"], cwds[1]["permission_mode"]), (str(self.repo), None))

    def test_tracked_pr_is_skipped_and_secrets_are_listed_for_review(self):
        self.seed({"prs": [{"repo": "acme/app", "number": 3, "party": "gamma", "project": "acme", "what": "mine"}]})
        self.rewrite(lambda state: state["asks"][0].update(context="ghp_abcdefgh123"))

        out = self.imported()

        self.assertIn("PR acme/app#3: already tracked here by gamma", out)
        self.assertIn("asks 1 context must not contain a secret pattern", out)

    def test_marks_and_blocked_pr_are_kept(self):
        def change(state):
            state["parties"][0].update(starred=True, parked="a vendor")
            state["prs"][0].update(blocked_external="legal", needs_human_pr_review=1)

        self.rewrite(change)

        self.imported()

        self.assertEqual(
            self.query("SELECT starred, parked, state FROM parties WHERE name = 'alpha'"),
            [{"starred": 1, "parked": "a vendor", "state": "awaiting-leader"}],
        )
        self.assertEqual(
            self.query("SELECT blocked_external, needs_human_pr_review, fixes_main FROM prs"),
            [{"blocked_external": "legal", "needs_human_pr_review": 1, "fixes_main": 1}],
        )

    def test_order_to_a_missing_quest_is_dropped(self):
        self.rewrite(lambda state: state["quests"][0].update(after="gone"))

        out = self.imported()

        self.assertIn("the order is dropped", out)

    def test_compaction_keeps_the_import_records(self):
        self.imported()
        self.cli("compact")

        self.assertIn("create:\n  nothing", self.imported())


class MigrateWorkTests(TwoHomesCase):
    def test_adventurer_becomes_an_idea_and_task_details_survive(self):
        self.make_source()
        self.open_quest("errand")
        self.cli("quest", "add", "later", "--open", "--no-epic", "--title", "L", "--tasks", "T01", "--titles", "x")
        start = ["adventurer", "start", "tidy up", "--task", "errand/T01", "--reason", "one job"]
        code, out, err = self.run_cli(start, AGENT, self.repo)
        self.assertEqual(code, 0, out + err)
        code, out, err = self.run_cli(["adventurer", "done", "--pending", "half left"], AGENT, self.repo)
        self.assertEqual(code, 0, out + err)
        self.seed(
            {
                "parties": [{"name": "delta", "project": "acme", "take": ["errand"]}],
                "quests": [
                    {
                        "slug": "extra",
                        "project": "acme",
                        "party": "delta",
                        "title": "E",
                        "tasks": [
                            {"tid": "T01", "state": "blocked", "reason": "waiting"},
                            {"tid": "T02", "state": "done", "summary": "ok"},
                        ],
                    }
                ],
            }
        )
        self.export()
        path = self.package / "state.json"
        state = json.loads(path.read_text())
        extra = next(quest for quest in state["quests"] if quest["slug"] == "extra")
        extra["after"] = "later"
        extra["tasks"][0]["no_sdd"] = True
        path.write_text(json.dumps(state))
        (self.package / "SHA256SUMS").unlink()
        migrate_files.write_sums(self.package)
        self.make_destination()

        out = self.imported("--rename", "errand=errand2")

        self.assertIn("adventurer 1 -> idea #", out)
        idea = self.query("SELECT description FROM ideas WHERE title = 'tidy up'")[0]["description"]
        self.assertIn("Pending: half left", idea)
        self.assertIn("Task: errand2/T01", idea)
        tasks = self.query("SELECT state, blocked_reason, summary, no_sdd FROM quest_tasks WHERE quest = 'extra'")
        self.assertEqual(
            [tuple(task.values()) for task in tasks],
            [("blocked", "waiting", None, 1), ("done", None, "ok", 0)],
        )
        self.assertEqual(self.query("SELECT \"after\" FROM quests WHERE slug = 'extra'"), [{"after": "later"}])


class PermissionPatternTests(TwoHomesCase):
    def test_english_and_spanish(self):
        for text in ("you can merge", "allowed to deploy", "puedes mergear", "tiene permiso", "do it without asking"):
            self.assertTrue(pii.looks_permission_like(text), text)
        self.assertFalse(pii.looks_permission_like("the merge queue is empty"))
