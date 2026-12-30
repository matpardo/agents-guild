import json
import re
import shutil
import unittest

from tests import node_harness
from tests.test_web_drift import _APP_JS_PATH, _BOARD, _HARNESS_NAME, _adventurer


def _render(board, hash_value, out_id, mode):
    return node_harness.request(
        _HARNESS_NAME,
        {
            "src": str(_APP_JS_PATH),
            "data": board,
            "hash": hash_value,
            "outId": out_id,
            "mode": mode,
        },
    )


def _entry(number, party):
    return {
        "ref": "o/r#" + str(number),
        "repo": "o/r",
        "number": number,
        "party": party,
        "task": "q/T1",
        "lifecycle": "ready",
        "branch": "b" + str(number),
        "checks_failing": 0,
        "checks_passing": 1,
        "checks_pending": 0,
        "labels": [],
        "url": "https://example.test/" + str(number),
        "position": number,
        "unblocks": 0,
        "state": "ready",
        "next_action": False,
        "action": "merge",
        "why": "ready",
        "reasons": [],
        "blockers": [],
        "waits": [],
        "gates": [],
        "human_state": "ready",
        "human_missing": [],
        "notes": [],
    }


def _queue(scope, entries):
    return {
        "head": None,
        "scope": scope,
        "synced_at": "now",
        "synced_label": "synced now",
        "main": [],
        "queue": entries,
    }


def _party(name, raids):
    party = dict(_BOARD["parties"][0], name=name)
    party["raids"] = [{"raid": raid} for raid in raids]
    return party


_VIEWS_BOARD = dict(
    _BOARD,
    raids=[{"name": "r", "members": ["a", "b"], "paused": True}, {"name": "r2", "members": ["b"], "paused": False}],
    parties=[_party("a", ["r"]), _party("b", ["r", "r2"]), _party("d", [])],
    merge_queues=[
        _queue("raid:r", [_entry(1, "a"), _entry(2, "b")]),
        _queue("raid:r2", [_entry(3, "b")]),
        _queue("party:d", [_entry(4, "d")]),
    ],
)

