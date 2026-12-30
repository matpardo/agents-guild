import json
import shutil
import unittest

from guild import context, db, paths, timeutil
from guild.commands import board as board_commands
from tests import node_harness, web_sources
from tests.fake_tmux import NoTmux
from tests.testutil import GuildTestCase

_HARNESS_NAME = "web_drift_harness.js"
_RESPONSES = {"/api/resources": {"machine": None, "projects": []}}
_UNTRUSTED = "<img src=x onerror=alert(1)>"
_PREVIEW = {
    "kind": "preview",
    "folder": "/media/usb/package",
    "renames": [],
    "running": False,
    "ok": True,
    "text": _UNTRUSTED,
    "plan": "digest",
}
_FILL_FOLDER = {"change": {"key": "move-importFolder", "value": "/media/usb/package"}}


def _walk(node):
    yield node
    for child in node["children"]:
        yield from _walk(child)


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class WebMigrateViewTests(GuildTestCase):
    def _board(self, export, imported):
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
        return dict(model, migration={"export": export, "import": imported})

    def _render(self, board, mode, actions, steps):
        payload = {
            "src": str(web_sources.WEB_DIR / "app.js"),
            "data": board,
            "hash": "#move",
            "outId": "move",
            "mode": mode,
            "actions": actions,
            "steps": steps,
            "responses": _RESPONSES,
        }
        return node_harness.request(_HARNESS_NAME, payload)

    def _nodes(self, board, actions, steps):
        return list(_walk(json.loads(self._render(board, "tree", actions, steps))))

    def _button(self, nodes, label):
        return next(node for node in nodes if node["tag"] == "button" and node["text"] == label)

    def test_the_view_shows_only_the_move_section_and_links_from_the_sidebar(self):
        board = self._board(None, None)

        hidden = json.loads(self._render(board, "hidden", [], []))
        payload = {
            "src": str(web_sources.WEB_DIR / "app.js"),
            "data": board,
            "hash": "#move",
            "outId": "sidebar",
            "mode": "tree",
            "responses": _RESPONSES,
        }
        sidebar = list(_walk(json.loads(node_harness.request(_HARNESS_NAME, payload))))

        self.assertNotIn("move", hidden)
        self.assertIn("parties", hidden)
        self.assertIn("move", [node["text"] for node in sidebar if node["tag"] == "a"])

    def test_apply_appears_for_the_previewed_folder_and_is_cleared_by_a_change(self):
        board = self._board(None, _PREVIEW)

        untouched = self._nodes(board, [], [])
        matching = self._nodes(board, [_FILL_FOLDER], [])
        renamed = self._nodes(board, [_FILL_FOLDER, {"type": "a=b"}], [])
        moved = self._nodes(board, [_FILL_FOLDER, {"change": {"key": "move-importFolder", "value": "/other"}}], [])

        self.assertTrue(self._button(untouched, "Apply")["hidden"])
        self.assertFalse(self._button(matching, "Apply")["hidden"])
        self.assertTrue(self._button(renamed, "Apply")["hidden"])
        self.assertTrue(self._button(moved, "Apply")["hidden"])

    def test_preview_then_apply_sends_the_typed_word_and_the_previewed_plan(self):
        actions = [
            _FILL_FOLDER,
            {"click": "Preview"},
            {"click": "Apply"},
            {"fill": "import"},
            {"clickDialog": "Apply"},
        ]

        posts = json.loads(self._render(self._board(None, _PREVIEW), "posts", actions, []))

        request = {"folder": "/media/usb/package", "renames": []}
        self.assertEqual(
            posts,
            [
                ["/api/migrate/preview", request],
                ["/api/migrate/import", {**request, "confirm": "import", "plan": "digest"}],
            ],
        )

    def test_export_sends_the_folder_and_the_live_choice(self):
        actions = [
            {"change": {"key": "move-exportFolder", "value": " ~/usb "}},
            {"check": True},
            {"click": "Export"},
        ]

        posts = json.loads(self._render(self._board(None, None), "posts", actions, []))

        self.assertEqual(posts, [["/api/migrate/export", {"folder": "~/usb", "allow_live": True}]])

    def test_a_running_job_disables_both_parts_across_a_refresh(self):
        running = dict(_PREVIEW, kind="export", running=True, ok=None, text="", plan=None)

        nodes = self._nodes(self._board(running, None), [], ["poll"])

        for label in ("Export", "Preview", "Apply"):
            self.assertTrue(self._button(nodes, label)["disabled"], label)
        self.assertIn("running…", [node["text"] for node in nodes])

    def test_package_text_is_shown_as_text(self):
        nodes = self._nodes(self._board(None, _PREVIEW), [], [])

        [output] = [node for node in nodes if node["tag"] == "pre"]
        self.assertEqual((output["text"], output["children"]), (_UNTRUSTED, []))
        self.assertNotIn("img", [node["tag"] for node in nodes])
