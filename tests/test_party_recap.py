import os
import sqlite3
from datetime import datetime, timedelta, timezone

from guild import db, events, party_recap
from guild.cli import _build_context
from tests.mq_fixtures import TASKS_MD, MergeQueueTestCase

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _at(hours):
    return T0 + timedelta(hours=hours)


class PartyRecapTests(MergeQueueTestCase):
    def setUp(self):
        super().setUp()
        self.start_party("alpha", "sess-1")
        code, out, err = self.sync_sdd(self.repo_dir, "sess-1", "acme", "demo-epic", TASKS_MD)
        self.assertEqual(code, 0, err)
        self.add_quest("sess-1", "qa", "demo-epic", "T01,T02,T03")
        self.track("sess-1", 1, "qa/T02", "draft")
        self.ctx = _build_context(None, self.repo_dir)
        self.ctx.now = _at(100)
        self.addCleanup(self.ctx.conn.close)

    def emit(self, hours, kind, payload, party=None, project="acme"):
        with db.writing(self.ctx.conn):
            events.record(self.ctx.conn, _at(hours), "test@host", party, None, project, kind, "local", payload)

    def stop(self, hours):
        self.emit(hours, "session.stopped", {}, party="alpha")

    def row(self, party="alpha"):
        return self.ctx.conn.execute("SELECT * FROM parties WHERE name = ?", (party,)).fetchone()

    def update(self, sql, args=()):
        self.ctx.conn.execute(sql, args)
        self.ctx.conn.commit()

    def lines(self):
        return party_recap.build(self.ctx, self.row())["lines"]

    def create_ask(self, ask_id, party):
        self.emit(
            0,
            "ask.created",
            {"id": ask_id, "party": party, "question": "q", "context": "c", "refs": [], "options": []},
            party=party,
        )

    def test_since_is_latest_session_activity(self):
        self.stop(5)
        self.assertEqual(party_recap.since(self.ctx.conn, self.row()), _at(5).isoformat())

    def test_since_ignores_ask_answers_of_the_party(self):
        self.stop(5)
        self.create_ask(1, "alpha")
        self.emit(20, "ask.answered", {"id": 1, "answer": "x"}, party="alpha")
        self.assertEqual(party_recap.since(self.ctx.conn, self.row()), _at(5).isoformat())

    def test_since_prefers_parked_at_when_later(self):
        self.stop(5)
        self.emit(8, "party.parked", {"party": "alpha", "reason": "legal"})
        self.assertEqual(party_recap.since(self.ctx.conn, self.row()), _at(8).isoformat())

    def test_since_falls_back_to_leader_start(self):
        started = self.ctx.conn.execute("SELECT started_at FROM leaders WHERE party = 'alpha'").fetchone()
        self.assertEqual(party_recap.since(self.ctx.conn, self.row()), started["started_at"])

    def test_since_none_without_any_trace(self):
        self.update("DELETE FROM leaders WHERE party = 'alpha'")
        self.assertIsNone(party_recap.since(self.ctx.conn, self.row()))
        self.assertIsNone(party_recap.build(self.ctx, self.row()))

    def test_closed_party_has_no_recap(self):
        self.stop(5)
        self.update("UPDATE parties SET state = 'closed' WHERE name = 'alpha'")
        self.assertIsNone(party_recap.build(self.ctx, self.row()))

    def test_live_party_has_no_recap(self):
        self.stop(5)
        self.update("UPDATE parties SET leader_session_id = 'live-1' WHERE name = 'alpha'")
        self.write_session(os.getpid(), "live-1", "x")
        self.assertIsNone(party_recap.build(self.ctx, self.row()))

    def test_recap_shape(self):
        self.stop(5)
        recap = party_recap.build(self.ctx, self.row())
        self.assertEqual(recap["since"], _at(5).isoformat())
        self.assertEqual(recap["since_label"], "3d ago")
        self.assertEqual(recap["lines"], [])
        self.assertEqual(recap["more"], 0)
        self.assertFalse(recap["ready_to_resume"])

    def test_pr_lines_only_after_since(self):
        self.stop(5)
        self.update("UPDATE prs SET lifecycle = 'merged', last_activity_at = ?", (_at(6).isoformat(),))
        self.assertEqual(self.lines(), ["pr acme/app#1 merged"])
        self.update("UPDATE prs SET last_activity_at = ?", (_at(4).isoformat(),))
        self.assertEqual(self.lines(), [])

    def test_pr_closed_and_ready_lines(self):
        self.stop(5)
        self.update("UPDATE prs SET lifecycle = 'closed', last_activity_at = ?", (_at(6).isoformat(),))
        self.assertEqual(self.lines(), ["pr acme/app#1 closed"])
        self.update("UPDATE prs SET lifecycle = 'ready'")
        self.assertEqual(self.lines(), ["pr acme/app#1 ready"])

    def test_draft_pr_has_no_line(self):
        self.stop(5)
        self.update("UPDATE prs SET lifecycle = 'draft', last_activity_at = ?", (_at(6).isoformat(),))
        self.assertEqual(self.lines(), [])

    def test_ask_of_the_party_only(self):
        self.create_ask(1, "alpha")
        self.create_ask(2, "beta")
        self.stop(5)
        self.emit(6, "ask.answered", {"id": 1, "answer": "x"})
        self.emit(7, "ask.dismissed", {"id": 2})
        self.assertEqual(self.lines(), ["ask #1 answered"])

    def test_ask_dismissed_line(self):
        self.create_ask(1, "alpha")
        self.stop(5)
        self.emit(6, "ask.dismissed", {"id": 1})
        self.assertEqual(self.lines(), ["ask #1 dismissed"])

    def test_notice_targeting_project_and_guild(self):
        self.stop(5)
        self.emit_notice(7, "project:acme", "ci broke")
        self.emit_notice(8, "project:other", "not for us")
        self.emit_notice(9, "guild", "hello")
        self.assertEqual(self.lines(), ["notice #7 project:acme: ci broke", "notice #9 guild: hello"])

    def emit_notice(self, notice_id, scope, text, party="beta"):
        self.emit(
            notice_id,
            "notice.created",
            {
                "id": notice_id,
                "party": party,
                "scope": scope,
                "text": text,
                "until_condition": None,
                "expires_at": "2099-01-01T00:00:00+00:00",
            },
        )

    def test_notice_own_and_before_since_skipped(self):
        self.emit_notice(3, "guild", "old")
        self.stop(5)
        self.emit_notice(7, "guild", "mine", party="alpha")
        self.assertEqual(self.lines(), [])

    def test_notice_raid_scope_needs_membership(self):
        self.stop(5)
        self.emit_notice(7, "raid:ops", "raid text")
        self.assertEqual(self.lines(), [])
        code, out, err = self.run_cli(["raid", "join", "ops", "--ttl", "1h"], "sess-1", self.repo_dir)
        self.assertEqual(code, 0, err)
        self.ctx.now = _at(8)
        self.update("UPDATE raid_members SET expires_at = '2099-01-01T00:00:00+00:00'")
        self.assertEqual(self.lines(), ["notice #7 raid:ops: raid text"])

    def test_notice_text_is_sanitized_and_cut(self):
        self.stop(5)
        self.emit_notice(7, "guild", "\x1b[31mred\x1b[0m\nline\t" + "x" * 100)
        line = self.lines()[0]
        self.assertEqual(line, "notice #7 guild: " + ("red line " + "x" * 100)[:80])

    def test_main_goes_red(self):
        self.emit(1, "main.status_synced", {"repo": "acme/app", "red": False, "reason": ""})
        self.stop(5)
        self.emit(6, "main.status_synced", {"repo": "acme/app", "red": True, "reason": "lint"})
        self.assertEqual(self.lines(), ["main of acme/app red: lint"])

    def test_main_goes_green(self):
        self.emit(1, "main.status_synced", {"repo": "acme/app", "red": True, "reason": "lint"})
        self.stop(5)
        self.emit(6, "main.marked", {"repo": "acme/app", "red": False, "reason": ""})
        self.assertEqual(self.lines(), ["main of acme/app green"])

    def test_main_staying_red_is_not_a_change(self):
        self.emit(1, "main.status_synced", {"repo": "acme/app", "red": True, "reason": "lint"})
        self.stop(5)
        self.emit(6, "main.status_synced", {"repo": "acme/app", "red": True, "reason": "lint"})
        self.assertEqual(self.lines(), [])

    def test_main_first_state_red_is_a_change_and_green_is_not(self):
        self.stop(5)
        self.emit(6, "main.status_synced", {"repo": "acme/app", "red": False, "reason": ""})
        self.assertEqual(self.lines(), [])
        self.emit(7, "main.status_synced", {"repo": "acme/app", "red": True, "reason": "lint"})
        self.assertEqual(self.lines(), ["main of acme/app red: lint"])

    def test_main_of_another_project_is_ignored(self):
        self.stop(5)
        self.emit(6, "main.status_synced", {"repo": "x/y", "red": True, "reason": "lint"}, project="other")
        self.assertEqual(self.lines(), [])

    def test_cap_keeps_newest_eight(self):
        for number in range(1, 13):
            self.create_ask(number, "alpha")
        self.stop(5)
        for number in range(1, 13):
            self.emit(10 + number, "ask.answered", {"id": number, "answer": "x"})
        recap = party_recap.build(self.ctx, self.row())
        self.assertEqual(recap["more"], 4)
        self.assertEqual(recap["lines"], ["ask #{} answered".format(number) for number in range(5, 13)])

    def test_changes_are_sorted_by_time(self):
        self.create_ask(1, "alpha")
        self.stop(5)
        self.update("UPDATE prs SET lifecycle = 'merged', last_activity_at = ?", (_at(8).isoformat(),))
        self.emit(6, "ask.answered", {"id": 1, "answer": "x"})
        self.emit_notice(9, "guild", "late")
        self.assertEqual(self.lines(), ["ask #1 answered", "pr acme/app#1 merged", "notice #9 guild: late"])

    def ready(self):
        return party_recap.build(self.ctx, self.row())["ready_to_resume"]

    def answer_ask(self, ask_id, hours, kind="ask.answered"):
        self.emit(hours, kind, {"id": ask_id, "answer": "x"})

    def test_ready_when_ask_answered_after_since(self):
        self.create_ask(1, "alpha")
        self.stop(5)
        self.update("DELETE FROM prs")
        self.answer_ask(1, 6)
        self.assertTrue(self.ready())

    def test_ready_when_ask_dismissed(self):
        self.create_ask(1, "alpha")
        self.stop(5)
        self.update("DELETE FROM prs")
        self.answer_ask(1, 6, "ask.dismissed")
        self.assertTrue(self.ready())

    def test_not_ready_while_another_ask_is_open(self):
        self.create_ask(1, "alpha")
        self.create_ask(2, "alpha")
        self.stop(5)
        self.update("DELETE FROM prs")
        self.answer_ask(1, 6)
        self.assertFalse(self.ready())

    def test_not_ready_when_ask_answered_before_since(self):
        self.create_ask(1, "alpha")
        self.answer_ask(1, 2)
        self.stop(5)
        self.update("DELETE FROM prs")
        self.assertFalse(self.ready())

    def test_ready_when_pr_merged_or_closed(self):
        self.stop(5)
        for lifecycle in ("merged", "closed"):
            self.update("UPDATE prs SET lifecycle = ?, last_activity_at = ?", (lifecycle, _at(6).isoformat()))
            self.assertTrue(self.ready(), lifecycle)

    def test_not_ready_when_pr_only_went_ready(self):
        self.stop(5)
        self.update("UPDATE prs SET lifecycle = 'ready', last_activity_at = ?", (_at(6).isoformat(),))
        self.assertFalse(self.ready())

    def test_not_ready_for_notice_or_main_red_only(self):
        self.stop(5)
        self.update("DELETE FROM prs")
        self.emit_notice(7, "guild", "hello")
        self.emit(8, "main.status_synced", {"repo": "acme/app", "red": True, "reason": "lint"})
        self.assertFalse(self.ready())

    def test_not_ready_while_a_human_merge_is_pending(self):
        self.create_ask(1, "alpha")
        self.stop(5)
        self.update("UPDATE prs SET lifecycle = 'ready', last_activity_at = ?", (_at(4).isoformat(),))
        self.answer_ask(1, 6)
        self.assertFalse(self.ready())

    def test_parked_party_is_never_ready(self):
        self.create_ask(1, "alpha")
        self.stop(5)
        self.update("UPDATE prs SET lifecycle = 'merged', last_activity_at = ?", (_at(6).isoformat(),))
        self.answer_ask(1, 6)
        self.update("UPDATE parties SET parked = 'legal'")
        self.assertFalse(self.ready())

    def test_failing_checks_do_not_block(self):
        self.create_ask(1, "alpha")
        self.stop(5)
        self.update(
            "UPDATE prs SET checks_failing = 2, checks_passing = 0, last_activity_at = ?", (_at(4).isoformat(),)
        )
        self.answer_ask(1, 6)
        self.assertTrue(self.ready())

    def test_flag_computed_beyond_the_line_cap(self):
        for number in range(1, 13):
            self.create_ask(number, "alpha")
        self.stop(5)
        self.update("DELETE FROM prs")
        for number in range(1, 13):
            self.answer_ask(number, 10 + number)
        self.assertTrue(self.ready())


class ResumeCostTests(MergeQueueTestCase):
    def pr(self, **values):
        base = {
            "lifecycle": "ready",
            "mergeable": "MERGEABLE",
            "merge_state": None,
            "review_decision": None,
            "unresolved_threads": 0,
            "checks_failing": 0,
            "checks_billing": 0,
        }
        base.update(values)
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE t (" + ", ".join(base) + ")")
        conn.execute("INSERT INTO t VALUES (" + ", ".join("?" for _ in base) + ")", list(base.values()))
        return conn.execute("SELECT * FROM t").fetchone()

    def test_conflict_and_failing_checks(self):
        parts = party_recap.resume_cost_parts(self.pr(mergeable="CONFLICTING", checks_failing=2))
        self.assertEqual(parts, ["merge conflict", "checks failing (2)"])

    def test_billing_only_failure_costs_nothing(self):
        self.assertEqual(party_recap.resume_cost_parts(self.pr(checks_failing=2, checks_billing=1)), [])

    def test_merged_and_closed_cost_nothing(self):
        for lifecycle in ("merged", "closed"):
            self.assertEqual(party_recap.resume_cost_parts(self.pr(lifecycle=lifecycle, mergeable="CONFLICTING")), [])