_PANE_IDS = {
    "revive-starred",
    "stopped-sessions",
    "done-adventurers",
    "asks",
    "ready-for-you",
    "ready-for-review",
    "answered-asks",
    "notices",
    "ideas",
    "adventurers",
    "health-jobs",
    "solo-players",
    "memory",
    "raids",
    "drift",
    "projects",
    "quest-board",
    "officer",
    "triage",
    "dungeons",
    "merge-queues",
    "progress",
    "daily-tasks",
    "parties",
    "realm",
    "guild-tasks",
    "activity-chart",
    "move",
}


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebViewBehaviorTests(unittest.TestCase):
    def _queues(self, hash_value):
        return _render(_VIEWS_BOARD, hash_value, "merge-queues", "text")

    def _hidden(self, hash_value):
        return set(json.loads(_render(_VIEWS_BOARD, hash_value, "asks", "hidden"))) - {"pr-filter", "state-screen"}

    def test_party_in_a_raid_sees_the_whole_raid_queue(self):
        text = self._queues("#party/a")
        self.assertIn("o/r#1", text)
        self.assertIn("o/r#2", text)
        self.assertNotIn("o/r#3", text)
        self.assertNotIn("o/r#4", text)

    def test_party_in_two_raids_sees_both_raid_queues(self):
        text = self._queues("#party/b")
        for ref in ("o/r#1", "o/r#2", "o/r#3"):
            with self.subTest(ref=ref):
                self.assertIn(ref, text)
        self.assertNotIn("o/r#4", text)

    def test_solo_party_sees_its_own_queue(self):
        text = self._queues("#party/d")
        self.assertIn("o/r#4", text)
        self.assertNotIn("o/r#1", text)

    def test_raid_view_shows_only_that_raid_queue(self):
        text = self._queues("#raid/r2")
        self.assertIn("o/r#3", text)
        self.assertNotIn("o/r#1", text)

    def _progress(self, hash_value, mode):
        def party(name, raids, quests, blocked, groups):
            remaining = {"quests": quests, "active": 1, "blocked": blocked, "queued": 2}
            return dict(_party(name, raids), remaining=remaining, blocked_groups=groups)

        parties = [
            party("a", ["r"], [{"slug": "x", "done": 1, "total": 4}], 2, [{"reason": "ci", "tids": ["x/T1", "x/T2"]}]),
            party("b", ["r"], [{"slug": "y", "done": 3, "total": 4}], 1, [{"reason": "ci", "tids": ["y/T1"]}]),
            party("c", ["r"], [], 0, []),
        ]
        board = dict(_VIEWS_BOARD, parties=parties + [party("d", [], [], 0, [])])
        return _render(board, hash_value, "progress", mode)

    def test_party_view_shows_its_progress(self):
        self.assertEqual(
            self._progress("#party/a", "text").split(),
            "progress 1/4 tasks done (25%) x 1/4 active 1 · blocked 2 · queued 2 2 blocked — ci".split(),
        )

    def test_raid_view_sums_progress_and_merges_blocked_groups(self):
        self.assertEqual(
            self._progress("#raid/r", "text").split(),
            "progress 4/8 tasks done (50%) x 1/4 y 3/4 active 2 · blocked 3 · queued 4 3 blocked — ci".split(),
        )

    def test_party_without_quests_renders_no_progress_section(self):
        self.assertEqual(self._progress("#party/c", "text"), "")

    def test_blocked_group_lists_its_tasks_in_a_tooltip(self):
        self.assertIn('"title": "x/T1, x/T2"', self._progress("#party/a", "tree").replace('":"', '": "'))

    def _daily_tasks_text(self, hash_value):
        def days(created, done, active):
            return [
                {"day": "2026-10-2{}".format(index), "created": created, "done": done, "active": flag, "existed": True}
                for index, flag in zip((4, 5), active, strict=True)
            ]

        parties = [
            dict(_party("a", ["r"]), daily_tasks=days(1, 0, (True, False))),
            dict(_party("b", ["r"]), daily_tasks=days(2, 3, (False, False))),
            dict(_party("c", ["r"]), daily_tasks=days(0, 0, (False, False))),
        ]
        board = dict(_VIEWS_BOARD, parties=parties + [dict(_party("d", []), daily_tasks=days(7, 7, (True, True)))])
        return _render(board, hash_value, "daily-tasks", "text").split()

    def test_party_view_shows_its_daily_tasks(self):
        self.assertEqual(
            self._daily_tasks_text("#party/a"),
            ["tasks", "per", "day", "day", "10-24", "10-25", "created", "1", "1", "done", "0", "\u00b7"],
        )

    def test_raid_view_sums_the_daily_tasks_of_its_members(self):
        self.assertEqual(
            self._daily_tasks_text("#raid/r"),
            ["tasks", "per", "day", "day", "10-24", "10-25", "created", "3", "3", "done", "3", "3"],
        )

    def test_party_view_marks_days_without_a_session(self):
        self.assertEqual(
            self._daily_tasks_text("#party/c"),
            ["tasks", "per", "day", "day", "10-24", "10-25", "created", "\u00b7", "\u00b7", "done", "\u00b7", "\u00b7"],
        )

    def test_dash_cells_explain_themselves_in_a_tooltip(self):
        board = dict(
            _VIEWS_BOARD,
            parties=[
                dict(
                    _party("a", []),
                    daily_tasks=[{"day": "2026-10-24", "created": 0, "done": 0, "active": False, "existed": True}],
                )
            ],
        )
        tree = json.loads(_render(board, "#party/a", "daily-tasks", "tree"))
        titles = []

        def walk(node):
            if node["text"] == "\u00b7":
                titles.append(node["title"])
            for child in node["children"]:
                walk(child)

        walk(tree)
        self.assertEqual(len(titles), 2)
        self.assertTrue(all("idle across midnight" in title for title in titles))

    def _missing_day_tree(self, hash_value):
        def day(existed):
            return {"day": "2026-10-24", "created": 0, "done": 0, "active": False, "existed": existed}

        board = dict(
            _VIEWS_BOARD,
            parties=[
                dict(_party("a", ["r"]), daily_tasks=[day(False)]),
                dict(_party("b", ["r"]), daily_tasks=[day(True)]),
            ],
        )
        return _render(board, hash_value, "daily-tasks", "tree")

    def test_days_before_the_party_existed_show_a_dot_with_a_tooltip(self):
        tree = json.loads(self._missing_day_tree("#party/a"))
        titles = []

        def walk(node):
            if node["text"] == "\u00b7":
                titles.append(node["title"])
            for child in node["children"]:
                walk(child)

        walk(tree)
        self.assertEqual(titles.count("party did not exist yet"), 2)

    def test_raid_day_exists_when_any_member_existed(self):
        self.assertNotIn("party did not exist yet", self._missing_day_tree("#raid/r"))

    def _activity_board(self, contributors):
        days = [
            {"day": "2026-10-2{}".format(index), "created": 1, "done": 0, "active": True, "existed": True}
            for index in (4, 5)
        ]
        for contributor in contributors:
            for day, count in zip(days, contributor["done"], strict=True):
                day["done"] += count
        return dict(_VIEWS_BOARD, guild_activity={"days": days, "contributors": contributors})

    def _walk_tree(self, board, out_id):
        nodes = []

        def walk(node):
            nodes.append(node)
            for child in node["children"]:
                walk(child)

        walk(json.loads(_render(board, "#activity", out_id, "tree")))
        return nodes

    def test_needs_you_shows_the_guild_tasks_table(self):
        board = self._activity_board([{"name": "alpha", "done": [2, 0]}])
        text = _render(board, "", "guild-tasks", "text").split()
        self.assertEqual(
            text, ["guild", "tasks", "per", "day", "day", "10-24", "10-25", "created", "1", "1", "done", "2", "0"]
        )

    def test_activity_chart_stacks_one_segment_per_contributor_and_day(self):
        board = self._activity_board([{"name": "alpha", "done": [3, 1]}, {"name": "adventurers", "done": [1, 0]}])
        nodes = self._walk_tree(board, "activity-chart")
        rects = [node for node in nodes if node["tag"] == "rect"]
        self.assertEqual([rect["className"] for rect in rects], ["series-0", "series-1", "series-0"])
        self.assertEqual([rect["geometry"]["height"] for rect in rects], [90, 30, 30])
        self.assertEqual([rect["geometry"]["y"] for rect in rects], [30, 0, 90])
        titles = [node["text"] for node in nodes if node["tag"] == "title"]
        self.assertEqual(titles, ["alpha · 3 done · 10-24", "adventurers · 1 done · 10-24", "alpha · 1 done · 10-25"])

    def test_activity_chart_is_labelled_and_lists_a_legend_and_day_labels(self):
        board = self._activity_board([{"name": "alpha", "done": [3, 1]}])
        nodes = self._walk_tree(board, "activity-chart")
        svg = next(node for node in nodes if node["tag"] == "svg")
        self.assertEqual(svg["attrs"]["role"], "img")
        self.assertIn("tasks done per day", svg["aria"])
        text = _render(board, "#activity", "activity-chart", "text").split()
        self.assertEqual(text[-3:], ["10-24", "10-25", "alpha"])

    def test_activity_chart_colors_cycle_beyond_the_palette(self):
        contributors = [{"name": "p{}".format(index), "done": [1, 0]} for index in range(9)]
        rects = [
            node
            for node in self._walk_tree(self._activity_board(contributors), "activity-chart")
            if node["tag"] == "rect"
        ]
        self.assertEqual(rects[8]["className"], "series-0")

    def test_activity_chart_says_so_when_nothing_was_done(self):
        text = _render(self._activity_board([]), "#activity", "activity-chart", "text")
        self.assertIn("no task done in the last 2 days", text)

    def test_party_and_raid_views_show_merge_queue_asks_party_card_in_dom_order(self):
        html = (_APP_JS_PATH.parent / "index.html").read_text()
        order = re.findall(r'<section id="([a-z-]+)"', html[html.index('<div class="pane">') :])
        for view in ("#party/a", "#raid/r"):
            hidden = json.loads(_render(_VIEWS_BOARD, view, "x", "hidden"))
            shown = [section for section in order if section not in hidden]
            self.assertEqual(shown, ["merge-queues", "asks", "parties", "progress", "daily-tasks", "memory"])

    def test_today_view_hides_parties_and_puts_merge_queue_after_pending(self):
        hidden = json.loads(_render(_VIEWS_BOARD, "#today", "x", "hidden"))
        self.assertIn("parties", hidden)
        self.assertNotIn("merge-queues", hidden)
        css = (_APP_JS_PATH.parent / "app.css").read_text()
        self.assertIn(".view-today #merge-queues {\n  order: 1;", css)
        tree = json.loads(_render(_VIEWS_BOARD, "#today", "board-main", "tree"))
        self.assertEqual(tree["className"], "view-today")

    def test_today_lists_starred_parties_to_revive_with_one_button_each(self):
        parties = [
            dict(_VIEWS_BOARD["parties"][0], name="s1", starred=True, revivable=True, generation=3),
            dict(_VIEWS_BOARD["parties"][0], name="s2", starred=True, revivable=False),
            dict(_VIEWS_BOARD["parties"][0], name="s3", starred=False, revivable=True),
        ]
        text = _render(dict(_VIEWS_BOARD, parties=parties), "#today", "revive-starred", "text")
        self.assertIn("revive starred (1)", text)
        self.assertIn("s1 · g3", text)
        self.assertIn("Revive", text)
        self.assertNotIn("s2", text)
        self.assertNotIn("s3", text)

    def test_today_lists_stopped_sessions_with_their_actions(self):
        parties = [
            dict(_VIEWS_BOARD["parties"][0], name="p1", stopped_without_report=True, starred=False, generation=2),
            dict(_VIEWS_BOARD["parties"][0], name="p2", stopped_without_report=True, starred=True),
            dict(_VIEWS_BOARD["parties"][0], name="p3", stopped_without_report=False, starred=False),
        ]
        adventurers = [
            _adventurer(id=7, stopped_without_report=True, revivable=True),
            _adventurer(id=8, stopped_without_report=True, revivable=False),
            _adventurer(id=9, stopped_without_report=False),
        ]
        board = dict(_VIEWS_BOARD, parties=parties, adventurers=adventurers)
        text = _render(board, "#today", "stopped-sessions", "text")
        self.assertIn("stopped without report (3)", text)
        for expected in ("p1 · g2", "adventurer 7", "adventurer 8"):
            self.assertIn(expected, text)
        for hidden in ("p2", "p3", "adventurer 9"):
            self.assertNotIn(hidden, text)
        self.assertEqual(text.count("Revive"), 2)
        self.assertEqual(text.count("Dismiss"), 2)

    def test_today_hides_stopped_sessions_when_none(self):
        board = dict(_VIEWS_BOARD, adventurers=[_adventurer(stopped_without_report=False)])
        self.assertNotIn("stopped without report", _render(board, "#today", "stopped-sessions", "text"))

    def test_today_lists_only_done_adventurers_with_dismiss(self):
        board = dict(
            _VIEWS_BOARD,
            adventurers=[
                _adventurer(id=7, state="done", pending="none"),
                _adventurer(id=8, state="active"),
            ],
        )
        text = _render(board, "#today", "done-adventurers", "text")
        self.assertIn("done adventurers (1)", text)
        self.assertIn("adventurer 7", text)
        self.assertIn("Dismiss", text)
        self.assertNotIn("adventurer 8", text)

    def test_today_folds_done_adventurers_with_nothing_pending(self):
        board = dict(
            _VIEWS_BOARD,
            adventurers=[
                _adventurer(id=7, state="done", pending="ping the owner"),
                _adventurer(id=9, state="done", pending="none"),
                _adventurer(id=11, state="done", pending="None: nothing open"),
                _adventurer(id=12, state="done", pending="nonessential docs left"),
            ],
        )
        nodes = _walk(json.loads(_render(board, "#today", "done-adventurers", "tree")), [])
        details = [node for node in nodes if node["tag"] == "details"]
        self.assertEqual(len(details), 1)
        folded = json.dumps(details[0])
        self.assertIn("2 with nothing pending", folded)
        self.assertIn("adventurer 9", folded)
        self.assertIn("adventurer 11", folded)
        self.assertNotIn("adventurer 7", folded)
        self.assertNotIn("adventurer 12", folded)
        self.assertIn("pending: ping the owner", _render(board, "#today", "done-adventurers", "text"))

    def test_sidebar_puts_raids_then_parties_after_the_fixed_items(self):
        text = _render(_VIEWS_BOARD, "", "sidebar", "text")
        self.assertEqual(text.count("raid r"), 2)
        self.assertLess(text.index("overview (0 new)"), text.index("raid r "))
        self.assertLess(text.index("raid r "), text.index("raid r2"))
        self.assertLess(text.index("raid r2"), text.index("parties"))
        self.assertEqual(text.count("paused"), 1)

    def _starred_sidebar(self):
        parties = [dict(party, starred=party["name"] == "b") for party in _VIEWS_BOARD["parties"]]
        return json.loads(_render(dict(_VIEWS_BOARD, parties=parties), "", "sidebar", "tree"))

    def test_sidebar_starred_group_sits_before_raids_and_keeps_the_party_in_its_raids(self):
        tree = self._starred_sidebar()
        headings = [node["text"] for node in _walk(tree, []) if node["tag"] == "h3"]
        self.assertEqual(headings[0], "★ starred")
        stars = [node for node in _walk(tree, []) if node["className"] == "sidebar-star"]
        self.assertEqual(len(stars), 3)
        links = [node["text"] for node in _walk(tree, []) if node["tag"] == "a"]
        self.assertEqual(links.count("b"), 3)

    def test_sidebar_has_no_starred_group_without_stars(self):
        tree = json.loads(_render(_VIEWS_BOARD, "", "sidebar", "tree"))
        headings = [node["text"] for node in _walk(tree, []) if node["tag"] == "h3"]
        self.assertNotIn("★ starred", headings)

    def test_sidebar_has_a_parties_heading_and_no_solo_group_heading(self):
        tree = json.loads(_render(_VIEWS_BOARD, "", "sidebar", "tree"))
        headings = [node["text"] for node in _walk(tree, []) if node["tag"] == "h3"]
        self.assertIn("parties", headings)
        self.assertNotIn("solo", headings)

    def test_sidebar_lists_a_party_in_two_raids_twice_and_solo_once(self):
        tree = json.loads(_render(_VIEWS_BOARD, "", "sidebar", "tree"))
        links = []

        def walk(node):
            if node["tag"] == "a":
                links.append(node["text"])
            for child in node["children"]:
                walk(child)

        walk(tree)
        self.assertEqual(links.count("b"), 2)
        self.assertEqual(links.count("a"), 1)
        self.assertEqual(links.count("d"), 1)

    def test_sidebar_counts(self):
        board = dict(
            _VIEWS_BOARD,
            ideas=[{}, {}],
            adventurers=[{"state": "active"}, {"state": "done"}],
            solo_players=[{}, {}],
            new_notice_count=3,
            triage=dict(_BOARD["triage"], ideas=[{}, {}], asks=[{}]),
            officer=dict(_BOARD["officer"], act_now={"rows": [{}], "more": 2}, revive={"rows": [{}], "more": 0}),
        )
        text = _render(board, "", "sidebar", "text")
        self.assertIn("ideas (2)", text)
        self.assertIn("triage (3)", text)
        self.assertIn("officer (4)", text)
        self.assertIn("adventurers (1)", text)
        self.assertIn("solo players (2)", text)
        self.assertIn("overview (3 new)", text)
        order = [
            "today",
            "dungeons",
            "adventurers (1)",
            "solo players (2)",
            "ideas (2)",
            "quest board",
            "officer (4)",
            "triage (3)",
            "overview (3 new)",
        ]
        positions = [text.index(label) for label in order]
        self.assertEqual(positions, sorted(positions))

    def test_needs_you_counts_above_zero_are_pills_by_type_and_zeros_are_hidden(self):
        board = dict(_VIEWS_BOARD, asks=[{"party": "a"}], ready_for_you=[], blocked=[{}, {}])
        nodes = _walk(json.loads(_render(board, "", "sidebar", "tree")), [])
        pairs = [(node["text"], node["className"]) for node in nodes]
        for pair in (
            ("1 ask", "pill needs-asks"),
            ("2 blocked", "pill needs-blocked"),
        ):
            with self.subTest(pair=pair):
                self.assertIn(pair, pairs)
        texts = [text for text, _ in pairs]
        self.assertNotIn("0 ready", texts)
        self.assertNotIn("0 context high", texts)

    def test_today_is_the_default_for_empty_and_unknown_hashes(self):
        expected = _PANE_IDS - {
            "revive-starred",
            "stopped-sessions",
            "asks",
            "done-adventurers",
            "ready-for-you",
            "ready-for-review",
            "merge-queues",
            "answered-asks",
        }
        for hash_value in ("", "#nonsense", "#needs-you", "#party", "#party/"):
            with self.subTest(hash=hash_value):
                self.assertEqual(self._hidden(hash_value), expected)

    def test_party_view_hides_every_section_it_does_not_list(self):
        self.assertEqual(
            self._hidden("#party/a"),
            _PANE_IDS - {"asks", "merge-queues", "progress", "daily-tasks", "parties", "memory"},
        )

    def test_state_filter_shows_only_in_views_with_pr_lists(self):
        for hash_value, hidden in (
            ("", True),
            ("#activity", True),
            ("#ideas", True),
            ("#overview", True),
            ("#party/a", False),
            ("#raid/r", False),
            ("#adventurers", False),
            ("#quests", False),
            ("#triage", True),
            ("#officer", True),
        ):
            with self.subTest(hash=hash_value):
                ids = json.loads(_render(_VIEWS_BOARD, hash_value, "asks", "hidden"))
                self.assertEqual("pr-filter" in ids, hidden)

    def test_other_views_hide_their_complement(self):
        shown = {
            "#adventurers": {"adventurers", "health-jobs"},
            "#solo-players": {"solo-players"},
            "#ideas": {"ideas"},
            "#quests": {"quest-board"},
            "#triage": {"triage"},
            "#officer": {"officer"},
            "#dungeons": {"dungeons"},
            "#activity": {"guild-tasks", "activity-chart"},
            "#overview": {"notices", "raids", "drift", "projects", "realm"},
            "#raid/r": {"asks", "merge-queues", "progress", "daily-tasks", "parties", "memory"},
        }
        for hash_value, ids in shown.items():
            with self.subTest(hash=hash_value):
                self.assertEqual(self._hidden(hash_value), _PANE_IDS - ids)


