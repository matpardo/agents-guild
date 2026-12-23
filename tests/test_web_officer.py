import json
import shutil
import unittest

from tests import node_harness
from tests.test_web_drift import _APP_JS_PATH, _BOARD, _HARNESS_NAME


def _bucket(rows, more=0):
    return {"rows": rows, "more": more}


def _party_row(name, bucket_command, **extra):
    return dict(
        {
            "key": "party:" + name,
            "kind": "party",
            "label": name,
            "reason": "idle 20d",
            "command": bucket_command,
            "name": name,
            "starred": False,
            "close_command": 'guild party close {} --pending "<text>"'.format(name),
        },
        **extra,
    )


_EMPTY = {
    "cap": 5,
    "act_now": _bucket([]),
    "revive": _bucket([]),
    "finish": _bucket([]),
    "close": _bucket([]),
    "drop": _bucket([]),
    "pendings": _bucket([]),
    "keeps": [],
    "resolved": [],
}
_OFFICER = dict(
    _EMPTY,
    act_now=_bucket(
        [
            {
                "key": "ask:4",
                "kind": "ask",
                "label": "#4 pick db",
                "reason": "pick db",
                "command": "guild asks 4",
                "id": 4,
            },
            {
                "key": "pr:a/b#2",
                "kind": "pr",
                "label": "a/b#2 title",
                "reason": "ready to merge",
                "command": "guild pr ready-check a/b#2",
                "ref": "a/b#2",
                "url": "https://github.com/a/b/pull/2",
            },
        ],
        3,
    ),
    revive=_bucket([_party_row("alpha", "guild revive --party alpha", starred=True)]),
    finish=_bucket([_party_row("beta", "guild revive --party beta")]),
    close=_bucket([_party_row("gamma", "x")]),
    drop=_bucket([_party_row("delta", "x")]),
    pendings=_bucket(
        [
            {
                "key": "pending:party:eps/g1",
                "kind": "pending",
                "label": "party:eps/g1",
                "reason": "left docs",
                "command": "c",
                "ref": "party:eps/g1",
            }
        ]
    ),
    keeps=[{"party": "zeta", "reason": "vendor", "until": "2099-01-01", "expired": False}],
    resolved=[{"ref": "adventurer:2", "text": "old", "reason": "done", "resolved_at": "x"}],
)


def _request(officer, **extra):
    board = dict(_BOARD, officer=officer)
    return node_harness.request(
        _HARNESS_NAME,
        dict(
            {"src": str(_APP_JS_PATH), "data": board, "hash": "#officer", "outId": "officer", "mode": "text"}, **extra
        ),
    )


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebOfficerTests(unittest.TestCase):
    def test_empty_state(self):
        self.assertIn("nothing to do", _request(_EMPTY))

    def test_buckets_have_counted_headings_and_more(self):
        text = _request(_OFFICER)
        for expected in (
            "act now (5)",
            "close (1)",
            "drop (1)",
            "finish (1)",
            "revive (1)",
            "pendings (1)",
            "+3 more",
            "#4 pick db",
            "a/b#2 title",
        ):
            self.assertIn(expected, text)

    def test_revive_and_finish_have_revive_button_and_close_is_text(self):
        text = _request(_OFFICER)
        self.assertIn("Revive", text)
        self.assertIn('guild party close gamma --pending "<text>"', text)
        self.assertNotIn("Close", text)

    def test_drop_row_has_keep_form_and_pending_has_resolve_form(self):
        text = _request(_OFFICER)
        self.assertIn("Keep", text)
        self.assertIn("Resolve", text)

    def test_keeps_and_resolved_lists_have_undo_buttons(self):
        text = _request(_OFFICER)
        self.assertIn("kept until 2099-01-01: vendor", text)
        self.assertIn("Unkeep", text)
        self.assertIn("Reopen", text)

    def test_keep_posts_party_reason_and_until(self):
        posts = json.loads(
            _request(
                _OFFICER,
                mode="posts",
                token="t",
                actions=[
                    {"change": {"key": "officer-reason|keep|delta", "value": "vendor"}},
                    {"change": {"key": "officer-until|keep|delta", "value": "2099-01-01"}},
                    {"click": "Keep"},
                ],
            )
        )
        self.assertEqual(posts[0][0], "/api/officer/keep")
        self.assertEqual(posts[0][1], {"party": "delta", "reason": "vendor", "until": "2099-01-01"})

    def test_empty_keep_posts_nothing(self):
        posts = json.loads(_request(_OFFICER, mode="posts", token="t", click="Keep"))
        self.assertEqual(posts, [])

    def test_resolve_unkeep_and_reopen_post_their_payloads(self):
        resolve = json.loads(
            _request(
                _OFFICER,
                mode="posts",
                token="t",
                actions=[
                    {"change": {"key": "officer-reason|resolve|party:eps/g1", "value": "by hand"}},
                    {"click": "Resolve"},
                ],
            )
        )
        self.assertEqual(resolve[0], ["/api/officer/resolve", {"ref": "party:eps/g1", "reason": "by hand"}])
        unkeep = json.loads(_request(_OFFICER, mode="posts", token="t", click="Unkeep"))
        self.assertEqual(unkeep[0], ["/api/officer/unkeep", {"party": "zeta"}])
        reopen = json.loads(_request(_OFFICER, mode="posts", token="t", click="Reopen"))
        self.assertEqual(reopen[0], ["/api/officer/reopen", {"ref": "adventurer:2"}])

    def test_party_card_shows_the_keep_line(self):
        for keep, expected in (
            ({"reason": "vendor", "until": "2099-01-01", "expired": False}, "kept until 2099-01-01: vendor"),
            ({"reason": "vendor", "until": "2020-01-01", "expired": True}, "keep expired 2020-01-01: vendor"),
        ):
            board = dict(_BOARD, parties=[dict(_BOARD["parties"][0], name="a", keep=keep)])
            text = node_harness.request(
                _HARNESS_NAME,
                {"src": str(_APP_JS_PATH), "data": board, "hash": "#party/a", "outId": "parties", "mode": "text"},
            )
            self.assertIn(expected, text)
