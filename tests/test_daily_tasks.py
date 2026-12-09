from datetime import datetime, timedelta, timezone
from unittest import mock

from guild import timeutil
from guild.commands import board as board_commands
from tests.fake_tmux import NoTmux
from tests.test_quest_board import QuestBoardTestCase

_NOW = datetime(2026, 10, 24, 12, 0, tzinfo=timezone.utc)


def _day(days_ago):
    return (_NOW - timedelta(days=days_ago)).astimezone().date().isoformat()


class DailyTasksTests(QuestBoardTestCase):
    def at(self, days_ago, argv, session_id):
        with mock.patch("guild.timeutil.utcnow", return_value=_NOW - timedelta(days=days_ago)):
            return self.ok(argv, session_id)

    def board(self, argv):
        with mock.patch("guild.timeutil.utcnow", return_value=_NOW):
            return self.ok(["board", *argv], None)

    def add_quest(self, days_ago, slug, session_id):
        self.at(
            days_ago,
            ["quest", "add", slug, "--title", slug, "--no-epic", "--tasks", "T01,T02", "--titles", "one,two"],
            session_id,
        )

    def setUp(self):
        super().setUp()
        self.at(
            20,
            ["party", "start", "alpha", "--reason", "r", "--goal", "test goal", "--done-when", "test done"],
            "sess-1",
        )
        self.add_quest(16, "old", "sess-1")
        self.at(3, ["task", "add", "old/T03", "--title", "three", "--reason", "serves the goal"], "sess-1")
        self.at(3, ["task", "done", "old/T01", "--summary", "s"], "sess-1")
        self.at(0, ["task", "done", "old/T03", "--summary", "s"], "sess-1")

    def party_days(self, name):
        with mock.patch("guild.timeutil.utcnow", return_value=_NOW):
            model = board_commands.board_model(self.ctx(), NoTmux())
        return next(party for party in model["parties"] if party["name"] == name)["daily_tasks"]

    def test_party_model_counts_created_and_done_tasks_per_day_for_fifteen_days(self):
        days = self.party_days("alpha")
        self.assertEqual(len(days), 15)
        self.assertEqual(days[0]["day"], _day(14))
        self.assertEqual(days[-1], {"day": _day(0), "created": 0, "done": 1, "active": True, "existed": True})
        self.assertEqual(days[-4], {"day": _day(3), "created": 1, "done": 1, "active": True, "existed": True})
        self.assertEqual(sum(day["created"] for day in days), 1)
        self.assertEqual(sum(day["done"] for day in days), 2)

    def test_days_without_a_session_event_are_inactive(self):
        days = self.party_days("alpha")
        self.assertEqual([day["day"] for day in days if day["active"]], [_day(3), _day(0)])

    def test_session_that_produced_nothing_shows_zero_not_a_dash(self):
        self.at(1, ["task", "start", "old/T02"], "sess-1")
        out = self.board(["--party", "alpha"])
        created_line = next(line for line in out.splitlines() if line.strip().startswith("created"))
        self.assertEqual(created_line.split()[-2], "0")

    def test_other_party_tasks_stay_out_of_the_party_counts(self):
        self.at(
            10, ["party", "start", "beta", "--reason", "r", "--goal", "test goal", "--done-when", "test done"], "sess-2"
        )
        self.add_quest(1, "fresh", "sess-2")
        self.assertEqual(sum(day["created"] for day in self.party_days("alpha")), 1)
        self.assertEqual(self.party_days("beta")[-2]["created"], 2)

    def test_party_board_prints_the_daily_rows(self):
        out = self.board(["--party", "alpha"])
        self.assertIn("TASKS PER DAY · last 15 days", out)
        self.assertIn("a session idle across midnight also shows -", out)
        created_line = next(line for line in out.splitlines() if line.strip().startswith("created"))
        done_line = next(line for line in out.splitlines() if line.strip().startswith("done "))
        self.assertEqual(created_line.split()[1:], ["-"] * 11 + ["1", "-", "-", "0"])
        self.assertEqual(done_line.split()[1:], ["-"] * 11 + ["1", "-", "-", "1"])

    def test_raid_board_sums_its_member_parties(self):
        self.at(
            10, ["party", "start", "beta", "--reason", "r", "--goal", "test goal", "--done-when", "test done"], "sess-2"
        )
        self.add_quest(3, "fresh", "sess-2")
        self.at(1, ["raid", "join", "ci", "--ttl", "30d"], "sess-1")
        self.at(1, ["raid", "join", "ci", "--ttl", "30d"], "sess-2")
        out = self.board(["--raid", "ci"])
        created_line = next(line for line in out.splitlines() if line.strip().startswith("created"))
        self.assertEqual(created_line.split()[-4], "3")
        self.assertEqual(created_line.split()[-2], "0")
        self.assertEqual(created_line.split()[-5], "-")

    def test_days_before_the_party_started_show_x(self):
        self.at(
            2, ["party", "start", "beta", "--reason", "r", "--goal", "test goal", "--done-when", "test done"], "sess-2"
        )
        self.assertEqual([day["existed"] for day in self.party_days("beta")], [False] * 12 + [True] * 3)
        out = self.board(["--party", "beta"])
        created_line = next(line for line in out.splitlines() if line.strip().startswith("created"))
        self.assertEqual(created_line.split()[1:], ["x"] * 12 + ["0", "-", "-"])
        self.assertIn("x party did not exist yet", out)

    def test_party_without_a_leader_row_never_shows_x(self):
        self.ctx().conn.execute("DELETE FROM leaders WHERE party = ?", ("alpha",))
        self.assertTrue(all(day["existed"] for day in self.party_days("alpha")))

    def test_raid_day_exists_when_any_member_existed(self):
        self.at(
            2, ["party", "start", "beta", "--reason", "r", "--goal", "test goal", "--done-when", "test done"], "sess-2"
        )
        self.at(1, ["raid", "join", "ci", "--ttl", "30d"], "sess-1")
        self.at(1, ["raid", "join", "ci", "--ttl", "30d"], "sess-2")
        created_line = next(
            line for line in self.board(["--raid", "ci"]).splitlines() if line.strip().startswith("created")
        )
        self.assertNotIn("x", created_line.split()[1:])

    def guild_activity(self):
        with mock.patch("guild.timeutil.utcnow", return_value=_NOW):
            return board_commands.board_model(self.ctx(), NoTmux())["guild_activity"]

    def add_partyless_quest(self):
        self.ok(
            ["quest", "add", "loose", "--open", "--no-epic", "--title", "loose", "--tasks", "T01", "--titles", "one"],
            None,
        )
        self.ctx().conn.execute(
            "UPDATE quest_tasks SET state = 'done', updated_at = ? WHERE quest = 'loose'", (timeutil.to_iso(_NOW),)
        )
        self.ctx().conn.commit()

    def test_full_board_prints_guild_rows_and_a_done_row_per_contributor(self):
        out = self.board([])
        self.assertIn("GUILD TASKS PER DAY · last 15 days", out)
        lines = out.splitlines()
        done_line = next(line for line in lines if line.strip().startswith("done "))
        self.assertEqual(done_line.split()[1:], ["-"] * 11 + ["1", "-", "-", "1"])
        by_party = lines.index("  done by party")
        self.assertEqual(lines[by_party + 1].split()[-1], "alpha")
        self.assertEqual(lines[by_party + 1].split()[:-1], ["0"] * 11 + ["1", "0", "0", "1"])

    def test_guild_activity_counts_closed_party_and_partyless_tasks(self):
        self.ctx().conn.execute("UPDATE parties SET state = 'closed' WHERE name = 'alpha'")
        self.add_partyless_quest()
        activity = self.guild_activity()
        self.assertEqual(sum(day["done"] for day in activity["days"]), 3)
        self.assertTrue(all(day["existed"] for day in activity["days"]))
        self.assertEqual([c["name"] for c in activity["contributors"]], ["alpha", "(adventurers)"])

    def test_partyless_tasks_stay_apart_from_a_party_named_adventurers(self):
        self.ctx().conn.execute("UPDATE quests SET party = 'adventurers' WHERE slug = 'old'")
        self.add_partyless_quest()
        activity = self.guild_activity()
        self.assertEqual(
            [(c["name"], sum(c["done"])) for c in activity["contributors"]], [("adventurers", 2), ("(adventurers)", 1)]
        )

    def test_guild_activity_contributors_sorted_by_total_then_name_and_skip_zero(self):
        self.add_partyless_quest()
        self.ctx().conn.execute("UPDATE quest_tasks SET updated_at = '2020-01-01T00:00:00+00:00' WHERE quest = 'loose'")
        self.ctx().conn.commit()
        activity = self.guild_activity()
        self.assertEqual([c["name"] for c in activity["contributors"]], ["alpha"])
        self.assertEqual(sum(activity["contributors"][0]["done"]), 2)
        self.assertEqual(len(activity["contributors"][0]["done"]), 15)


