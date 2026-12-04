import json

from tests.test_web_write import WebWriteTestCase

_ADD = {"project": "acme", "slug": "d", "title": "Payments", "goal": "Ship", "done_when": "All merged"}


class WebDungeonTests(WebWriteTestCase):
    def _dungeons(self):
        return json.loads(self._get("/api/board", self._host())[1])["dungeons"]

    def _post_ok(self, path, data):
        response, payload = self._post_json(path, self._good_headers(), data)
        self.assertEqual(response.status, 200, payload)

    def _add(self):
        self._post_ok("/api/dungeons/add", _ADD)

    def _status(self, path, data):
        return self._post_json(path, self._good_headers(), data)[0].status

    def test_add_is_reflected_in_the_board(self):
        self._add()
        dungeon = self._dungeons()[0]
        self.assertEqual((dungeon["slug"], dungeon["project"], dungeon["state"]), ("d", "acme", "open"))
        self.assertEqual(dungeon["nodes"], [])

    def test_link_set_item_unlink_and_clear(self):
        self._add()
        self._post_ok("/api/dungeons/d/link", {"ref": "item:docs", "note": "Write docs"})
        self._post_ok("/api/dungeons/d/link", {"ref": "quest:demo", "note": None})
        self.assertEqual(sorted(node["ref"] for node in self._dungeons()[0]["nodes"]), ["demo", "docs"])
        self._post_ok("/api/dungeons/d/set-item", {"ref": "item:docs", "state": "done"})
        states = {node["ref"]: node["state"] for node in self._dungeons()[0]["nodes"]}
        self.assertEqual(states["docs"], "done")
        self._post_ok("/api/dungeons/d/unlink", {"ref": "quest:demo"})
        self.assertEqual([node["ref"] for node in self._dungeons()[0]["nodes"]], ["docs"])
        self._post_ok("/api/dungeons/d/clear", {"force": False})
        self.assertEqual(self._dungeons()[0]["state"], "cleared")

    def test_clear_with_open_pieces_needs_force(self):
        self._add()
        self._post_ok("/api/dungeons/d/link", {"ref": "item:docs", "note": "Write docs"})
        self.assertEqual(self._status("/api/dungeons/d/clear", {"force": False}), 422)
        self.assertEqual(self._dungeons()[0]["state"], "open")
        self._post_ok("/api/dungeons/d/clear", {"force": True})
        self.assertEqual(self._dungeons()[0]["state"], "cleared")

    def test_open_quest_lists_its_dungeons(self):
        code, out, err = self.run_cli(
            ["quest", "add", "pre", "--open", "--no-epic", "--title", "Pre", "--tasks", "T01", "--titles", "First"],
            None,
            self.repo_dir,
        )
        self.assertEqual(code, 0, err)
        self._add()
        self._post_ok("/api/dungeons/d/link", {"ref": "quest:pre", "note": None})
        board = json.loads(self._get("/api/board", self._host())[1])
        self.assertEqual(board["quest_boards"][0]["open_quests"][0]["dungeons"], ["d"])

    def test_missing_token_is_403_for_every_endpoint(self):
        self._add()
        headers = self._good_headers()
        del headers["X-Guild-Token"]
        for path, data in (
            ("/api/dungeons/add", dict(_ADD, slug="e")),
            ("/api/dungeons/d/link", {"ref": "item:x", "note": "x"}),
            ("/api/dungeons/d/unlink", {"ref": "item:x"}),
            ("/api/dungeons/d/set-item", {"ref": "item:x", "state": "done"}),
            ("/api/dungeons/d/clear", {"force": True}),
        ):
            with self.subTest(path=path):
                self.assertEqual(self._post_json(path, headers, data)[0].status, 403)
        self.assertEqual([dungeon["slug"] for dungeon in self._dungeons()], ["d"])

    def test_refusals_are_422(self):
        self._add()
        self.assertEqual(self._status("/api/dungeons/add", _ADD), 422)
        self.assertEqual(self._status("/api/dungeons/add", dict(_ADD, slug="e", project="ghost")), 422)
        self.assertEqual(self._status("/api/dungeons/ghost/link", {"ref": "item:x", "note": "x"}), 422)
        self.assertEqual(self._status("/api/dungeons/d/link", {"ref": "quest:ghost", "note": None}), 422)
        self.assertEqual(self._status("/api/dungeons/d/unlink", {"ref": "quest:demo"}), 422)
        self.assertEqual(self._status("/api/dungeons/d/set-item", {"ref": "item:x", "state": "done"}), 422)
        self._post_ok("/api/dungeons/d/clear", {"force": False})
        self.assertEqual(self._status("/api/dungeons/d/link", {"ref": "item:x", "note": "x"}), 422)

    def test_bad_payloads_are_400(self):
        self._add()
        for path, data in (
            ("/api/dungeons/add", dict(_ADD, goal=3)),
            ("/api/dungeons/add", {"project": "acme"}),
            ("/api/dungeons/d/link", {"ref": "item:x"}),
            ("/api/dungeons/d/link", {"ref": "item:x", "note": 3}),
            ("/api/dungeons/d/link", {"note": None}),
            ("/api/dungeons/d/unlink", {"ref": 3}),
            ("/api/dungeons/d/set-item", {"ref": "item:x"}),
            ("/api/dungeons/d/clear", {}),
            ("/api/dungeons/d/clear", {"force": "yes"}),
        ):
            with self.subTest(path=path, data=data):
                self.assertEqual(self._status(path, data), 400)
