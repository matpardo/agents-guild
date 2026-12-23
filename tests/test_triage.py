from datetime import datetime, timedelta, timezone

from guild import triage
from guild.cli import _build_context
from guild.commands import triage as triage_commands
from guild.errors import GuildError
from tests.mq_fixtures import MergeQueueTestCase

NOW = datetime(2026, 3, 1, tzinfo=timezone.utc)


def _ago(days):
    return (NOW - timedelta(days=days)).isoformat()


class TriageTests(MergeQueueTestCase):
    def setUp(self):
        super().setUp()
        self.start_party("alpha", "sess-1")
        self.ctx = _build_context(None, self.repo_dir)
        self.ctx.now = NOW
        self.addCleanup(self.ctx.conn.close)
        self.sql("DELETE FROM events")

    def sql(self, statement, params=()):
        self.ctx.conn.execute(statement, params)
        self.ctx.conn.commit()

    def stopped_for(self, days, party="alpha"):
        self.sql("UPDATE leaders SET started_at = ? WHERE party = ?", (_ago(days), party))

    def add_idea(self, idea_id, title, days, exported_to=None):
        self.sql(
            "INSERT INTO ideas (id, title, description, created_at, updated_at, exported_to) VALUES (?, ?, '', ?, ?, ?)",
            (idea_id, title, _ago(days), _ago(days), exported_to),
        )

    def add_quest(self, slug, party, updated_at, created_at):
        self.sql(
            "INSERT INTO quests (slug, project, party, title, state, created_at, updated_at)"
            " VALUES (?, 'acme', ?, 'a title', 'active', ?, ?)",
            (slug, party, created_at, updated_at),
        )

    def add_adventurer(self, adventurer_id, state, done_days):
        self.sql(
            "INSERT INTO adventurers (id, session_id, project, job, state, started_at, done_at)"
            " VALUES (?, 's', 'acme', 'docs-sweep', ?, ?, ?)",
            (adventurer_id, state, _ago(60), None if done_days is None else _ago(done_days)),
        )

    def add_ask(self, ask_id, state, days):
        self.sql(
            "INSERT INTO asks (id, party, question, context, refs, options, state, created_at)"
            " VALUES (?, 'alpha', 'pick db', '', '[]', '[]', ?, ?)",
            (ask_id, state, _ago(days)),
        )

    def model(self, days=14):
        return triage_commands.model(self.ctx, days)

    def keys(self, kind, days=14):
        return [row["key"] for row in self.model(days)[kind]]

    def test_stopped_party_idle_long_enough_is_listed(self):
        self.stopped_for(20)
        row = self.model()["parties"][0]
        self.assertEqual(row["key"], "party:alpha")
        self.assertEqual(row["age"], "stopped 20d ago")
        self.assertEqual(row["command"], "guild revive --party alpha")
        self.assertEqual(row["close_command"], 'guild party close alpha --pending "<text>"')

    def test_recent_party_is_not_listed(self):
        self.stopped_for(2)
        self.assertEqual(self.keys("parties"), [])

    def test_party_with_unknown_idle_date_is_not_listed(self):
        self.sql("DELETE FROM leaders")
        self.assertEqual(self.keys("parties"), [])

    def test_closed_party_is_not_listed(self):
        self.stopped_for(20)
        self.sql("UPDATE parties SET state = 'closed'")
        self.assertEqual(self.keys("parties"), [])

    def test_starred_party_is_listed_and_marked(self):
        self.stopped_for(20)
        self.sql("UPDATE parties SET starred = 1")
        self.assertTrue(self.model()["parties"][0]["starred"])

    def test_old_unlinked_idea_is_listed(self):
        self.add_idea(7, "retry flag", 40)
        row = self.model()["ideas"][0]
        self.assertEqual((row["key"], row["label"], row["command"]), ("idea:7", "#7 retry flag", "guild idea delete 7"))

    def test_linked_recent_and_exported_ideas_are_not_listed(self):
        self.add_idea(1, "party linked", 40)
        self.add_idea(2, "adventurer linked", 40)
        self.add_idea(3, "recent", 3)
        self.add_idea(4, "exported", 40, "somewhere")
        self.sql("INSERT INTO idea_links (idea_id, party, linked_at) VALUES (1, 'alpha', ?)", (_ago(1),))
        self.sql("INSERT INTO idea_adventurer_links (idea_id, adventurer, linked_at) VALUES (2, 9, ?)", (_ago(1),))
        self.assertEqual(self.keys("ideas"), [])

    def test_old_open_quest_is_listed_by_created_at_when_never_updated(self):
        self.add_quest("fix-docs", None, None, _ago(30))
        row = self.model()["quests"][0]
        self.assertEqual((row["key"], row["slug"], row["age"]), ("quest:fix-docs", "fix-docs", "untouched 30d"))
        self.assertEqual(row["command"], "guild quest take fix-docs")

    def test_quest_with_no_date_or_an_owner_is_not_listed(self):
        self.add_quest("undated", None, None, None)
        self.add_quest("owned", "alpha", _ago(40), _ago(40))
        self.add_quest("fresh", None, _ago(1), _ago(40))
        self.assertEqual(self.keys("quests"), [])

    def test_old_done_adventurer_is_listed(self):
        self.add_adventurer(3, "done", 18)
        row = self.model()["adventurers"][0]
        self.assertEqual((row["key"], row["label"], row["age"]), ("adventurer:3", "3 docs-sweep", "done 18d ago"))
        self.assertEqual(row["command"], "guild adventurer dismiss 3")

    def test_dismissed_active_and_undated_adventurers_are_not_listed(self):
        self.add_adventurer(1, "dismissed", 30)
        self.add_adventurer(2, "active", None)
        self.add_adventurer(3, "done", None)
        self.add_adventurer(4, "done", 2)
        self.assertEqual(self.keys("adventurers"), [])

    def test_old_open_ask_is_listed(self):
        self.add_ask(12, "open", 16)
        self.add_ask(13, "answered", 40)
        row = self.model()["asks"][0]
        self.assertEqual((row["key"], row["label"], row["age"]), ("ask:12", "#12 pick db", "open 16d"))
        self.assertEqual(row["command"], "guild asks 12")

    def test_days_threshold_is_inclusive(self):
        self.add_idea(1, "edge", 14)
        self.assertEqual(self.keys("ideas", 14), ["idea:1"])
        self.assertEqual(self.keys("ideas", 15), [])

    def test_titles_lose_control_sequences(self):
        self.add_idea(1, "bad\x1b[31m title", 40)
        self.assertEqual(self.model()["ideas"][0]["label"], "#1 bad title")

    def test_build_is_shared_by_the_core_module(self):
        self.assertEqual(triage.build(self.ctx, 14, [])["days"], 14)

    def test_days_below_one_is_rejected(self):
        with self.assertRaises(GuildError):
            triage_commands.run(self.ctx, 0)

    def test_render_empty(self):
        self.assertEqual(triage_commands.run(self.ctx, 14), "triage: nothing idle for 14 days")

    def test_render_populated(self):
        self.stopped_for(21)
        self.add_idea(7, "retry flag", 40)
        self.add_ask(12, "open", 16)
        out = triage_commands.run(self.ctx, 14)
        self.assertIn("triage: idle 14+ days", out)
        self.assertIn("parties (1):", out)
        self.assertIn('guild revive --party alpha | guild party close alpha --pending "<text>"', out)
        self.assertIn("ideas (1):", out)
        self.assertIn("#7 retry flag", out)
        self.assertIn("asks (1):", out)
        self.assertNotIn("quests (", out)

    def test_cli_command(self):
        self.add_idea(7, "retry flag", 400)
        code, out, err = self.run_cli(["triage", "--days", "30"], None, None)
        self.assertEqual(code, 0)
        self.assertIn("guild idea delete 7", out)
        code, out, err = self.run_cli(["triage", "--days", "0"], None, None)
        self.assertEqual(code, 1)