class ProgressLinesTests(DailyTasksTests):
    def test_party_board_prints_progress_before_daily_rows(self):
        self.at(0, ["task", "start", "old/T02"], "sess-1")
        self.at(0, ["task", "block", "old/T02", "--reason", "waits on ci"], "sess-1")
        lines = self.board(["--party", "alpha"]).splitlines()
        self.assertEqual(
            lines[lines.index("PROGRESS · 2/3 tasks done (67%)") + 1 :][:2], ["  old 2/3", "  blocked 1 — waits on ci"]
        )
        self.assertLess(lines.index("PROGRESS · 2/3 tasks done (67%)"), lines.index("TASKS PER DAY · last 15 days"))

    def test_raid_board_sums_progress_of_members(self):
        self.at(
            10, ["party", "start", "beta", "--reason", "r", "--goal", "test goal", "--done-when", "test done"], "sess-2"
        )
        self.add_quest(3, "fresh", "sess-2")
        self.at(1, ["raid", "join", "ci", "--ttl", "30d"], "sess-1")
        self.at(1, ["raid", "join", "ci", "--ttl", "30d"], "sess-2")
        self.assertIn("PROGRESS · 2/5 tasks done (40%)", self.board(["--raid", "ci"]))

    def test_full_board_has_no_progress_lines(self):
        self.assertNotIn("PROGRESS", self.board([]))
