import unittest
from datetime import datetime, timedelta, timezone

from guild import officer

NOW = datetime(2026, 3, 1, tzinfo=timezone.utc)


def _ago(days):
    return (NOW - timedelta(days=days)).isoformat()


def _party(name, days=1, **fields):
    party = {
        "name": name,
        "starred": False,
        "parked": None,
        "remaining": {"quests": [{"slug": "q"}], "pending": 5, "extra_prs": 0},
        "work": {"dungeons": [{"slug": "d"}], "loot": None},
        "recap": {
            "since": _ago(days),
            "idle_label": "stopped {}d".format(days),
            "ready_to_resume": False,
            "next": None,
            "cost": [],
        },
    }
    for key, value in fields.items():
        if key == "recap" and value is not None:
            party["recap"] = dict(party["recap"], **value)
        else:
            party[key] = value
    return party


def _build(parties=(), asks=(), ready=(), counts=None, keeps=(), pendings=(), resolved=()):
    return officer.build(
        NOW, list(ready), list(asks), list(parties), counts or {}, list(keeps), list(pendings), list(resolved)
    )


def _names(model, bucket):
    return [row["name"] for row in model[bucket]["rows"]]


def _closable(name, days):
    return _party(name, days, remaining={"quests": [], "pending": 0, "extra_prs": 0})


def _ask(ask_id, party="alpha", state="open"):
    return {"id": ask_id, "party": party, "question": "pick\ndb {}".format(ask_id), "state": state}


def _pr(ref, review_first=False, notes=()):
    return {"ref": ref, "title": "t", "url": "u", "review_first": review_first, "notes": list(notes)}


class ActNowTests(unittest.TestCase):
    def test_asks_first_by_id_then_prs_in_order(self):
        model = _build(asks=[_ask(9), _ask(3), _ask(5, state="answered")], ready=[_pr("a/b#2"), _pr("a/b#1", True)])
        keys = [row["key"] for row in model["act_now"]["rows"]]
        self.assertEqual(keys, ["ask:3", "ask:9", "pr:a/b#2", "pr:a/b#1"])
        self.assertEqual(model["act_now"]["rows"][0]["reason"], "pick db 3")
        self.assertEqual(model["act_now"]["rows"][3]["reason"], "review first")
        self.assertEqual(model["act_now"]["rows"][2]["reason"], "ready to merge")

    def test_notes_join_ready_reason(self):
        model = _build(ready=[_pr("a/b#2", notes=["x", "y"])])
        self.assertEqual(model["act_now"]["rows"][0]["reason"], "ready to merge x y")

    def test_cap_and_more(self):
        model = _build(asks=[_ask(index) for index in range(1, 9)])
        self.assertEqual(len(model["act_now"]["rows"]), officer.CAP)
        self.assertEqual(model["act_now"]["more"], 3)


class CloseTests(unittest.TestCase):
    def test_idle_empty_party_closes_oldest_first(self):
        model = _build([_closable("new", 2), _closable("old", 9)])
        self.assertEqual(_names(model, "close"), ["old", "new"])
        self.assertIn('guild party close old --pending "<text>"', model["close"]["rows"][0]["command"])

    def test_open_pr_ask_or_quest_blocks_close(self):
        parties = [_closable("pr", 3), _closable("ask", 3), _party("quest", 3)]
        model = _build(parties, asks=[_ask(1, party="ask")], counts={"pr": 1})
        self.assertEqual(_names(model, "close"), [])

    def test_live_party_is_not_listed(self):
        model = _build([_party("live", recap=None)])
        for bucket in ("close", "drop", "finish", "revive"):
            self.assertEqual(_names(model, bucket), [])

    def test_parked_party_can_close(self):
        model = _build([dict(_closable("p", 3), parked="x")])
        self.assertEqual(_names(model, "close"), ["p"])


class DropTests(unittest.TestCase):
    def test_conflict_cause(self):
        cost = [{"ref": "r#1", "parts": ["merge conflict"]}]
        model = _build([_party("a", 20, recap={"cost": cost})])
        self.assertEqual(model["drop"]["rows"][0]["reason"], "stopped 20d, conflict")
        self.assertIn("guild officer keep a", model["drop"]["rows"][0]["command"])

    def test_far_behind_cause(self):
        for part in ("behind base", "12 behind main"):
            cost = [{"ref": "r#1", "parts": [part]}]
            model = _build([_party("a", 20, recap={"cost": cost})])
            self.assertTrue(model["drop"]["rows"][0]["reason"].endswith("far behind"))

    def test_no_dungeon_cause(self):
        model = _build([_party("a", 20, work={"dungeons": [], "loot": None})])
        self.assertTrue(model["drop"]["rows"][0]["reason"].endswith("no dungeon"))

    def test_young_starred_or_healthy_not_dropped(self):
        empty = {"dungeons": [], "loot": None}
        parties = [_party("young", 3, work=empty), _party("star", 20, work=empty, starred=True), _party("ok", 20)]
        self.assertEqual(_names(_build(parties), "drop"), [])

    def test_active_keep_hides_expired_keep_returns(self):
        empty = {"dungeons": [], "loot": None}
        party = _party("a", 20, work=empty)
        active = {"party": "a", "reason": "r", "until": "2026-03-05", "expired": False}
        expired = {"party": "a", "reason": "r", "until": "2026-02-20", "expired": True}
        self.assertEqual(_names(_build([party], keeps=[active]), "drop"), [])
        model = _build([party], keeps=[expired])
        self.assertTrue(model["drop"]["rows"][0]["reason"].startswith("keep expired 2026-02-20, "))

    def test_drop_wins_over_finish_and_revive(self):
        party = _party(
            "a", 20, work={"dungeons": [], "loot": None}, remaining={"quests": [1], "pending": 1, "extra_prs": 0}
        )
        model = _build([party])
        self.assertEqual(_names(model, "drop"), ["a"])
        self.assertEqual(_names(model, "finish"), [])
        self.assertEqual(_names(model, "revive"), [])

    def test_close_wins_over_drop(self):
        party = dict(_closable("a", 20), work={"dungeons": [], "loot": None})
        model = _build([party])
        self.assertEqual(_names(model, "close"), ["a"])
        self.assertEqual(_names(model, "drop"), [])


