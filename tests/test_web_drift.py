import json
import re
import shutil
import unittest

from guild import context, db, paths, timeutil
from guild.commands import board as board_commands
from tests import node_harness, web_sources
from tests.fake_tmux import NoTmux
from tests.test_party_drift import PartyDriftTestCase

_APP_JS_PATH = web_sources.WEB_DIR / "app.js"
_APP_JS = web_sources.page_js("app.js")


class WebDriftModelTests(PartyDriftTestCase):
    def _model(self):
        conn = db.connect(paths.db_path())
        ctx = context.RunContext(
            conn,
            None,
            None,
            timeutil.utcnow(),
            None,
            paths.claude_sessions_dir(),
            paths.projects_config_dir(),
            paths.state_dir(),
        )
        model = board_commands.board_model(ctx, NoTmux())
        conn.close()
        return model

    def _parties(self, model):
        return {party["name"]: party for party in model["parties"]}

    def test_board_findings_carry_the_owning_party(self):
        self._record_cards([self._card("DEMO-90", "new")])
        self._start_task()
        findings = self._model()["drift"][0]["findings"]["task started, card not started"]
        self.assertEqual([finding["party"] for finding in findings], ["alpha"])
        self.assertIn("move DEMO-90 to In Progress", findings[0]["text"])

    def test_finding_without_a_party_carries_none(self):
        self._record_cards([self._card("DEMO-90", "done", status="Done")])
        findings = self._model()["drift"][0]["findings"]["tracker and SDD disagree"]
        self.assertEqual([finding["party"] for finding in findings], [None])

    def test_party_card_lists_its_own_drift_only(self):
        self._record_cards([self._card("DEMO-90", "new")])
        self._start_task()
        parties = self._parties(self._model())
        self.assertEqual(len(parties["alpha"]["drift"]["findings"]), 1)
        self.assertEqual(parties["alpha"]["drift"]["more"], 0)
        self.assertEqual(parties["beta"]["drift"], {"findings": [], "more": 0})

    def test_party_card_drift_is_capped_with_a_more_count(self):
        self._record_cards([self._card("DEMO-90", "new")])
        for number in range(1, 8):
            self._track_pr(number, "wave9", "T01")
        drift = self._parties(self._model())["alpha"]["drift"]
        self.assertEqual((len(drift["findings"]), drift["more"]), (5, 2))


class WebDriftScriptTests(unittest.TestCase):
    def test_drift_follows_the_party_and_raid_filters(self):
        self.assertIn("drift: filterDriftByParties(data.drift, [state.partyFilter])", _APP_JS)
        self.assertIn("drift: filterDriftByParties(data.drift, members)", _APP_JS)
        self.assertIn("finding.party !== null && parties.indexOf(finding.party) !== -1", _APP_JS)

    def test_party_card_renders_its_drift_with_a_more_line(self):
        self.assertIn("renderPartyDrift(party.drift)", _APP_JS)
        self.assertIn('partyDrift.more + " more"', _APP_JS)

    def test_renders_finding_text(self):
        self.assertTrue(re.search(r'textEl\("li", finding\.text\)', _APP_JS))


_HARNESS_NAME = "web_drift_harness.js"


def _view_hash(party_filter, raid_filter):
    if party_filter != "all":
        return "#party/" + party_filter
    if raid_filter != "all":
        return "#raid/" + raid_filter
    return ""


def _render(board, party_filter, raid_filter, out_id, mode):
    return _render_at(board, _view_hash(party_filter, raid_filter), out_id, mode)


def _render_at(board, view_hash, out_id, mode, **extra):
    return node_harness.request(
        _HARNESS_NAME,
        dict(
            {
                "src": str(_APP_JS_PATH),
                "data": board,
                "hash": view_hash,
                "outId": out_id,
                "mode": mode,
            },
            **extra,
        ),
    )


def _project(name):
    return {
        "name": name,
        "max_open_prs": None,
        "open_prs": 0,
        "wait": None,
        "hot_files": [],
        "finding_classes": [],
        "freshness": {},
    }


