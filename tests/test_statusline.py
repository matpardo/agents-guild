import json

from guild import paths, statusline_state
from tests.testutil import GuildTestCase


class RecordAndReadCtxTests(GuildTestCase):
    def test_read_ctx_returns_none_when_never_recorded(self):
        self.assertIsNone(statusline_state.read_ctx(paths.state_dir(), "sess-1"))

    def test_read_ctx_returns_recorded_value(self):
        statusline_state.record_ctx(paths.state_dir(), "sess-1", 42)
        self.assertEqual(statusline_state.read_ctx(paths.state_dir(), "sess-1"), 42)


class StatuslineTests(GuildTestCase):
    def test_ctx_flag_persists_pct_and_leaves_render_unchanged(self):
        code, out, err = self.run_cli(["statusline", "--session", "sess-1", "--ctx", "81"], None, None)
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        ctx_file = paths.state_dir() / "ctx" / "sess-1"
        self.assertEqual(ctx_file.read_text(), "81")

    def test_ctx_flag_keeps_the_first_nonzero_pct_as_baseline(self):
        for pct in ("0", "12", "30"):
            self.run_cli(["statusline", "--session", "sess-1", "--ctx", pct], None, None)
        self.assertEqual((paths.state_dir() / "ctx-baseline" / "sess-1").read_text(), "12")

    def test_empty_when_nothing_pending(self):
        code, out, err = self.run_cli(["statusline", "--session", "sess-1"], None, None)
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_unbound_session_shows_project_of_its_folder(self):
        repo_dir = self.register_project("acme", ["acme/app"])
        code, out, err = self.run_cli(["statusline", "--session", "sess-9"], None, repo_dir)
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "acme")

    def test_shows_open_asks_and_notices(self):
        repo_dir = self.register_project("acme", ["acme/app"])
        self.run_cli(
            ["party", "start", "alpha", "--reason", "test reason", "--goal", "test goal", "--done-when", "test done"],
            "sess-1",
            repo_dir,
        )
        self.run_cli(["quest", "add", "demo", "--title", "Demo", "--no-epic"], "sess-1", repo_dir)
        self.run_cli(["task", "add", "demo/T01", "--title", "First", "--reason", "serves the goal"], "sess-1", repo_dir)
        self.run_cli(["ask", "ready?", "--context", "x", "--ref", "task:demo/T01"], "sess-1", repo_dir)
        self.run_cli(["notice", "create", "pipeline down", "--to", "guild", "--ttl", "2h"], None, None)

        code, out, err = self.run_cli(["statusline", "--session", "sess-1"], None, None)
        self.assertEqual(code, 0)
        self.assertIn("1 asks", out)
        self.assertIn("1 notice", out)