class FinishTests(unittest.TestCase):
    def _finishing(self, name, days, pending, **fields):
        return _party(name, days, remaining={"quests": [1], "pending": pending, "extra_prs": 0}, **fields)

    def test_few_tasks_finish_sorted_by_remaining_then_oldest(self):
        parties = [self._finishing("two", 3, 2), self._finishing("one-new", 2, 1), self._finishing("one-old", 5, 1)]
        self.assertEqual(_names(_build(parties), "finish"), ["one-old", "one-new", "two"])

    def test_extra_prs_only_finishes(self):
        party = _party("a", 3, remaining={"quests": [1], "pending": 0, "extra_prs": 1})
        model = _build([party])
        self.assertEqual(model["finish"]["rows"][0]["reason"], "1 extra PR(s) left")

    def test_too_many_tasks_or_heavy_cost_goes_to_revive(self):
        heavy = [{"ref": "r#1", "parts": ["a", "b"]}]
        two_prs = [{"ref": "r#1", "parts": ["a"]}, {"ref": "r#2", "parts": ["a"]}]
        parties = [
            self._finishing("many", 3, 3),
            self._finishing("heavy", 3, 1, recap={"cost": heavy}),
            self._finishing("prs", 3, 1, recap={"cost": two_prs}),
        ]
        model = _build(parties)
        self.assertEqual(_names(model, "finish"), [])
        self.assertEqual(sorted(_names(model, "revive")), ["heavy", "many", "prs"])

    def test_reason_lists_tasks_and_cost(self):
        cost = [{"ref": "r#1", "parts": ["checks failing (1)"]}]
        model = _build([self._finishing("a", 3, 2, recap={"cost": cost})])
        self.assertEqual(model["finish"]["rows"][0]["reason"], "2 task(s) left, checks failing (1)")

    def test_parked_excluded_from_finish_and_revive(self):
        model = _build([self._finishing("a", 3, 1, parked="wait")])
        self.assertEqual(_names(model, "finish"), [])
        self.assertEqual(_names(model, "revive"), [])


class ReviveTests(unittest.TestCase):
    def test_order_starred_ready_next_then_oldest(self):
        parties = [
            _party("plain-old", 9),
            _party("next", 3, recap={"next": "do x"}),
            _party("ready", 3, recap={"ready_to_resume": True}),
            _party("star", 1, starred=True),
        ]
        self.assertEqual(_names(_build(parties), "revive"), ["star", "ready", "next", "plain-old"])

    def test_reason_joins_parts(self):
        party = _party("a", 3, starred=True, recap={"ready_to_resume": True, "next": "do x"})
        reason = _build([party])["revive"]["rows"][0]["reason"]
        self.assertEqual(reason, "starred, may be ready to resume, next: do x, stopped 3d")

    def test_revive_command(self):
        self.assertEqual(_build([_party("a")])["revive"]["rows"][0]["command"], "guild revive --party a")


class PendingTests(unittest.TestCase):
    def _pending(self, ref, since):
        return {"ref": ref, "text": "left " + ref, "since": since, "project": "p"}

    def test_newest_first_and_resolved_excluded(self):
        pendings = [
            self._pending("adventurer:1", _ago(5)),
            self._pending("party:a/g1", _ago(1)),
            self._pending("adventurer:2", _ago(3)),
        ]
        resolved = [{"ref": "adventurer:2", "text": "x", "reason": "r", "resolved_at": _ago(0)}]
        model = _build(pendings=pendings, resolved=resolved)
        self.assertEqual([row["ref"] for row in model["pendings"]["rows"]], ["party:a/g1", "adventurer:1"])
        self.assertIn('guild officer resolve party:a/g1 --reason "<how>"', model["pendings"]["rows"][0]["command"])
        self.assertEqual(model["resolved"][0]["ref"], "adventurer:2")

    def test_reason_cut_to_80(self):
        long = {"ref": "adventurer:1", "text": "x" * 200, "since": _ago(1), "project": "p"}
        self.assertEqual(len(_build(pendings=[long])["pendings"]["rows"][0]["reason"]), 80)

    def test_resolved_shown_capped(self):
        resolved = [
            {"ref": "adventurer:{}".format(i), "text": "x", "reason": "r", "resolved_at": _ago(i)} for i in range(1, 30)
        ]
        self.assertEqual(len(_build(resolved=resolved)["resolved"]), 20)


class KeepStateTests(unittest.TestCase):
    def test_expired_when_until_before_today(self):
        row = {"party": "a", "reason": "r", "until": "2026-02-28"}
        self.assertTrue(officer.keep_state(row, "2026-03-01")["expired"])
        self.assertFalse(officer.keep_state(dict(row, until="2026-03-01"), "2026-03-01")["expired"])


if __name__ == "__main__":
    unittest.main()