def _state_party(name, raids, status, **extra):
    party = _party(name, raids)
    party["status"] = {"name": status, "label": status}
    party["remaining"] = {"all_done": False, "pending": 2, "extra_prs": 0, "quests": []}
    party.update(extra)
    return party


def _walk(node, found):
    found.append(node)
    for child in node["children"]:
        _walk(child, found)
    return found


_STATE_BOARD = dict(
    _BOARD,
    raids=[{"name": "r", "members": ["w", "q", "k"], "paused": False}],
    parties=[
        _state_party("w", ["r"], "working"),
        _state_party("q", ["r"], "queued", stopped_without_report=True),
        _state_party("k", ["r"], "waiting-ask"),
        _state_party("p", [], "waiting-permission"),
        _state_party("i", [], "idle"),
        _state_party("sa", [], "waiting-sub-agents"),
        _state_party("lm", [], "waiting-limit"),
        dict(
            _state_party("pk", [], "parked"), status={"name": "parked", "label": "parked 3h", "detail": "legal answer"}
        ),
        _state_party("h", [], "idle", ctx={"pct": 80, "threshold": 70, "source": "configured", "high": True}),
    ],
    asks=[{"party": "k"}, {"party": "k"}],
)


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebSidebarStateTests(unittest.TestCase):
    def _nodes(self):
        return _walk(json.loads(_render(_STATE_BOARD, "", "sidebar", "tree")), [])

    def _text(self):
        return _render(_STATE_BOARD, "", "sidebar", "text")

    def test_party_rows_carry_a_status_badge_class(self):
        classes = [node["className"] for node in self._nodes()]
        for name in (
            "working",
            "queued",
            "waiting-ask",
            "waiting-permission",
            "idle",
            "waiting-sub-agents",
            "waiting-limit",
        ):
            with self.subTest(status=name):
                self.assertIn("status-badge status-" + name, classes)

    def test_parked_row_shows_the_reason_with_a_title(self):
        details = [node for node in self._nodes() if node["className"] == "status-detail"]
        self.assertEqual([node["text"] for node in details], ["legal answer"])

    def test_ask_count_is_plain_text_only_for_parties_with_asks(self):
        nodes = self._nodes()
        self.assertEqual([node["text"] for node in nodes if node["text"].endswith(" asks")], ["2 asks", "2 asks"])
        self.assertEqual([node for node in nodes if node["className"] == "pill ask-count"], [])

    def test_stopped_without_report_pill(self):
        pills = [node for node in self._nodes() if node["className"] == "pill stopped-without-report"]
        self.assertEqual(len(pills), 1)

    def test_left_work_badge(self):
        self.assertIn("2 left", self._text())

    def test_parties_sort_by_attention_inside_a_group(self):
        text = self._text()
        self.assertLess(text.index("waiting-ask"), text.index("working"))
        self.assertLess(text.index("working"), text.index("queued"))

    def test_waiting_sub_agents_sorts_before_unlisted_idle(self):
        links = [node["text"] for node in self._nodes() if node["tag"] == "a" and node["text"] in ("sa", "i", "pk")]
        self.assertEqual(links, ["sa", "pk", "i"])

    def test_solo_group_puts_permission_then_context_high_before_the_rest(self):
        links = [node["text"] for node in self._nodes() if node["tag"] == "a" and node["text"] in ("p", "i", "h")]
        self.assertEqual(links, ["p", "h", "i"])

    def test_raid_header_shows_worst_member_state(self):
        header = [
            node
            for node in self._nodes()
            if node["tag"] == "h3" and "raid r" in "".join(c["text"] for c in node["children"])
        ]
        badges = [c for c in _walk(header[0], []) if c["className"].startswith("status-badge")]
        self.assertEqual([b["className"] for b in badges], ["status-badge status-waiting-ask"])