class StatuslineIdentityTests(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.repo_dir = self.register_project("acme", ["acme/app"])
        self.run_cli(
            ["party", "start", "alpha", "--reason", "test reason", "--goal", "test goal", "--done-when", "test done"],
            "sess-1",
            self.repo_dir,
        )

    def _statusline(self, session):
        code, out, err = self.run_cli(["statusline", "--session", session], None, None)
        self.assertEqual(code, 0)
        return out.strip()

    def test_solo_bound_shows_generation_only(self):
        self.assertEqual(self._statusline("sess-1"), "acme/alpha · g1 · ▣ —")

    def test_solo_bound_appends_pending_parts_after_generation(self):
        self.run_cli(["notice", "create", "pipeline down", "--to", "guild", "--ttl", "2h"], None, None)
        self.assertEqual(self._statusline("sess-1"), "acme/alpha · g1 · ▣ — · 1 notice")

    def test_member_shows_raid_name(self):
        self.run_cli(["raid", "join", "infra", "--ttl", "2h"], "sess-1", self.repo_dir)
        self.assertEqual(self._statusline("sess-1"), "acme/alpha · ⚔ infra · g1 · ▣ —")

    def test_paused_raid_shows_pause_marker(self):
        self.run_cli(["raid", "join", "infra", "--ttl", "2h"], "sess-1", self.repo_dir)
        self.run_cli(["raid", "pause", "infra"], "sess-1", self.repo_dir)
        self.assertEqual(self._statusline("sess-1"), "acme/alpha · ⚔ infra ⏸ · g1 · ▣ —")

    def test_multiple_raids_are_sorted_and_comma_joined(self):
        self.run_cli(["raid", "join", "zeta", "--ttl", "2h"], "sess-1", self.repo_dir)
        self.run_cli(["raid", "join", "infra", "--ttl", "2h"], "sess-1", self.repo_dir)
        self.assertEqual(self._statusline("sess-1"), "acme/alpha · ⚔ infra, zeta · g1 · ▣ —")

    def test_unbound_session_is_unchanged(self):
        self.assertEqual(self._statusline("sess-unbound"), "")


class StatuslineBlockedTests(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.repo_dir = self.register_project("acme", ["acme/app"])
        self.run_cli(
            ["party", "start", "alpha", "--reason", "test reason", "--goal", "test goal", "--done-when", "test done"],
            "sess-1",
            self.repo_dir,
        )
        self.run_cli(
            ["party", "start", "beta", "--reason", "test reason", "--goal", "test goal", "--done-when", "test done"],
            "sess-2",
            self.repo_dir,
        )

    def _block(self, session_id):
        self.run_hook(
            "notification",
            {
                "session_id": session_id,
                "cwd": str(self.repo_dir),
                "notification_type": "permission_prompt",
                "message": "x",
            },
        )

    def _statusline(self, session):
        code, out, err = self.run_cli(["statusline", "--session", session], None, None)
        self.assertEqual(code, 0)
        return out.strip()

    def test_omitted_when_nobody_blocked(self):
        self.assertNotIn("blocked", self._statusline("sess-1"))

    def test_counts_blocked_parties(self):
        self._block("sess-2")
        self.assertEqual(self._statusline("sess-1"), "acme/alpha · g1 · ▣ — · ⏸1 blocked")
        self._block("sess-1")
        self.assertEqual(self._statusline("sess-1"), "acme/alpha · g1 · ▣ — · ⏸2 blocked")

    def test_closed_party_not_counted(self):
        self._block("sess-2")
        self.run_cli(["party", "close", "--pending", "none"], "sess-2", self.repo_dir)
        self.assertNotIn("blocked", self._statusline("sess-1"))


class UnsafeSessionIdTests(GuildTestCase):
    def test_traversal_session_id_stays_inside_the_state_dir(self):
        state_dir = paths.state_dir()
        statusline_state.record_ctx(state_dir, "../../escaped", 42)
        statusline_state.record_baseline_once(state_dir, "../../escaped", 42)
        self.assertEqual(statusline_state.read_ctx(state_dir, "../../escaped"), 42)
        self.assertFalse((state_dir.parent / "escaped").exists())
        self.assertFalse((state_dir.parent.parent / "escaped").exists())
        self.assertEqual(len(list((state_dir / "ctx").iterdir())), 1)
        self.assertNotIn("escaped", [path.name for path in (state_dir / "ctx").iterdir()])


_EPIC_MD = """---
epic: e1
type: tasks
title: E1
status: active
updated: 2026-09-28
---

# Tasks

## T01 — First
**Status:** [ ] todo
"""


class StatuslineDungeonTests(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.repo_dir = self.register_project("acme", ["acme/app"])
        self.cli(
            ["party", "start", "alpha", "--reason", "test reason", "--goal", "test goal", "--done-when", "test done"]
        )

    def cli(self, argv, session="sess-1"):
        code, out, err = self.run_cli(argv, session, self.repo_dir)
        self.assertEqual(code, 0, err)
        return out

    def _statusline(self, session="sess-1"):
        return self.cli(["statusline", "--session", session], None).strip()

    def _dungeon(self, slug, *refs):
        self.cli(["dungeon", "add", slug, "--title", "D", "--goal", "g", "--done-when", "w"])
        for ref in refs:
            self.cli(["dungeon", "link", slug, ref])

    def _quest(self, slug, *extra):
        self.cli(["quest", "add", slug, "--title", "Q", "--no-epic", "--tasks", "T01"] + list(extra))

    def test_linked_quest_shows_the_dungeon_after_the_generation(self):
        self._quest("demo")
        self._dungeon("d", "quest:demo")
        self.assertEqual(self._statusline(), "acme/alpha · g1 · ▣ d")

    def test_two_dungeons_show_the_first_and_a_count(self):
        self._quest("demo")
        self._dungeon("a", "quest:demo")
        self._dungeon("b", "quest:demo")
        self.assertEqual(self._statusline(), "acme/alpha · g1 · ▣ a +1")

    def test_cleared_dungeon_shows_a_dash(self):
        self._quest("demo")
        self._dungeon("d", "quest:demo")
        self.cli(["dungeon", "clear", "d", "--force"])
        self.assertEqual(self._statusline(), "acme/alpha · g1 · ▣ —")

    def test_task_link_matches(self):
        self._quest("demo")
        self._dungeon("d", "task:demo/T01")
        self.assertEqual(self._statusline(), "acme/alpha · g1 · ▣ d")

    def test_epic_link_matches(self):
        code, out, err = self.sync_sdd(self.repo_dir, "sess-1", "acme", "e1", _EPIC_MD)
        self.assertEqual(code, 0, err)
        self.cli(["quest", "add", "demo", "--title", "Q", "--epic", "e1", "--tasks", "T01"])
        self._dungeon("d", "epic:e1")
        self.assertEqual(self._statusline(), "acme/alpha · g1 · ▣ d")

    def test_other_project_dungeon_is_not_matched(self):
        self._quest("demo")
        self.register_project("other", ["acme/other"])
        self.cli(["dungeon", "add", "d", "--title", "D", "--goal", "g", "--done-when", "w", "--project", "other"])
        self.cli(["dungeon", "link", "d", "quest:demo"])
        self.assertEqual(self._statusline(), "acme/alpha · g1 · ▣ —")

    def test_party_without_quests_shows_a_dash_and_no_loot(self):
        self.assertEqual(self._statusline(), "acme/alpha · g1 · ▣ —")

    def test_promised_loot_shows_after_the_dungeon(self):
        self._quest("demo", "--loot", "delivers:the new flow")
        self._dungeon("d", "quest:demo")
        self.assertEqual(self._statusline(), "acme/alpha · g1 · ▣ d · ⟶ delivers: the new flow")

    def test_quest_with_an_active_task_wins(self):
        self._quest("aaa", "--loot", "delivers:first")
        self._quest("zzz", "--loot", "unlocks:second")
        self.cli(["task", "start", "zzz/T01"])
        self.assertEqual(self._statusline(), "acme/alpha · g1 · ▣ — · ⟶ unlocks: second")

    def test_long_loot_is_cut_at_forty_characters(self):
        self._quest("demo", "--loot", "delivers:" + "x" * 50)
        self.assertEqual(self._statusline(), "acme/alpha · g1 · ▣ — · ⟶ delivers: " + "x" * 40 + "…")

    def test_discarded_loot_shows_nothing(self):
        self._quest("demo", "--loot", "delivers:gone")
        self.cli(["loot", "discard", "1", "--reason", "gone"])
        self.assertEqual(self._statusline(), "acme/alpha · g1 · ▣ —")

    def test_loot_on_a_done_quest_shows_nothing(self):
        self._quest("demo", "--loot", "delivers:done")
        self.cli(["task", "done", "demo/T01"])
        self.cli(["quest", "done", "demo"])
        self.assertEqual(self._statusline(), "acme/alpha · g1 · ▣ —")


class StatuslineAdventurerTests(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.repo_dir = self.register_project("acme", ["acme/app"])

    def cli(self, argv, session="adv-1"):
        code, out, err = self.run_cli(argv, session, self.repo_dir)
        self.assertEqual(code, 0, err)
        return out

    def _statusline(self):
        return self.cli(["statusline", "--session", "adv-1"], None).strip()

    def _start(self):
        self.cli(
            [
                "quest",
                "add",
                "chore",
                "--open",
                "--no-epic",
                "--title",
                "C",
                "--tasks",
                "T01",
                "--loot",
                "delivers:typo",
            ]
        )
        self.cli(["adventurer", "start", "fix typo", "--task", "chore/T01", "--reason", "test reason"])

    def test_adventurer_with_a_linked_task_shows_dungeon_and_loot(self):
        self._start()
        self.cli(["dungeon", "add", "d", "--title", "D", "--goal", "g", "--done-when", "w"])
        self.cli(["dungeon", "link", "d", "task:chore/T01"])
        self.assertEqual(self._statusline(), "acme · ▣ d · ⟶ delivers: typo")

    def test_adventurer_without_a_dungeon_shows_a_dash(self):
        self._start()
        self.assertEqual(self._statusline(), "acme · ▣ — · ⟶ delivers: typo")

    def test_health_job_adventurer_shows_no_dungeon(self):
        config_path = self.config_home / "guild" / "projects" / "acme.json"
        data = json.loads(config_path.read_text())
        data["health_jobs"] = [{"name": "red-main", "command": "/check-main", "every": "1d"}]
        config_path.write_text(json.dumps(data))
        self.cli(["adventurer", "start", "--job", "red-main", "--reason", "test reason"])
        self.assertNotIn("▣", self._statusline())


if __name__ == "__main__":
    import unittest

    unittest.main()