_MISSING = object()
_BOARD = {
    "generated_at": "now",
    "guild_activity": {"days": [], "contributors": []},
    "asks": [],
    "notices": [],
    "ideas": [],
    "exported_ideas": [],
    "adventurers": [],
    "health_jobs": [],
    "solo_players": [],
    "solo_channel": [],
    "solo_pending": [],
    "project_names": [],
    "bases": [],
    "memory": [],
    "blocked": [],
    "merge_queues": [],
    "ready_for_you": [],
    "ready_for_review": [],
    "projects": [],
    "quest_boards": [],
    "officer": {
        "cap": 5,
        "act_now": {"rows": [], "more": 0},
        "revive": {"rows": [], "more": 0},
        "finish": {"rows": [], "more": 0},
        "close": {"rows": [], "more": 0},
        "drop": {"rows": [], "more": 0},
        "pendings": {"rows": [], "more": 0},
        "keeps": [],
        "resolved": [],
    },
    "triage": {"days": 14, "parties": [], "quests": [], "ideas": [], "adventurers": [], "asks": []},
    "dungeons": [],
    "dungeon_suggestions": [],
    "realm": None,
    "new_notice_count": 0,
    "raids": [{"name": "r", "members": ["c"]}],
    "parties": [
        {
            "name": name,
            "raids": [],
            "quests": [],
            "prs": [],
            "claims": [],
            "state": "active",
            "generation": 1,
            "reason": None,
            "goal": None,
            "done_when": None,
            "parked": None,
            "from_adventurer": None,
            "dates": "created 2026-10-24 10:00",
            "status": {"name": "idle", "label": "idle"},
            "remaining": {"all_done": True, "quests": [], "active": 0, "blocked": 0, "queued": 0},
            "quest_order": None,
            "work": {"dungeons": [], "loot": None},
            "ctx": None,
            "resume_command": None,
            "caps": None,
            "drift": {"findings": [], "more": 0},
            "leader_session_name": None,
            "leader_session_id": None,
            "waits": [],
            "recap": None,
            "ideas": [],
            "followups": [],
            "outputs": {"dir": "/out/acme/" + name, "files": []},
            "daily_tasks": [],
            "blocked_groups": [],
            "tmux_windows": [],
        }
        for name in ("a", "c")
    ],
    "drift": [
        {
            "project": "p",
            "scope": "scope: x",
            "findings": {
                "rule1": [{"text": "FA", "party": "a"}, {"text": "FC", "party": "c"}, {"text": "FN", "party": None}],
                "rule2": [{"text": "FC2", "party": "c"}],
            },
        }
    ],
}


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebDriftBehaviorTests(unittest.TestCase):
    def _rendered(self, party_filter, raid_filter):
        result = _render(_BOARD, party_filter, raid_filter, "drift", "text")
        return result.strip()

    def test_no_filter_shows_every_finding(self):
        self.assertEqual(self._rendered("all", "all"), "drift p scope: x rule1 (3) FA FC FN rule2 (1) FC2")

    def test_party_filter_keeps_only_that_party(self):
        self.assertEqual(self._rendered("a", "all"), "drift p scope: x rule1 (1) FA")

    def test_raid_filter_keeps_member_findings_and_drops_empty_rules(self):
        self.assertEqual(self._rendered("all", "r"), "drift p scope: x rule1 (1) FC rule2 (1) FC2")

    def test_party_without_findings_shows_no_drift(self):
        board = dict(
            _BOARD, drift=[{"project": "p", "scope": "scope: x", "findings": {"rule1": [{"text": "FC", "party": "c"}]}}]
        )
        out = _render(board, "a", "all", "drift", "text").strip()
        self.assertEqual(out, "drift p scope: x no drift")

    def _leader_text(self, name, session_id):
        party = dict(_BOARD["parties"][0], leader_session_name=name, leader_session_id=session_id)
        out = _render(dict(_BOARD, parties=[party]), "all", "all", "parties", "text")
        return out

    def test_party_without_session_name_shows_unnamed_session(self):
        self.assertIn("unnamed session abcdef12", self._leader_text(None, "abcdef1234567890"))

    def test_party_without_any_leader_shows_no_leader(self):
        self.assertIn("no leader", self._leader_text(None, None))

    def test_party_with_session_name_shows_the_name(self):
        out = self._leader_text("main-window", "abcdef1234567890")
        self.assertIn("main-window", out)
        self.assertNotIn("unnamed session", out)

    def test_party_filter_renders_a_board_with_a_merge_queue(self):
        entry = {
            "ref": "o/r#1",
            "repo": "o/r",
            "number": 1,
            "party": "a",
            "task": "q/T1",
            "lifecycle": "ready",
            "branch": "b",
            "checks_failing": 0,
            "checks_passing": 1,
            "checks_pending": 0,
            "labels": [],
            "url": "https://example.test/1",
            "position": 1,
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
        queue = {
            "head": None,
            "scope": "party:a",
            "synced_at": "now",
            "synced_label": "synced now",
            "main": [],
            "queue": [entry],
        }
        board = dict(_BOARD, merge_queues=[queue])
        out = _render(board, "a", "all", "drift", "text").strip()
        self.assertEqual(out, "drift p scope: x rule1 (1) FA")


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebQueueBlockBehaviorTests(unittest.TestCase):
    def _queue_text(self, blocked_external):
        return _render(self._queue_board(blocked_external), "all", "all", "merge-queues", "text")

    def _queue_board(self, blocked_external):
        labels = [] if blocked_external in (None, _MISSING) else ["blocked-external"]
        entry = {
            "ref": "o/r#1",
            "repo": "o/r",
            "number": 1,
            "party": "a",
            "task": "q/T1",
            "lifecycle": "ready",
            "branch": "b",
            "checks_failing": 0,
            "checks_passing": 1,
            "checks_pending": 0,
            "labels": labels,
            "url": "https://example.test/1",
            "position": 1,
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
        if blocked_external is not _MISSING:
            entry["blocked_external"] = blocked_external
        queue = {
            "head": None,
            "scope": "party:a",
            "synced_at": "now",
            "synced_label": "synced now",
            "main": [],
            "queue": [entry],
        }
        return dict(_BOARD, merge_queues=[queue])

    def _menu_tree(self, **extra):
        request = {
            "src": str(_APP_JS_PATH),
            "data": self._queue_board(None),
            "hash": _view_hash("all", "all"),
            "outId": "merge-queues",
            "mode": "tree",
        }
        return json.loads(node_harness.request(_HARNESS_NAME, dict(request, **extra)))

    def test_pr_row_has_no_visible_action_buttons_only_a_menu(self):
        tree = self._menu_tree()
        menus = _find(tree, lambda n: n["className"] == "row-menu")
        self.assertEqual(len(menus), 1)
        menu_labels = [n["text"] for n in _find(menus[0], lambda n: n["tag"] == "button")]
        self.assertEqual(menu_labels, ["Block manually", "Relink", "Untrack"])
        outside = [
            n["text"]
            for n in _find(tree, lambda n: n["tag"] == "button")
            if n["text"] in ("Block manually", "Relink", "Untrack") and n not in _flatten(menus[0])
        ]
        self.assertEqual(outside, [])

    def test_menu_summary_is_labelled_actions(self):
        summary = _find(self._menu_tree(), lambda n: n["tag"] == "summary" and n["text"] == "\u22ef")
        self.assertEqual([n["aria"] for n in summary], ["actions"])

    def test_relink_from_the_menu_opens_its_inputs(self):
        tree = self._menu_tree(actions=[{"click": "Relink"}], token="t")
        placeholders = [n["placeholder"] for n in _find(tree, lambda n: n["tag"] == "input")]
        self.assertEqual(placeholders, ["quest/tid", "card key"])
        self.assertTrue(_find(tree, lambda n: n["tag"] == "button" and n["text"] == "Confirm relink"))

    def test_untrack_opens_a_dialog_and_posts_nothing_until_confirmed(self):
        actions = [{"click": "Untrack"}]
        dialogs = self._menu_tree(actions=actions, token="t", mode="dialogs")
        self.assertEqual(len(_find(dialogs, lambda n: n["tag"] == "dialog" and n["open"])), 1)
        self.assertEqual(self._menu_tree(actions=actions, token="t", mode="posts"), [])

    def test_cancelling_the_untrack_dialog_posts_nothing(self):
        actions = [{"click": "Untrack"}, {"clickDialog": "Cancel"}]
        self.assertEqual(self._menu_tree(actions=actions, token="t", mode="posts"), [])

    def test_confirming_untrack_posts(self):
        actions = [{"click": "Untrack"}, {"clickDialog": "Untrack"}]
        posts = self._menu_tree(actions=actions, token="t", mode="posts")
        self.assertEqual(posts, [["/api/prs/o/r/1/untrack", {}]])

    def _human_board(self, **overrides):
        entry = {
            "ref": "o/r#1",
            "repo": "o/r",
            "number": 1,
            "party": "a",
            "task": "q/T1",
            "lifecycle": "ready",
            "branch": "b",
            "checks_failing": 0,
            "checks_passing": 0,
            "checks_pending": 0,
            "labels": [],
            "url": "https://example.test/1",
            "position": 1,
            "unblocks": 0,
            "blocked_external": None,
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
        entry.update(overrides)
        queue = {
            "head": None,
            "scope": "party:a",
            "synced_at": "now",
            "synced_label": "synced now",
            "main": [],
            "queue": [entry],
        }
        return dict(_BOARD, merge_queues=[queue])

    def _human_text(self, **overrides):
        return _render(self._human_board(**overrides), "all", "all", "merge-queues", "text")

    def _state_pills(self, state):
        tree = json.loads(
            _render(self._human_board(state=state, human_state=state), "all", "all", "merge-queues", "tree")
        )
        return [node["className"] for node in _walk_tree(tree) if node["text"] == state and node["tag"] == "span"]

    def test_ready_state_renders_as_a_pill(self):
        self.assertIn("pill queue-state-ready", self._state_pills("ready"))

    def test_waiting_state_renders_as_a_pill(self):
        self.assertIn("pill queue-state-waiting", self._state_pills("waiting"))

    def test_unseen_comments_offer_the_ack_button(self):
        text = self._human_text(unseen_comments=2, gates=["2 review comments since last read (guild pr ack o/r#1)"])
        self.assertIn("Mark 2 comments read", text)
        self.assertIn("gate: 2 review comments since last read", text)

    def test_single_unseen_comment_is_singular(self):
        self.assertIn("Mark 1 comment read", self._human_text(unseen_comments=1))

    def test_no_unseen_comments_hide_the_ack_button(self):
        self.assertNotIn("comments read", self._human_text(unseen_comments=0))

    def test_ci_pending_entry_shows_pill_and_note(self):
        text = self._human_text(human_state="ready (CI pending)", notes=["CI label run-ci not on the PR"])
        self.assertIn("b ready (CI pending) no checks", text)
        self.assertIn("note: CI label run-ci not on the PR", text)

    def test_blocked_human_state_lists_missing_without_pill(self):
        text = self._human_text(human_state="blocked", human_missing=["1 comment after head"])
        self.assertIn("1 comment after head", text)
        self.assertNotIn("b ready no checks", text)
        self.assertNotIn("(CI pending)", text)

    def test_entry_without_the_field_offers_block_manually(self):
        text = self._queue_text(_MISSING)
        self.assertIn("Block manually", text)
        self.assertNotIn("Unblock", text)

    def test_null_entry_offers_block_manually(self):
        text = self._queue_text(None)
        self.assertIn("Block manually", text)
        self.assertNotIn("Unblock", text)

    def test_queue_entry_offers_relink_and_untrack(self):
        text = self._queue_text(None)
        self.assertIn("Relink", text)
        self.assertIn("Untrack", text)

    def test_blocked_queue_entry_offers_unblock_and_shows_the_reason(self):
        text = self._queue_text("waiting on legal")
        self.assertIn("Unblock", text)
        self.assertIn("waiting on legal", text)
        self.assertIn("blocked: manual", text)
        self.assertNotIn("Block manually", text)


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebMainRowBehaviorTests(unittest.TestCase):
    def _text(self, external):
        row = {"repo": "o/r", "source": "gh", "reason": "checks failing: lint", "external": external}
        queue = {
            "head": None,
            "scope": "party:a",
            "synced_at": "now",
            "synced_label": "synced now",
            "main": [row],
            "queue": [],
        }
        return _render(dict(_BOARD, merge_queues=[queue]), "all", "all", "merge-queues", "text")

    def test_red_main_row_says_fix_before_anything(self):
        text = self._text(None)
        self.assertIn("MAIN RED o/r", text)
        self.assertIn("fix before anything", text)

    def test_billing_blocked_main_row_says_rerun_once_fixed(self):
        text = self._text("billing")
        self.assertIn("MAIN BLOCKED (billing) o/r \u2192 re-run main once billing is fixed", text)
        self.assertNotIn("MAIN RED", text)


def _health_job(**overrides):
    job = {
        "project": "acme",
        "name": "red-main",
        "state": "due",
        "last_done": None,
        "every": "1d",
        "launch": "guild adventurer launch red-main",
    }
    return dict(job, **overrides)


def _party_queue_entry(number, party):
    return {
        "ref": "o/r#{}".format(number),
        "repo": "o/r",
        "number": number,
        "party": party,
        "task": "q/T1",
        "lifecycle": "ready",
        "branch": "b",
        "checks_failing": 0,
        "checks_passing": 1,
        "checks_pending": 0,
        "labels": [],
        "url": "https://example.test/{}".format(number),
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


def _raid_queue_board():
    queue = {
        "head": {"ref": "o/r#1", "url": "https://example.test/1", "party": "a", "task": "q/T1"},
        "scope": "raid:r",
        "synced_at": "now",
        "synced_label": "synced now",
        "main": [],
        "queue": [_party_queue_entry(1, "a"), _party_queue_entry(2, "c"), _party_queue_entry(3, "a")],
    }
    parties = [dict(party, raids=[{"raid": "r"}]) for party in _BOARD["parties"]]
    return dict(_BOARD, merge_queues=[queue], parties=parties, raids=[{"name": "r", "members": ["a", "c"]}])


def _party_tags(view_hash):
    tree = json.loads(_render_at(_raid_queue_board(), view_hash, "merge-queues", "tree"))
    return [
        (node["text"], node["className"])
        for node in _walk_tree(tree)
        if node["text"] in ("a", "c") and node["tag"] == "span"
    ]


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebQueuePartyTagTests(unittest.TestCase):
    def test_raid_view_colors_every_party_and_keeps_one_color_per_party(self):
        tags = _party_tags("#raid/r")
        self.assertEqual([text for text, _ in tags], ["a", "a", "c", "a"])
        self.assertTrue(all(cls.startswith("pill party-pill party-color-") for _, cls in tags))
        self.assertEqual(len({cls for text, cls in tags if text == "a"}), 1)

    def test_party_view_colors_only_the_viewed_party(self):
        tags = _party_tags("#party/c")
        self.assertEqual(tags[0], ("a", "muted"))
        self.assertEqual([cls for text, cls in tags if text == "a"], ["muted", "muted", "muted"])
        self.assertEqual(len([cls for text, cls in tags if text == "c" and cls.startswith("pill party-pill")]), 1)

    def test_party_view_shows_the_whole_raid_queue(self):
        out = _render_at(_raid_queue_board(), "#party/c", "merge-queues", "text")
        for ref in ("o/r#1", "o/r#2", "o/r#3"):
            self.assertIn(ref, out)


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebHealthJobBehaviorTests(unittest.TestCase):
    def _text(self, jobs, party_filter="all"):
        return _render(dict(_BOARD, health_jobs=jobs), party_filter, "all", "health-jobs", "text")

    def test_due_job_shows_the_launch_command(self):
        out = self._text([_health_job()])
        for expected in ("red-main", "due", "acme", "guild adventurer launch red-main", "never"):
            self.assertIn(expected, out)

    def test_running_job_shows_running_without_launch_command(self):
        out = self._text([_health_job(state="running")])
        self.assertIn("running", out)
        self.assertNotIn("guild adventurer launch", out)

    def test_ok_job_is_hidden(self):
        self.assertEqual(self._text([_health_job(state="ok", last_done="2026-10-23T00:00:00+00:00")]), "")

    def test_jobs_survive_the_party_filter(self):
        self.assertIn("red-main", self._text([_health_job()], "a"))

    def test_there_is_no_launch_post_from_the_web(self):
        self.assertNotIn("/api/health", _APP_JS)


def _solo_player(**overrides):
    player = {
        "project": "acme",
        "repo": "acme/app",
        "job": "red-main",
        "class": "cleric",
        "name": "mender",
        "health_job": "red-main-acme-app",
        "trigger": "main red: checks failing: lint",
        "schedule": "main-red",
        "state": "due",
        "last_done": None,
        "last_pending": None,
        "launch": "guild solo launch acme/app red-main",
        "waits_on": [],
        "stalled_adventurer": None,
        "retry_after": "4h",
        "retry_at": None,
        "next_run_at": None,
        "runs": [],
        "to_merge": [],
    }
    return dict(player, **overrides)


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebSoloPlayerBehaviorTests(unittest.TestCase):
    def _text(self, players, party_filter="all"):
        return _render(dict(_BOARD, solo_players=players), party_filter, "all", "solo-players", "text")

    def test_due_player_shows_class_trigger_and_launch_command(self):
        out = self._text([_solo_player()])
        for expected in ("mender", "cleric", "acme/app", "due", "main red: checks failing: lint", "never", "none"):
            self.assertIn(expected, out)
        self.assertIn("guild solo launch acme/app red-main", out)

    def test_player_shows_its_schedule(self):
        out = self._text([_solo_player(schedule="every 7d", trigger=None, state="idle")])
        self.assertIn("on every 7d", out)

    def test_idle_player_shows_no_trigger_and_launch_command(self):
        out = self._text([_solo_player(trigger=None, state="idle")])
        self.assertIn("no trigger", out)
        self.assertIn("guild solo launch acme/app red-main", out)

    def test_running_and_cooling_players_hide_the_launch_command(self):
        for state in ("running", "cooling"):
            out = self._text(
                [_solo_player(state=state, last_done="2026-11-01T00:00:00+00:00", last_pending="none left")]
            )
            self.assertIn(state, out)
            self.assertIn("none left", out)
            self.assertNotIn("guild solo launch", out)

    def test_fixing_player_shows_what_it_waits_on_without_launch_command(self):
        out = self._text([_solo_player(state="fixing", waits_on=["acme/app#12"])])
        self.assertIn("fixing", out)
        self.assertIn("fixing: waits on acme/app#12", out)
        self.assertNotIn("guild solo launch", out)

    def test_stalled_player_shows_the_dismiss_hint_without_launch_command(self):
        out = self._text([_solo_player(state="stalled", stalled_adventurer=7)])
        self.assertIn("stalled: session gone, run guild adventurer dismiss 7", out)
        self.assertNotIn("guild solo launch", out)

    def test_to_merge_lists_each_ready_pr_with_its_title(self):
        entries = [
            {"ref": "acme/app#1", "repo": "acme/app", "title": "Bump x", "url": "https://github.com/acme/app/pull/1"},
            {"ref": "acme/app#2", "repo": "acme/app", "title": "Bump y", "url": "https://github.com/acme/app/pull/2"},
        ]
        out = self._text([_solo_player(job="dependabot", to_merge=entries)])
        for expected in ("to merge", "acme/app#1", "Bump x", "acme/app#2", "Bump y"):
            self.assertIn(expected, out)

    def test_to_merge_is_absent_when_the_list_is_empty(self):
        self.assertNotIn("to merge", self._text([_solo_player(job="dependabot")]))

    def test_paused_player_shows_state_and_the_resume_command(self):
        out = self._text([_solo_player(state="paused", launch="guild solo resume acme/app red-main")])
        self.assertIn("paused", out)
        self.assertIn("guild solo resume acme/app red-main", out)

    def test_backing_off_player_shows_the_retry_time(self):
        stamp = "2026-11-02T10:00:00+00:00"
        out = self._text([_solo_player(state="cooling", retry_at=stamp, next_run_at=stamp)])
        self.assertIn("cooling: same trigger", out)
        self.assertRegex(out, r"retry after 4h \S next run \d{4}-\d{2}-\d{2} \d{2}:\d{2}")
        self.assertNotIn("guild solo launch", out)

    def test_due_player_runs_on_the_next_tick(self):
        self.assertIn("next run next tick", self._text([_solo_player()]))

    def test_idle_trigger_driven_player_has_no_next_run(self):
        self.assertIn("next run none", self._text([_solo_player(state="idle", trigger=None)]))

    def test_every_player_has_no_retry_wait(self):
        self.assertNotIn("retry after", self._text([_solo_player(retry_after=None, schedule="every 2h")]))

    def _channel_text(self, channel, players):
        return _render(dict(_BOARD, solo_players=players, solo_channel=channel), "all", "all", "solo-players", "text")

    def test_channel_feed_shows_time_name_class_and_text(self):
        message = {
            "ts": "2026-11-02T09:30:00+00:00",
            "name": "mender",
            "class": "cleric",
            "project": "acme",
            "text": "fix PR ready",
        }
        out = self._channel_text([message], [_solo_player()])
        for expected in ("mender", "cleric", "fix PR ready"):
            self.assertIn(expected, out)

    def test_empty_channel_shows_heading_and_placeholder(self):
        out = self._channel_text([], [_solo_player()])
        self.assertIn("channel", out)
        self.assertIn("no messages yet", out)

    def test_filled_channel_has_no_placeholder(self):
        message = {"ts": "2026-11-02T09:30:00+00:00", "name": "mender", "class": "", "project": "acme", "text": "hi"}
        self.assertNotIn("no messages yet", self._channel_text([message], [_solo_player()]))

    def test_dates_use_the_short_local_format(self):
        message = {"ts": "2026-11-02T09:30:00+00:00", "name": "mender", "class": "", "project": "acme", "text": "hi"}
        run = {
            "started_at": "2026-11-02T08:00:00+00:00",
            "done_at": None,
            "state": "running",
            "duration": None,
            "pending": None,
            "prs": [],
        }
        player = _solo_player(
            last_done="2026-11-01T10:00:00+00:00", next_run_at="2026-11-02T10:00:00+00:00", state="cooling", runs=[run]
        )
        out = self._channel_text([message], [player])
        self.assertNotIn("+00:00", out)
        self.assertNotRegex(out, r"\d{4}-\d{2}-\d{2}T")
        self.assertGreaterEqual(len(re.findall(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", out)), 4)

    def test_channel_text_stays_literal(self):
        message = {
            "ts": "t",
            "name": "mender",
            "class": "cleric",
            "project": "acme",
            "text": "<img src=x onerror=alert(1)>",
        }
        board = dict(_BOARD, solo_players=[_solo_player()], solo_channel=[message])
        tree = _render(board, "all", "all", "solo-players", "tree")
        self.assertIn("<img src=x onerror=alert(1)>", tree)
        self.assertNotIn('"tag":"img"', tree)

    def test_channel_has_no_input(self):
        message = {"ts": "t", "name": "mender", "class": "cleric", "project": "acme", "text": "hi"}
        board = dict(_BOARD, solo_players=[_solo_player()], solo_channel=[message])
        tree = _render(board, "all", "all", "solo-players", "tree")
        self.assertNotIn('"tag":"input"', tree)
        self.assertNotIn('"tag":"textarea"', tree)

    def test_runs_render_in_a_details_with_literal_pending(self):
        run = {
            "started_at": "2026-11-02T08:00:00+00:00",
            "done_at": "2026-11-02T08:20:00+00:00",
            "state": "done",
            "duration": 1200,
            "pending": "<img src=x onerror=alert(1)>",
            "prs": [{"ref": "acme/app#7", "lifecycle": "converging"}, {"ref": "acme/app#9", "lifecycle": "ready"}],
        }
        running = {
            "started_at": "2026-11-02T09:00:00+00:00",
            "done_at": None,
            "state": "running",
            "duration": None,
            "pending": None,
            "prs": [],
        }
        board = dict(_BOARD, solo_players=[_solo_player(runs=[running, run])])
        tree = _render(board, "all", "all", "solo-players", "tree")
        self.assertIn('"tag":"details"', tree)
        self.assertIn("<img src=x onerror=alert(1)>", tree)
        self.assertNotIn('"tag":"img"', tree)
        text = _render(board, "all", "all", "solo-players", "text")
        for expected in ("runs", "running", "done", "20m", "PRs: acme/app#7 converging, acme/app#9 ready"):
            self.assertIn(expected, text)

    def test_player_without_runs_has_no_details(self):
        tree = _render(dict(_BOARD, solo_players=[_solo_player()]), "all", "all", "solo-players", "tree")
        self.assertNotIn('"tag":"details"', tree)

    def test_no_players_render_nothing(self):
        self.assertEqual(self._text([]), "")

    def test_players_survive_the_party_filter(self):
        self.assertIn("mender", self._text([_solo_player()], "a"))


def _walk_tree(node):
    nodes = [node]
    for child in node["children"]:
        nodes.extend(_walk_tree(child))
    return nodes


def _two_project_board():
    players = [
        _solo_player(project="acme", name="mender"),
        _solo_player(project="acme", name="dep", job="dependabot"),
        _solo_player(project="zeta", name="zed", repo="zeta/app"),
    ]
    channel = [
        {"ts": "t", "name": "zed", "class": "", "text": "zeta said", "project": "zeta"},
        {"ts": "t", "name": "mender", "class": "", "text": "acme said", "project": "acme"},
    ]
    return dict(_BOARD, solo_players=players, solo_channel=channel, project_names=["acme", "idle", "zeta"])


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebSoloByProjectTests(unittest.TestCase):
    def _text(self, view_hash):
        return _render_at(_two_project_board(), view_hash, "solo-players", "text")

    def test_bare_view_selects_the_first_project_alphabetically(self):
        out = self._text("#solo-players")
        self.assertIn("acme said", out)
        self.assertIn("mender", out)
        self.assertNotIn("zeta said", out)
        self.assertNotIn("zed", out)

    def _tabs(self, view_hash, board):
        tree = json.loads(_render_at(board, view_hash, "solo-players", "tree"))
        nodes = _walk_tree(tree)
        bar = [node for node in nodes if node["attrs"].get("role") == "tablist"]
        self.assertEqual(len(bar), 1)
        return [(tab["text"], tab["attrs"]["aria-selected"]) for tab in bar[0]["children"]]

    def test_one_tab_per_project_with_the_current_selected(self):
        self.assertEqual(self._tabs("#solo-players/zeta", _two_project_board()), [("acme", "false"), ("zeta", "true")])

    def test_bare_view_marks_the_first_tab_selected(self):
        self.assertEqual(self._tabs("#solo-players", _two_project_board()), [("acme", "true"), ("zeta", "false")])

    def test_tab_bar_shows_with_a_single_project(self):
        board = dict(_two_project_board(), solo_players=[_solo_player()])
        self.assertEqual(self._tabs("#solo-players", board), [("acme", "true")])

    def test_clicking_a_tab_sets_the_hash(self):
        request = {
            "src": str(_APP_JS_PATH),
            "data": _two_project_board(),
            "hash": "#solo-players",
            "outId": "solo-players",
            "mode": "hash",
            "click": "zeta",
        }
        self.assertEqual(node_harness.request(_HARNESS_NAME, request), "#solo-players/zeta")

    def test_channel_comes_after_the_players(self):
        out = self._text("#solo-players/acme")
        self.assertLess(out.index("mender"), out.index("channel"))
        self.assertLess(out.index("channel"), out.index("acme said"))

    def test_project_view_renders_only_that_project(self):
        out = self._text("#solo-players/zeta")
        self.assertIn("zeta said", out)
        self.assertIn("zed", out)
        self.assertNotIn("acme said", out)
        self.assertNotIn("mender", out)

    def test_project_without_messages_shows_the_placeholder(self):
        board = _two_project_board()
        board["solo_channel"] = [message for message in board["solo_channel"] if message["project"] == "zeta"]
        out = _render_at(board, "#solo-players/acme", "solo-players", "text")
        self.assertIn("no messages yet", out)
        self.assertNotIn("zeta said", out)

    def _solo_menu(self, view_hash):
        tree = json.loads(_render_at(_two_project_board(), view_hash, "sidebar", "tree"))
        menu = [node for node in _walk_tree(tree) if node["tag"] == "details"]
        self.assertEqual(len(menu), 1)
        return menu[0]

    def test_solo_menu_is_collapsed_by_default(self):
        menu = self._solo_menu("#solo-players")
        self.assertFalse(menu["open"])
        self.assertEqual(menu["children"][0]["tag"], "summary")
        self.assertEqual(menu["children"][0]["children"][0]["text"], "solo players (3)")

    def test_solo_menu_opens_when_the_hash_names_a_project(self):
        self.assertTrue(self._solo_menu("#solo-players/zeta")["open"])

    def _menu_open_after(self, steps):
        request = {
            "src": str(_APP_JS_PATH),
            "data": _two_project_board(),
            "hash": "#solo-players/acme",
            "outId": "sidebar",
            "mode": "tree",
            "steps": steps,
        }
        tree = json.loads(node_harness.request(_HARNESS_NAME, request))
        return [node for node in _walk_tree(tree) if node["tag"] == "details"][0]["open"]

    def test_menu_opens_on_the_first_render_of_a_project_hash(self):
        self.assertTrue(self._menu_open_after([]))

    def test_closed_menu_stays_closed_on_a_poll_with_the_same_hash(self):
        self.assertFalse(self._menu_open_after(["close-details", "poll"]))

    def test_navigating_to_another_project_reopens_the_menu(self):
        self.assertTrue(self._menu_open_after(["close-details", "poll", "#solo-players/zeta"]))

    def test_sidebar_lists_only_projects_with_players(self):
        tree = _render_at(_two_project_board(), "#solo-players", "sidebar", "tree")
        text = _render_at(_two_project_board(), "#solo-players", "sidebar", "text")
        self.assertIn("solo players (3)", text)
        self.assertIn("acme (2)", text)
        self.assertIn("zeta (1)", text)
        self.assertNotIn("idle (", text)
        self.assertIn(
            '"tag":"a","className":"","type":"","value":"all","placeholder":"","title":"","text":"acme (2)"', tree
        )

    def test_project_view_shows_the_solo_players_section(self):
        hidden = json.loads(_render_at(_two_project_board(), "#solo-players/acme", "x", "hidden"))
        self.assertNotIn("solo-players", hidden)
        self.assertIn("adventurers", hidden)

    def test_project_text_stays_literal(self):
        board = _two_project_board()
        board["solo_channel"][0]["text"] = "<img src=x onerror=alert(1)>"
        tree = _render_at(board, "#solo-players/zeta", "solo-players", "tree")
        self.assertIn("<img src=x onerror=alert(1)>", tree)
        self.assertNotIn('"tag":"img"', tree)


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebBasesBehaviorTests(unittest.TestCase):
    def _tree(self, bases):
        return json.loads(_render(dict(_BOARD, bases=bases), "all", "all", "bases", "tree"))

    def _pills(self, bases):
        tree = self._tree(bases)
        return [
            (line["children"][0]["className"], line["children"][0]["text"])
            for line in tree["children"][0]["children"][1:]
        ]

    def test_behind_repo_shows_a_warning_pill_and_up_to_date_stays_quiet(self):
        bases = [
            {
                "repo": "o/a",
                "base": "main",
                "behind": 2,
                "ahead": 0,
                "warn": True,
                "text": "o/a main: 2 behind (never fetched)",
            },
            {
                "repo": "o/b",
                "base": "main",
                "behind": 0,
                "ahead": 0,
                "warn": False,
                "text": "o/b main: up to date (fetched 1m ago)",
            },
        ]
        self.assertEqual(
            self._pills(bases),
            [
                ("pill res-warn", "o/a main: 2 behind (never fetched)"),
                ("muted", "o/b main: up to date (fetched 1m ago)"),
            ],
        )

    def test_each_base_has_a_pause_or_resume_button(self):
        bases = [
            {
                "repo": "o/a",
                "base": "main",
                "behind": 0,
                "ahead": 0,
                "paused": False,
                "warn": False,
                "text": "o/a main: up to date",
            },
            {
                "repo": "o/b",
                "base": None,
                "behind": None,
                "ahead": None,
                "paused": True,
                "warn": False,
                "text": "o/b: paused",
            },
        ]
        lines = self._tree(bases)["children"][0]["children"][1:]
        self.assertEqual(
            [(line["children"][0]["className"], line["children"][1]["text"]) for line in lines],
            [("muted", "pause"), ("pill lifecycle-blocked-external", "resume")],
        )

    def test_bases_collapse_to_a_summary_line_over_a_details_list(self):
        bases = [
            {"repo": "o/a", "paused": False, "warn": True, "text": "o/a main: 2 behind"},
            {"repo": "o/b", "paused": False, "warn": False, "text": "o/b main: up to date"},
            {"repo": "o/c", "paused": False, "warn": False, "text": "o/c main: up to date"},
        ]
        details = self._tree(bases)["children"][0]
        self.assertEqual(details["tag"], "details")
        self.assertFalse(details["open"])
        self.assertEqual(details["children"][0]["tag"], "summary")
        self.assertEqual(details["children"][0]["text"], "3 bases · 1 behind")
        self.assertIn("bases-warn", details["children"][0]["className"])
        self.assertEqual(len(details["children"]), 4)

    def test_all_fine_summary_is_muted_without_a_behind_count(self):
        bases = [{"repo": "o/b", "paused": False, "warn": False, "text": "o/b main: up to date"}]
        summary = self._tree(bases)["children"][0]["children"][0]
        self.assertEqual(summary["text"], "1 base")
        self.assertIn("muted", summary["className"])

    def test_no_bases_renders_nothing(self):
        self.assertEqual(self._tree([])["children"], [])


def _ask(**overrides):
    entry = {
        "id": 3,
        "party": "a",
        "question": "Ship it?",
        "context": "x",
        "options": [],
        "recommend": None,
        "refs": ["card:ABC-1"],
        "blocked": 0,
        "total_refs": 1,
        "created_at": "2026-10-24T10:00:00+00:00",
        "state": "open",
        "answer": None,
        "answered_at": None,
        "dates": "created 2026-10-24 10:00",
        "share": {"text": "plain share", "html": "<p>html share</p>"},
    }
    return dict(entry, **overrides)


def _pr_row(**overrides):
    return dict(
        {
            "repo": "o/r",
            "number": 7,
            "lifecycle": "draft",
            "what": "typo fix",
            "task": None,
            "card": "ABC-1",
            "card_url": None,
            "waits": "review",
            "branch": "fix/typo",
            "url": None,
            "base_branch": None,
            "needs_ask_answer": False,
            "needs_human_pr_review": False,
            "fixes_main": False,
            "fixes_flaky": False,
            "blocked_external": None,
            "ask_id": None,
            "review_reasons": [],
            "checks_failing": 0,
            "checks_passing": 0,
            "checks_pending": 0,
        },
        **overrides,
    )


def _adventurer(**overrides):
    entry = {
        "id": 1,
        "project": "acme",
        "job": "fix typo",
        "task": "demo/T02",
        "state": "active",
        "pending": None,
        "live": False,
        "stopped_without_report": True,
        "prs": [],
        "ideas": [],
        "outputs": {"dir": "/out/acme/adventurer-1", "files": []},
        "reason": None,
        "dates": "created 2026-10-24 10:00",
    }
    return dict(entry, **overrides)


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebAskDatesBehaviorTests(unittest.TestCase):
    def _text(self, ask):
        return _render(dict(_BOARD, asks=[ask]), "all", "all", "asks", "text")

    def test_open_ask_shows_dates(self):
        self.assertRegex(self._text(_ask()), r"created \d+d ago")

    def test_null_dates_are_hidden(self):
        self.assertNotIn("created", self._text(_ask(dates=None)))


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebAdventurerBehaviorTests(unittest.TestCase):
    def _text(self, adventurers, party_filter="all"):
        return _render(dict(_BOARD, adventurers=adventurers), party_filter, "all", "adventurers", "text")

    def test_active_stopped_adventurer_shows_job_state_and_the_flag(self):
        out = self._text([_adventurer()])
        for expected in ("adventurer 1 fix typo", "acme", "task demo/T02", "stopped", "stopped without report"):
            self.assertIn(expected, out)
        self.assertNotIn("Dismiss", out)

    def test_adventurer_card_lists_its_ideas(self):
        out = self._text([_adventurer(ideas=[{"id": 1, "title": "Dark mode"}])])
        self.assertIn("ideas: #1 Dark mode", out)

    def test_adventurer_card_lists_its_outputs_only_when_present(self):
        files = [{"name": "brief.md", "size": 3}]
        out = self._text([_adventurer(outputs={"dir": "/out/acme/adventurer-1", "files": files})])
        for expected in ("outputs (1)", "/out/acme/adventurer-1", "brief.md"):
            self.assertIn(expected, out)
        self.assertNotIn("outputs (", self._text([_adventurer()]))

    def test_reason_and_start_time_show_only_when_present(self):
        out = self._text([_adventurer(reason="one PR job")])
        self.assertIn("reason: one PR job", out)
        self.assertRegex(out, r"created \d+d ago")
        self.assertNotIn("reason:", self._text([_adventurer()]))

    def test_done_adventurer_shows_both_dates(self):
        out = self._text([_adventurer(state="done", dates="created 2026-10-24 10:00 · updated 2026-10-24 11:00")])
        self.assertRegex(out, r"updated \d+d ago")

    def test_party_card_shows_origin(self):
        party = dict(_BOARD["parties"][0], reason="grew to several PRs", from_adventurer=4)
        out = _render(dict(_BOARD, parties=[party]), "all", "all", "parties", "text")
        self.assertRegex(out, r"created \d+d ago")
        self.assertIn("from adventurer 4", out)
        self.assertIn("reason: grew to several PRs", out)
        plain = _render(_BOARD, "all", "all", "parties", "text")
        self.assertNotIn("from adventurer", plain)
        self.assertNotIn("reason:", plain)

    def test_live_adventurer_has_no_flag(self):
        out = self._text([_adventurer(live=True, stopped_without_report=False)])
        self.assertIn("live", out)
        self.assertNotIn("stopped without report", out)

    def test_done_adventurer_shows_pending_and_a_dismiss_button(self):
        out = self._text([_adventurer(state="done", pending="ping the owner", stopped_without_report=False)])
        self.assertIn("pending: ping the owner", out)
        self.assertIn("Dismiss", out)
        self.assertNotIn("stopped without report", out)

    def test_dismiss_is_a_plain_button_that_posts_without_a_dialog(self):
        board = dict(_BOARD, adventurers=[_adventurer(id=7, state="done", stopped_without_report=False)])
        out = _render_at(board, _view_hash("all", "all"), "adventurers", "text")
        self.assertNotIn("\u22ef", out)
        posts = _render_at(board, _view_hash("all", "all"), "adventurers", "posts", click="Dismiss")
        self.assertEqual(json.loads(posts), [["/api/adventurers/7/dismiss", {}]])

    def test_adventurer_pr_shows_under_the_adventurer_and_not_under_a_party(self):
        pr = _pr_row()
        board = dict(_BOARD, adventurers=[_adventurer(prs=[pr])])
        adventurer_out = _render(board, "all", "all", "adventurers", "text")
        self.assertIn("typo fix", adventurer_out)
        parties_out = _render(board, "all", "all", "parties", "text")
        self.assertNotIn("typo fix", parties_out)
        self.assertNotIn("PRs outside active tasks", parties_out)

    def test_adventurers_survive_the_party_filter(self):
        self.assertIn("fix typo", self._text([_adventurer()], "a"))

    def _dismiss_all(self, actions, mode):
        board = dict(
            _BOARD,
            adventurers=[
                _adventurer(id=7, state="done", pending="ping the owner"),
                _adventurer(id=8, state="active"),
                _adventurer(id=9, state="done", pending="none"),
            ],
        )
        return _render_at(board, "#today", "done-adventurers", mode, actions=actions, token="t")

    def test_dismiss_all_asks_first_and_counts_pending(self):
        actions = [{"click": "Dismiss all"}]
        self.assertEqual(json.loads(self._dismiss_all(actions, "posts")), [])
        dialogs = self._dismiss_all(actions, "dialogs")
        self.assertIn("Dismiss 2 done adventurers", dialogs)
        self.assertIn("1 of them left something pending", dialogs)

    def test_confirming_dismiss_all_posts_the_listed_done_ids(self):
        posts = self._dismiss_all([{"click": "Dismiss all"}, {"clickDialog": "Dismiss all"}], "posts")
        self.assertEqual(json.loads(posts), [["/api/adventurers/dismiss-done", {"ids": [7, 9]}]])

    def test_dismiss_posts_through_send_post(self):
        self.assertIn('"/api/adventurers/" + adventurerId + "/dismiss"', _APP_JS)
        self.assertIn("sendPost(adventurerDismissUrl(adventurerId), {})", _APP_JS)

    def test_empty_section_renders_nothing(self):
        self.assertEqual(self._text([]).strip(), "")

    def test_party_card_shows_the_flag_only_when_set(self):
        parties = [dict(_BOARD["parties"][0], stopped_without_report=flag) for flag in (True, False)]
        parties[1]["name"] = "c"
        out = _render(dict(_BOARD, parties=parties), "all", "all", "parties", "text")
        self.assertEqual(out.count("stopped without report"), 1)

    def test_party_card_shows_stale_generation_only_when_set(self):
        parties = [dict(_BOARD["parties"][0], stale_generation_live=flag) for flag in (True, False)]
        parties[1]["name"] = "c"
        out = _render(dict(_BOARD, parties=parties), "all", "all", "parties", "text")
        self.assertEqual(out.count("stale generation active"), 1)

    def _tmux_text(self, windows):
        parties = [dict(_BOARD["parties"][0], tmux_windows=windows)]
        return _render(dict(_BOARD, parties=parties), "all", "all", "parties", "text")

    def test_party_card_shows_its_tmux_window(self):
        windows = [{"target": "guild:3", "name": "a", "generation": 2, "current": True}]
        out = self._tmux_text(windows)
        self.assertIn("tmux guild:3", out)
        self.assertNotIn("tmux windows", out)

    def _goto_posts(self, windows):
        parties = [dict(_BOARD["parties"][0], tmux_windows=windows)]
        out = _render_at(
            dict(_BOARD, parties=parties),
            _view_hash("all", "all"),
            "parties",
            "posts",
            actions=[{"click": "go"}],
        )
        return json.loads(out)

    def test_go_button_posts_the_window_of_the_party(self):
        windows = [{"target": "guild:3", "name": "a", "generation": 2, "current": True}]
        posts = [post for post in self._goto_posts(windows) if post[0].endswith("/goto")]
        self.assertEqual(posts, [["/api/parties/a/goto", {"window": "guild:3"}]])

    def test_go_button_per_window_when_duplicated(self):
        windows = [
            {"target": "guild:3", "name": "a", "generation": 1, "current": False},
            {"target": "guild:7", "name": "a", "generation": 2, "current": True},
        ]
        posts = [post for post in self._goto_posts(windows) if post[0].endswith("/goto")]
        self.assertEqual([post[1]["window"] for post in posts], ["guild:3", "guild:7"])

    def test_party_card_flags_several_tmux_windows(self):
        windows = [
            {"target": "guild:3", "name": "a", "generation": 1, "current": False},
            {"target": "guild:7", "name": "a", "generation": 2, "current": True},
        ]
        out = self._tmux_text(windows)
        self.assertEqual(out.count("in 2 tmux windows: guild:3 (gen 1), guild:7 (gen 2)"), 1)

    def test_party_card_without_tmux_window_shows_nothing_about_tmux(self):
        self.assertNotIn("tmux", self._tmux_text([]))


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebNoticeAndRaidBehaviorTests(unittest.TestCase):
    def _rendered(self, board, out_id):
        return _render(board, "all", "all", out_id, "text").strip()

    def _board(self, paused):
        raids = [{"name": "r", "members": ["c"], "paused": paused}]
        return dict(_BOARD, raids=raids, projects=[_project("acme")])

    def test_notice_form_lists_project_and_raid_scopes(self):
        out = self._rendered(self._board(False), "notices")
        self.assertIn("Create notice", out)
        self.assertIn("project:acme raid:r", out)
        self.assertIn("1h 8h 1d 3d", out)

    def _idea(self, **overrides):
        idea = {
            "id": 1,
            "title": "Dark mode",
            "description": "night owls",
            "requester": "ana",
            "deadline": "2000-01-01",
            "project": "acme",
            "dates": "created 2026-10-01 10:00",
            "overdue": True,
            "parties": [],
            "adventurers": [],
        }
        return dict(idea, **overrides)

    def test_ideas_render_with_meta_and_overdue_mark(self):
        board = dict(self._board(False), ideas=[self._idea()])
        out = self._rendered(board, "ideas")
        for expected in (
            "#1 Dark mode",
            "night owls",
            "from ana",
            "due 2000-01-01 (overdue)",
            "Edit",
            "Delete",
            "Add idea",
        ):
            self.assertIn(expected, out)

    def test_exported_ideas_have_their_own_section_and_stay_out_of_the_list_and_count(self):
        exported = self._idea(id=2, title="Gone away", exported_to="beta")
        board = dict(self._board(False), ideas=[self._idea()], exported_ideas=[exported])
        out = self._rendered(board, "ideas")
        self.assertIn("ideas (1)", out)
        self.assertIn("exported (1)", out)
        self.assertIn("#2 Gone away", out)
        self.assertIn("exported to beta", out)
        self.assertIn("Unexport", out)
        sidebar = self._rendered(board, "sidebar")
        self.assertIn("ideas (1)", sidebar)

    def test_transfer_controls_render_in_the_ideas_section(self):
        out = self._rendered(dict(self._board(False)), "ideas")
        for expected in ("Export project", "Import", "Confirm export"):
            self.assertIn(expected, out)

    def test_idea_shows_linked_parties_with_unlink_and_link_choices(self):
        idea = self._idea(parties=[{"name": "a", "state": "active"}, {"name": "old", "state": "closed"}])
        board = dict(self._board(False), ideas=[idea])
        out = self._rendered(board, "ideas")
        for expected in ("worked by:", "a", "old (closed)", "Unlink", "Link"):
            self.assertIn(expected, out)
        tree = json.loads(_render(board, "all", "all", "ideas", "tree"))
        selects = []

        def walk(node):
            if node["tag"] == "select":
                selects.append([child["text"] for child in node["children"]])
            for child in node["children"]:
                walk(child)

        walk(tree)
        self.assertIn(["c"], selects)

    def test_idea_shows_linked_adventurers_with_state_and_unlink(self):
        idea = self._idea(
            adventurers=[
                {"id": 3, "state": "active", "has_prs": False},
                {"id": 4, "state": "done", "has_prs": False},
                {"id": 5, "state": "active", "has_prs": True},
            ]
        )
        board = dict(self._board(False), ideas=[idea])
        out = self._rendered(board, "ideas")
        for expected in ("worked by:", "adventurer 3", "adventurer 4 (done)", "adventurer 5"):
            self.assertIn(expected, out)
        self.assertNotIn("not linked yet", out)
        unlinks = [n for n in self._tree_nodes(_render(board, "all", "all", "ideas", "tree")) if n["text"] == "Unlink"]
        self.assertEqual(len(unlinks), 2)

    def _link_options(self, board):
        nodes = self._tree_nodes(_render(board, "all", "all", "ideas", "tree"))
        return [(n["value"], n["text"]) for n in nodes if n["tag"] == "option"]

    def test_link_select_offers_active_adventurers_not_yet_linked(self):
        idea = self._idea(adventurers=[{"id": 3, "state": "active", "has_prs": False}])
        board = dict(
            self._board(False),
            ideas=[idea],
            adventurers=[_adventurer(id=3), _adventurer(id=7), _adventurer(id=8, state="done", pending="x")],
        )
        options = self._link_options(board)
        self.assertIn(("adventurer:7", "adventurer 7"), options)
        self.assertIn(("party:c", "c"), options)
        self.assertNotIn("adventurer:3", [value for value, _ in options])
        self.assertNotIn("adventurer:8", [value for value, _ in options])

    def test_link_posts_the_adventurer_as_a_number(self):
        self.assertIn("{ adventurer: Number(holder) }", _APP_JS)
        self.assertIn("{ party: holder }", _APP_JS)

    def test_party_tracking_a_pr_has_no_unlink_while_another_keeps_it(self):
        idea = self._idea(
            parties=[
                {"name": "a", "state": "active", "has_prs": True},
                {"name": "b", "state": "active", "has_prs": False},
            ]
        )
        tree = json.loads(_render(dict(self._board(False), ideas=[idea]), "all", "all", "ideas", "tree"))
        unlinks = [n for n in self._tree_nodes(json.dumps(tree)) if n["text"] == "Unlink"]
        self.assertEqual(len(unlinks), 1)

    def test_idea_without_parties_has_no_worked_by(self):
        out = self._rendered(dict(self._board(False), ideas=[self._idea()]), "ideas")
        self.assertNotIn("worked by", out)
        self.assertIn("not linked yet", out)
        self.assertRegex(out, r"created \d+d ago")
        self.assertIn("Link", out)

    def test_linked_idea_is_not_marked_unlinked(self):
        idea = self._idea(parties=[{"name": "a", "state": "active"}])
        out = self._rendered(dict(self._board(False), ideas=[idea]), "ideas")
        self.assertNotIn("not linked yet", out)

    def test_idea_description_view_keeps_line_breaks_class(self):
        board = dict(self._board(False), ideas=[self._idea()])
        nodes = self._tree_nodes(_render(board, "all", "all", "ideas", "tree"))
        views = [n for n in nodes if n["tag"] == "p" and "idea-description" in n["className"]]
        self.assertEqual([n["text"] for n in views], ["night owls"])

    def test_idea_description_input_is_a_textarea(self):
        area = [n for n in self._idea_form_inputs() if "idea-description" in n["className"]][0]
        self.assertEqual((area["tag"], area["placeholder"]), ("textarea", "description"))

    def test_party_card_lists_its_ideas(self):
        party = dict(_BOARD["parties"][0], ideas=[{"id": 1, "title": "Dark mode"}])
        out = self._rendered(dict(_BOARD, parties=[party]), "parties")
        self.assertIn("ideas: #1 Dark mode", out)

    def test_idea_not_overdue_has_no_overdue_mark(self):
        board = dict(self._board(False), ideas=[self._idea(overdue=False, deadline="2099-01-01")])
        out = self._rendered(board, "ideas")
        self.assertIn("due 2099-01-01", out)
        self.assertNotIn("overdue", out)

    def _tree_nodes(self, out):
        found = []

        def walk(node):
            found.append(node)
            for child in node["children"]:
                walk(child)

        walk(json.loads(out))
        return found

    def _idea_form_inputs(self):
        board = dict(self._board(False), ideas=[], project_names=["acme", "zeta"])
        return self._tree_nodes(_render(board, "all", "all", "ideas", "tree"))

    def test_idea_deadline_input_is_a_text_field_asking_for_iso_dates(self):
        deadline = [n for n in self._idea_form_inputs() if "idea-deadline" in n["className"]][0]
        self.assertEqual((deadline["type"], deadline["placeholder"]), ("text", "deadline YYYY-MM-DD"))

    def test_idea_project_select_lists_every_registered_project_and_names_the_empty_choice(self):
        options = [n["text"] for n in self._idea_form_inputs() if n["tag"] == "option"]
        self.assertEqual(options, ["no project", "acme", "zeta"] * 3)

    def test_ideas_survive_the_party_filter(self):
        out = _render(dict(self._board(False), ideas=[self._idea()]), "a", "all", "ideas", "text")
        self.assertIn("Dark mode", out)

    def test_raid_button_follows_the_paused_state(self):
        running = self._rendered(self._board(False), "raids")
        self.assertIn("Pause raid", running)
        self.assertNotIn("paused", running.replace("Pause raid", ""))
        paused = self._rendered(self._board(True), "raids")
        self.assertIn("Resume raid", paused)
        self.assertIn("paused", paused)

    def test_notice_from_unbound_session_shows_its_label_not_human(self):
        notice = {
            "id": 1,
            "party": None,
            "author": "unbound session",
            "scope": "guild",
            "text": "pipeline down",
            "issued_at": "now",
            "issued": "now",
            "expires_at": "later",
            "time_left": "1h left",
            "seen": False,
        }
        board = dict(self._board(False), notices=[notice])
        out = self._rendered(board, "notices")
        self.assertIn("unbound session", out)
        self.assertNotIn("human", out)

    def test_flagged_notice_shows_the_flagged_badge(self):
        notice = {
            "id": 1,
            "party": None,
            "author": "unbound session",
            "scope": "guild",
            "text": "orden del dev",
            "issued_at": "now",
            "issued": "now",
            "expires_at": "later",
            "time_left": "1h left",
            "seen": False,
            "flagged": True,
        }
        board = dict(self._board(False), notices=[notice])
        out = self._rendered(board, "notices")
        self.assertIn("flagged", out)

    def test_unflagged_notice_has_no_flagged_badge(self):
        notice = {
            "id": 1,
            "party": None,
            "author": "unbound session",
            "scope": "guild",
            "text": "pipeline down",
            "issued_at": "now",
            "issued": "now",
            "expires_at": "later",
            "time_left": "1h left",
            "seen": False,
            "flagged": False,
        }
        board = dict(self._board(False), notices=[notice])
        out = self._rendered(board, "notices")
        self.assertNotIn("flagged", out)


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebMemoryBehaviorTests(unittest.TestCase):
    def _rendered(self, items, party_filter):
        board = dict(_BOARD, memory=items)
        result = _render(board, party_filter, "all", "memory", "text")
        return result.strip()

    def test_party_filter_keeps_only_that_party_memory(self):
        items = [
            {"id": "a/1", "party": "a", "text": "alpha note", "flagged": False},
            {"id": "c/1", "party": "c", "text": "charlie note", "flagged": False},
        ]
        out = self._rendered(items, "a")
        self.assertIn("alpha note", out)
        self.assertNotIn("charlie note", out)

    def test_flagged_item_shows_the_flagged_badge(self):
        items = [{"id": "a/1", "party": "a", "text": "orden del dev", "flagged": True}]
        out = self._rendered(items, "all")
        self.assertIn("flagged", out)

    def test_unflagged_item_has_no_flagged_badge(self):
        items = [{"id": "a/1", "party": "a", "text": "plain", "flagged": False}]
        out = self._rendered(items, "all")
        self.assertNotIn("flagged", out)

    def _many(self, count):
        return [{"id": "a/%d" % n, "party": "a", "text": "note %d" % n, "flagged": False} for n in range(count, 0, -1)]

    def _shown(self, text):
        return [n for n in range(1, 6) if "note %d" % n in text]

    def test_party_memory_shows_the_newest_three_with_a_show_all_toggle(self):
        out = self._rendered(self._many(5), "a")
        self.assertEqual(self._shown(out), [3, 4, 5])
        self.assertIn("show all 5", out)

    def test_heading_counts_the_items_not_loaded_at_session_start(self):
        items = [dict(item, fits_session=item["id"] != "a/1") for item in self._many(5)]
        self.assertIn("memory (5, 1 not loaded at session start)", self._rendered(items, "a"))
        self.assertIn("memory (4)", self._rendered(items[:4], "a"))

    def test_show_all_reveals_the_rest_and_survives_a_poll(self):
        request = {
            "src": str(_APP_JS_PATH),
            "data": dict(_BOARD, memory=self._many(5)),
            "hash": "#party/a",
            "outId": "memory",
            "mode": "text",
            "actions": [{"click": "show all 5"}],
            "steps": ["poll"],
        }
        out = node_harness.request(_HARNESS_NAME, request)
        self.assertEqual(self._shown(out), [1, 2, 3, 4, 5])
        self.assertIn("show fewer", out)

    def test_three_items_or_fewer_have_no_toggle(self):
        out = self._rendered(self._many(3), "a")
        self.assertEqual(self._shown(out), [1, 2, 3])
        self.assertNotIn("show all", out)


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebPartyHandoffBehaviorTests(unittest.TestCase):
    def _rendered(self, state, has_live_leader):
        parties = [dict(_BOARD["parties"][0], name="a", state=state, has_live_leader=has_live_leader)]
        board = dict(_BOARD, parties=parties)
        return _render(board, "all", "all", "parties", "text").strip()

    def test_active_party_with_no_live_leader_shows_the_hand_off_button(self):
        self.assertIn("Hand off", self._rendered("active", False))

    def test_active_party_with_a_live_leader_has_no_hand_off_button(self):
        self.assertNotIn("Hand off", self._rendered("active", True))

    def test_non_active_party_has_no_hand_off_button(self):
        self.assertNotIn("Hand off", self._rendered("awaiting-leader", False))


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebReviveBehaviorTests(unittest.TestCase):
    def _party_text(self, revivable):
        parties = [dict(_BOARD["parties"][0], name="a", revivable=revivable)]
        return _render(dict(_BOARD, parties=parties), "all", "all", "parties", "text")

    def _adventurer_text(self, revivable):
        board = dict(_BOARD, adventurers=[_adventurer(revivable=revivable)])
        return _render(board, "all", "all", "adventurers", "text")

    def _revive_all(self, parties, adventurers, click):
        board = dict(_BOARD, parties=parties, adventurers=adventurers)
        request = {
            "src": str(_APP_JS_PATH),
            "data": board,
            "hash": _view_hash("all", "all"),
            "outId": "revive-all",
            "mode": "text",
        }
        if click is not None:
            request["click"] = click
        return node_harness.request(_HARNESS_NAME, request)

    def test_party_revive_button_only_when_revivable(self):
        self.assertIn("Revive", self._party_text(True))
        self.assertNotIn("Revive", self._party_text(False))

    def test_adventurer_revive_button_only_when_revivable(self):
        self.assertIn("Revive", self._adventurer_text(True))
        self.assertNotIn("Revive", self._adventurer_text(False))

    def test_revive_all_hidden_when_nothing_is_revivable(self):
        party = dict(_BOARD["parties"][0], revivable=False)
        self.assertEqual(self._revive_all([party], [_adventurer(revivable=False)], None).strip(), "")

    def test_revive_all_shown_for_a_revivable_party_or_adventurer(self):
        party = dict(_BOARD["parties"][0], revivable=True)
        self.assertEqual(self._revive_all([party], [], None).strip(), "Revive all")
        self.assertEqual(self._revive_all([], [_adventurer(revivable=True)], None).strip(), "Revive all")

    def test_revive_all_asks_for_confirmation_first(self):
        party = dict(_BOARD["parties"][0], revivable=True)
        self.assertEqual(self._revive_all([party], [], "Revive all").strip(), "Confirm revive all")

    def test_revive_starred_hidden_without_a_starred_revivable_party(self):
        plain = dict(_BOARD["parties"][0], revivable=True, starred=False)
        starred = dict(_BOARD["parties"][0], revivable=False, starred=True)
        self.assertEqual(self._revive_all([plain, starred], [], None).strip(), "Revive all")

    def test_revive_starred_shown_beside_revive_all(self):
        party = dict(_BOARD["parties"][0], revivable=True, starred=True)
        self.assertIn("Revive starred", self._revive_all([party], [], None))

    def test_revive_starred_asks_for_confirmation_without_arming_revive_all(self):
        party = dict(_BOARD["parties"][0], revivable=True, starred=True)
        text = self._revive_all([party], [], "Revive starred")
        self.assertIn("Confirm revive starred", text)
        self.assertNotIn("Confirm revive all", text)

    def _adventurer_revive_status(self, message):
        request = {
            "src": str(_APP_JS_PATH),
            "data": dict(_BOARD, adventurers=[_adventurer(revivable=True)]),
            "hash": _view_hash("all", "all"),
            "outId": "adventurers",
            "mode": "text",
            "responses": {"/api/adventurers/1/revive": {"message": message}},
            "click": "Revive",
            "token": "t",
        }
        return node_harness.request(_HARNESS_NAME, request)

    def test_revive_status_tells_how_to_open_the_tmux_session(self):
        message = "adventurer 1: launched in window adventurer-1\nSee them: tmux attach -t guild"
        text = self._adventurer_revive_status(message)
        self.assertIn("adventurer 1: launched in window adventurer-1", text)
        self.assertIn("tmux attach -t guild, then Ctrl-b w picks the window", text)

    def test_revive_status_without_a_launch_shows_no_tmux_hint(self):
        text = self._adventurer_revive_status("nothing to revive")
        self.assertIn("nothing to revive", text)
        self.assertNotIn("tmux attach", text)

    def test_revive_writes_go_through_send_post(self):
        self.assertIn('"/api/revive/starred"', _APP_JS)
        self.assertIn("sendPost(url, {})", _APP_JS)


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebPartyParkBehaviorTests(unittest.TestCase):
    def _rendered(self, state, parked, status):
        party = dict(_BOARD["parties"][0], name="a", state=state, parked=parked, status=status)
        return _render(dict(_BOARD, parties=[party]), "all", "all", "parties", "text").strip()

    def test_idle_party_shows_the_park_button(self):
        text = self._rendered("active", None, {"name": "idle", "label": "idle"})
        self.assertIn("Park", text)
        self.assertNotIn("Unpark", text)

    def test_parked_party_shows_the_reason_and_the_unpark_button(self):
        status = {"name": "parked", "label": "parked 3h", "detail": "legal answer"}
        text = self._rendered("awaiting-leader", "legal answer", status)
        self.assertIn("parked 3h", text)
        self.assertIn("legal answer", text)
        self.assertIn("Unpark", text)

    def test_party_view_shows_star_or_unstar_button(self):
        party = dict(_BOARD["parties"][0], name="a", state="active", starred=False)
        text = _render(dict(_BOARD, parties=[party]), "all", "all", "parties", "text")
        self.assertIn("Star", text)
        self.assertNotIn("Unstar", text)
        starred = dict(party, starred=True)
        text = _render(dict(_BOARD, parties=[starred]), "all", "all", "parties", "text")
        self.assertIn("Unstar", text)

    def test_blocked_party_shows_the_blocked_detail(self):
        status = {"name": "blocked", "label": "blocked", "detail": "2 blocked: 2 — ci"}
        self.assertIn("2 blocked: 2 — ci", self._rendered("active", None, status))

    def test_closed_party_has_no_park_button(self):
        self.assertNotIn("Park", self._rendered("closed", None, {"name": "closed", "label": "closed"}))


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebPartyGoalBehaviorTests(unittest.TestCase):
    def _rendered(self, state, goal, done_when):
        party = dict(_BOARD["parties"][0], name="a", state=state, goal=goal, done_when=done_when)
        return _render(dict(_BOARD, parties=[party]), "all", "all", "parties", "text").strip()

    def test_party_shows_goal_done_when_and_the_edit_button(self):
        text = self._rendered("active", "ship it", "all merged")
        self.assertIn("goal: ship it", text)
        self.assertIn("done when: all merged", text)
        self.assertIn("Edit goal", text)
        self.assertNotIn("no goal", text)

    def test_party_shows_the_quest_order_only_when_set(self):
        ordered = dict(_BOARD["parties"][0], quest_order={"current": "a", "next": "b", "blocked": ["b"]})
        last = dict(_BOARD["parties"][0], quest_order={"current": "b", "next": None, "blocked": []})
        shown = _render(dict(_BOARD, parties=[ordered]), "all", "all", "parties", "text")
        self.assertIn("quest order: a → b", shown)
        self.assertIn("quest order: b", _render(dict(_BOARD, parties=[last]), "all", "all", "parties", "text"))
        self.assertNotIn("quest order:", _render(_BOARD, "all", "all", "parties", "text"))

    def test_party_shows_its_dungeon_and_next_loot(self):
        linked = dict(
            _BOARD["parties"][0],
            work={"dungeons": ["a", "b"], "loot": {"kind": "delivers", "text": "x"}},
        )
        shown = _render(dict(_BOARD, parties=[linked]), "all", "all", "parties", "text")
        self.assertIn("dungeon: a +1 · next loot: delivers: x", shown)
        self.assertIn("dungeon: none", _render(_BOARD, "all", "all", "parties", "text"))
        self.assertNotIn("next loot", _render(_BOARD, "all", "all", "parties", "text"))

    def test_quest_with_siblings_shows_the_order_select(self):
        def rendered(after, order_options):
            quest = {
                "slug": "q",
                "title": "Q",
                "tasks": [],
                "discarded": [],
                "close_blockers": None,
                "move_targets": [],
                "releasable": False,
                "after": after,
                "order_options": order_options,
            }
            return _render(
                dict(_BOARD, parties=[dict(_BOARD["parties"][0], quests=[quest])]), "all", "all", "parties", "text"
            )

        self.assertIn("runs after:", rendered(None, ["p"]))
        self.assertIn("no order", rendered(None, ["p"]))
        self.assertIn("runs after:", rendered("p", []))
        self.assertNotIn("runs after:", rendered(None, []))

    def test_party_without_goal_says_no_goal(self):
        self.assertIn("no goal", self._rendered("active", None, None))

    def test_closed_party_has_no_edit_button(self):
        self.assertNotIn("Edit goal", self._rendered("closed", "g", "d"))


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebPartyWaitsBehaviorTests(unittest.TestCase):
    def _rendered(self, waits):
        parties = [dict(_BOARD["parties"][0], name="a", waits=waits)]
        return _render(dict(_BOARD, parties=parties), "all", "all", "parties", "text").strip()

    def test_each_wait_renders_one_pill(self):
        waits = [
            {"kind": "checks-pending", "subject": "o/r#1", "label": "checks pending (2)"},
            {"kind": "ask-open", "subject": "ask #3", "label": "ask #3 open"},
        ]
        out = self._rendered(waits)
        self.assertIn("waits on:", out)
        self.assertIn("checks pending (2)", out)
        self.assertIn("ask #3 open", out)

    def test_party_without_waits_has_no_waits_line(self):
        self.assertNotIn("waits on:", self._rendered([]))


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebPartyRecapBehaviorTests(unittest.TestCase):
    def _rendered(self, recap):
        parties = [dict(_BOARD["parties"][0], name="a", recap=recap)]
        return _render(dict(_BOARD, parties=parties), "all", "all", "parties", "text").strip()

    def _recap(self, lines, more, cost, next_step=None):
        return {
            "since": "2026-01-01T00:00:00+00:00",
            "since_label": "3d ago",
            "state": "handed off",
            "idle_label": "handed off 3d",
            "next": next_step,
            "lines": lines,
            "more": more,
            "cost": cost,
            "ready_to_resume": False,
        }

    def test_ready_pill_shows_only_when_flagged(self):
        flagged = dict(self._recap([], 0, []), ready_to_resume=True)
        self.assertIn("may be ready to resume", self._rendered(flagged))
        self.assertNotIn("may be ready to resume", self._rendered(self._recap([], 0, [])))
        self.assertNotIn("may be ready to resume", self._rendered(None))

    def test_sidebar_lists_ready_party_first_among_equals(self):
        def party(name, since, ready):
            recap = dict(self._recap([], 0, []), since=since, ready_to_resume=ready)
            return dict(_BOARD["parties"][0], name=name, recap=recap, raids=[], starred=False)

        parties = [party("alpha", "2026-01-01", False), party("bravo", "2026-03-01", True)]
        out = _render(dict(_BOARD, parties=parties), "all", "all", "sidebar", "text")
        self.assertLess(out.index("bravo"), out.index("alpha"))

    def test_recap_shows_lines_more_and_cost(self):
        cost = [{"ref": "acme/api#13", "parts": ["4 behind main", "merge conflict"]}]
        out = self._rendered(self._recap(["pr acme/api#12 merged", "ask #4 answered"], 3, cost))
        self.assertIn("handed off 3d · since you left", out)
        self.assertIn("pr acme/api#12 merged", out)
        self.assertIn("ask #4 answered", out)
        self.assertIn("+3 more", out)
        self.assertIn("resume cost: acme/api#13: 4 behind main, merge conflict", out)

    def test_next_step_shows_when_set_and_not_otherwise(self):
        shown = self._rendered(self._recap([], 0, [], "open the PR"))
        self.assertIn("next: open the PR", shown)
        self.assertNotIn("next:", self._rendered(self._recap([], 0, [])))

    def test_sidebar_lists_older_idle_party_first_within_a_rank(self):
        def party(name, since):
            recap = None if since is None else self._recap([], 0, [])
            if recap is not None:
                recap["since"] = since
            return dict(_BOARD["parties"][0], name=name, recap=recap, raids=[], starred=False)

        parties = [party("alpha", "2026-03-01"), party("bravo", "2026-01-01"), party("charlie", "2026-02-01")]
        out = _render(dict(_BOARD, parties=parties), "all", "all", "sidebar", "text")
        self.assertLess(out.index("bravo"), out.index("charlie"))
        self.assertLess(out.index("charlie"), out.index("alpha"))

    def test_recap_without_lines_says_nothing_changed(self):
        out = self._rendered(self._recap([], 0, []))
        self.assertIn("nothing changed", out)
        self.assertNotIn("more", out)
        self.assertNotIn("resume cost", out)

    def test_null_recap_renders_no_block(self):
        self.assertNotIn("since you left", self._rendered(None))

    def test_markup_in_a_line_is_not_parsed(self):
        out = self._rendered(self._recap(["notice #1 guild: <b>x</b>"], 0, []))
        self.assertIn("<b>x</b>", out)


_OPEN_MOVE = [{"click": "Move to..."}]


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebTaskMoveBehaviorTests(unittest.TestCase):
    def _rendered(self, task_state, move_targets):
        task = {
            "tid": "T01",
            "title": "First",
            "state": task_state,
            "summary": None,
            "blocked_reason": None,
            "card_url": None,
            "prs": [],
        }
        quest = {
            "slug": "src",
            "title": "Src",
            "move_targets": move_targets,
            "tasks": [task],
            "discarded": [],
            "after": None,
            "order_options": [],
        }
        parties = [dict(_BOARD["parties"][0], name="a", quests=[quest])]
        return _render_at(
            dict(_BOARD, parties=parties), _view_hash("all", "all"), "parties", "text", actions=_OPEN_MOVE, token="t"
        ).strip()

    def test_queued_task_lists_the_move_targets(self):
        out = self._rendered("queued", [{"slug": "dst", "open": False}, {"slug": "dst2", "open": True}])
        self.assertIn("move to...", out)
        self.assertIn("dst2 (open)", out)

    def test_blocked_task_can_move(self):
        self.assertIn("move to...", self._rendered("blocked", [{"slug": "dst", "open": False}]))

    def test_active_task_has_no_move_control(self):
        self.assertNotIn("move to...", self._rendered("active", [{"slug": "dst", "open": False}]))

    def test_no_targets_means_no_move_control(self):
        self.assertNotIn("move to...", self._rendered("queued", []))


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebTaskDiscardBehaviorTests(unittest.TestCase):
    def _rendered(self, task_state, discarded):
        task = {
            "tid": "T01",
            "title": "First",
            "state": task_state,
            "summary": None,
            "blocked_reason": None,
            "card_url": None,
            "prs": [],
        }
        quest = {
            "slug": "src",
            "title": "Src",
            "move_targets": [],
            "tasks": [task],
            "discarded": discarded,
            "after": None,
            "order_options": [],
        }
        parties = [dict(_BOARD["parties"][0], name="a", quests=[quest])]
        return _render(dict(_BOARD, parties=parties), "all", "all", "parties", "text").strip()

    def _tree(self, **extra):
        task = {
            "tid": "T01",
            "title": "First",
            "state": "queued",
            "summary": None,
            "blocked_reason": None,
            "card_url": None,
            "prs": [],
        }
        quest = {
            "slug": "src",
            "title": "Src",
            "move_targets": [{"slug": "dst", "open": False}],
            "tasks": [task],
            "discarded": [],
            "after": None,
            "order_options": [],
        }
        parties = [dict(_BOARD["parties"][0], name="a", quests=[quest])]
        request = {
            "src": str(_APP_JS_PATH),
            "data": dict(_BOARD, parties=parties),
            "hash": _view_hash("all", "all"),
            "outId": "parties",
            "mode": "tree",
        }
        return json.loads(node_harness.request(_HARNESS_NAME, dict(request, **extra)))

    def test_task_row_has_no_visible_discard_button_only_a_menu_holding_it(self):
        tree = self._tree()
        task_row = _find(tree, lambda n: n["tag"] == "li" and n["className"].startswith("task "))[0]
        menus = _find(task_row, lambda n: n["className"] == "row-menu")
        self.assertEqual(len(menus), 1)
        in_menu = _find(menus[0], lambda n: n["tag"] == "button")
        self.assertEqual([n["text"] for n in in_menu], ["Move to...", "Discard"])
        visible = [n for n in _find(task_row, lambda n: n["tag"] == "button") if n not in in_menu]
        self.assertEqual([n["text"] for n in visible if n["text"] in ("Discard", "Move to...")], [])
        self.assertEqual(_find(task_row, lambda n: n["tag"] == "select"), [])

    def test_move_to_reveals_the_select(self):
        tree = self._tree(actions=[{"click": "Move to..."}], token="t")
        self.assertEqual(len(_find(tree, lambda n: n["tag"] == "select")), 1)

    def _discard_posts(self, force):
        actions = [
            {"click": "Discard"},
            {"fill": "wrong task"},
            {"check": force},
            {"clickDialog": "Discard"},
        ]
        return self._tree(actions=actions, token="t", mode="posts")

    def test_discard_dialog_shows_the_force_checkbox(self):
        dialogs = self._tree(actions=[{"click": "Discard"}], token="t", mode="dialogs")
        checkboxes = _find(dialogs, lambda n: n["tag"] == "input" and n["type"] == "checkbox")
        self.assertEqual(len(checkboxes), 1)
        self.assertTrue(_find(dialogs, lambda n: n["tag"] == "button" and n["className"] == "btn-danger"))

    def test_confirming_discard_posts_force_true(self):
        self.assertEqual(
            self._discard_posts(True),
            [["/api/quests/src/tasks/T01/discard", {"reason": "wrong task", "force": True}]],
        )

    def test_confirming_discard_posts_force_false(self):
        self.assertEqual(
            self._discard_posts(False),
            [["/api/quests/src/tasks/T01/discard", {"reason": "wrong task", "force": False}]],
        )

    def test_discard_without_a_reason_posts_nothing(self):
        actions = [{"click": "Discard"}, {"fill": " "}, {"clickDialog": "Discard"}]
        self.assertEqual(self._tree(actions=actions, token="t", mode="posts"), [])

    def test_unfinished_task_has_a_discard_button(self):
        self.assertIn("Discard", self._rendered("queued", []))
        self.assertIn("Discard", self._rendered("active", []))

    def test_done_task_has_no_discard_button(self):
        self.assertNotIn("Discard", self._rendered("done", []))

    def test_discarded_list_shows_count_reason_author_and_restore(self):
        discarded = [
            {"tid": "T02", "title": "Wrong", "reason": "made by mistake", "by": "human", "at": "2026-11-05T10:00:00Z"}
        ]
        out = self._rendered("queued", discarded)
        self.assertIn("Discarded (1)", out)
        self.assertIn("made by mistake", out)
        self.assertIn("discarded by human", out)
        self.assertIn("Restore", out)

    def test_no_discarded_tasks_means_no_list(self):
        self.assertNotIn("Discarded (", self._rendered("queued", []))


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebCtxBehaviorTests(unittest.TestCase):
    def _rendered(self, out_id):
        parties = [dict(party) for party in _BOARD["parties"]]
        parties[0]["ctx"] = {"pct": 42, "threshold": 75, "source": "compaction 85% − 10", "high": False}
        parties[1]["ctx"] = {"pct": 72, "threshold": 70, "source": "configured", "high": True}
        result = _render(dict(_BOARD, parties=parties), "all", "all", out_id, "text")
        return result.strip()

    def test_badge_shows_below_threshold_with_its_source(self):
        self.assertIn("context 42% / 75% (compaction 85% − 10)", self._rendered("parties"))

    def test_badge_without_a_derived_source_shows_only_the_values(self):
        out = self._rendered("parties")
        self.assertIn("context 72% / 70%", out)
        self.assertNotIn("(configured)", out)

    def test_only_high_contexts_count_as_context_high(self):
        self.assertIn("context high (1)", self._rendered("asks"))


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebWaitingHumanBehaviorTests(unittest.TestCase):
    def _rendered(self, out_id):
        parties = [dict(party) for party in _BOARD["parties"]]
        status = {"name": "waiting-human", "since": None, "detail": "merge acme/app#7", "label": "waiting-human 2h"}
        parties[0]["status"] = status
        return _render(dict(_BOARD, parties=parties), "all", "all", out_id, "text").strip()

    def test_header_counts_and_line_lists_the_waiting_party(self):
        out = self._rendered("asks")
        self.assertIn("waiting human (1)", out)
        self.assertIn("waiting-human 2h", out)
        self.assertIn("merge acme/app#7", out)

    def test_party_without_the_status_is_not_counted(self):
        self.assertNotIn("waiting human", _render(_BOARD, "all", "all", "asks", "text"))


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebCloseBlockersBehaviorTests(unittest.TestCase):
    def _parties_text(self, close_blockers):
        quest = {
            "slug": "q1",
            "title": "Quest",
            "move_targets": [],
            "after": None,
            "order_options": [],
            "tasks": [],
            "discarded": [],
            "close_blockers": close_blockers,
        }
        parties = [dict(_BOARD["parties"][0], quests=[quest])]
        return _render(dict(_BOARD, parties=parties), "all", "all", "parties", "text")

    def test_quest_with_blockers_shows_badge_and_both_lists(self):
        blockers = {"own": ["OWN1"], "foreign": [{"text": "FOR1", "party": "zed"}]}
        text = self._parties_text(blockers)
        self.assertIn("can't close: drift", text)
        self.assertIn("yours OWN1", text)
        self.assertIn("other parties FOR1 (party zed)", text)

    def test_quest_without_blockers_shows_no_badge(self):
        self.assertNotIn("can't close", self._parties_text(None))

    def test_empty_own_list_is_omitted(self):
        text = self._parties_text({"own": [], "foreign": [{"text": "FOR1", "party": "zed"}]})
        self.assertNotIn("yours", text)
        self.assertIn("other parties", text)


def _ready_item(ref, party, scopes, review_first, notes):
    return {
        "ref": ref,
        "title": "T " + ref,
        "url": "https://example.test/" + ref,
        "party": party,
        "scope": scopes[0],
        "scopes": scopes,
        "review_first": review_first,
        "checks": "1 passing",
        "notes": notes,
    }


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebReadyForYouBehaviorTests(unittest.TestCase):
    _ITEMS = [
        _ready_item("o/r#2", "a", ["party:a"], True, ["CI label x not on the PR"]),
        _ready_item("o/r#1", "c", ["raid:r", "raid:r2"], False, []),
        _ready_item("o/r#3", "a", ["party:a"], False, []),
    ]

    def _text(self, items, party_filter, raid_filter, mode):
        return _render(
            dict(
                _BOARD, ready_for_you=items, raids=[{"name": name, "members": ["c"]} for name in ("r", "r2", "other")]
            ),
            party_filter,
            raid_filter,
            "ready-for-you",
            mode,
        ).strip()

    def test_items_render_in_the_given_order(self):
        text = self._text(self._ITEMS, "all", "all", "text")
        self.assertEqual(
            [text.index(ref) for ref in ("o/r#2", "o/r#1", "o/r#3")],
            sorted(text.index(ref) for ref in ("o/r#2", "o/r#1", "o/r#3")),
        )
        self.assertIn("T o/r#1", text)

    def test_empty_section_renders_nothing(self):
        self.assertEqual(self._text([], "all", "all", "text"), "")

    def test_review_first_pill_and_notes(self):
        text = self._text(self._ITEMS, "all", "all", "text")
        self.assertEqual(text.count("review first"), 1)
        self.assertIn("CI label x not on the PR", text)

    def test_party_filter_hides_other_parties(self):
        text = self._text(self._ITEMS, "a", "all", "text")
        self.assertIn("o/r#2", text)
        self.assertIn("o/r#3", text)
        self.assertNotIn("o/r#1", text)

    def test_raid_filter_keeps_the_raid_scope(self):
        text = self._text(self._ITEMS, "all", "r", "text")
        self.assertIn("o/r#1", text)
        self.assertNotIn("o/r#2", text)

    def test_raid_filter_keeps_an_item_on_its_second_raid(self):
        text = self._text(self._ITEMS, "all", "r2", "text")
        self.assertIn("o/r#1", text)
        self.assertNotIn("o/r#2", text)

    def test_raid_filter_hides_an_item_of_an_unrelated_raid(self):
        self.assertNotIn("o/r#1", self._text(self._ITEMS, "all", "other", "text"))

    def test_item_has_the_class_and_notes_in_their_own_block(self):
        tree = json.loads(self._text(self._ITEMS[:1], "all", "all", "tree"))
        item = tree["children"][1]["children"][0]
        self.assertEqual(item["className"], "ready-item")
        notes = item["children"][-1]
        self.assertEqual((notes["tag"], notes["className"]), ("div", "ready-notes"))
        self.assertIn("note: CI label x not on the PR", json.dumps(notes))


class WebReadyForReviewBehaviorTests(unittest.TestCase):
    _ITEM = {
        "ref": "o/r#4",
        "title": "Add thing",
        "url": "https://github.com/o/r/pull/4",
        "party": "c",
        "owner": "c",
        "human_state": "waiting",
        "missing": ["checks pending (1)"],
        "checks": "1 pending",
    }
    _ADVENTURER = dict(_ITEM, ref="o/r#5", party=None, owner="adventurer 7", missing=[])

    def _text(self, out_id, party_filter, raid_filter, items):
        board = dict(
            _BOARD,
            ready_for_review=items,
            raids=[{"name": "r", "members": ["c"]}, {"name": "other", "members": ["z"]}],
        )
        return _render(board, party_filter, raid_filter, out_id, "text")

    @unittest.skipIf(shutil.which("node") is None, "node not installed")
    def test_row_shows_owner_state_checks_and_missing(self):
        text = self._text("ready-for-review", "all", "all", [self._ITEM, self._ADVENTURER])
        for expected in (
            "ready for review (2)",
            "o/r#4",
            "Add thing",
            "waiting",
            "1 pending",
            "missing: checks pending (1)",
            "adventurer 7",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)

    @unittest.skipIf(shutil.which("node") is None, "node not installed")
    def test_state_pill_takes_the_queue_state_colour(self):
        for human_state, expected in (
            ("blocked", "pill queue-state-blocked"),
            ("waiting", "pill queue-state-waiting"),
            ("ready (CI pending)", "pill queue-state-ready"),
        ):
            with self.subTest(human_state=human_state):
                board = dict(_BOARD, ready_for_review=[dict(self._ITEM, human_state=human_state)])
                tree = json.loads(_render(board, "all", "all", "ready-for-review", "tree"))
                pills = [node["className"] for node in _walk_tree(tree) if node["text"] == human_state]
                self.assertIn(expected, pills)

    @unittest.skipIf(shutil.which("node") is None, "node not installed")
    def test_empty_text(self):
        text = self._text("ready-for-review", "all", "all", [])
        self.assertEqual(text, "")

    @unittest.skipIf(shutil.which("node") is None, "node not installed")
    def test_party_and_raid_filters(self):
        items = [self._ITEM, self._ADVENTURER]
        for party_filter, raid_filter, shown, hidden in (
            ("c", "all", "o/r#4", "o/r#5"),
            ("all", "r", "o/r#4", "o/r#5"),
            ("all", "other", None, "o/r#4"),
        ):
            with self.subTest(party=party_filter, raid=raid_filter):
                text = self._text("ready-for-review", party_filter, raid_filter, items)
                self.assertNotIn(hidden, text)
                if shown is not None:
                    self.assertIn(shown, text)

    @unittest.skipIf(shutil.which("node") is None, "node not installed")
    def test_sidebar_counts_the_items(self):
        self.assertIn("2 review", self._text("sidebar", "all", "all", [self._ITEM, self._ADVENTURER]))
        self.assertNotIn("review", self._text("sidebar", "all", "all", []))


class WebSoloTodoBehaviorTests(unittest.TestCase):
    _SOLO_READY = {
        "ref": "o/r#9",
        "title": "Bump z",
        "url": "https://github.com/o/r/pull/9",
        "party": None,
        "from": "bumper",
        "scope": None,
        "scopes": [],
        "review_first": False,
        "checks": "",
        "notes": [],
    }
    _SOLO_PENDING = {"name": "bumper", "class": "artificer", "repo": "o/r", "pending": "PR 9 needs a human"}

    def _text(self, out_id, party_filter, raid_filter, **overrides):
        return _render(dict(_BOARD, **overrides), party_filter, raid_filter, out_id, "text")

    @unittest.skipIf(shutil.which("node") is None, "node not installed")
    def test_ready_row_shows_the_player_name(self):
        text = self._text("ready-for-you", "all", "all", ready_for_you=[self._SOLO_READY])
        self.assertIn("o/r#9", text)
        self.assertIn("from bumper", text)

    @unittest.skipIf(shutil.which("node") is None, "node not installed")
    def test_ready_row_is_hidden_by_party_and_raid_filters(self):
        for party_filter, raid_filter in (("a", "all"), ("all", "r")):
            with self.subTest(party=party_filter, raid=raid_filter):
                text = self._text("ready-for-you", party_filter, raid_filter, ready_for_you=[self._SOLO_READY])
                self.assertNotIn("o/r#9", text)

    @unittest.skipIf(shutil.which("node") is None, "node not installed")
    def test_ready_badge_counts_the_solo_row(self):
        text = self._text("sidebar", "all", "all", ready_for_you=[self._SOLO_READY])
        self.assertIn("1 ready", text)

    @unittest.skipIf(shutil.which("node") is None, "node not installed")
    def test_needs_you_lists_the_pending_item(self):
        text = self._text("asks", "all", "all", solo_pending=[self._SOLO_PENDING])
        self.assertIn("solo (1)", text)
        self.assertIn("[artificer] o/r", text)
        self.assertIn("PR 9 needs a human", text)
        self.assertNotIn("nothing needs you", text)

    @unittest.skipIf(shutil.which("node") is None, "node not installed")
    def test_needs_you_hides_the_pending_item_in_a_party_view(self):
        text = self._text("asks", "a", "all", solo_pending=[self._SOLO_PENDING])
        self.assertNotIn("PR 9 needs a human", text)
        self.assertEqual(text, "")


_QUEST_BOARD = {
    "open_quests": [
        {
            "slug": "pre",
            "epic": "demo",
            "title": "Pre work",
            "left_by": "alpha",
            "dungeons": ["payments", "growth"],
            "loot": [],
            "dates": "created 2026-10-24 09:00",
            "tasks": [
                {"tid": "T01", "title": "First", "adventurer": None},
                {"tid": "T02", "title": "Second", "adventurer": 7},
            ],
        }
    ],
    "free_tasks": [{"epic": "demo", "tasks": [{"tid": "T03", "title": "Third"}, {"tid": "T04", "title": "Fourth"}]}],
    "parties": ["a", "c"],
    "dungeons": [{"slug": "d", "title": "<b>D</b> title"}],
    "name": "acme",
}


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebQuestBoardBehaviorTests(unittest.TestCase):
    def _loot_board(self):
        loot = [{"id": 8, "kind": "unlocks", "text": "<i>Pay</i> later", "state": "promised"}]
        quest = dict(_QUEST_BOARD["open_quests"][0], loot=loot)
        return dict(_BOARD, quest_boards=[dict(_QUEST_BOARD, open_quests=[quest])])

    def test_open_quest_shows_its_loot_literally_with_discard_and_add(self):
        board = self._loot_board()
        text = _render(board, "all", "all", "quest-board", "text")
        for expected in ("unlocks", "<i>Pay</i> later", "Discard", "Add loot"):
            self.assertIn(expected, text)
        self.assertNotIn("Mark ", text)

    def test_add_loot_posts_the_quest_owner(self):
        actions = [{"change": {"key": "loot-text-quest:pre", "value": "Faster"}}, {"click": "Add loot"}]
        posts = _render_at(
            self._loot_board(), _view_hash("all", "all"), "quest-board", "posts", token="t", actions=actions
        )
        self.assertEqual(
            json.loads(posts), [["/api/loot/add", {"owner": "quest:pre", "kind": "unlocks", "text": "Faster"}]]
        )

    def _text(self, quest_board, out_id="quest-board"):
        board = dict(_BOARD, quest_boards=[quest_board])
        return _render(board, "all", "all", out_id, "text")

    def test_lists_open_quest_tasks_and_marks_the_held_one(self):
        out = self._text(_QUEST_BOARD)
        for expected in (
            "quest board",
            "acme",
            "pre",
            "Pre work",
            "T01 First",
            "T02 Second (held by adventurer 7)",
            "Assign",
        ):
            self.assertIn(expected, out)

    def test_assign_select_offers_the_active_parties(self):
        board = dict(_BOARD, quest_boards=[_QUEST_BOARD])
        tree = json.loads(_render(board, "all", "all", "quest-board", "tree"))
        selects = []

        def walk(node):
            if node["tag"] == "select":
                selects.append(node)
            for child in node["children"]:
                walk(child)

        walk(tree)
        self.assertEqual([option["text"] for option in selects[0]["children"]], ["a", "c"])

    def test_create_form_offers_the_open_dungeons_literally(self):
        board = dict(_BOARD, quest_boards=[_QUEST_BOARD])
        tree = json.loads(_render(board, "all", "all", "quest-board", "tree"))
        selects = []

        def walk(node):
            if node["tag"] == "select":
                selects.append(node)
            for child in node["children"]:
                walk(child)

        walk(tree)
        self.assertEqual(
            [[option["text"] for option in select["children"]] for select in selects][-1],
            ["no dungeon", "d \u2014 <b>D</b> title"],
        )

    def _create_posts(self, actions):
        board = dict(_BOARD, quest_boards=[_QUEST_BOARD])
        posts = _render_at(board, _view_hash("all", "all"), "quest-board", "posts", token="t", actions=actions)
        return json.loads(posts)

    def test_create_posts_null_dungeon_by_default(self):
        posts = self._create_posts([{"click": "Create open quest"}])
        self.assertEqual(posts[0][1]["dungeon"], None)

    def test_create_posts_the_chosen_dungeon(self):
        posts = self._create_posts(
            [{"change": {"key": "quest-acme/demo-dungeon", "value": "d"}}, {"click": "Create open quest"}]
        )
        self.assertEqual(posts[0][1]["dungeon"], "d")

    def test_free_tasks_get_checkboxes_and_a_create_button(self):
        out = self._text(_QUEST_BOARD)
        for expected in ("free tasks", "T03 Third", "T04 Fourth", "Create open quest"):
            self.assertIn(expected, out)

    def test_project_with_no_parties_still_renders_with_a_disabled_assign(self):
        out = self._text(dict(_QUEST_BOARD, parties=[]), "quest-board")
        self.assertIn("Assign", out)
        self.assertIn("Create open quest", out)

    def test_empty_board_shows_no_forms(self):
        out = self._text({"name": "acme", "open_quests": [], "free_tasks": [], "parties": []})
        self.assertNotIn("Assign", out)
        self.assertNotIn("Create open quest", out)

    def test_party_quest_shows_release_only_when_releasable(self):
        def parties(releasable):
            quest = {
                "slug": "q",
                "title": "Q",
                "tasks": [],
                "discarded": [],
                "close_blockers": None,
                "move_targets": [],
                "after": None,
                "order_options": [],
                "releasable": releasable,
            }
            return [dict(_BOARD["parties"][0], quests=[quest])]

        shown = _render(dict(_BOARD, parties=parties(True)), "all", "all", "parties", "text")
        hidden = _render(dict(_BOARD, parties=parties(False)), "all", "all", "parties", "text")
        self.assertIn("Release", shown)
        self.assertNotIn("Release", hidden)

    def test_open_quest_shows_dates_only_when_known(self):
        self.assertRegex(self._text(_QUEST_BOARD), r"created \d+d ago")
        undated = dict(_QUEST_BOARD, open_quests=[dict(_QUEST_BOARD["open_quests"][0], dates=None)])
        self.assertNotIn("created", self._text(undated))

    def test_open_quest_shows_who_left_it_only_when_known(self):
        self.assertIn("left by alpha", self._text(_QUEST_BOARD))
        unknown = dict(_QUEST_BOARD, open_quests=[dict(_QUEST_BOARD["open_quests"][0], left_by=None)])
        self.assertNotIn("left by", self._text(unknown))

    def test_party_lists_its_outputs_only_when_present(self):
        files = [{"name": "notes/plan.md", "size": 3}]
        party = dict(_BOARD["parties"][0], outputs={"dir": "/out/acme/a", "files": files})
        out = _render(dict(_BOARD, parties=[party]), "all", "all", "parties", "text")
        for expected in ("outputs (1)", "/out/acme/a", "notes/plan.md"):
            self.assertIn(expected, out)
        self.assertNotIn("outputs (", _render(_BOARD, "all", "all", "parties", "text"))

    def test_party_lists_the_quests_it_left(self):
        followup = {"slug": "later", "title": "Later work", "state": "no party yet"}
        with_followup = dict(_BOARD, parties=[dict(_BOARD["parties"][0], followups=[followup])])
        self.assertIn(
            "left: later — Later work (no party yet)", _render(with_followup, "all", "all", "parties", "text")
        )
        self.assertNotIn("left: ", _render(_BOARD, "all", "all", "parties", "text"))

    def test_party_quest_and_task_show_dates_only_when_known(self):
        def rendered(quest_dates, task_dates):
            task = {
                "tid": "T01",
                "title": "First",
                "state": "active",
                "dates": task_dates,
                "summary": None,
                "blocked_reason": None,
                "card_url": None,
                "prs": [],
            }
            quest = {
                "slug": "q",
                "title": "Q",
                "dates": quest_dates,
                "tasks": [task],
                "discarded": [],
                "close_blockers": None,
                "move_targets": [],
                "after": None,
                "order_options": [],
                "releasable": False,
            }
            parties = [dict(_BOARD["parties"][0], quests=[quest])]
            return _render(dict(_BOARD, parties=parties), "all", "all", "parties", "text")

        shown = rendered("created QUESTDATE", "created TASKDATE")
        self.assertIn("QUESTDATE", shown)
        self.assertIn("TASKDATE", shown)
        hidden = rendered(None, None)
        self.assertNotIn("QUESTDATE", hidden)
        self.assertNotIn("TASKDATE", hidden)

    def test_party_pr_shows_the_behind_pill_only_when_behind(self):
        def rendered(behind):
            pr = {
                "repo": "o/r",
                "number": 1,
                "lifecycle": "ready",
                "task": None,
                "needs_ask_answer": False,
                "ask_id": None,
                "needs_human_pr_review": False,
                "fixes_main": False,
                "fixes_flaky": False,
                "blocked_external": None,
                "party": "a",
                "checks_failing": 0,
                "checks_passing": 0,
                "checks_pending": 0,
                "what": "w",
                "waits": None,
                "branch": None,
                "base_branch": None,
                "review_reasons": [],
                "behind": behind,
                "card": None,
                "card_url": None,
                "dates": None,
                "url": "https://example.com/pr",
            }
            party = dict(_BOARD["parties"][0], prs=[pr])
            return _render(dict(_BOARD, parties=[party]), "all", "all", "parties", "text")

        self.assertIn("3 behind main", rendered("3 behind main"))
        self.assertNotIn("behind", rendered(None))

    def test_party_pr_and_claim_show_dates_only_when_known(self):
        def rendered(party_dates, pr_dates, claim_dates):
            pr = {
                "repo": "o/r",
                "number": 1,
                "lifecycle": "ready",
                "needs_ask_answer": False,
                "ask_id": None,
                "needs_human_pr_review": False,
                "fixes_main": False,
                "fixes_flaky": False,
                "blocked_external": None,
                "party": "a",
                "checks_failing": 0,
                "checks_passing": 0,
                "checks_pending": 0,
                "what": "w",
                "waits": None,
                "branch": None,
                "base_branch": None,
                "review_reasons": [],
                "card": None,
                "card_url": None,
                "dates": pr_dates,
                "url": "https://example.com/pr",
            }
            claim = {"area": "src/x", "expires_at": "2026-10-24T11:00:00+00:00", "dates": claim_dates}
            party = dict(_BOARD["parties"][0], dates=party_dates, prs=[pr], claims=[claim])
            return _render(dict(_BOARD, parties=[party]), "all", "all", "parties", "text")

        shown = rendered("created PARTYDATE", "created PRDATE", "created CLAIMDATE")
        for expected in ("PARTYDATE", "PRDATE", "src/x (created CLAIMDATE)"):
            self.assertIn(expected, shown)
        hidden = rendered(None, None, None)
        for unexpected in ("PARTYDATE", "PRDATE", "CLAIMDATE"):
            self.assertNotIn(unexpected, hidden)
        self.assertIn("claims: src/x", hidden)

    def test_writes_go_through_send_post(self):
        for expected in (
            '"/api/quests/create-open"',
            '"/api/quests/" + quest.slug + "/take"',
            '"/api/quests/" + quest.slug + "/release"',
        ):
            self.assertIn(expected, _APP_JS)


def _flatten(node):
    yield node
    for child in node["children"]:
        yield from _flatten(child)


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebAskTextBehaviorTests(unittest.TestCase):
    def _asks_tree(self, context_text, recommend):
        ask = _ask(context=context_text, recommend=recommend)
        rendered = _render(dict(_BOARD, asks=[ask]), "all", "all", "asks", "tree")
        return list(_flatten(json.loads(rendered)))

    def test_context_builds_paragraphs_breaks_and_bold(self):
        nodes = self._asks_tree("one\ntwo **bold**\n\nthree", None)
        self.assertEqual(sum(1 for node in nodes if node["tag"] == "br"), 1)
        self.assertEqual(
            [node["text"] for node in nodes if node["tag"] == "strong" and node["text"] == "bold"], ["bold"]
        )
        self.assertEqual(
            sum(
                1 for node in nodes if node["tag"] == "p" and node["children"] and node["children"][0]["tag"] == "#text"
            ),
            2,
        )

    def test_markup_in_text_stays_text(self):
        nodes = self._asks_tree("<script>x</script>", None)
        self.assertFalse([node for node in nodes if node["tag"] == "script"])
        self.assertIn("<script>x</script>", [node["text"] for node in nodes])

    def test_recommend_shows_only_when_set(self):
        shown = self._asks_tree("ctx", "do **this**")
        self.assertTrue([node for node in shown if node["className"] == "ask-recommend"])
        hidden = self._asks_tree("ctx", None)
        self.assertFalse([node for node in hidden if node["className"] == "ask-recommend"])


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebAskCardBehaviorTests(unittest.TestCase):
    def _card(self, mode, **kwargs):
        ask = _ask(options=["alpha", "beta", "gamma"], **kwargs.pop("ask", {}))
        rendered = _render_at(dict(_BOARD, asks=[ask]), _view_hash("all", "all"), "asks", mode, token="t", **kwargs)
        return json.loads(rendered)

    def _radios(self, tree):
        return _find(tree, lambda n: n["tag"] == "input" and n["type"] == "radio")

    def _answer_button(self, tree):
        return _find(tree, lambda n: n["tag"] == "button" and n["text"] == "Answer")[0]

    def _textarea(self, tree):
        return _find(tree, lambda n: n["tag"] == "textarea")[0]

    def test_options_are_radios_plus_other_and_no_options_paragraph(self):
        tree = self._card("tree")
        self.assertEqual(len(self._radios(tree)), 4)
        labels = [n["text"] for n in _find(tree, lambda n: n["tag"] == "label")]
        self.assertEqual([label for label in labels if label], [])
        spans = [n["text"] for n in _find(tree, lambda n: n["tag"] == "span")]
        for expected in ("alpha", "beta", "gamma", "Other\u2026"):
            self.assertIn(expected, spans)
        self.assertFalse([n for n in _find(tree, lambda n: n["tag"] == "p") if n["text"].startswith("options:")])
        self.assertEqual([n["attrs"]["role"] for n in _find(tree, lambda n: n["tag"] == "fieldset")], ["radiogroup"])

    def test_answer_is_disabled_until_a_choice_and_posts_the_chosen_option(self):
        before = self._card("tree")
        self.assertTrue(self._answer_button(before)["disabled"])
        actions = [{"choose": 1}, {"click": "Answer"}]
        after = self._card("tree", actions=actions[:1])
        self.assertFalse(self._answer_button(after)["disabled"])
        self.assertEqual(self._card("posts", actions=actions), [["/api/asks/3/answer", {"answer": "beta"}]])

    def test_other_reveals_the_textarea_and_posts_the_typed_text(self):
        self.assertTrue(self._textarea(self._card("tree"))["hidden"])
        opened = self._card("tree", actions=[{"choose": 3}])
        self.assertFalse(self._textarea(opened)["hidden"])
        self.assertTrue(self._answer_button(opened)["disabled"])
        actions = [{"choose": 3}, {"type": "something else"}, {"click": "Answer"}]
        self.assertEqual(self._card("posts", actions=actions), [["/api/asks/3/answer", {"answer": "something else"}]])

    def test_an_ask_without_options_shows_the_textarea_and_no_radios(self):
        ask = _ask(options=[])
        rendered = _render_at(dict(_BOARD, asks=[ask]), _view_hash("all", "all"), "asks", "tree")
        tree = json.loads(rendered)
        self.assertEqual(self._radios(tree), [])
        self.assertFalse(self._textarea(tree)["hidden"])

    def _tagged(self, recommend):
        tree = self._card("tree", ask={"recommend": recommend})
        cards = _find(tree, lambda n: n["tag"] == "label")
        return [[c["text"] for c in card["children"] if c["tag"] == "span"] for card in cards]

    def test_recommended_tag_marks_only_the_option_the_recommendation_contains(self):
        tagged = self._tagged("Go with BETA because it is cheaper")
        self.assertEqual(tagged, [["alpha"], ["beta", "recommended"], ["gamma"], ["Other\u2026"]])

    def test_no_recommended_tag_without_a_match(self):
        for recommend in (None, "none of them"):
            tagged = self._tagged(recommend)
            self.assertFalse([spans for spans in tagged if "recommended" in spans])

    def test_selection_survives_a_rerender(self):
        tree = self._card("tree", actions=[{"choose": 2}], steps=["poll"])
        self.assertEqual([n["checked"] for n in self._radios(tree)], [False, False, True, False])
        self.assertFalse(self._answer_button(tree)["disabled"])

    def test_typed_other_text_survives_a_rerender(self):
        tree = self._card("tree", actions=[{"choose": 3}, {"type": "kept"}], steps=["poll"])
        self.assertEqual(self._textarea(tree)["value"], "kept")
        self.assertFalse(self._textarea(tree)["hidden"])

    def test_meta_is_one_muted_line(self):
        tree = self._card("tree")
        meta = _find(tree, lambda n: "ask-meta" in n["className"])
        self.assertEqual(len(meta), 1)
        texts = [child["text"] for child in meta[0]["children"]]
        self.assertEqual(texts[0], "#3 \u00b7 a \u00b7 card:ABC-1")
        self.assertIn("blocks 0 of 1 (may be stale)", texts)


def _render_opened(board, out_id, responses, open_summaries):
    return node_harness.request(
        _HARNESS_NAME,
        {
            "src": str(_APP_JS_PATH),
            "data": board,
            "hash": _view_hash("all", "all"),
            "outId": out_id,
            "mode": "tree",
            "responses": responses,
            "open": open_summaries,
        },
    )


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebMultilineAnswerBehaviorTests(unittest.TestCase):
    def _breaks(self, rendered):
        return sum(1 for node in _flatten(json.loads(rendered)) if node["tag"] == "br")

    def test_answered_list_keeps_answer_line_breaks(self):
        answered_model = {
            "asks": [
                {
                    "id": 5,
                    "party": "alpha",
                    "question": "Q",
                    "answer": "one\ntwo",
                    "answered_at": None,
                    "dates": None,
                    "share": {"text": "t", "html": "h"},
                }
            ],
            "total": 1,
            "page": 1,
            "page_count": 1,
        }
        rendered = _render_opened(
            _BOARD, "answered-asks", {"/api/asks/answered?page=1": answered_model}, ["answered asks"]
        )
        self.assertEqual(self._breaks(rendered), 1)

    def test_ask_detail_keeps_answer_line_breaks(self):
        detail_model = {"refs": [], "origin": None, "resume": None, "answer": "one\ntwo\nthree"}
        rendered = _render_opened(
            dict(_BOARD, asks=[_ask(context="ctx", recommend=None)]), "asks", {"/api/asks/3": detail_model}, ["detail"]
        )
        self.assertEqual(self._breaks(rendered), 2)


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebCopyAskBehaviorTests(unittest.TestCase):
    _SHARE = {"text": "plain share", "html": "<p>html share</p>"}

    def _copy(self, board, out_id, responses, open_summaries):
        payload = {
            "src": str(_APP_JS_PATH),
            "data": board,
            "hash": _view_hash("all", "all"),
            "outId": out_id,
            "responses": responses,
            "open": open_summaries,
            "click": "Copy",
        }
        buttons = [
            node
            for node in _flatten(json.loads(node_harness.request(_HARNESS_NAME, dict(payload, mode="tree"))))
            if node["tag"] == "button" and node["text"] == "Copy"
        ]
        written = node_harness.request(_HARNESS_NAME, dict(payload, mode="clipboard"))
        return buttons, json.loads(written)

    def test_open_ask_copy_writes_html_and_plain_text(self):
        buttons, written = self._copy(dict(_BOARD, asks=[_ask()]), "asks", {}, [])
        self.assertEqual(len(buttons), 1)
        self.assertIn("Copy question", buttons[0]["title"])
        self.assertEqual(written, [["text/html", "<p>html share</p>"], ["text/plain", "plain share"]])

    def test_answered_ask_copy_writes_html_and_plain_text(self):
        answered_model = {
            "asks": [dict(_ask(state="answered", answer="yes", answered_at=None, dates=None))],
            "total": 1,
            "page": 1,
            "page_count": 1,
        }
        buttons, written = self._copy(
            _BOARD, "answered-asks", {"/api/asks/answered?page=1": answered_model}, ["answered asks"]
        )
        self.assertEqual(len(buttons), 1)
        self.assertEqual(written, [["text/html", "<p>html share</p>"], ["text/plain", "plain share"]])


def _leaf_text(node):
    if not node["children"]:
        return node["text"]
    return node["text"] + "".join(_leaf_text(child) for child in node["children"])


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebBlockedLineBehaviorTests(unittest.TestCase):
    def _line(self, detail):
        entry = {
            "party": "alpha",
            "wait": "permission",
            "since": None,
            "detail": detail,
            "label": "waiting-permission 27m",
        }
        tree = json.loads(_render(dict(_BOARD, blocked=[entry]), "all", "all", "asks", "tree"))
        lines = [node for node in _flatten(tree) if node["className"] == "blocked-session"]
        return _leaf_text(lines[0])

    def test_party_status_and_detail_are_separated(self):
        self.assertEqual(
            self._line("Claude needs your permission"),
            "alpha · waiting-permission 27m · Claude needs your permission",
        )

    def test_no_trailing_separator_without_detail(self):
        self.assertEqual(self._line(None), "alpha · waiting-permission 27m")


def _dnode(kind, ref, state, owner, children, title=None, note=None):
    return {
        "kind": kind,
        "ref": ref,
        "title": ref if title is None else title,
        "note": note,
        "state": state,
        "owner": owner,
        "asks": [],
        "next_step": None,
        "progress": None,
        "added_by": None,
        "added_at": None,
        "loot": [],
        "after": None,
        "children": children,
    }


_DUNGEON = {
    "slug": "payments",
    "project": "acme",
    "title": "Payments revamp",
    "goal": "Ship the flow",
    "done_when": "All merged",
    "state": "open",
    "created_by": "alpha",
    "created_at": "2026-12-01T00:00:00Z",
    "counts": {
        "total": 5,
        "done": 2,
        "doing": 1,
        "blocked": 0,
        "waiting": 0,
        "todo": 2,
        "unknown": 0,
        "no_owner": 1,
    },
    "loot": [],
    "loot_counts": {},
    "verdict": {"mode": "parallel", "reason": "no shared files"},
    "nodes": [
        _dnode(
            "quest",
            "wave",
            "done",
            "alpha",
            [_dnode("task", "wave/T01", "todo", "beta", [], title="Late step")],
        ),
        _dnode("item", "docs", "todo", None, [], title="<b>Write</b> docs", note="<b>Write</b> docs"),
        _dnode("item", "old", "done", None, [], title="Old thing", note="Old thing"),
        _dnode("pr", "o/r#1", "doing", "gamma", [], title="Open pr"),
        _dnode("epic", "loose", "todo", None, []),
    ],
}


def _render_dungeon_board(board, mode, **extra):
    request = {
        "src": str(_APP_JS_PATH),
        "data": board,
        "hash": "#dungeons",
        "outId": "dungeons",
        "mode": mode,
    }
    return node_harness.request(_HARNESS_NAME, dict(request, **extra))


def _render_dungeons(dungeons, mode, suggestions=(), **extra):
    board = dict(_BOARD, dungeons=dungeons, project_names=["acme"], dungeon_suggestions=list(suggestions))
    return _render_dungeon_board(board, mode, **extra)


_EXPAND = {"click": "\u25b8 Payments revamp"}


def _find(tree, predicate):
    return [node for node in _flatten(tree) if predicate(node)]


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebDungeonBehaviorTests(unittest.TestCase):
    def _text(self, **extra):
        return _render_dungeons([_DUNGEON], "text", actions=[_EXPAND], **extra)

    def _expanded_tree(self, actions):
        return json.loads(_render_dungeons([_DUNGEON], "tree", actions=[_EXPAND] + actions))

    def test_collapsed_card_shows_chips_and_no_owner_count_without_the_tree(self):
        text = _render_dungeons([_DUNGEON], "text")
        for expected in ("Payments revamp", "payments", "2/5 done", "2 done", "1 doing", "2 todo", "1 no owner"):
            self.assertIn(expected, text)
        for hidden in ("goal:", "quest", "Late step", "Link piece", "Clear dungeon"):
            self.assertNotIn(hidden, text)

    def test_chips_skip_states_without_pieces(self):
        chips = _find(
            json.loads(_render_dungeons([_DUNGEON], "tree")), lambda n: n["className"].startswith("pill dungeon-chip")
        )
        self.assertEqual([chip["text"] for chip in chips], ["2 done", "1 doing", "2 todo"])

    def test_expanding_shows_goal_filters_legend_and_tree(self):
        text = self._text()
        for expected in ("goal: Ship the flow", "done when: All merged", "Late step", "Link piece", "Clear dungeon"):
            self.assertIn(expected, text)
        tree = self._expanded_tree([])
        self.assertTrue(_find(tree, lambda n: n["className"] == "dungeon-legend muted"))
        self.assertTrue(_find(tree, lambda n: n["tag"] == "select"))

    def test_expanded_card_shows_the_verdict(self):
        self.assertIn("Verdict: run in parallel  — no shared files", self._text())
        raid = dict(_DUNGEON, verdict={"mode": "raid", "reason": "quest b runs after quest a"})
        tree = json.loads(_render_dungeons([raid], "tree", actions=[_EXPAND]))
        lines = _find(tree, lambda n: n["className"] == "dungeon-verdict dungeon-verdict-raid")
        self.assertEqual(len(lines), 1)

    def test_row_shows_after_and_waits_on(self):
        node = dict(_dnode("quest", "late", "todo", "beta", []), after="wave", next_step="ask #3 open")
        text = _render_dungeons([dict(_DUNGEON, nodes=[node])], "text", actions=[_EXPAND])
        self.assertIn("after wave", text)
        self.assertIn("waits on ask #3 open", text)

    def test_expanding_twice_collapses_again(self):
        collapsed = {"click": "\u25be Payments revamp"}
        text = _render_dungeons([_DUNGEON], "text", actions=[_EXPAND, collapsed])
        self.assertNotIn("Late step", text)

    def test_glyphs_carry_their_state_as_title(self):
        glyphs = _find(self._expanded_tree([]), lambda n: "dungeon-glyph" in n["className"] and n["text"] == "\u25b6")
        self.assertEqual({glyph["title"] for glyph in glyphs}, {"doing"})

    def test_legend_names_every_state(self):
        titles = {n["title"] for n in _find(self._expanded_tree([]), lambda n: "dungeon-glyph" in n["className"])}
        self.assertEqual(titles, {"done", "doing", "blocked", "waiting", "todo", "unknown"})

    def test_row_splits_kind_ref_title_and_owner(self):
        tree = self._expanded_tree([])
        pills = _find(tree, lambda n: n["className"].startswith("pill party-pill party-color-"))
        self.assertEqual({pill["text"] for pill in pills}, {"alpha", "beta", "gamma"})
        no_owner = _find(tree, lambda n: n["className"] == "pill dungeon-no-owner" and n["text"] == "no owner")
        self.assertEqual(len(no_owner), 1)
        self.assertIn("Late step", self._text())

    def test_progress_shows_as_bar_and_fraction(self):
        node = _dnode("quest", "q", "doing", "alpha", [])
        node["progress"] = {"done": 4, "total": 14}
        text = _render_dungeons([dict(_DUNGEON, nodes=[node])], "text", actions=[_EXPAND])
        self.assertIn("4/14", text)

    def test_free_text_stays_literal(self):
        tags = {node["tag"] for node in _flatten(self._expanded_tree([]))}
        self.assertNotIn("b", tags)
        self.assertIn("<b>Write</b> docs", self._text())

    def test_default_filter_hides_done_leaves_but_keeps_ancestors_of_open_ones(self):
        text = self._text()
        self.assertIn("wave", text)
        self.assertIn("Late step", text)
        self.assertNotIn("Old thing", text)

    def test_state_filter_all_shows_done_pieces(self):
        text = _render_dungeons(
            [_DUNGEON], "text", actions=[_EXPAND, {"change": {"key": "dungeon-state", "value": "all"}}]
        )
        self.assertIn("Old thing", text)

    def test_owner_filter_keeps_matching_ancestors(self):
        text = _render_dungeons(
            [_DUNGEON], "text", actions=[_EXPAND, {"change": {"key": "dungeon-owner", "value": "beta"}}]
        )
        self.assertIn("Late step", text)
        self.assertNotIn("<b>Write</b> docs", text)
        self.assertNotIn("Open pr", text)

    def test_no_owner_filter_lists_unowned_pieces(self):
        text = _render_dungeons(
            [_DUNGEON], "text", actions=[_EXPAND, {"change": {"key": "dungeon-owner", "value": "no owner"}}]
        )
        self.assertIn("loose", text)
        self.assertNotIn("Open pr", text)
        self.assertNotIn("<b>Write</b> docs", text)

    def test_collapse_hides_children(self):
        text = _render_dungeons([_DUNGEON], "text", actions=[_EXPAND, {"click": "\u25be"}])
        self.assertNotIn("Late step", text)

    def test_row_has_no_controls_until_selected(self):
        tree = self._expanded_tree([])
        self.assertEqual(_find(tree, lambda n: n["tag"] == "button" and n["text"] == "Unlink"), [])
        self.assertFalse(_find(tree, lambda n: n["dataset"].get("focusKey", "") == "dungeon-payments-docs"))

    def test_item_detail_holds_state_select_and_unlink(self):
        tree = self._expanded_tree([{"click": "docs"}])
        detail = _find(tree, lambda n: n["className"] == "dungeon-detail muted")[0]
        self.assertIn("owner: none", detail["text"] + "".join(_leaf_text(c) for c in detail["children"]))
        self.assertEqual(len(_find(detail, lambda n: n["tag"] == "select")), 1)
        self.assertEqual(len(_find(detail, lambda n: n["tag"] == "button" and n["text"] == "Unlink")), 1)

    def test_nested_piece_detail_has_no_unlink(self):
        tree = self._expanded_tree([{"click": "wave/T01"}])
        detail = _find(tree, lambda n: n["className"] == "dungeon-detail muted")[0]
        self.assertEqual(_find(detail, lambda n: n["tag"] == "button"), [])
        self.assertEqual(_find(detail, lambda n: n["tag"] == "select"), [])

    def test_unlink_in_detail_posts_the_ref(self):
        posts = _render_dungeons(
            [_DUNGEON], "posts", actions=[_EXPAND, {"click": "docs"}, {"click": "Unlink"}], token="t"
        )
        self.assertEqual(json.loads(posts), [["/api/dungeons/payments/unlink", {"ref": "item:docs"}]])

    def test_ask_ids_in_detail_link_to_the_asks(self):
        node = dict(_dnode("quest", "q", "blocked", "alpha", []), asks=[7, 9])
        tree = json.loads(_render_dungeons([dict(_DUNGEON, nodes=[node])], "tree", actions=[_EXPAND, {"click": "q"}]))
        links = _find(tree, lambda n: n["tag"] == "a")
        self.assertEqual([link["text"] for link in links], ["#7", "#9"])

    def test_link_form_posts_kind_and_ref(self):
        actions = [
            _EXPAND,
            {"change": {"key": "dungeon-link-kind-payments", "value": "pr"}},
            {"change": {"key": "quest-link-payments-ref", "value": "o/r#4"}},
            {"click": "Link piece"},
        ]
        posts = json.loads(_render_dungeons([_DUNGEON], "posts", actions=actions, token="t"))
        self.assertEqual(posts, [["/api/dungeons/payments/link", {"ref": "pr:o/r#4", "note": None}]])

    def test_link_form_offers_every_kind_the_server_accepts(self):
        tree = self._expanded_tree([])
        select = _find(tree, lambda n: n["tag"] == "select" and n["value"] == "quest")[0]
        self.assertEqual(
            [option["text"] for option in select["children"]], ["quest", "epic", "task", "pr", "card", "item"]
        )

    def _board_with_refs(self):
        party = dict(_BOARD["parties"][0])
        party["prs"] = [{"repo": "o/r", "number": 3}]
        party["quests"] = [{"slug": "mine", "tasks": [{"tid": "T01", "prs": [{"repo": "o/r", "number": 5}]}]}]
        return dict(
            _BOARD,
            dungeons=[_DUNGEON],
            project_names=["acme"],
            dungeon_suggestions=[],
            quest_boards=[_QUEST_BOARD],
            parties=[party],
        )

    def _datalist(self, kind):
        actions = [_EXPAND, {"change": {"key": "dungeon-link-kind-payments", "value": kind}}]
        tree = json.loads(_render_dungeon_board(self._board_with_refs(), "tree", actions=actions))
        lists = _find(tree, lambda n: n["tag"] == "datalist")
        return [[option["text"] for option in lst["children"]] for lst in lists]

    def test_datalist_lists_known_refs_for_the_kind(self):
        self.assertEqual(self._datalist("quest"), [["mine", "pre"]])
        self.assertEqual(self._datalist("epic"), [["demo"]])
        self.assertEqual(self._datalist("task"), [["demo/T03", "demo/T04", "mine/T01", "pre/T01", "pre/T02"]])
        self.assertEqual(self._datalist("pr"), [["o/r#3", "o/r#5"]])

    def test_ref_input_points_at_the_datalist(self):
        actions = [_EXPAND, {"change": {"key": "dungeon-link-kind-payments", "value": "pr"}}]
        tree = json.loads(_render_dungeon_board(self._board_with_refs(), "tree", actions=actions))
        datalist = _find(tree, lambda n: n["tag"] == "datalist")[0]
        refs = _find(tree, lambda n: n["tag"] == "input" and "list" in n["attrs"])
        self.assertEqual([ref["attrs"]["list"] for ref in refs], [datalist["id"]])

    def test_datalist_is_skipped_for_kinds_without_data(self):
        self.assertEqual(self._datalist("card"), [])
        self.assertEqual(self._datalist("item"), [])

    def test_suggestions_are_closed_by_default_and_show_without_dungeons(self):
        suggestion = [{"project": "acme", "lines": ["possible dungeon: epic e spans parties a, b"]}]
        tree = json.loads(_render_dungeons([], "tree", suggestion))
        details = _find(tree, lambda n: n["tag"] == "details" and n["children"][0]["text"] == "suggestions (1)")
        self.assertEqual(len(details), 1)
        self.assertFalse(details[0]["open"])
        self.assertIn("possible dungeon: epic e spans parties a, b", _render_dungeons([], "text", suggestion))

    def test_suggestions_stay_literal(self):
        suggestion = [{"project": "acme", "lines": ["ungrouped loose work: quest <b>x</b> (1 task)"]}]
        self.assertIn("quest <b>x</b> (1 task)", _render_dungeons([_DUNGEON], "text", suggestion))
        tags = {node["tag"] for node in _flatten(json.loads(_render_dungeons([_DUNGEON], "tree", suggestion)))}
        self.assertNotIn("b", tags)

    def test_no_suggestions_render_no_suggestion_block(self):
        self.assertNotIn("suggestions", _render_dungeons([], "text"))

    def _add_details(self, tree):
        return _find(tree, lambda n: n["tag"] == "details" and n["children"][0]["text"] == "new dungeon")[0]

    def test_new_dungeon_form_is_closed_by_default(self):
        self.assertFalse(self._add_details(json.loads(_render_dungeons([], "tree")))["open"])

    def test_suggestion_button_prefills_the_project_and_opens_the_form(self):
        board = dict(
            _BOARD,
            dungeons=[],
            project_names=["acme", "beta"],
            dungeon_suggestions=[{"project": "beta", "lines": ["possible dungeon: cards under AB-1: AB-2"]}],
        )
        tree = json.loads(
            _render_dungeon_board(board, "tree", actions=[{"open": ["suggestions (1)"]}, {"click": "New dungeon"}])
        )
        details = self._add_details(tree)
        self.assertTrue(details["open"])
        project = _find(details, lambda n: n["tag"] == "select")[0]
        self.assertEqual(project["value"], "beta")

    def test_open_dungeon_offers_actions_and_cleared_does_not(self):
        text = self._text()
        for expected in ("Add dungeon", "Link piece", "Clear dungeon"):
            self.assertIn(expected, text)
        cleared = _render_dungeons([dict(_DUNGEON, state="cleared")], "text", actions=[_EXPAND])
        for gone in ("Link piece", "Clear dungeon"):
            self.assertNotIn(gone, cleared)
        detail = _render_dungeons([dict(_DUNGEON, state="cleared")], "text", actions=[_EXPAND, {"click": "docs"}])
        self.assertNotIn("Unlink", detail)

    def _sidebar(self, dungeons):
        return _render_dungeons(dungeons, "text", outId="sidebar")

    def _loot_entries(self):
        return [
            {"id": 1, "kind": "delivers", "text": "<b>Report</b>", "state": "dropped", "source": "dungeon"},
            {"id": 2, "kind": "unlocks", "text": "Fast pay", "state": "promised", "source": "dungeon"},
            {"id": 3, "kind": "delivers", "text": "Docs", "state": "promised", "source": "quest:wave"},
        ]

    def _loot_dungeon(self, **extra):
        return dict(_DUNGEON, **dict({"loot": self._loot_entries()}, **extra))

    def test_collapsed_card_shows_the_loot_chip_only_with_loot(self):
        self.assertIn("loot 1/3", _render_dungeons([self._loot_dungeon()], "text"))
        self.assertNotIn("loot", _render_dungeons([_DUNGEON], "text").replace("Clear", ""))

    def test_expanded_card_groups_loot_by_kind_with_glyph_titles_and_source(self):
        tree = json.loads(_render_dungeons([self._loot_dungeon()], "tree", actions=[_EXPAND]))
        groups = _find(tree, lambda n: n["className"] == "loot-group")
        self.assertEqual([group["children"][0]["text"] for group in groups], ["unlocks", "delivers"])
        glyphs = _find(tree, lambda n: "loot-glyph" in n["className"])
        self.assertEqual(
            [(g["text"], g["title"]) for g in glyphs],
            [("\u25c7", "promised"), ("\u25c6", "dropped"), ("\u25c7", "promised")],
        )
        text = _render_dungeons([self._loot_dungeon()], "text", actions=[_EXPAND])
        self.assertIn("<b>Report</b>", text)
        self.assertIn("quest:wave", text)
        self.assertEqual(_find(tree, lambda n: n["tag"] == "b"), [])

    def test_quest_node_shows_its_loot_fraction(self):
        node = dict(
            _dnode("quest", "q", "doing", "alpha", []),
            loot=[{"id": 4, "kind": "removes", "text": "x", "state": "dropped"}],
        )
        text = _render_dungeons([dict(_DUNGEON, nodes=[node])], "text", actions=[_EXPAND])
        self.assertIn("loot 1/1", text)

    def _loot_posts(self, actions, dungeon):
        return json.loads(_render_dungeons([dungeon], "posts", actions=[_EXPAND] + actions, token="t"))

    def test_dungeon_loot_buttons_toggle_state(self):
        posts = self._loot_posts([{"click": "Mark promised"}], self._loot_dungeon())
        self.assertEqual(posts, [["/api/loot/1/set", {"state": "promised"}]])
        posts = self._loot_posts([{"click": "Mark dropped"}], self._loot_dungeon())
        self.assertEqual(posts, [["/api/loot/2/set", {"state": "dropped"}]])

    def test_quest_loot_has_discard_but_no_set_button(self):
        dungeon = self._loot_dungeon(loot=self._loot_entries()[2:])
        text = _render_dungeons([dungeon], "text", actions=[_EXPAND])
        self.assertIn("Discard", text)
        self.assertNotIn("Mark ", text)

    def test_discard_asks_a_reason_then_posts(self):
        actions = [{"click": "Discard"}, {"fill": "stale"}, {"clickDialog": "Discard"}]
        posts = self._loot_posts(actions, self._loot_dungeon(loot=self._loot_entries()[:1]))
        self.assertEqual(posts, [["/api/loot/1/discard", {"reason": "stale"}]])

    def test_add_loot_form_posts_kind_and_text(self):
        actions = [
            {"change": {"key": "loot-kind-dungeon:payments", "value": "removes"}},
            {"change": {"key": "loot-text-dungeon:payments", "value": "No more retries"}},
            {"click": "Add loot"},
        ]
        posts = self._loot_posts(actions, _DUNGEON)
        self.assertEqual(
            posts, [["/api/loot/add", {"owner": "dungeon:payments", "kind": "removes", "text": "No more retries"}]]
        )

    def test_cleared_dungeon_shows_loot_without_buttons(self):
        text = _render_dungeons([self._loot_dungeon(state="cleared")], "text", actions=[_EXPAND])
        self.assertIn("Fast pay", text)
        for gone in ("Add loot", "Discard", "Mark "):
            self.assertNotIn(gone, text)

    def test_sidebar_counts_open_dungeons(self):
        text = self._sidebar([_DUNGEON, dict(_DUNGEON, slug="b", state="cleared")])
        self.assertIn("dungeons (1)", text)

    def test_sidebar_badge_counts_open_dungeons_with_blocked_or_no_owner_pieces(self):
        owned_counts = dict(_DUNGEON["counts"], no_owner=0)
        owned = dict(_DUNGEON, slug="owned", counts=owned_counts, nodes=[_dnode("quest", "q", "doing", "alpha", [])])
        blocked = dict(
            _DUNGEON, slug="blocked", counts=owned_counts, nodes=[_dnode("quest", "q", "blocked", "alpha", [])]
        )
        nested = dict(
            _DUNGEON,
            slug="nested",
            nodes=[_dnode("quest", "q", "doing", "alpha", [_dnode("task", "q/T01", "todo", None, [])])],
        )
        cleared = dict(_DUNGEON, slug="cleared", state="cleared")
        text = self._sidebar([owned, blocked, nested, cleared, _DUNGEON])
        self.assertIn("3 need attention", text)
        self.assertNotIn("need attention", self._sidebar([owned]))

    def test_open_quest_shows_its_dungeons(self):
        board = dict(_BOARD, quest_boards=[_QUEST_BOARD])
        self.assertIn("dungeon: payments, growth", _render(board, "all", "all", "quest-board", "text"))


_THEME_JS_PATH = _APP_JS_PATH.parent / "theme.js"


class WebBoardErrorTests(unittest.TestCase):
    def _generated_at(self, status):
        request = {
            "src": str(_APP_JS_PATH),
            "data": _BOARD,
            "hash": _view_hash("all", "all"),
            "outId": "generated-at",
            "mode": "text",
            "boardStatus": status,
            "token": "bad",
        }
        return node_harness.request(_HARNESS_NAME, request)

    def _screen(self, mode, **extra):
        request = {
            "src": str(_APP_JS_PATH),
            "data": _BOARD,
            "hash": _view_hash("all", "all"),
            "outId": "state-screen",
            "mode": mode,
        }
        return node_harness.request(_HARNESS_NAME, dict(request, **extra))

    def test_no_token_shows_only_the_session_link_message(self):
        self.assertEqual(
            " ".join(self._screen("text", token="").split()),
            "This board needs its session link. Run guild web and open the URL it prints (it ends in #t=…).",
        )
        hidden = json.loads(self._screen("hidden", token=""))
        self.assertIn("board-main", hidden)
        self.assertIn("bases-row", hidden)
        self.assertNotIn("state-screen", hidden)

    def test_session_link_message_renders_guild_web_as_code(self):
        tree = json.loads(self._screen("tree", token=""))
        codes = _find(tree, lambda n: n["tag"] == "code")
        self.assertEqual([code["text"] for code in codes], ["guild web"])
        self.assertNotIn("`", self._screen("text", token=""))

    def test_forbidden_board_says_the_link_is_out_of_date(self):
        text = " ".join(self._screen("text", boardStatus=403, token="bad").split())
        self.assertIn("out of date", text)
        self.assertIn("Run guild web and open the URL it prints", text)
        self.assertIn("board-main", json.loads(self._screen("hidden", boardStatus=403, token="bad")))

    def test_first_load_shows_only_the_loading_line(self):
        self.assertEqual(self._screen("text", boardPending=True, token="t"), "loading…")
        hidden = json.loads(self._screen("hidden", boardPending=True, token="t"))
        self.assertIn("board-main", hidden)
        self.assertNotIn("state-screen", hidden)

    def test_valid_board_leaves_the_state_screen(self):
        self.assertEqual(self._screen("text", token="t"), "")
        hidden = json.loads(self._screen("hidden", token="t"))
        self.assertIn("state-screen", hidden)
        self.assertNotIn("board-main", hidden)
        self.assertNotIn("bases-row", hidden)

    def test_other_board_failure_shows_the_status(self):
        self.assertEqual(self._generated_at(500), "board unavailable (500)")

    def test_forbidden_board_leaves_the_bases_untouched(self):
        request = {
            "src": str(_APP_JS_PATH),
            "data": _BOARD,
            "hash": _view_hash("all", "all"),
            "outId": "bases",
            "mode": "text",
            "boardStatus": 403,
        }
        self.assertEqual(node_harness.request(_HARNESS_NAME, request), "")


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebPolishBehaviorTests(unittest.TestCase):
    def _board(self, **changes):
        return dict(_BOARD, **changes)

    def test_generated_at_is_relative_with_the_iso_in_the_title(self):
        board = self._board(generated_at="2020-01-01T00:00:00+00:00")
        request = {
            "src": str(_APP_JS_PATH),
            "data": board,
            "hash": _view_hash("all", "all"),
            "outId": "generated-at",
        }
        text = node_harness.request(_HARNESS_NAME, dict(request, mode="text"))
        title = node_harness.request(_HARNESS_NAME, dict(request, mode="title"))
        self.assertRegex(text, r"^generated \d+d ago$")
        self.assertEqual(title, "2020-01-01T00:00:00+00:00")

    def test_zero_needs_you_badges_are_hidden(self):
        text = _render(self._board(asks=[{"party": "a"}]), "all", "all", "sidebar", "text")
        self.assertIn("1 ask", text)
        for zero in ("0 ready", "0 review", "0 blocked", "0 waiting human", "0 context high"):
            with self.subTest(badge=zero):
                self.assertNotIn(zero, text)

    def test_needs_you_heading_lists_only_non_zero_buckets(self):
        text = _render(self._board(asks=[{"party": "a"}]), "all", "all", "asks", "text")
        self.assertIn("asks (1)", text)
        self.assertNotIn("blocked (0)", text)
        self.assertNotIn("solo (0)", text)

    def test_empty_needs_you_keeps_the_empty_text(self):
        text = _render(self._board(asks=[], blocked=[]), "all", "all", "asks", "text")
        self.assertEqual(text, "all clear — nothing needs you")

    def test_needs_you_view_shows_only_the_all_clear_line_when_every_inbox_is_empty(self):
        board = self._board()
        hash_value = _view_hash("all", "all")
        self.assertEqual(_render_at(board, hash_value, "asks", "text").strip(), "all clear — nothing needs you")
        for out_id in ("ready-for-you", "ready-for-review"):
            with self.subTest(section=out_id):
                self.assertEqual(_render_at(board, hash_value, out_id, "text"), "")

    def test_all_clear_line_gives_way_when_a_ready_pr_waits(self):
        item = dict(WebReadyForReviewBehaviorTests._ITEM)
        board = self._board(ready_for_review=[item])
        self.assertEqual(_render_at(board, _view_hash("all", "all"), "asks", "text"), "")

    def test_party_view_does_not_show_the_all_clear_line(self):
        self.assertEqual(_render_at(self._board(), "#party/a", "asks", "text"), "")


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebThemeTests(unittest.TestCase):
    def _theme(self, theme, click):
        request = {
            "src": str(_THEME_JS_PATH),
            "data": _BOARD,
            "hash": "",
            "outId": "theme-toggle",
            "mode": "theme",
            "theme": theme,
        }
        if click:
            request["click"] = click
        return json.loads(node_harness.request(_HARNESS_NAME, request))

    def test_guild_is_the_default(self):
        result = self._theme(None, None)
        self.assertEqual(result["theme"], "guild")
        self.assertEqual(result["label"], "\u263e")
        self.assertEqual(result["aria"], "switch to dark theme")

    def test_stored_dark_theme_is_applied(self):
        result = self._theme("dark", None)
        self.assertEqual(result["theme"], "dark")
        self.assertEqual(result["label"], "\u2600")
        self.assertEqual(result["aria"], "switch to light theme")

    def test_stored_light_theme_is_applied(self):
        result = self._theme("light", None)
        self.assertEqual(result["theme"], "light")
        self.assertEqual(result["label"], "\u2694")
        self.assertEqual(result["aria"], "switch to guild theme")

    def test_unknown_stored_theme_falls_back_to_guild(self):
        self.assertEqual(self._theme("neon", None)["theme"], "guild")
        self.assertEqual(self._theme("constructor", None)["theme"], "guild")

    def test_stored_guild_theme_is_applied(self):
        result = self._theme("guild", None)
        self.assertEqual(result["theme"], "guild")
        self.assertEqual(result["label"], "\u263e")
        self.assertEqual(result["aria"], "switch to dark theme")

    def test_toggle_cycles_dark_light_guild_dark(self):
        steps = (
            ("dark", "\u2600", "light", "\u2694", "switch to guild theme"),
            ("light", "\u2694", "guild", "\u263e", "switch to dark theme"),
            (None, "\u263e", "dark", "\u2600", "switch to light theme"),
        )
        for stored, clicked, theme, label, aria in steps:
            with self.subTest(theme=theme):
                result = self._theme(stored, clicked)
                self.assertEqual(result["theme"], theme)
                self.assertEqual(result["stored"], "guild-theme=" + theme)
                self.assertEqual(result["label"], label)
                self.assertEqual(result["aria"], aria)


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebSmallPolishBehaviorTests(unittest.TestCase):
    def _sidebar(self, asks):
        return _render_at(dict(_BOARD, asks=asks), "", "sidebar", "text")

    def test_sidebar_pluralizes_the_ask_count(self):
        one = self._sidebar([_ask(id=1)])
        self.assertIn("1 ask", one)
        self.assertNotIn("1 asks", one)
        self.assertIn("2 asks", self._sidebar([_ask(id=1), _ask(id=2)]))

    def test_sidebar_items_carry_no_emoji(self):
        text = self._sidebar([_ask(id=1)])
        self.assertIsNone(re.search("[\u2600-\u27bf\U0001f300-\U0001faff]", text))

    def test_pr_branch_carries_the_full_name_as_title(self):
        name = "feat/a-very-long-branch-name-that-needs-truncating-in-the-pr-head"
        pr = _pr_row(branch=name)
        board = dict(_BOARD, adventurers=[_adventurer(prs=[pr])])
        tree = json.loads(_render_at(board, "", "adventurers", "tree"))
        branches = _find(tree, lambda n: n["className"] == "branch" and n["text"] == name)
        self.assertEqual([branch["title"] for branch in branches], [name])

    def test_filter_moves_into_the_merge_queue_heading(self):
        queue = {
            "head": None,
            "scope": "party:a",
            "synced_at": "now",
            "synced_label": "synced now",
            "main": [],
            "queue": [],
        }
        tree = json.loads(_render_at(dict(_BOARD, merge_queues=[queue]), "", "merge-queues", "tree"))
        heads = _find(tree, lambda n: n["className"] == "section-head")
        self.assertEqual([[child["text"] for child in head["children"]][:1] for head in heads], [["merge queue"]])
        self.assertEqual(len(heads[0]["children"]), 2)
