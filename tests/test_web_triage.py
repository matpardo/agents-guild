import json
import shutil
import unittest

from tests import node_harness
from tests.test_web_drift import _APP_JS_PATH, _BOARD, _HARNESS_NAME

_TRIAGE = {
    "days": 14,
    "parties": [
        {
            "key": "party:alpha",
            "label": "alpha",
            "age": "parked 21d ago",
            "since": "x",
            "command": "guild revive --party alpha",
            "name": "alpha",
            "state": "active",
            "starred": True,
            "close_command": 'guild party close alpha --pending "<text>"',
        }
    ],
    "quests": [
        {"key": "quest:fix", "label": "fix", "age": "untouched 30d", "since": "x", "command": "c", "slug": "fix"}
    ],
    "ideas": [{"key": "idea:7", "label": "#7 retry", "age": "idle 40d", "since": "x", "command": "c", "id": 7}],
    "adventurers": [
        {"key": "adventurer:3", "label": "3 docs", "age": "done 18d ago", "since": "x", "command": "c", "id": 3}
    ],
    "asks": [
        {"key": "ask:12", "label": "#12 pick db", "age": "open 16d", "since": "x", "command": "guild asks 12", "id": 12}
    ],
}


def _request(triage, **extra):
    board = dict(_BOARD, triage=triage, parties=[dict(_BOARD["parties"][0], name="alpha")])
    return node_harness.request(
        _HARNESS_NAME,
        dict({"src": str(_APP_JS_PATH), "data": board, "hash": "#triage", "outId": "triage", "mode": "text"}, **extra),
    )


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebTriageTests(unittest.TestCase):
    def test_empty_state_names_the_days(self):
        empty = dict(_TRIAGE, parties=[], quests=[], ideas=[], adventurers=[], asks=[])
        self.assertIn("nothing idle for 14 days", _request(empty))

    def test_every_kind_has_a_counted_heading_and_its_rows(self):
        text = _request(_TRIAGE)
        for expected in (
            "parties (1)",
            "quests (1)",
            "ideas (1)",
            "done adventurers (1)",
            "asks (1)",
            "parked 21d ago",
            "#12 pick db",
            "guild asks 12",
        ):
            self.assertIn(expected, text)

    def test_starred_party_is_marked(self):
        self.assertIn("\u2605 alpha", _request(_TRIAGE))

    def test_party_shows_revive_and_close_as_text_only(self):
        text = _request(_TRIAGE)
        self.assertIn("Revive", text)
        self.assertIn('guild party close alpha --pending "<text>"', text)
        self.assertIn("close has no web action", text)
        self.assertNotIn("Close", text)

    def test_quest_can_only_be_assigned(self):
        text = _request(_TRIAGE)
        self.assertIn("Assign", text)
        self.assertIn("no command to drop an open quest", text)

    def test_idea_has_delete_and_adventurer_has_dismiss(self):
        text = _request(_TRIAGE)
        self.assertIn("Delete", text)
        self.assertIn("Dismiss", text)

    def test_revive_posts_to_the_party_route(self):
        posts = json.loads(
            _request(
                _TRIAGE,
                mode="posts",
                token="t",
                click="Revive",
                responses={"/api/parties/alpha/revive": {"message": "ok"}},
            )
        )
        self.assertEqual(posts[0][0], "/api/parties/alpha/revive")

    def test_dismiss_posts_to_the_adventurer_route(self):
        posts = json.loads(_request(_TRIAGE, mode="posts", token="t", click="Dismiss"))
        self.assertTrue(posts[0][0].startswith("/api/adventurers/3"))

    def test_assign_posts_to_the_quest_take_route(self):
        posts = json.loads(_request(_TRIAGE, mode="posts", token="t", click="Assign"))
        self.assertEqual(posts[0][0], "/api/quests/fix/take")