_DATED = "created 2020-01-01 10:00 \u00b7 updated 2020-01-02 10:00"


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebBadgeDietTests(unittest.TestCase):
    def _summary(self, party_name):
        tree = json.loads(_render(_STATE_BOARD, "#party/" + party_name, "parties", "tree"))
        return [node for node in _walk(tree, []) if node["tag"] == "summary"][0]

    def test_party_row_has_one_status_pill_and_counts_as_muted_text(self):
        summary = self._summary("w")
        nodes = _walk(summary, [])
        self.assertEqual(
            [node["className"] for node in nodes if node["className"].startswith(("pill", "status-badge"))],
            ["status-badge status-working"],
        )
        facts = [node for node in nodes if node["className"] == "inline-facts muted"]
        self.assertEqual(len(facts), 1)
        self.assertIn("2 left", "".join(child["text"] for child in facts[0]["children"]))
        self.assertIn(" \u00b7 ", [child["text"] for child in facts[0]["children"]])

    def test_row_shows_a_relative_age_with_the_absolute_dates_in_title(self):
        board = dict(_STATE_BOARD, parties=[dict(_state_party("w", [], "working"), dates=_DATED)])
        tree = json.loads(_render(board, "#party/w", "parties", "tree"))
        origin = [node for node in _walk(tree, []) if node["text"].startswith("updated ")]
        self.assertEqual(len(origin), 1)
        self.assertRegex(origin[0]["text"], r"^updated \d+d ago")
        self.assertNotIn("2020", origin[0]["text"])
        self.assertIn(_DATED, origin[0]["title"])


if __name__ == "__main__":
    unittest.main()
