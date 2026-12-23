import json

from guild import officer
from guild.cli import _build_context
from guild.commands import board as board_commands
from guild.commands import officer as officer_commands
from tests.mq_fixtures import MergeQueueTestCase
from tests.test_web_board_model import NoTmux

FUTURE = "2099-01-01"


class OfficerCommandTests(MergeQueueTestCase):
    def setUp(self):
        super().setUp()
        self.start_party("alpha", "sess-1")
        self.start_party("beta", "sess-2")

    def officer(self, *argv):
        return self.run_cli(["officer", *argv], None, None)

    def keep(self, party="alpha", reason="waiting on vendor", until=FUTURE):
        return self.officer("keep", party, "--reason", reason, "--until", until)

    def close_alpha(self, pending):
        code, out, err = self.run_cli(
            ["party", "close", "alpha", "--force", "--pending", pending], "sess-1", self.repo_dir
        )
        self.assertEqual(code, 0, err)

    def rows(self, table):
        ctx = _build_context(None, self.repo_dir)
        try:
            return [tuple(row) for row in ctx.conn.execute("SELECT * FROM {} ORDER BY 1".format(table)).fetchall()]
        finally:
            ctx.conn.close()

    def test_keep_records_and_reports(self):
        code, out, err = self.keep()
        self.assertEqual((code, out.strip()), (0, "party 'alpha' kept until {}".format(FUTURE)))
        self.assertEqual(self.rows("officer_keeps")[0][:3], ("alpha", "waiting on vendor", FUTURE))

    def test_keep_requires_until(self):
        code, out, err = self.officer("keep", "alpha", "--reason", "x")
        self.assertNotEqual(code, 0)

    def test_keep_rejects_past_and_invalid_dates(self):
        for until in ("2000-01-01", "soon", "2099-13-01", "20990101"):
            code, out, err = self.keep(until=until)
            self.assertEqual(code, 1, until)
        self.assertEqual(self.rows("officer_keeps"), [])

    def test_keep_rejects_unknown_closed_party_and_empty_reason(self):
        self.assertEqual(self.keep(party="ghost")[0], 1)
        self.assertEqual(self.keep(reason="  ")[0], 1)
        self.close_alpha("none")
        self.assertEqual(self.keep()[0], 1)

    def test_unkeep_removes_and_fails_without_keep(self):
        self.assertEqual(self.officer("unkeep", "alpha")[0], 1)
        self.keep()
        self.assertEqual(self.officer("unkeep", "alpha")[0], 0)
        self.assertEqual(self.rows("officer_keeps"), [])

    def test_closing_the_party_drops_its_keep(self):
        self.keep()
        self.close_alpha("none")
        self.assertEqual(self.rows("officer_keeps"), [])

    def test_resolve_round_trip_with_reopen(self):
        self.close_alpha("finish the docs")
        ref = "party:alpha/g1"
        board = json.loads(self.officer("--json")[1])
        self.assertEqual([row["ref"] for row in board["pendings"]["rows"]], [ref])
        code, out, err = self.officer("resolve", ref, "--reason", "done by hand")
        self.assertEqual((code, out.strip()), (0, "pending '{}' resolved".format(ref)))
        board = json.loads(self.officer("--json")[1])
        self.assertEqual(board["pendings"]["rows"], [])
        self.assertEqual(board["resolved"][0]["text"], "finish the docs")
        self.assertEqual(self.officer("resolve", ref, "--reason", "again")[0], 1)
        self.assertEqual(self.officer("reopen", ref)[0], 0)
        self.assertEqual(self.officer("reopen", ref)[0], 1)
        board = json.loads(self.officer("--json")[1])
        self.assertEqual(len(board["pendings"]["rows"]), 1)

    def test_none_pending_is_not_listed(self):
        self.close_alpha("None")
        self.assertEqual(json.loads(self.officer("--json")[1])["pendings"]["rows"], [])

    def test_resolve_rejects_bad_or_unknown_refs(self):
        for ref in ("nonsense", "party:alpha/g0", "party:/g1", "adventurer:x", "party:alpha/g9", "adventurer:4"):
            self.assertEqual(self.officer("resolve", ref, "--reason", "x")[0], 1, ref)

    def test_resolve_rejects_empty_reason(self):
        self.close_alpha("left")
        self.assertEqual(self.officer("resolve", "party:alpha/g1", "--reason", " ")[0], 1)

    def test_adventurer_pending_listed_when_done_or_dismissed_not_promoted(self):
        ctx = _build_context(None, self.repo_dir)
        for number, state in ((1, "done"), (2, "dismissed"), (3, "promoted"), (4, "active")):
            ctx.conn.execute(
                "INSERT INTO adventurers (id, session_id, project, job, state, pending, started_at, done_at)"
                " VALUES (?, 's', 'acme', 'job', ?, 'left over', '2026-01-01T00:00:00+00:00', '2026-01-02T00:00:00+00:00')",
                (number, state),
            )
        ctx.conn.commit()
        refs = sorted(row["ref"] for row in officer.pending_rows(ctx.conn))
        ctx.conn.close()
        self.assertEqual(refs, ["adventurer:1", "adventurer:2"])

    def test_json_equals_board_key(self):
        self.keep()
        ctx = _build_context(None, self.repo_dir)
        try:
            expected = board_commands.board_model(ctx, NoTmux())["officer"]
        finally:
            ctx.conn.close()
        code, out, err = self.officer("--json")
        self.assertEqual(json.loads(out)["keeps"], expected["keeps"])
        self.assertEqual(json.loads(out)["cap"], expected["cap"])

    def test_text_output_and_empty(self):
        self.assertIn("officer", self.officer()[1])
        self.assertEqual(officer_commands.render(_empty_model()), "officer: nothing to do")

    def test_rebuild_reproduces_both_tables(self):
        self.keep()
        self.close_alpha("left over")
        self.officer("resolve", "party:alpha/g1", "--reason", "done")
        self.keep("beta", "later")
        before = (self.rows("officer_keeps"), self.rows("officer_resolved"))
        self.assertEqual(self.run_cli(["rebuild"], None, None)[0], 0)
        self.assertEqual((self.rows("officer_keeps"), self.rows("officer_resolved")), before)
        self.assertEqual(len(before[1]), 1)


def _empty_model():
    bucket = {"rows": [], "more": 0}
    return {
        "cap": 5,
        "act_now": bucket,
        "revive": bucket,
        "finish": bucket,
        "close": bucket,
        "drop": bucket,
        "pendings": bucket,
        "keeps": [],
        "resolved": [],
    }


class RenderTests(MergeQueueTestCase):
    def test_render_lists_rows_and_more(self):
        rows = [{"label": "alpha", "reason": "stopped 3d", "command": "guild revive --party alpha"}]
        model = dict(_empty_model(), revive={"rows": rows, "more": 2})
        text = officer_commands.render(model)
        self.assertIn("revive (3):", text)
        self.assertIn("guild revive --party alpha", text)
        self.assertIn("+2 more", text)
